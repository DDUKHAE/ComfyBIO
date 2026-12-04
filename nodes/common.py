"""Common utilities for bioinformatics nodes: sample discovery, batch processing, and UI output summaries."""

import ast
import codecs
import collections
import contextlib
import contextvars
import csv
import hashlib
import inspect
import json
import logging
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import wraps
from pathlib import Path
from typing import Any, List, Literal, Optional, Tuple

_logger = logging.getLogger("ComfyBIO")

try:
    from bioflow.runtime.command_runner import (
        extract_workflow_conda_env,
        get_active_workflow_env,
        resolve_tool_environment,
        scoped_workflow_env,
    )
except ImportError:
    sys.path.append(str(Path(__file__).resolve().parents[1] / "engine" / "src"))
    from bioflow.runtime.command_runner import (
        extract_workflow_conda_env,
        get_active_workflow_env,
        resolve_tool_environment,
        scoped_workflow_env,
    )

from bioflow.runtime.artifacts import (
    CACHE_IGNORE_SUFFIXES,
    CACHE_META_FILES,
    compute_input_fingerprint,
    get_run_output_dir,
    hybrid_dir_hash,
    hybrid_file_hash,
)

try:
    from .preview_plots import collect_node_previews
except (ImportError, ValueError):
    from nodes.preview_plots import collect_node_previews

try:
    from .result_inspector import extract_bam_sample_names
except (ImportError, ValueError):
    from nodes.result_inspector import extract_bam_sample_names

LAST_NODE_SUMMARIES: dict[str, dict[str, Any]] = sys.modules.setdefault("_comfybio_shared_summaries", {})
_PROMPT_WORKSPACES: dict[str, dict[str, Any]] = sys.modules.setdefault("_comfybio_prompt_workspaces", {})
CACHE_FILENAME = ".comfybio_cache.json"
BATCH_STATE_FILENAME = ".comfybio_batch_state.json"
_CACHE_SUMMARY_IGNORE_SUFFIXES = CACHE_IGNORE_SUFFIXES
_CACHE_SUMMARY_IGNORE_NAMES = CACHE_META_FILES | frozenset({"commands.jsonl"})
_REPO_ROOT = Path(__file__).resolve().parents[1]
_REPO_DATA_PATH_RE = re.compile(r"^(?:\./)?(?:custom_nodes/[^/]+/)?(data/.+)$")
_RECORD_CMD_LOCK = threading.Lock()
_BATCH_STATE_LOCK = threading.Lock()


def resolve_repo_relative_path(value: str) -> str:
    """Resolve `data/...` or `custom_nodes/<repo>/data/...` path strings relative to this checkout."""
    if not isinstance(value, str) or "data/" not in value:
        return value
    parts: list[str] = []
    changed = False
    for raw in value.split(","):
        tok = raw.strip()
        if not tok:
            parts.append(raw)
            continue
        if Path(tok).expanduser().exists():
            parts.append(tok)
            continue
        m = _REPO_DATA_PATH_RE.match(tok)
        if m:
            candidate = _REPO_ROOT / m.group(1)
            if candidate.exists() or (
                tok.startswith(("custom_nodes/", "./custom_nodes/"))
                and (_REPO_ROOT / "data").is_dir()
            ):
                parts.append(str(candidate))
                changed = True
                continue
        parts.append(raw)
    return ",".join(parts) if changed else value
_CURRENT_NODE_OUT_DIR: contextvars.ContextVar[Optional[Path]] = contextvars.ContextVar(
    "_CURRENT_NODE_OUT_DIR",
    default=None,
)
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_CURRENT_PROGRESS: contextvars.ContextVar[Optional["_NodeProgressTracker"]] = contextvars.ContextVar(
    "_CURRENT_PROGRESS",
    default=None,
)
_CANCEL_EVENT: contextvars.ContextVar[Optional[threading.Event]] = contextvars.ContextVar(
    "_CANCEL_EVENT",
    default=None,
)
_ACTIVE_CONTAINER_CIDS: contextvars.ContextVar[Optional[list[Path]]] = contextvars.ContextVar(
    "_ACTIVE_CONTAINER_CIDS",
    default=None,
)
_ACTIVE_WORKSPACE: contextvars.ContextVar[Optional[dict[str, Any]]] = contextvars.ContextVar(
    "_ACTIVE_WORKSPACE",
    default=None,
)
_CURRENT_TOOL_BINARIES: contextvars.ContextVar[Optional[set[str]]] = contextvars.ContextVar(
    "_CURRENT_TOOL_BINARIES",
    default=None,
)


def get_active_workspace() -> Optional[dict[str, Any]]:
    """Return active ProjectWorkspace configuration dict for the current execution context."""
    return _ACTIVE_WORKSPACE.get()


@contextlib.contextmanager
def scoped_workspace(workspace_cfg: Optional[dict[str, Any]]):
    """Temporarily bind a ProjectWorkspace configuration dict in the current ContextVar."""
    if not workspace_cfg:
        yield
        return
    token = _ACTIVE_WORKSPACE.set(dict(workspace_cfg))
    try:
        yield
    finally:
        _ACTIVE_WORKSPACE.reset(token)


def register_prompt_workspace(prompt_id: str, workspace_cfg: dict[str, Any]) -> None:
    """Associate a ProjectWorkspace config dict with a running ComfyUI prompt_id."""
    if prompt_id and workspace_cfg:
        _PROMPT_WORKSPACES[str(prompt_id)] = dict(workspace_cfg)


class ComfyBioInterruptedError(RuntimeError):
    """Fallback exception raised when execution is cancelled outside ComfyUI."""


def _is_interrupted() -> bool:
    """Return True if a batch cancel event or ComfyUI processing interrupt has been signaled."""
    ev = _CANCEL_EVENT.get()
    if ev is not None and ev.is_set():
        return True
    try:
        import comfy.model_management as _mm  # type: ignore

        return bool(callable(getattr(_mm, "processing_interrupted", None)) and _mm.processing_interrupted())
    except Exception:
        return False


def _raise_interrupt_error(message: str = "ComfyBIO execution interrupted by user") -> None:
    """Raise ComfyUI's InterruptProcessingException if available, else ComfyBioInterruptedError."""
    try:
        from comfy.model_management import InterruptProcessingException  # type: ignore

        raise InterruptProcessingException(message)
    except ImportError as exc:
        raise ComfyBioInterruptedError(message) from exc


def _clean_progress_line(raw: str) -> str:
    """Strip ANSI codes and extract the last non-empty CR-delimited progress fragment."""
    cleaned = _ANSI_RE.sub("", raw or "")
    parts = [p.strip() for p in cleaned.split("\r") if p.strip()]
    if not parts:
        return ""
    line = parts[-1]
    return line[:157] + "..." if len(line) > 160 else line


class _NodeProgressTracker:
    """Thread-safe live execution progress & CLI log streamer for ComfyUI node panels."""

    def __init__(self, node_class: str, node_id: str = ""):
        self.node_class = node_class
        self.node_id = node_id
        self.started_at = time.perf_counter()
        self.completed = 0
        self.total = 0
        self.recent_lines: collections.deque[str] = collections.deque(maxlen=40)
        self.lock = threading.Lock()
        self.last_emit = 0.0
        self.comfy_pbar = None

    def _status_line_locked(self, elapsed_s: float) -> str:
        if self.total > 0:
            pct = int(round(100 * self.completed / self.total))
            return f"⏳ Running {self.node_class} ({elapsed_s:.1f}s) | {self.completed}/{self.total} samples ({pct}%)"
        return f"⏳ Running {self.node_class} ({elapsed_s:.1f}s)..."

    def emit(self, force: bool = False) -> None:
        now = time.perf_counter()
        with self.lock:
            if not force and (now - self.last_emit) < 0.25:
                return
            self.last_emit = now
            elapsed = round(now - self.started_at, 1)
            pct = int(round(100 * self.completed / self.total)) if self.total > 0 else None
            payload = {
                "node_class": self.node_class,
                "node_id": self.node_id,
                "phase": "running",
                "elapsed_s": elapsed,
                "completed": self.completed,
                "total": self.total,
                "percent": pct,
                "status_line": self._status_line_locked(elapsed),
                "lines": list(self.recent_lines),
            }
        try:
            from server import PromptServer  # type: ignore

            inst = getattr(PromptServer, "instance", None)
            if inst is not None:
                inst.send_sync("comfybio.node_progress", payload)
        except Exception:
            pass

    def start_samples(self, total: int) -> None:
        with self.lock:
            self.total = max(int(total), 0)
            self.completed = 0
            if self.total > 0:
                try:
                    from comfy.utils import ProgressBar  # type: ignore

                    self.comfy_pbar = ProgressBar(self.total, node_id=self.node_id or None)
                except Exception:
                    self.comfy_pbar = None
        self.emit(force=True)

    def advance_sample(self, label: str = "") -> None:
        with self.lock:
            self.completed += 1
            done = self.completed
            tot = self.total
            pbar = self.comfy_pbar
            suffix = f" {label}" if label else ""
            if tot > 0:
                self.recent_lines.append(f"▶ [{done}/{tot}]{suffix}")
            elif label:
                self.recent_lines.append(f"▶ {label}")
        if pbar is not None:
            try:
                pbar.update_absolute(done, tot)
            except Exception:
                pass
        self.emit(force=True)

    def log_command(self, argv) -> None:
        cmd_name = Path(str(argv[0])).name if argv else "tool"
        with self.lock:
            self.recent_lines.append(f"🔎 Running {cmd_name}...")
        self.emit(force=True)

    def log_line(self, raw: str) -> None:
        line = _clean_progress_line(raw)
        if not line:
            return
        with self.lock:
            self.recent_lines.append(line)
        self.emit(force=False)


def _sample_label(sample: Any, idx: int) -> str:
    """Extract a readable sample id from common ComfyBIO sample tuple layouts."""
    if isinstance(sample, (tuple, list)) and sample:
        first = sample[0]
        if isinstance(first, str) and first.strip():
            return first.strip()
        if len(sample) > 1 and isinstance(sample[1], (tuple, list)) and sample[1]:
            inner = sample[1][0]
            if isinstance(inner, str) and inner.strip():
                return inner.strip()
        if isinstance(first, Path):
            return first.name
    return f"sample {idx + 1}"


class BioNodeResult(tuple):
    """Tuple subclass returned by ComfyBIO nodes that carries execution summary metadata.

    Preserves standard Python tuple unpacking, indexing, equality, and JSON serialization
    while exposing `.summary`, `.summary_data`, and `.ui` for ComfyUI display.
    """

    def __new__(cls, items, summary: str = "", summary_data: Optional[dict[str, Any]] = None):
        return super().__new__(cls, items)

    def __init__(self, items, summary: str = "", summary_data: Optional[dict[str, Any]] = None):
        self.summary = summary
        self.summary_data = summary_data or {}
        self.ui = {
            "text": [summary] if summary else [],
            "comfybio_summary": [self.summary_data] if self.summary_data else [],
        }


def _human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{num_bytes} B"


def _quick_file_metric(path: Path) -> str:
    """Extract a lightweight summary metric from common bioinformatics outputs."""
    if not path.is_file():
        if path.is_dir():
            count = sum(1 for p in path.iterdir() if p.is_file())
            return f"{count} files"
        return ""
    name = path.name.lower()
    size = path.stat().st_size
    if size > 50 * 1024 * 1024:
        return ""
    try:
        if name.endswith("fastp.json"):
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            after = data.get("summary", {}).get("after_filtering", {})
            reads = after.get("total_reads")
            q30 = after.get("q30_rate")
            if reads is not None:
                q30_str = f", Q30={q30:.1%}" if isinstance(q30, (int, float)) else ""
                return f"{int(reads):,} reads{q30_str}"
        if name.endswith("log.final.out"):
            text = path.read_text(encoding="utf-8", errors="replace")
            uniq = re.search(r"Uniquely mapped reads %\s*\|\s*([^\s]+)", text)
            if uniq:
                return f"uniq={uniq.group(1)}"
        if name.endswith("deg_summary.json") or name.endswith("_summary.json"):
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, dict):
                parts = [f"{k}={v}" for k, v in list(data.items())[:4] if isinstance(v, (int, float, str))]
                if parts:
                    return ", ".join(parts)
        if name.endswith((".vcf", ".narrowpeak", ".broadpeak", ".bed", ".bedgraph", ".gtf", ".gff", ".gff3")):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                n = sum(1 for line in fh if line.strip() and not line.startswith("#"))
            return f"{n:,} records"
        if name.endswith((".tsv", ".csv", ".sf", ".genes.results", ".isoforms.results", ".ctab")):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                n = sum(1 for line in fh if line.strip())
            return f"{max(n - 1, 0):,} rows"
        if name.endswith((".fa", ".fasta", ".fna")):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                n = sum(1 for line in fh if line.startswith(">"))
            return f"{n:,} seqs"
    except Exception:
        return ""
    return ""


def _extract_analysis_highlights(
    node_name: str,
    outputs: tuple,
    first_out_dir: Optional[Path],
) -> list[str]:
    """Extract concise, lightweight bioinformatics metrics from text/JSON output reports."""
    del node_name  # Parsers inspect actual output artifacts regardless of node name.
    files: list[Path] = []
    dirs: list[Path] = []
    seen_files: set[Path] = set()
    seen_dirs: set[Path] = set()

    def _add_path(p: Path) -> None:
        try:
            rp = p.resolve()
        except Exception:
            rp = p
        if p.is_file() and rp not in seen_files:
            seen_files.add(rp)
            files.append(p)
        elif p.is_dir() and rp not in seen_dirs:
            seen_dirs.add(rp)
            dirs.append(p)

    for val in outputs:
        if not isinstance(val, str):
            continue
        for tok in val.split(","):
            raw = tok.strip()
            if raw:
                p = Path(raw)
                if p.exists():
                    _add_path(p)

    # Also check well-known sibling reports created right next to primary outputs.
    for p in list(files):
        if p.name == "quant.sf":
            meta = p.parent / "aux_info" / "meta_info.json"
            if meta.is_file():
                _add_path(meta)
        elif p.suffix.lower() in (".tsv", ".txt"):
            sib_sum = Path(f"{p}.summary")
            if sib_sum.is_file():
                _add_path(sib_sum)
            sib_json = p.parent / "summary.json"
            if sib_json.is_file():
                _add_path(sib_json)
        elif p.suffix.lower() in (".gz", ".fastq", ".fq", ".bam"):
            try:
                for child in sorted(p.parent.iterdir())[:24]:
                    name_l = child.name.lower()
                    if child.is_file() and (
                        name_l.endswith("_trimming_report.txt")
                        or name_l.endswith("metrics.txt")
                        or name_l == "rnaseq_qc_results.txt"
                    ):
                        _add_path(child)
            except Exception:
                pass

    def _wanted_qc_child(child: Path) -> bool:
        name_l = child.name.lower()
        return child.is_file() and (
            name_l.endswith("_fastqc.zip")
            or name_l == "report.tsv"
            or name_l.endswith("_trimming_report.txt")
            or name_l == "rnaseq_qc_results.txt"
            or name_l.endswith("metrics.txt")
        )

    for d in dirs:
        try:
            for child in sorted(d.iterdir()):
                if _wanted_qc_child(child):
                    _add_path(child)
                elif child.is_dir() and not child.name.startswith("."):
                    for sub in sorted(child.iterdir())[:16]:
                        if _wanted_qc_child(sub):
                            _add_path(sub)
        except Exception:
            pass

    if not dirs and first_out_dir is not None and first_out_dir.is_dir():
        for name in ("report.tsv", "rnaseq_qc_results.txt"):
            cand = first_out_dir / name
            if cand.is_file():
                _add_path(cand)

    highlights: list[str] = []

    try:
        # 1. Fastp JSON
        for p in [x for x in files if x.name.lower().endswith("fastp.json") and x.stat().st_size <= 10 * 1024 * 1024][:3]:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            summ = data.get("summary", {})
            before = summ.get("before_filtering", {})
            after = summ.get("after_filtering", {})
            b_reads = before.get("total_reads")
            a_reads = after.get("total_reads")
            q30 = after.get("q30_rate")
            gc = after.get("gc_content")
            if a_reads is not None:
                sid = sample_name(p)
                pct = (100.0 * a_reads / b_reads) if b_reads else None
                parts = []
                if b_reads is not None and pct is not None:
                    parts.append(f"{int(b_reads):,} -> {int(a_reads):,} reads ({pct:.1f}%)")
                else:
                    parts.append(f"{int(a_reads):,} reads")
                if isinstance(q30, (int, float)):
                    parts.append(f"Q30={q30:.1%}")
                if isinstance(gc, (int, float)):
                    parts.append(f"GC={gc:.1%}")
                highlights.append(f"  📊 Fastp ({sid}): {', '.join(parts)}")

        # 2. Cutadapt text report
        for p in [x for x in files if x.name.lower().endswith(".cutadapt.txt") and x.stat().st_size <= 5 * 1024 * 1024][:3]:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m_tot = re.search(r"Total (?:read pairs|reads) processed:\s+([\d,]+)", txt)
            m_wrt = re.search(r"(?:Pairs|Reads) written \(passing filters\):\s+([\d,]+)\s+\(([^)]+)\)", txt)
            if m_tot and m_wrt:
                highlights.append(
                    f"  📊 Cutadapt ({sample_name(p)}): {m_tot.group(1)} -> {m_wrt.group(1)} ({m_wrt.group(2)}) written"
                )

        # 3. FastQC zips
        fqc_zips = [x for x in files if x.name.lower().endswith("_fastqc.zip")][:24]
        if fqc_zips:
            pass_n = warn_n = fail_n = 0
            failed_mods: list[str] = []
            for zp in fqc_zips:
                try:
                    with zipfile.ZipFile(zp, "r") as zf:
                        sum_names = [n for n in zf.namelist() if n.endswith("summary.txt")]
                        if not sum_names:
                            continue
                        raw = zf.read(sum_names[0]).decode("utf-8", errors="replace")
                        for line in raw.splitlines():
                            cols = line.split("\t")
                            if len(cols) >= 2:
                                st = cols[0].strip().upper()
                                if st == "PASS":
                                    pass_n += 1
                                elif st == "WARN":
                                    warn_n += 1
                                elif st == "FAIL":
                                    fail_n += 1
                                    if cols[1] not in failed_mods and len(failed_mods) < 3:
                                        failed_mods.append(cols[1])
                except Exception:
                    continue
            if pass_n + warn_n + fail_n > 0:
                extra = f" (fail: {', '.join(failed_mods)})" if failed_mods else ""
                highlights.append(
                    f"  📊 FastQC ({len(fqc_zips)} files): PASS={pass_n}, WARN={warn_n}, FAIL={fail_n}{extra}"
                )

        # 4. STAR Log.final.out
        for p in [x for x in files if x.name.lower().endswith("log.final.out") and x.stat().st_size <= 2 * 1024 * 1024][:3]:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m_in = re.search(r"Number of input reads\s*\|\s*(\d+)", txt)
            m_un = re.search(r"Uniquely mapped reads number\s*\|\s*(\d+)", txt)
            m_up = re.search(r"Uniquely mapped reads %\s*\|\s*([^\s]+)", txt)
            m_mp = re.search(r"% of reads mapped to multiple loci\s*\|\s*([^\s]+)", txt)
            if m_in and m_up:
                uniq_part = f"uniq={int(m_un.group(1)):,} ({m_up.group(1)})" if m_un else f"uniq={m_up.group(1)}"
                multi_part = f", multi={m_mp.group(1)}" if m_mp else ""
                highlights.append(
                    f"  📊 STAR ({sample_name(p)}): in={int(m_in.group(1)):,}, {uniq_part}{multi_part}"
                )

        # 5. Salmon aux_info/meta_info.json
        for p in [x for x in files if x.name == "meta_info.json" and x.stat().st_size <= 5 * 1024 * 1024][:3]:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            num_proc = data.get("num_processed")
            num_map = data.get("num_mapped")
            pct_map = data.get("percent_mapped")
            libs = data.get("library_types") or []
            if num_proc is not None and num_map is not None:
                sid = p.parent.parent.name if p.parent.name == "aux_info" else sample_name(p)
                pct_s = f"{pct_map:.2f}%" if isinstance(pct_map, (int, float)) else ""
                lib_s = f", {libs[0]}" if libs else ""
                highlights.append(
                    f"  📊 Salmon ({sid}): {int(num_map):,} / {int(num_proc):,} mapped ({pct_s}{lib_s})"
                )

        # 6. FeatureCounts .summary
        for p in [x for x in files if x.name.lower().endswith(".summary") and x.stat().st_size <= 5 * 1024 * 1024][:2]:
            assigned = total = 0
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                cols = line.split("\t")
                if len(cols) >= 2 and cols[0] != "Status":
                    try:
                        vals = [int(float(v)) for v in cols[1:] if v.strip()]
                    except ValueError:
                        continue
                    row_sum = sum(vals)
                    total += row_sum
                    if cols[0] == "Assigned":
                        assigned += row_sum
            if total > 0:
                highlights.append(
                    f"  📊 FeatureCounts: Assigned={assigned:,} / {total:,} ({100.0 * assigned / total:.1f}%)"
                )

        # 7. Samtools stats
        for p in [x for x in files if x.name.lower().endswith(".stats.txt") and x.stat().st_size <= 10 * 1024 * 1024][:3]:
            sn: dict[str, float] = {}
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.startswith("SN\t"):
                    continue
                cols = line.split("\t")
                if len(cols) >= 3:
                    key = cols[1].rstrip(":").strip()
                    try:
                        sn[key] = float(cols[2])
                    except ValueError:
                        pass
            raw_tot = sn.get("raw total sequences")
            mapped = sn.get("reads mapped")
            if raw_tot and raw_tot > 0 and mapped is not None:
                parts = [f"reads={int(raw_tot):,}", f"mapped={100.0 * mapped / raw_tot:.1f}%"]
                proper = sn.get("reads properly paired")
                if proper is not None and sn.get("reads paired", 0) > 0:
                    parts.append(f"proper_pair={100.0 * proper / raw_tot:.1f}%")
                err_r = sn.get("error rate")
                if err_r is not None:
                    parts.append(f"err={err_r:.4g}")
                highlights.append(f"  📊 Samtools ({sample_name(p)}): {', '.join(parts)}")

        # 8. RSeQC infer_experiment
        for p in [x for x in files if x.name.lower().endswith(".infer_experiment.txt") and x.stat().st_size <= 2 * 1024 * 1024][:3]:
            txt = p.read_text(encoding="utf-8", errors="replace")
            layout = "PairEnd" if "PairEnd" in txt else ("SingleEnd" if "SingleEnd" in txt else "")
            fracs: list[str] = []
            for m in re.finditer(r"Fraction of reads (failed to determine|explained by \"[^\"]+\"):\s*([0-9.]+)", txt):
                lbl = "failed" if m.group(1).startswith("failed") else m.group(1).split('"')[1]
                fracs.append(f"{lbl}={float(m.group(2)):.1%}")
            if fracs:
                prefix_l = f"{layout} | " if layout else ""
                highlights.append(f"  📊 RSeQC ({sample_name(p)}): {prefix_l}{' | '.join(fracs[:3])}")

        # 9. DESeq2 / edgeR DEG summary + top DEGs
        for p in [x for x in files if x.name.lower().endswith(("summary.json", "deg_summary.json")) and not x.name.lower().endswith(".summary.json") and x.stat().st_size <= 2 * 1024 * 1024][:2]:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, dict) and ("total_genes_tested" in data or "total_significant_degs" in data):
                tot = data.get("total_genes_tested", "?")
                sig = data.get("total_significant_degs", "?")
                up = data.get("significant_upregulated", "?")
                dn = data.get("significant_downregulated", "?")
                alpha = data.get("alpha", "?")
                ref = data.get("contrast_reference", "?")
                tgt = data.get("contrast_target", "?")
                highlights.append(
                    f"  📊 DEG ({tgt} vs {ref}): {sig}/{tot} sig (alpha={alpha}, up={up}, down={dn})"
                )

        for p in [x for x in files if "results" in x.name.lower() and x.suffix.lower() in (".csv", ".tsv") and x.stat().st_size <= 10 * 1024 * 1024][:1]:
            delim = "\t" if p.suffix.lower() == ".tsv" else ","
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter=delim)
                fields = reader.fieldnames or []
                p_col = next((c for c in ("padj", "FDR", "adj.P.Val") if c in fields), None)
                l_col = next((c for c in ("log2FoldChange", "logFC") if c in fields), None)
                g_col = fields[0] if fields else None
                if p_col and l_col and g_col:
                    ranked = []
                    for i, row in enumerate(reader):
                        if i >= 50000:
                            break
                        try:
                            padj = float(row[p_col])
                            lfc = float(row[l_col])
                        except (TypeError, ValueError):
                            continue
                        if padj == padj and lfc == lfc:
                            ranked.append((padj, lfc, str(row[g_col])))
                    if ranked:
                        ranked.sort(key=lambda item: item[0])
                        top = ", ".join(f"{g} (LFC={lfc:+.2f}, {p_col}={padj:.2g})" for padj, lfc, g in ranked[:3])
                        highlights.append(f"  📊 Top DEGs: {top}")

        # 10. Plain VCF stats
        for p in [x for x in files if x.suffix.lower() == ".vcf" and x.stat().st_size <= 10 * 1024 * 1024][:2]:
            total_v = snp_v = indel_v = 0
            with p.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if not line or line.startswith("#"):
                        continue
                    cols = line.split("\t", 6)
                    if len(cols) < 5:
                        continue
                    total_v += 1
                    ref = cols[3].strip()
                    alts = [a.strip() for a in cols[4].split(",") if a.strip()]
                    if len(ref) == 1 and alts and all(len(a) == 1 for a in alts):
                        snp_v += 1
                    else:
                        indel_v += 1
                    if total_v >= 100000:
                        break
            if total_v > 0:
                highlights.append(f"  📊 VCF ({p.name}): {total_v:,} variants ({snp_v:,} SNPs, {indel_v:,} Indels)")

        # 11. TrimGalore *_trimming_report.txt
        for p in [x for x in files if x.name.lower().endswith("_trimming_report.txt") and x.stat().st_size <= 2 * 1024 * 1024][:3]:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m_tot = re.search(r"Total reads processed:\s+([\d,]+)", txt)
            m_adp = re.search(r"Reads with adapters:\s+([\d,]+)\s+\(([^)]+)\)", txt)
            m_wrt = re.search(r"Reads written \(passing filters\):\s+([\d,]+)\s+\(([^)]+)\)", txt)
            if m_tot:
                parts = [f"in={m_tot.group(1)}"]
                if m_wrt:
                    parts.append(f"kept={m_wrt.group(2)}")
                if m_adp:
                    parts.append(f"adapter={m_adp.group(2)}")
                highlights.append(f"  📊 TrimGalore ({sample_name(p)}): {', '.join(parts)}")

        # 12. Picard MarkDuplicates metrics
        for p in [x for x in files if x.name.lower().endswith("metrics.txt") and x.stat().st_size <= 5 * 1024 * 1024][:3]:
            hdr_cols: list[str] = []
            val_cols: list[str] = []
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                if "PERCENT_DUPLICATION" in s and not hdr_cols:
                    hdr_cols = s.split("\t")
                elif hdr_cols:
                    val_cols = s.split("\t")
                    break
            if hdr_cols and len(val_cols) >= len(hdr_cols):
                rec = dict(zip(hdr_cols, val_cols))
                try:
                    dup_pct = float(rec["PERCENT_DUPLICATION"]) * 100.0
                    pairs = int(float(rec.get("READ_PAIRS_EXAMINED") or rec.get("UNPAIRED_READS_EXAMINED") or 0))
                    parts = [f"dup={dup_pct:.1f}%"]
                    if pairs > 0:
                        parts.insert(0, f"examined={pairs:,}")
                    highlights.append(f"  📊 Picard ({sample_name(p)}): {', '.join(parts)}")
                except (KeyError, TypeError, ValueError):
                    pass

        # 13. Qualimap RNA-seq QC report
        for p in [x for x in files if x.name.lower() == "rnaseq_qc_results.txt" and x.stat().st_size <= 2 * 1024 * 1024][:3]:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m_exo = re.search(r"exonic\s*=\s*[\d,]+\s*\(([\d.]+%)\)", txt)
            m_int = re.search(r"intronic\s*=\s*[\d,]+\s*\(([\d.]+%)\)", txt)
            m_itr = re.search(r"intergenic\s*=\s*[\d,]+\s*\(([\d.]+%)\)", txt)
            m_bias = re.search(r"5'-3'\s*bias\s*=\s*([0-9.]+)", txt)
            if m_exo:
                sid = p.parent.name if p.parent.name else sample_name(p)
                parts = [f"exonic={m_exo.group(1)}"]
                if m_int:
                    parts.append(f"intronic={m_int.group(1)}")
                if m_itr:
                    parts.append(f"intergenic={m_itr.group(1)}")
                if m_bias:
                    parts.append(f"5'-3' bias={m_bias.group(1)}")
                highlights.append(f"  📊 Qualimap ({sid}): {', '.join(parts)}")

        # 14. QUAST report.tsv
        for p in [x for x in files if x.name.lower() == "report.tsv" and x.stat().st_size <= 2 * 1024 * 1024][:1]:
            kv: dict[str, str] = {}
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                cols = line.split("\t")
                if len(cols) >= 2:
                    kv[cols[0].strip()] = cols[1].strip()
            wanted = [(k, kv[k]) for k in ("# contigs", "Total length", "N50", "GC (%)") if k in kv]
            if wanted:
                highlights.append("  📊 QUAST: " + ", ".join(f"{k}={v}" for k, v in wanted))

        # 15. Fallback compact table preview if no specialized highlights matched
        if not highlights:
            for p in files:
                if (
                    p.suffix.lower() in (".tsv", ".csv", ".tab")
                    and not p.name.lower().endswith((".summary.json", ".summary.txt"))
                    and p.stat().st_size <= 5 * 1024 * 1024
                ):
                    delim = "," if p.suffix.lower() == ".csv" else "\t"
                    preview_rows: list[str] = []
                    with p.open("r", encoding="utf-8", errors="replace") as fh:
                        for line in fh:
                            line = line.strip()
                            if not line:
                                continue
                            cells = [c[:24] for c in line.split(delim)[:4]]
                            preview_rows.append(" | ".join(cells))
                            if len(preview_rows) >= 3:
                                break
                    if preview_rows:
                        highlights.append(f"  📋 Preview ({p.name}): {preview_rows[0]}")
                        for r in preview_rows[1:]:
                            highlights.append(f"     {r}")
                    break
    except Exception:
        return []

    return highlights[:6]


def summarize_node_output(
    node_name: str,
    return_names: tuple,
    outputs: tuple,
    duration_s: float,
    status: str = "SUCCESS",
    error: str = "",
    tracked_out_dir: Optional[Path] = None,
) -> tuple[str, dict[str, Any]]:
    """Build a concise human-readable and structured execution summary for ComfyUI."""
    if status not in ("SUCCESS", "CACHED"):
        short_err = (error or "Execution failed").splitlines()[0][:180]
        summary_text = f"ERR {node_name} ({duration_s:.2f}s): {short_err}"
        return summary_text, {
            "node_class": node_name,
            "status": status,
            "duration_s": round(duration_s, 3),
            "sample_count": 0,
            "outputs": [],
            "previews": [],
            "html_reports": [],
            "lines": [summary_text],
            "summary_text": summary_text,
        }

    port_summaries = []
    max_samples = 0
    total_bytes = 0
    parent_dirs: list[Path] = []

    for idx, val in enumerate(outputs):
        port_label = return_names[idx] if idx < len(return_names) else f"out_{idx}"
        items = [x.strip() for x in str(val).split(",") if x.strip()] if val is not None else []
        if not items:
            continue
        max_samples = max(max_samples, len(items))
        existing = [Path(p) for p in items if Path(p).exists()]
        port_bytes = 0
        resolved_paths: list[str] = []
        for p in existing:
            try:
                rp = p.resolve()
            except OSError:
                rp = p
            resolved_paths.append(str(rp))
            if p.is_file():
                port_bytes += p.stat().st_size
                parent_dirs.append(rp.parent)
            elif p.is_dir():
                parent_dirs.append(rp)
                port_bytes += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        total_bytes += port_bytes
        sample_path = existing[0] if existing else Path(items[0])
        metric = _quick_file_metric(sample_path) if existing else ""
        size_str = _human_size(port_bytes) if existing else "missing"
        count_prefix = f"{len(items)}x " if len(items) > 1 else ""
        detail = f"{count_prefix}{sample_path.name} ({size_str}" + (f", {metric}" if metric else "") + ")"
        port_summaries.append({
            "port": port_label,
            "count": len(items),
            "bytes": port_bytes,
            "sample": sample_path.name,
            "metric": metric,
            "paths": resolved_paths,
            "line": f"  • {port_label}: {detail}",
        })

    first_out_dir: Optional[Path] = None
    if tracked_out_dir is not None and tracked_out_dir.is_dir():
        first_out_dir = tracked_out_dir.resolve()
    else:
        distinct_dirs = list(dict.fromkeys(parent_dirs))
        if len(distinct_dirs) == 1:
            first_out_dir = distinct_dirs[0]
        elif len(distinct_dirs) > 1:
            first_out_dir = distinct_dirs[0]
            try:
                common = Path(os.path.commonpath([str(d) for d in distinct_dirs]))
                out_root = get_default_output_root()
                strictly_below_root = (
                    out_root not in distinct_dirs[0].parents
                    or (common != out_root and out_root in common.parents)
                )
                if (
                    common.is_dir()
                    and common != common.parent
                    and common != out_root
                    and strictly_below_root
                    and all(len(d.relative_to(common).parts) <= 2 for d in distinct_dirs)
                ):
                    first_out_dir = common
            except Exception:
                pass

    prefix = "CACHED" if status == "CACHED" else "OK"
    header = f"{prefix} {node_name} ({duration_s:.2f}s) | {max_samples or 1} sample(s) | {_human_size(total_bytes)}"
    lines = [header] + [p["line"] for p in port_summaries[:6]]
    if len(port_summaries) > 6:
        lines.append(f"  ... +{len(port_summaries) - 6} more output port(s)")
    highlights = _extract_analysis_highlights(node_name, outputs, first_out_dir)
    lines.extend(highlights)
    if first_out_dir is not None:
        lines.append(f"  📁 Output: {first_out_dir}")
    summary_text = "\n".join(lines)

    try:
        previews, html_reports = collect_node_previews(node_name, outputs, first_out_dir)
    except Exception:
        previews, html_reports = [], []

    data = {
        "node_class": node_name,
        "status": status,
        "duration_s": round(duration_s, 3),
        "sample_count": max_samples or 1,
        "total_bytes": total_bytes,
        "output_dir": str(first_out_dir) if first_out_dir else "",
        "outputs": port_summaries,
        "analysis_lines": highlights,
        "previews": previews,
        "html_reports": html_reports,
        "lines": lines,
        "summary_text": summary_text,
    }
    return summary_text, data


def get_default_output_root() -> Path:
    """Return ComfyUI's configured output directory (or local ./output fallback)."""
    try:
        import folder_paths  # type: ignore
    except ImportError:
        return Path("output").resolve()
    return Path(folder_paths.get_output_directory()).resolve()


def _iter_candidate_output_dirs(base_out: Path, node_name: str) -> list[Path]:
    """Return existing <node_name> and numbered <node_name>_N directories in scan order."""
    if not base_out.is_dir():
        return []
    exact = base_out / node_name
    candidates: list[Path] = [exact] if exact.is_dir() else []
    numbered: list[tuple[int, Path]] = []
    prefix = f"{node_name}_"
    for child in base_out.iterdir():
        if child.is_dir() and child.name.startswith(prefix):
            suffix = child.name[len(prefix):]
            if suffix.isdigit() and int(suffix) >= 2:
                numbered.append((int(suffix), child))
    numbered.sort(key=lambda item: item[0])
    candidates.extend(path for _, path in numbered)
    return candidates


def _build_output_manifest(raw_tuple: tuple) -> list[dict[str, Any]]:
    """Capture output files/directories and hybrid hashes for disk-cache integrity verification."""
    manifest: list[dict[str, Any]] = []
    seen: set[Path] = set()
    for val in raw_tuple:
        if not isinstance(val, str):
            continue
        for tok in val.split(","):
            item = tok.strip()
            if not item:
                continue
            p = Path(item).expanduser().resolve()
            if p in seen:
                continue
            seen.add(p)
            if p.is_file():
                st = p.stat()
                manifest.append({
                    "kind": "file",
                    "path": str(p),
                    "size": st.st_size,
                    "mtime_ns": st.st_mtime_ns,
                    "hash": hybrid_file_hash(p),
                })
            elif p.is_dir():
                file_count, dhash, truncated = hybrid_dir_hash(
                    p,
                    ignore_names=_CACHE_SUMMARY_IGNORE_NAMES,
                    ignore_suffixes=_CACHE_SUMMARY_IGNORE_SUFFIXES,
                )
                if truncated:
                    return []
                manifest.append({
                    "kind": "dir",
                    "path": str(p),
                    "file_count": file_count,
                    "dir_hash": dhash,
                    "truncated": truncated,
                })
    return manifest


def _verify_output_manifest(manifest: list[dict[str, Any]]) -> bool:
    """Verify every recorded output artifact still exists on disk and matches its recorded hash."""
    if not manifest:
        return False
    for rec in manifest:
        kind = rec.get("kind")
        raw_path = rec.get("path", "")
        if not raw_path:
            return False
        p = Path(raw_path)
        if kind == "file":
            if not p.is_file():
                return False
            st = p.stat()
            if st.st_size != rec.get("size"):
                return False
            if st.st_mtime_ns != rec.get("mtime_ns") and hybrid_file_hash(p) != rec.get("hash"):
                return False
        elif kind == "dir":
            if not p.is_dir():
                return False
            file_count, dhash, truncated = hybrid_dir_hash(
                p,
                ignore_names=_CACHE_SUMMARY_IGNORE_NAMES,
                ignore_suffixes=_CACHE_SUMMARY_IGNORE_SUFFIXES,
            )
            if truncated or file_count != rec.get("file_count") or dhash != rec.get("dir_hash"):
                return False
        else:
            return False
    return True


def _resolved_tool_signature(cls, active_env: str) -> str:
    """Hash executable paths/stat metadata and Conda env state so upgrades invalidate cache."""
    hasher = hashlib.sha256()
    hasher.update(f"env:{active_env};".encode("utf-8"))
    conda_roots: list[Path] = []
    for env_key in ("CONDA_PREFIX", "MAMBA_ROOT_PREFIX", "CONDA_EXE"):
        val = os.environ.get(env_key, "").strip()
        if val:
            p = Path(val).expanduser()
            if env_key == "CONDA_EXE" and p.name in ("conda", "mamba"):
                conda_roots.append(p.parent.parent)
            else:
                conda_roots.append(p)
    if active_env:
        for root in conda_roots:
            for cand in (root / "envs" / active_env / "conda-meta", root / "conda-meta"):
                if cand.is_dir():
                    try:
                        st = cand.stat()
                        n_meta = sum(1 for _ in cand.glob("*.json"))
                        hasher.update(f"meta:{cand}:{st.st_mtime_ns}:{n_meta};".encode("utf-8"))
                    except OSError:
                        pass
                    break
    for tool_name in tuple(getattr(cls, "TOOL_BINARIES", ()) or ()):
        exe = find_tool(str(tool_name))
        if exe:
            try:
                rp = Path(exe).resolve()
                st = rp.stat()
                hasher.update(f"bin:{tool_name}:{rp}:{st.st_size}:{st.st_mtime_ns};".encode("utf-8"))
            except OSError:
                hasher.update(f"bin:{tool_name}:{exe};".encode("utf-8"))
        else:
            hasher.update(f"bin:{tool_name}:missing;".encode("utf-8"))
    return hasher.hexdigest()[:16]


def _verify_tool_executables(recorded_tools: Any) -> bool:
    """Return True if all previously resolved executable paths still match on-disk size/mtime."""
    if not isinstance(recorded_tools, list):
        return True
    for rec in recorded_tools:
        if not isinstance(rec, dict):
            return False
        raw_exe = rec.get("realpath", "")
        if not raw_exe:
            continue
        p = Path(raw_exe)
        if not p.is_file():
            return False
        try:
            st = p.stat()
            if st.st_size != rec.get("size") or st.st_mtime_ns != rec.get("mtime_ns"):
                return False
        except OSError:
            return False
    return True


def _compute_disk_cache_key(
    cls, orig_fn, self_obj, args, kwargs
) -> tuple[Optional[str], Optional[Path], bool]:
    """Return (cache_key, explicit_output_dir_or_None, use_disk_cache)."""
    flag = os.environ.get("COMFYBIO_DISABLE_DISK_CACHE", "").strip().lower()
    if flag in ("1", "true", "yes"):
        return None, None, False
    try:
        bound = inspect.signature(orig_fn).bind(self_obj, *args, **kwargs)
        bound.apply_defaults()
    except Exception:
        return None, None, False
    params = {k: v for k, v in bound.arguments.items() if k != "self"}
    if "output_dir" not in params:
        return None, None, False
    out_raw = str(params.get("output_dir") or "").strip()
    explicit_dir = Path(out_raw).expanduser().resolve() if out_raw else None
    active_env = get_active_workflow_env() or ""
    try:
        key = compute_input_fingerprint(
            __node_class__=cls.__name__,
            __schema_ver__=2,
            __tool_env__=active_env,
            __tool_path__=os.environ.get("COMFYBIO_TOOL_PATH", ""),
            __tool_sig__=_resolved_tool_signature(cls, active_env),
            ignore_keys=("threads", "max_parallel", "output_dir", "workspace"),
            **params,
        )
    except Exception:
        return None, explicit_dir, False
    return key, explicit_dir, True


def _cache_entry_matches(entry: dict[str, Any], node_name: str, cache_key: str) -> bool:
    return (
        entry.get("version") in (1, 2)
        and entry.get("node_class") == node_name
        and entry.get("cache_key") == cache_key
        and isinstance(entry.get("outputs"), list)
        and _verify_output_manifest(entry.get("output_manifest", []))
        and _verify_tool_executables(entry.get("tool_executables"))
    )


def _find_disk_cache_hit(
    base_out: Path,
    node_name: str,
    cache_key: str,
    explicit_dir: Optional[Path] = None,
) -> Optional[tuple[Path, tuple]]:
    """Search explicit output_dir or existing default output directories for a matching cache entry."""
    if explicit_dir is not None:
        meta_path = explicit_dir / CACHE_FILENAME
        if meta_path.is_file():
            try:
                entry = json.loads(meta_path.read_text(encoding="utf-8"))
                if _cache_entry_matches(entry, node_name, cache_key):
                    return explicit_dir, tuple(entry["outputs"])
                if entry.get("cache_key") and entry.get("cache_key") != cache_key:
                    _logger.warning(
                        "ComfyBIO cache key changed for explicit output_dir %s (%s); overwriting previous outputs.",
                        explicit_dir,
                        node_name,
                    )
            except Exception:
                pass
        return None

    for cand in _iter_candidate_output_dirs(base_out, node_name):
        meta_path = cand / CACHE_FILENAME
        if not meta_path.is_file():
            continue
        try:
            entry = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if _cache_entry_matches(entry, node_name, cache_key):
            return cand, tuple(entry["outputs"])
    return None


def _write_disk_cache(
    run_dir: Path,
    node_name: str,
    cache_key: str,
    raw_tuple: tuple,
    tool_paths: Optional[set[str]] = None,
) -> None:
    """Persist verified cache metadata inside *run_dir* for future restarts."""
    try:
        manifest = _build_output_manifest(raw_tuple)
        if not manifest or not run_dir.is_dir():
            return
        tool_recs: list[dict[str, Any]] = []
        for exe in sorted(tool_paths or ()):
            p = Path(exe)
            if p.is_file():
                try:
                    st = p.stat()
                    tool_recs.append({"realpath": str(p), "size": st.st_size, "mtime_ns": st.st_mtime_ns})
                except OSError:
                    pass
        payload = {
            "version": 2,
            "node_class": node_name,
            "cache_key": cache_key,
            "outputs": list(raw_tuple),
            "output_manifest": manifest,
            "tool_executables": tool_recs,
        }
        tmp_path = run_dir / f".{CACHE_FILENAME}.{os.getpid()}.tmp"
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(run_dir / CACHE_FILENAME)
    except Exception:
        pass


def _infer_run_dir(node_name: str, raw_tuple: tuple, base_out: Path, tracked: Optional[Path]) -> Optional[Path]:
    """Locate the output run folder created by a node invocation."""
    if tracked is not None and tracked.is_dir():
        return tracked
    base_resolved = base_out.resolve()
    prefix = f"{node_name}_"
    for val in raw_tuple:
        if not isinstance(val, str):
            continue
        for tok in val.split(","):
            item = tok.strip()
            if not item:
                continue
            p = Path(item).expanduser().resolve()
            if not p.exists():
                continue
            cur = p if p.is_dir() else p.parent
            for parent in (cur, *cur.parents):
                if parent.parent == base_resolved and (
                    parent.name == node_name or parent.name.startswith(prefix)
                ):
                    return parent
            return cur
    return None


def _get_comfyui_executing_context():
    """Return ComfyUI's current ExecutionContext when running inside ComfyUI, else None."""
    try:
        from comfy_execution.utils import get_executing_context  # type: ignore

        return get_executing_context()
    except Exception:
        return None


def _resolve_prompt_workflow_env(prompt_id: str) -> Optional[str]:
    """Look up `extra.comfybio.conda_env` for a running or queued ComfyUI prompt_id."""
    if not prompt_id:
        return None
    try:
        from server import PromptServer  # type: ignore

        inst = getattr(PromptServer, "instance", None)
        pq = getattr(inst, "prompt_queue", None) if inst is not None else None
        if pq is None or not callable(getattr(pq, "get_current_queue_volatile", None)):
            return None
        running, queued = pq.get_current_queue_volatile()
        target = str(prompt_id)
        for bucket in (running or (), queued or ()):
            for item in bucket:
                if isinstance(item, (tuple, list)) and len(item) >= 4 and str(item[1]) == target:
                    env = extract_workflow_conda_env(item[3])
                    if env:
                        return env
    except Exception:
        pass
    return None


def _emit_summary_event(data: dict[str, Any]) -> None:
    """Publish execution summary to ComfyUI frontend websocket if PromptServer is active."""
    try:
        from server import PromptServer  # type: ignore
        inst = getattr(PromptServer, "instance", None)
        if inst is not None:
            inst.send_sync("comfybio.node_summary", data)
    except Exception:
        pass


def _attach_error_diagnosis(data: dict[str, Any], exc: Exception, node_class: str) -> None:
    """Attach structured error diagnosis to summary metadata if diagnostics module is available."""
    try:
        from bioflow.runtime.diagnostics import diagnose_error

        diag = diagnose_error(exc, node_class=node_class)
        if diag:
            data["diagnosis"] = diag
    except Exception:
        pass


def _parse_workspace_cfg(raw: Any) -> Optional[dict[str, Any]]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip().startswith("{"):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return None
    return None


def _workspace_base_out(ws_cfg: Optional[dict[str, Any]]) -> Path:
    if not ws_cfg:
        return get_default_output_root()
    base_raw = str(ws_cfg.get("base_output_dir") or "").strip()
    base = Path(base_raw).expanduser().resolve() if base_raw else get_default_output_root()
    proj = str(ws_cfg.get("project_name") or "").strip()
    rid = str(ws_cfg.get("run_id") or "").strip()
    if proj:
        base = base / proj
    if rid:
        base = base / rid
    return base


def _apply_workspace_thread_guard(
    orig_fn, self_obj, args: tuple, kwargs: dict[str, Any], ws_cfg: Optional[dict[str, Any]]
) -> tuple[tuple, dict[str, Any]]:
    """Clamp `threads` parameter against ProjectWorkspace total_cpu_budget // max_parallel."""
    if not ws_cfg or cls_has_no_budget(ws_cfg):
        return args, kwargs
    try:
        budget = int(ws_cfg.get("total_cpu_budget") or 0)
    except (TypeError, ValueError):
        return args, kwargs
    if budget <= 0:
        return args, kwargs
    try:
        bound = inspect.signature(orig_fn).bind_partial(self_obj, *args, **kwargs)
        bound.apply_defaults()
    except Exception:
        return args, kwargs
    if "threads" not in bound.arguments or not isinstance(bound.arguments["threads"], int):
        return args, kwargs
    cur_threads = bound.arguments["threads"]
    try:
        mp = max(1, int(bound.arguments.get("max_parallel") or 1))
    except (TypeError, ValueError):
        mp = 1
    cap = max(1, budget // mp)
    eff = cap if cur_threads <= 0 else min(cur_threads, cap)
    if eff != cur_threads:
        sig_params = list(inspect.signature(orig_fn).parameters.keys())
        if "threads" in sig_params:
            t_idx = sig_params.index("threads") - 1
            if 0 <= t_idx < len(args):
                args_l = list(args)
                args_l[t_idx] = eff
                args = tuple(args_l)
            else:
                kwargs = dict(kwargs)
                kwargs["threads"] = eff
    return args, kwargs


def cls_has_no_budget(ws_cfg: dict[str, Any]) -> bool:
    return not bool(ws_cfg.get("total_cpu_budget"))


def wrap_node_run_with_summary(cls):
    """Wrap cls.<FUNCTION> once so runs record and emit an execution summary."""
    if getattr(cls, "_comfybio_summary_wrapped", False):
        return cls
    func_name = getattr(cls, "FUNCTION", "run")
    orig_fn = getattr(cls, func_name, None)
    if not callable(orig_fn):
        return cls

    @wraps(orig_fn)
    def wrapped(self, *args, **kwargs):
        t0 = time.perf_counter()
        args = tuple(resolve_repo_relative_path(a) if isinstance(a, str) else a for a in args)
        kwargs = {
            k: (resolve_repo_relative_path(v) if isinstance(v, str) and k != "extra_command" else v)
            for k, v in kwargs.items()
        }
        exec_ctx = _get_comfyui_executing_context()
        node_id = str(getattr(exec_ctx, "node_id", "") or "")
        prompt_id = str(getattr(exec_ctx, "prompt_id", "") or "")
        prompt_env = _resolve_prompt_workflow_env(prompt_id) if prompt_id else None
        ws_cfg = (
            _parse_workspace_cfg(kwargs.get("workspace"))
            or (dict(_PROMPT_WORKSPACES[prompt_id]) if prompt_id and prompt_id in _PROMPT_WORKSPACES else None)
            or get_active_workspace()
        )
        summary_key = f"{cls.__name__}#{node_id}" if node_id else cls.__name__

        def _record_summary(summary_data: dict[str, Any]) -> None:
            if node_id:
                summary_data["node_id"] = node_id
            cls._last_summary = summary_data
            LAST_NODE_SUMMARIES[summary_key] = summary_data

        with scoped_workflow_env(prompt_env), scoped_workspace(ws_cfg):
            args, kwargs = _apply_workspace_thread_guard(orig_fn, self, args, kwargs, ws_cfg)
            cache_key, explicit_dir, use_disk_cache = _compute_disk_cache_key(cls, orig_fn, self, args, kwargs)
            base_out = _workspace_base_out(ws_cfg)
            if use_disk_cache and cache_key:
                hit = _find_disk_cache_hit(base_out, cls.__name__, cache_key, explicit_dir=explicit_dir)
                if hit is not None:
                    cached_dir, cached_tuple = hit
                    dt = time.perf_counter() - t0
                    summary_text, data = summarize_node_output(
                        cls.__name__,
                        getattr(cls, "RETURN_NAMES", ()),
                        cached_tuple,
                        dt,
                        status="CACHED",
                        tracked_out_dir=cached_dir,
                    )
                    _record_summary(data)
                    _emit_summary_event(data)
                    bio_result = BioNodeResult(cached_tuple, summary=summary_text, summary_data=data)
                    if exec_ctx is not None:
                        return {"ui": bio_result.ui, "result": cached_tuple}
                    return bio_result

            token = _CURRENT_NODE_OUT_DIR.set(None)
            tool_tok = _CURRENT_TOOL_BINARIES.set(set())
            prog_token = None
            if exec_ctx is not None:
                tracker = _NodeProgressTracker(cls.__name__, node_id)
                prog_token = _CURRENT_PROGRESS.set(tracker)
                tracker.emit(force=True)
            try:
                raw = orig_fn(self, *args, **kwargs)
                tracked_out = _CURRENT_NODE_OUT_DIR.get()
                used_tools = set(_CURRENT_TOOL_BINARIES.get() or ())
            except Exception as exc:
                dt = time.perf_counter() - t0
                _, data = summarize_node_output(
                    cls.__name__,
                    getattr(cls, "RETURN_NAMES", ()),
                    (),
                    dt,
                    status="FAILED",
                    error=str(exc),
                )
                _attach_error_diagnosis(data, exc, cls.__name__)
                _record_summary(data)
                _emit_summary_event(data)
                raise
            finally:
                if prog_token is not None:
                    _CURRENT_PROGRESS.reset(prog_token)
                _CURRENT_TOOL_BINARIES.reset(tool_tok)
                _CURRENT_NODE_OUT_DIR.reset(token)

        dt = time.perf_counter() - t0
        raw_tuple = raw if isinstance(raw, tuple) else (raw,)
        if cls.__name__ == "ProjectWorkspace" and prompt_id and raw_tuple:
            parsed_ws = _parse_workspace_cfg(raw_tuple[0])
            if parsed_ws:
                register_prompt_workspace(prompt_id, parsed_ws)
        summary_text, data = summarize_node_output(
            cls.__name__,
            getattr(cls, "RETURN_NAMES", ()),
            raw_tuple,
            dt,
            status="SUCCESS",
            tracked_out_dir=(tracked_out or explicit_dir),
        )
        _record_summary(data)
        out_dir = data.get("output_dir")
        if out_dir:
            try:
                out_path = Path(out_dir)
                if out_path.is_dir():
                    (out_path / f"{cls.__name__}.summary.txt").write_text(summary_text + "\n", encoding="utf-8")
                    (out_path / f"{cls.__name__}.summary.json").write_text(
                        json.dumps(data, indent=2) + "\n", encoding="utf-8"
                    )
            except Exception:
                pass
        if use_disk_cache and cache_key:
            run_dir = explicit_dir or _infer_run_dir(cls.__name__, raw_tuple, base_out, tracked_out)
            if run_dir is not None:
                _write_disk_cache(run_dir, cls.__name__, cache_key, raw_tuple, tool_paths=used_tools)
        _emit_summary_event(data)
        bio_result = BioNodeResult(raw_tuple, summary=summary_text, summary_data=data)
        if exec_ctx is not None:
            return {"ui": bio_result.ui, "result": raw_tuple}
        return bio_result

    setattr(cls, func_name, wrapped)
    cls._comfybio_summary_wrapped = True
    return cls


def resolve_output_dir(value: str, node_name: str) -> Path:
    """Resolve explicit output_dir or fall back to workspace/default output/<node_name>[_N] directory."""
    if value and str(value).strip():
        out = Path(str(value).strip()).expanduser().resolve()
    else:
        ws_cfg = _ACTIVE_WORKSPACE.get()
        if ws_cfg:
            base = _workspace_base_out(ws_cfg)
            base.mkdir(parents=True, exist_ok=True)
            out = base / node_name
            idx = 2
            while out.is_dir() and any(out.iterdir()):
                out = base / f"{node_name}_{idx}"
                idx += 1
        else:
            base = get_default_output_root()
            out = base / node_name
            idx = 2
            while out.is_dir() and any(out.iterdir()):
                out = base / f"{node_name}_{idx}"
                idx += 1
    out.mkdir(parents=True, exist_ok=True)
    _CURRENT_NODE_OUT_DIR.set(out)
    return out


def is_same_directory_pair(fwd_value: str, rev_value: str) -> bool:
    """Return True when both inputs refer to a single identical existing directory."""
    f_raw = resolve_repo_relative_path(str(fwd_value).strip())
    r_raw = resolve_repo_relative_path(str(rev_value).strip())
    if not f_raw or not r_raw or "," in f_raw or "," in r_raw:
        return False
    f_path = Path(f_raw).expanduser().resolve()
    r_path = Path(r_raw).expanduser().resolve()
    return f_path.is_dir() and f_path == r_path


_COMFYBIO_SUMMARY_FILE_RE = re.compile(r"^[A-Z][A-Za-z0-9_]*\.summary\.(?:txt|json)$")


def scan_directory(path: Path, extensions: tuple[str, ...]) -> list[Path]:
    """Return sorted matching files in *path*, preferring direct entries over nested subdirectories."""
    exts = tuple(e.lower() for e in extensions)
    direct = sorted(
        p for p in path.iterdir()
        if p.is_file()
        and not p.name.startswith(".")
        and not _COMFYBIO_SUMMARY_FILE_RE.match(p.name)
        and p.name.lower().endswith(exts)
    )
    if direct:
        return direct
    return sorted(
        p for p in path.rglob("*")
        if p.is_file()
        and not any(part.startswith(".") for part in p.relative_to(path).parts)
        and not _COMFYBIO_SUMMARY_FILE_RE.match(p.name)
        and p.name.lower().endswith(exts)
    )


def discover_files(value: str, port: str, extensions: tuple[str, ...]) -> list[Path]:
    """Resolve one or more files or directories matching extensions."""
    exts = tuple(e.lower() for e in extensions)
    paths: list[Path] = []
    for raw in resolve_repo_relative_path(str(value)).split(","):
        if not raw.strip():
            raise ValueError(f"{port}: empty path {raw!r}")
        path = Path(raw.strip()).expanduser().resolve()
        if path.is_dir():
            found = scan_directory(path, exts)
            if not found:
                raise ValueError(f"{port}: no {extensions} files in {path}")
            paths.extend(found)
        elif path.is_file() and path.name.lower().endswith(exts):
            paths.append(path)
        else:
            raise ValueError(f"{port}: file or directory not found: {path}")
    return paths


def check_output_files(paths: list[Optional[Path]], tool_label: str, sid: str = "") -> None:
    """Verify expected output files exist and are non-empty."""
    for path in paths:
        if path is not None and (not path.exists() or (path.is_file() and path.stat().st_size == 0)):
            ctx = f" for {sid}" if sid else ""
            raise RuntimeError(f"{tool_label}: expected output missing or empty{ctx}: {path}")


def require_tool(executable: str, bioconda_pkg: Optional[str] = None) -> str:
    """Locate executable via find_tool or raise an actionable installation error."""
    exe = find_tool(executable, required_pkg=bioconda_pkg)
    if exe is None:
        pkg = bioconda_pkg or executable
        raise RuntimeError(f"{executable} executable not found; install bioconda package {pkg}")
    return exe


def ensure_bam_index(bam_path: Any) -> Any:
    """Return an existing ``.bai``/``.csi`` index for *bam_path*, creating one via ``samtools index`` if needed."""
    from pathlib import Path

    bam = Path(bam_path)
    for candidate in (Path(f"{bam}.bai"), bam.with_suffix(".bai"), Path(f"{bam}.csi")):
        if candidate.exists() and candidate.stat().st_size > 0:
            return candidate
    samtools = require_tool("samtools", "samtools")
    proc = run_tool([samtools, "index", str(bam)], capture_output=True, text=True)
    idx = Path(f"{bam}.bai")
    if proc.returncode != 0 or not idx.exists():
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"samtools index failed for {bam}: {detail}")
    return idx


def ensure_fasta_index(fasta_path: Any) -> Any:
    """Return an existing ``.fai`` index for *fasta_path*, creating one via ``samtools faidx`` if needed."""
    from pathlib import Path

    fa = Path(fasta_path)
    fai = Path(f"{fa}.fai")
    if fai.exists() and fai.stat().st_size > 0:
        return fai
    samtools = require_tool("samtools", "samtools")
    proc = run_tool([samtools, "faidx", str(fa)], capture_output=True, text=True)
    if proc.returncode != 0 or not fai.exists():
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"samtools faidx failed for {fa}: {detail}")
    return fai


class _ExtraToken(str):
    """String token originating from extra_command."""


def _is_cli_flag(token: str) -> bool:
    if not token.startswith("-") or token in ("-", "--"):
        return False
    if token in ("-1", "-2"):
        return True
    body = token[1:]
    if body[0].isdigit() or (body.startswith(".") and len(body) > 1 and body[1].isdigit()):
        return False
    return True


def safe_extra_tokens(extra_command: str, reserved: Optional[set[str]] = None) -> list[str]:
    """Tokenize extra_command and drop flags reserved by managed node ports/widgets."""
    raw_tokens = shlex.split(extra_command or "")
    kept: list[str] = []
    i = 0
    while i < len(raw_tokens):
        tok = raw_tokens[i]
        flag = tok.split("=", 1)[0]
        if reserved and _is_cli_flag(tok) and flag in reserved:
            if "=" not in tok and i + 1 < len(raw_tokens) and not _is_cli_flag(raw_tokens[i + 1]):
                i += 2
            else:
                i += 1
            continue
        kept.append(_ExtraToken(tok))
        if _is_cli_flag(tok) and "=" not in tok and i + 1 < len(raw_tokens) and not _is_cli_flag(raw_tokens[i + 1]):
            kept.append(_ExtraToken(raw_tokens[i + 1]))
            i += 2
        else:
            i += 1
    return kept


def deduplicate_argv_flags(argv: list[str]) -> list[str]:
    """Keep ALL non-extra base arguments untouched and drop duplicate flag occurrences from extra_command."""
    if not argv:
        return []
    out_argv: list[str] = [str(argv[0])]
    rest = argv[1:]
    if not any(isinstance(t, _ExtraToken) for t in rest):
        return [str(a) for a in argv]

    base_flags: set[str] = set()
    flag_takes_value: dict[str, bool] = {}
    i = 0
    while i < len(rest):
        tok = rest[i]
        if isinstance(tok, _ExtraToken):
            i += 1
            continue
        if _is_cli_flag(tok):
            flag = tok.split("=", 1)[0]
            base_flags.add(flag)
            if "=" in tok:
                flag_takes_value[flag] = True
            elif i + 1 < len(rest) and not isinstance(rest[i + 1], _ExtraToken) and not _is_cli_flag(rest[i + 1]):
                flag_takes_value[flag] = True
                i += 1
            else:
                flag_takes_value.setdefault(flag, False)
        i += 1

    i = 0
    while i < len(rest):
        tok = rest[i]
        if not isinstance(tok, _ExtraToken):
            out_argv.append(str(tok))
            i += 1
            continue
        if _is_cli_flag(tok):
            flag = tok.split("=", 1)[0]
            if flag in base_flags:
                if (
                    "=" not in tok
                    and flag_takes_value.get(flag, True)
                    and i + 1 < len(rest)
                    and isinstance(rest[i + 1], _ExtraToken)
                    and not _is_cli_flag(rest[i + 1])
                ):
                    i += 2
                else:
                    i += 1
                continue
            base_flags.add(flag)
            if (
                "=" not in tok
                and i + 1 < len(rest)
                and isinstance(rest[i + 1], _ExtraToken)
                and not _is_cli_flag(rest[i + 1])
            ):
                flag_takes_value[flag] = True
                out_argv.append(str(tok))
                out_argv.append(str(rest[i + 1]))
                i += 2
            else:
                flag_takes_value[flag] = "=" in tok
                out_argv.append(str(tok))
                i += 1
        else:
            out_argv.append(str(tok))
            i += 1
    return out_argv


def run_checked_command(
    argv: list[str],
    out: Path,
    tool_label: str,
    sid: str = "",
    expected: Optional[list[Optional[Path]]] = None,
    stdout_path: Optional[Path] = None,
    cwd: Optional[Path] = None,
    env: Optional[dict[str, str]] = None,
) -> subprocess.CompletedProcess:
    """Record command, execute without shell, raise on failure, and verify expected outputs."""
    argv = deduplicate_argv_flags(argv)
    record_command(out, argv)
    work_cwd = str(cwd or out)
    extra_kw: dict[str, Any] = {}
    if env is not None:
        extra_kw["env"] = env
    if stdout_path is not None:
        stdout_path.parent.mkdir(parents=True, exist_ok=True)
        with open(stdout_path, "wb") as out_fh:
            proc = run_tool(argv, cwd=work_cwd, stdout=out_fh, stderr=subprocess.PIPE, **extra_kw)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace") if isinstance(proc.stderr, bytes) else (proc.stderr or "")
            raise RuntimeError(f"{tool_label} failed (exit {proc.returncode}){f' for {sid}' if sid else ''}: {err}")
    else:
        proc = run_tool(argv, cwd=work_cwd, capture_output=True, text=True, **extra_kw)
        if proc.returncode != 0:
            raise RuntimeError(
                f"{tool_label} failed (exit {proc.returncode}){f' for {sid}' if sid else ''}: {proc.stderr or proc.stdout}"
            )
    if expected:
        check_output_files(expected, tool_label, sid)
    return proc


def resolve_single_inputs(value: str, port: str, extensions: tuple[str, ...]) -> list[tuple[str, Path]]:
    """Resolve single-file/dir/comma-list inputs into unique `(sample_id, path)` pairs."""
    files = discover_files(value, port, extensions)
    samples = [(sample_name(p), p) for p in files]
    ids = [s[0] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{port}: duplicate sample ids in {value!r}: {ids}")
    return samples


def resolve_paired_inputs(
    fwd_value: str,
    rev_value: str = "",
    fwd_port: str = "read1",
    rev_port: str = "read2",
    extensions: tuple[str, ...] = (".fastq", ".fq", ".fastq.gz", ".fq.gz"),
    lane_mode: str = "error",
    merge_dir: Optional[Path] = None,
) -> list[tuple[str, Path, Optional[Path]]]:
    """Resolve paired or single-end sequence inputs into unique `(sample_id, fwd, rev)` tuples."""
    exts_l = tuple(e.lower() for e in extensions)
    fwd_value = resolve_repo_relative_path(str(fwd_value))
    rev_value = resolve_repo_relative_path(str(rev_value)) if rev_value else ""
    if is_same_directory_pair(fwd_value, rev_value):
        rev_value = ""
    fwds = discover_files(fwd_value, fwd_port, exts_l)
    if rev_value and rev_value.strip(" ,"):
        revs = []
        for raw in rev_value.split(","):
            revs.extend(discover_files(raw, rev_port, exts_l) if raw.strip() else [None])
        if len(fwds) != len(revs):
            raise ValueError(f"{rev_port}: expected {len(fwds)} mate paths, got {len(revs)}")
        samples = [
            discover_samples(
                str(f), str(r) if r else "", extensions=exts_l, lane_mode=lane_mode, merge_dir=merge_dir
            )[0]
            for f, r in zip(fwds, revs)
        ]
    else:
        samples = []
        for raw in fwd_value.split(","):
            found = discover_samples(raw.strip(), extensions=exts_l, lane_mode=lane_mode, merge_dir=merge_dir)
            samples.extend(s for s in found if s[1].name.lower().endswith(exts_l))
    samples = [(_clean_stem(sid, is_fastq=False), f, r) for sid, f, r in samples]
    ids = [s[0] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{fwd_port}: duplicate sample ids in {fwd_value!r}: {ids}")
    return samples


def check_input_format(value, port, extensions):
    """Check literal files only; discovery handles directories and missing paths."""
    exts = tuple(e.lower() for e in extensions)
    for raw in resolve_repo_relative_path(str(value)).split(","):
        if not raw.strip():
            continue
        path = Path(raw.strip()).expanduser().resolve()
        if path.is_file() and not path.name.lower().endswith(exts):
            raise ValueError(f'{port}: unsupported file {path}; allowed extensions: {", ".join(extensions)}')


def find_tool(name: str, required_pkg: Optional[str] = None) -> Optional[str]:
    """Like shutil.which, but the installed Conda env comes first.

    Order: COMFYBIO_TOOL_PATH, active workflow env, default mapped env, any other env, then PATH.
    """
    try:
        if required_pkg is not None:
            return resolve_tool_environment(name, required_pkg=required_pkg)[1]
        return resolve_tool_environment(name)[1]
    except (FileNotFoundError, EnvironmentError):
        return None


def _terminate_process_group(proc: subprocess.Popen, grace_s: float = 3.0) -> None:
    """Terminate an external subprocess and its entire process group (SIGTERM -> SIGKILL)."""
    cids = _ACTIVE_CONTAINER_CIDS.get()
    if cids:
        for cid_file in list(cids):
            try:
                if cid_file.is_file():
                    cid = cid_file.read_text(encoding="utf-8").strip()
                    if cid:
                        runtime = "podman" if "podman" in cid_file.name else "docker"
                        subprocess.run([runtime, "kill", cid], capture_output=True, timeout=5)
            except Exception:
                pass
    try:
        if os.name == "posix":
            pgid = os.getpgid(proc.pid)
            os.killpg(pgid, signal.SIGTERM)
        else:
            proc.terminate()
    except ProcessLookupError:
        return
    except Exception:
        try:
            proc.terminate()
        except Exception:
            return

    deadline = time.monotonic() + grace_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.05)

    try:
        if os.name == "posix":
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        else:
            proc.kill()
    except ProcessLookupError:
        return
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _inject_workspace_env(argv: list[Any], env: dict[str, str]) -> None:
    """Apply ProjectWorkspace JVM (-Xmx) and GPU (CUDA_VISIBLE_DEVICES) guards onto env."""
    ws = _ACTIVE_WORKSPACE.get()
    if not ws:
        return
    exe_name = Path(str(argv[0])).name.lower() if argv else ""
    base_name = Path(str(argv[0])).name if argv else ""
    java_tools = ("gatk", "picard", "snpeff", "snpsift", "qualimap", "trimmomatic", "java")
    if any(t in exe_name for t in java_tools) or any("trimmomatic" in str(a).lower() or "snpeff" in str(a).lower() for a in argv[:3]):
        try:
            xmx = int(ws.get("java_xmx_gb") or 0)
            if xmx > 0:
                cur_j = env.get("JAVA_TOOL_OPTIONS", "")
                if "-Xmx" not in cur_j:
                    env["JAVA_TOOL_OPTIONS"] = f"{cur_j} -Xmx{xmx}g".strip()
                cur_o = env.get("_JAVA_OPTIONS", "")
                if "-Xmx" not in cur_o:
                    env["_JAVA_OPTIONS"] = f"{cur_o} -Xmx{xmx}g".strip()
        except (TypeError, ValueError):
            pass
    gpu_val = str(ws.get("gpu_device") or "auto").strip().lower()
    if gpu_val != "auto" and ("python" in base_name or "colabfold" in exe_name or "esmfold" in exe_name or "cellbender" in exe_name):
        if gpu_val == "cpu":
            env["CUDA_VISIBLE_DEVICES"] = ""
        else:
            env["CUDA_VISIBLE_DEVICES"] = gpu_val


def _maybe_wrap_backend_argv(argv: list[Any], env: dict[str, str], cwd_path: Path) -> tuple[list[Any], dict[str, str], Optional[Path]]:
    """Delegate argv transformation to configured ExecutionBackend when container mode is active."""
    try:
        from bioflow.runtime.backends import resolve_execution_backend
    except Exception:
        return argv, env, None

    ws = _ACTIVE_WORKSPACE.get() or {}
    preferred = str(ws.get("backend") or os.environ.get("COMFYBIO_BACKEND", "auto")).strip()
    if preferred in ("conda", ""):
        return argv, env, None
    backend = resolve_execution_backend(preferred)
    if backend is None or backend.name == "conda":
        return argv, env, None

    tool_name = Path(str(argv[0])).name if argv else ""
    env_name = get_active_workflow_env() or ""
    io_paths: list[Path] = []
    for tok in argv[1:]:
        s = str(tok)
        if s.startswith("/"):
            io_paths.append(Path(s))
    return backend.prepare_argv(tool_name, [str(a) for a in argv], env_name, cwd_path, io_paths, ws, env=env)


def run_tool(argv, **kwargs):
    """Execute command in an interrupt-safe process group with tool bin PATH and live streaming."""
    argv_list = list(argv) if argv else []
    env_in = kwargs.pop("env", None)
    env = dict(os.environ if env_in is None else env_in)
    if argv_list and os.path.isabs(str(argv_list[0])):
        env["PATH"] = os.path.dirname(str(argv_list[0])) + os.pathsep + env.get("PATH", "")
        tool_set = _CURRENT_TOOL_BINARIES.get()
        if tool_set is not None:
            try:
                tool_set.add(os.path.realpath(str(argv_list[0])))
            except OSError:
                pass
    _inject_workspace_env(argv_list, env)
    cwd_raw = kwargs.get("cwd") or os.getcwd()
    argv_list, env, cidfile = _maybe_wrap_backend_argv(argv_list, env, Path(str(cwd_raw)))
    kwargs["env"] = env

    tracker = _CURRENT_PROGRESS.get()
    if tracker is not None:
        tracker.log_command(argv_list)

    capture_output = bool(kwargs.pop("capture_output", False))
    want_check = bool(kwargs.pop("check", False))
    timeout_s = kwargs.pop("timeout", None)
    stdin_input = kwargs.pop("input", None)
    want_text = bool(kwargs.pop("text", False) or kwargs.pop("universal_newlines", False))
    encoding = kwargs.pop("encoding", None) or "utf-8"
    errors = kwargs.pop("errors", None) or "replace"

    pipe_out = capture_output or kwargs.get("stdout") == subprocess.PIPE
    pipe_err = capture_output or kwargs.get("stderr") == subprocess.PIPE
    if pipe_out:
        kwargs["stdout"] = subprocess.PIPE
    if pipe_err:
        kwargs["stderr"] = subprocess.PIPE
    if stdin_input is not None:
        kwargs["stdin"] = subprocess.PIPE
    if os.name == "posix" and "start_new_session" not in kwargs:
        kwargs["start_new_session"] = True

    cids = _ACTIVE_CONTAINER_CIDS.get()
    if cidfile is not None and cids is not None:
        cids.append(cidfile)

    proc = subprocess.Popen(argv_list, **kwargs)
    out_buf = bytearray()
    err_buf = bytearray()

    def _pump(pipe, buf: bytearray):
        dec = codecs.getincrementaldecoder(encoding)(errors) if tracker is not None else None
        pending = ""
        fd = pipe.fileno()
        try:
            while True:
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                buf.extend(chunk)
                if tracker is not None and dec is not None:
                    text_chunk = dec.decode(chunk, False)
                    if text_chunk:
                        pending += text_chunk
                        while "\n" in pending:
                            line, pending = pending.split("\n", 1)
                            tracker.log_line(line)
                        if "\r" in pending:
                            parts = pending.split("\r")
                            for part in parts[:-1]:
                                tracker.log_line(part)
                            pending = parts[-1]
            if tracker is not None and dec is not None:
                pending += dec.decode(b"", True)
                if pending.strip():
                    tracker.log_line(pending)
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    threads: list[threading.Thread] = []
    if proc.stdout is not None:
        t_out = threading.Thread(target=_pump, args=(proc.stdout, out_buf), daemon=True)
        t_out.start()
        threads.append(t_out)
    if proc.stderr is not None:
        t_err = threading.Thread(target=_pump, args=(proc.stderr, err_buf), daemon=True)
        t_err.start()
        threads.append(t_err)

    if stdin_input is not None and proc.stdin is not None:
        def _feed_stdin():
            try:
                data = stdin_input.encode(encoding, errors) if isinstance(stdin_input, str) else stdin_input
                proc.stdin.write(data)
                proc.stdin.close()
            except Exception:
                pass

        t_in = threading.Thread(target=_feed_stdin, daemon=True)
        t_in.start()
        threads.append(t_in)

    deadline = (time.monotonic() + float(timeout_s)) if timeout_s is not None else None
    try:
        while proc.poll() is None:
            if _is_interrupted():
                _terminate_process_group(proc)
                if tracker is not None:
                    tracker.log_line("⛔ Cancelled")
                for t in threads:
                    t.join(timeout=1.0)
                _raise_interrupt_error()
            if deadline is not None and time.monotonic() >= deadline:
                _terminate_process_group(proc)
                for t in threads:
                    t.join(timeout=1.0)
                raise subprocess.TimeoutExpired(
                    argv_list,
                    timeout_s,
                    output=bytes(out_buf) if pipe_out else None,
                    stderr=bytes(err_buf) if pipe_err else None,
                )
            time.sleep(0.15)
        rc = proc.returncode
    finally:
        if cidfile is not None:
            try:
                cidfile.unlink(missing_ok=True)
            except Exception:
                pass

    for t in threads:
        t.join()

    if want_text:
        stdout_val = out_buf.decode(encoding, errors) if pipe_out else None
        stderr_val = err_buf.decode(encoding, errors) if pipe_err else None
    else:
        stdout_val = bytes(out_buf) if pipe_out else None
        stderr_val = bytes(err_buf) if pipe_err else None
    if want_check and rc != 0:
        raise subprocess.CalledProcessError(rc, argv_list, output=stdout_val, stderr=stderr_val)
    return subprocess.CompletedProcess(argv_list, rc, stdout_val, stderr_val)


_FASTQ_EXTS = (".fastq.gz", ".fq.gz", ".fastq", ".fq")
_KNOWN_FILE_EXTS = tuple(
    sorted(
        (
            ".fastq.gz", ".fq.gz", ".fa.gz", ".fasta.gz", ".fna.gz", ".bed.gz", ".vcf.gz",
            ".pairs.gz", ".gtf.gz", ".gff3.gz", ".gff.gz", ".bedgraph.gz", ".bg.gz",
            ".genes.results.gz", ".isoforms.results.gz", ".sf.gz", ".tsv.gz",
            ".genes.results", ".isoforms.results",
            ".fastq", ".fq", ".bam", ".sam", ".cram", ".bedgraph", ".bg", ".bigwig", ".bw",
            ".narrowpeak", ".broadpeak", ".bed", ".vcf", ".bcf", ".gtf", ".gff3", ".gff",
            ".fasta", ".fa", ".fna", ".faa", ".pairs", ".cool", ".mcool", ".h5ad", ".h5",
            ".results", ".sf", ".ctab", ".tsv", ".csv", ".txt", ".json", ".html", ".xls",
            ".out", ".tab", ".log", ".sig", ".table", ".gfa", ".paf", ".gz", ".bz2",
        ),
        key=len,
        reverse=True,
    )
)
_UNAMBIGUOUS_MATE_RE = re.compile(
    r"(?:(?:_S\d+)?_L\d{3})?(?:[._-](?:val_[12]|pair[12]|R[12]|fwd|rev))(?:_\d{3})?$",
    re.IGNORECASE,
)
_NUMERIC_MATE_RE = re.compile(
    r"(?:(?:_S\d+)?_L\d{3})?(?:[._-][12])(?:_\d{3})?$",
    re.IGNORECASE,
)
_STAGE_SUFFIXES = tuple(
    sorted(
        (
            ".filtered", ".trimmed", ".unpaired", ".clean", ".preclean", ".repaired", ".singletons",
            ".truncated", ".collapsed", ".porechop", ".umi", ".umi_dedup", ".bbduk", ".seqkit_filtered",
            ".non_rrna", ".rrna", ".aligned", ".sorted", ".markdup", ".dedup", ".rmdup", ".with_rg",
            ".gatk_markdup", ".splitncigar", ".recal", ".bqsr", ".haplotypecaller", ".mutect2",
            ".gatk_filtered", ".mpileup", ".raw", ".norm", ".consensus", ".sniffles", ".cutesv",
            ".ivar_trim", ".ivar", ".snpeff", ".snpsift", ".bowtie", ".bwa", ".minimap2", ".picard",
            ".bamtools", ".cpm", ".coverage", ".unstranded", ".seacr", ".parsed", ".genes", ".isoforms",
            ".qc", ".clustered", ".contigs", ".p_ctg", ".bp", ".proteins", ".prodigal", ".arriba",
            ".fusions", ".discarded", ".paraclu", ".paraclu_input", ".freyja", ".variants", ".depth",
            ".demix", ".kraken2", ".report", ".unclassified", ".amrfinder", ".abricate", ".bracken",
            ".metaphlan", ".sylph", ".mosdepth", ".global", ".dist", ".regions", ".dupradar",
            ".infer_experiment", ".lc_extrap", ".c_curve", ".Aligned", ".sortedByCoord",
            "_peaks", "_summits", "_CpG", "_tags", "_busco", "_genefamilies", "_pathabundance",
            "_pathcoverage", "_trimmed",
        ),
        key=len,
        reverse=True,
    )
)


def _clean_stem(filename: str, is_fastq: Optional[bool] = None) -> str:
    stem = filename
    fastq_flag = is_fastq if is_fastq is not None else filename.lower().endswith(_FASTQ_EXTS)
    while True:
        lower = stem.lower()
        stripped = False
        for ext in _KNOWN_FILE_EXTS:
            if lower.endswith(ext) and len(stem) > len(ext):
                stem = stem[:-len(ext)]
                stripped = True
                break
        if not stripped:
            break

    mate_stripped = False
    while True:
        lower = stem.lower()
        matched = False
        for sfx in _STAGE_SUFFIXES:
            if lower.endswith(sfx.lower()) and len(stem) > len(sfx):
                stem = stem[:-len(sfx)]
                matched = True
                break
        if matched:
            continue
        if not mate_stripped:
            m = _UNAMBIGUOUS_MATE_RE.search(stem)
            if m and m.start() > 0:
                stem = stem[:m.start()]
                mate_stripped = True
                continue
            if fastq_flag:
                m = _NUMERIC_MATE_RE.search(stem)
                if m and m.start() > 0:
                    stem = stem[:m.start()]
                    mate_stripped = True
                    continue
        break
    return stem


def record_command(out_dir, argv) -> None:
    """Append the exact argv and resolved executable to <out_dir>/commands.jsonl (rerun diffing)."""
    argv = [str(a) for a in argv]
    exe = shutil.which(argv[0]) or argv[0]
    with _RECORD_CMD_LOCK:
        with open(Path(out_dir) / "commands.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"argv": argv, "executable": os.path.realpath(exe)}) + "\n")


def _default_sample_input_hash(sample: Any) -> Optional[str]:
    """Build a deterministic SHA-256 hash of Path inputs in a sample item for batch checkpointing."""
    paths: list[Path] = []
    def _collect(obj: Any):
        if isinstance(obj, Path):
            paths.append(obj)
        elif isinstance(obj, (tuple, list)):
            for item in obj:
                _collect(item)
    _collect(sample)
    if not paths:
        return None
    hasher = hashlib.sha256()
    for p in paths:
        if p.is_file():
            hasher.update(f"f:{p}:{hybrid_file_hash(p)};".encode("utf-8"))
        elif p.is_dir():
            cnt, dhash, trunc = hybrid_dir_hash(p)
            hasher.update(f"d:{p}:{cnt}:{dhash}:{trunc};".encode("utf-8"))
        else:
            hasher.update(f"s:{p};".encode("utf-8"))
    return hasher.hexdigest()


def _checkpoint_outputs_exist(res: Any) -> bool:
    """Verify serialized output paths from a cached batch sample still exist on disk."""
    vals: list[str] = []
    if isinstance(res, str):
        vals = [res]
    elif isinstance(res, list):
        vals = [str(v) for v in res if isinstance(v, str)]
    else:
        return True
    checked_any = False
    for raw in vals:
        s = raw.strip()
        if not s:
            continue
        p = Path(s)
        if p.is_absolute():
            checked_any = True
            if not p.exists():
                return False
    return checked_any or bool(vals)


def _deserialize_sample_result(val: Any) -> Any:
    return tuple(val) if isinstance(val, list) else val


def _serialize_sample_result(val: Any) -> Any:
    if isinstance(val, tuple):
        return list(val)
    return val


def _load_batch_state(state_path: Optional[Path]) -> dict[str, Any]:
    if state_path is None or not state_path.is_file():
        return {"samples": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("samples"), dict):
            return data
    except Exception:
        pass
    return {"samples": {}}


def _save_batch_state(state_path: Optional[Path], state: dict[str, Any]) -> None:
    if state_path is None:
        return
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = state_path.parent / f".{state_path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, state_path)
    except Exception:
        pass


def run_per_sample(
    fn,
    samples,
    max_parallel: int = 1,
    *,
    checkpoint_dir: Optional[Path] = None,
    sample_id_fn=None,
    sample_hash_fn=None,
) -> list:
    """fn(sample) for every sample, at most max_parallel at once; preserves order & supports checkpoint/cancel."""
    samples = list(samples)
    tracker = _CURRENT_PROGRESS.get()
    if tracker is not None and samples:
        tracker.start_samples(len(samples))

    disable_cache = os.environ.get("COMFYBIO_DISABLE_DISK_CACHE", "").strip().lower() in ("1", "true", "yes")
    ckpt_dir = checkpoint_dir or _CURRENT_NODE_OUT_DIR.get()
    state_path = (ckpt_dir / BATCH_STATE_FILENAME) if (ckpt_dir is not None and not disable_cache) else None

    existing_cancel = _CANCEL_EVENT.get()
    cancel_event = existing_cancel if existing_cancel is not None else threading.Event()
    cids_list: list[Path] = _ACTIVE_CONTAINER_CIDS.get() if _ACTIVE_CONTAINER_CIDS.get() is not None else []

    with _BATCH_STATE_LOCK:
        batch_state = _load_batch_state(state_path)
    sample_entries = batch_state.setdefault("samples", {})

    def _sid(sample: Any, idx: int) -> str:
        if callable(sample_id_fn):
            return str(sample_id_fn(sample, idx))
        return _sample_label(sample, idx)

    def _shash(sample: Any) -> Optional[str]:
        if callable(sample_hash_fn):
            return sample_hash_fn(sample)
        return _default_sample_input_hash(sample)

    def _run_or_resume(idx: int, sample: Any):
        if cancel_event.is_set() or _is_interrupted():
            _raise_interrupt_error()
        sid = _sid(sample, idx)
        in_hash = _shash(sample) if state_path is not None else None
        if state_path is not None and in_hash is not None:
            with _BATCH_STATE_LOCK:
                rec = sample_entries.get(sid)
            if (
                isinstance(rec, dict)
                and rec.get("status") == "DONE"
                and rec.get("input_hash") == in_hash
                and _checkpoint_outputs_exist(rec.get("outputs"))
            ):
                return _deserialize_sample_result(rec["outputs"])
        try:
            res = fn(sample)
        except Exception as exc:
            if state_path is not None and in_hash is not None:
                with _BATCH_STATE_LOCK:
                    sample_entries[sid] = {"status": "FAILED", "input_hash": in_hash, "error": str(exc)}
                    _save_batch_state(state_path, batch_state)
            raise
        if state_path is not None and in_hash is not None:
            with _BATCH_STATE_LOCK:
                sample_entries[sid] = {
                    "status": "DONE",
                    "input_hash": in_hash,
                    "outputs": _serialize_sample_result(res),
                }
                _save_batch_state(state_path, batch_state)
        return res

    cancel_tok = _CANCEL_EVENT.set(cancel_event) if existing_cancel is None else None
    cids_tok = _ACTIVE_CONTAINER_CIDS.set(cids_list) if _ACTIVE_CONTAINER_CIDS.get() is None else None
    try:
        if max_parallel <= 1 or len(samples) <= 1:
            out = []
            for idx, sample in enumerate(samples):
                if cancel_event.is_set() or _is_interrupted():
                    _raise_interrupt_error()
                out.append(_run_or_resume(idx, sample))
                if tracker is not None:
                    tracker.advance_sample(_sid(sample, idx))
            return out

        with ThreadPoolExecutor(max_workers=max_parallel) as pool:
            future_to_label = {}
            futures = []
            for idx, sample in enumerate(samples):
                ctx = contextvars.copy_context()
                fut = pool.submit(ctx.run, _run_or_resume, idx, sample)
                futures.append(fut)
                future_to_label[fut] = _sid(sample, idx)
            for done in as_completed(futures):
                exc = done.exception()
                if exc is not None:
                    cancel_event.set()
                    for f in futures:
                        f.cancel()
                    raise exc
                if tracker is not None:
                    tracker.advance_sample(future_to_label[done])
            return [f.result() for f in futures]
    except Exception:
        cancel_event.set()
        raise
    finally:
        if cids_tok is not None:
            _ACTIVE_CONTAINER_CIDS.reset(cids_tok)
        if cancel_tok is not None:
            _CANCEL_EVENT.reset(cancel_tok)


def split_paths(value: str) -> List[Path]:
    """Batch ports carry comma-joined paths; returns them resolved, empties dropped."""
    return [Path(x.strip()).expanduser().resolve() for x in resolve_repo_relative_path(str(value)).split(",") if x.strip()]


def sample_name(path: Path) -> str:
    """Sample id of a per-sample file: preserves dotted sample names while stripping known stages/extensions."""
    if path.name.startswith("Aligned."):
        return path.parent.name
    return _clean_stem(path.name)


_LANE_TAG_RE = re.compile(r"_L(\d{3})(?:[^A-Za-z0-9]|$)", re.IGNORECASE)


def _extract_lane_number(filename: str) -> int:
    m = _LANE_TAG_RE.search(filename)
    return int(m.group(1)) if m else 0


def _concat_fastq_lanes(src_paths: list[Path], dest_path: Path) -> Path:
    """Concatenate multi-lane FASTQ(.gz) streams byte-wise into *dest_path*."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.parent / f".{dest_path.name}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as wfh:
        for src in src_paths:
            with open(src, "rb") as rfh:
                shutil.copyfileobj(rfh, wfh, 1 << 20)
    os.replace(tmp_path, dest_path)
    return dest_path


def discover_samples(
    fwd_input: str,
    rev_input: str = "",
    extensions: Optional[tuple[str, ...]] = None,
    lane_mode: Literal["error", "merge", "separate"] = "error",
    merge_dir: Optional[Path] = None,
) -> List[Tuple[str, Path, Optional[Path]]]:
    """Discover sample file pairs or single files from a file path, directory path, or comma-separated paths.

    Handles multi-lane Illumina FASTQs via *lane_mode*:
      - "error" (default): raise ValueError rather than silently dropping lanes.
      - "separate": preserve `_L001` lane suffix as distinct per-lane samples.
      - "merge": byte-concatenate R1 (and R2) lanes per sample into *merge_dir*.
    """
    if lane_mode not in ("error", "merge", "separate"):
        raise ValueError(f"lane_mode: expected 'error', 'merge', or 'separate', got {lane_mode!r}")

    fwd_raw = resolve_repo_relative_path(str(fwd_input).strip())
    rev_raw = resolve_repo_relative_path(str(rev_input).strip()) if rev_input else ""
    if not fwd_raw:
        raise ValueError("Input reads / file path cannot be empty")

    # 1. Comma-separated list of files or directories
    if "," in fwd_raw:
        fwds = [Path(x.strip()).expanduser().resolve() for x in fwd_raw.split(",") if x.strip()]
        revs = [Path(x.strip()).expanduser().resolve() for x in rev_raw.split(",") if x.strip()] if rev_raw else []
        if rev_raw and len(revs) != len(fwds):
            raise ValueError(f"Mismatched forward ({len(fwds)}) and reverse ({len(revs)}) file counts.")
        samples = []
        for idx, f in enumerate(fwds):
            if not f.is_file() and not f.is_dir():
                raise FileNotFoundError(f"Input path not found: {f}")
            if f.is_dir():
                rev_item = revs[idx] if idx < len(revs) else None
                rev_arg = "" if (rev_item is None or rev_item == f) else str(rev_item)
                sub = discover_samples(str(f), rev_arg, extensions=extensions, lane_mode=lane_mode, merge_dir=merge_dir)
                samples.extend(sub)
                continue
            r = revs[idx] if idx < len(revs) else None
            if r is not None and not r.is_file():
                raise FileNotFoundError(f"Reverse mate file not found: {r}")
            stem = _clean_stem(f.name)
            samples.append((stem, f, r))
        return samples

    fwd_path = Path(fwd_raw).expanduser().resolve()
    rev_path = Path(rev_raw).expanduser().resolve() if rev_raw else None

    # 2. Single file input
    if fwd_path.is_file():
        if rev_raw:
            if not rev_path.is_file():
                raise FileNotFoundError(f"Reverse mate file not found: {rev_path}")
        stem = _clean_stem(fwd_path.name)
        return [(stem, fwd_path, rev_path)]

    # 3. Directory input
    if not fwd_path.exists():
        raise FileNotFoundError(f"Forward input file or directory not found: {fwd_path}")
    if not fwd_path.is_dir():
        raise FileNotFoundError(f"Input path is neither a file nor a directory: {fwd_path}")
    if rev_raw and rev_path == fwd_path:
        rev_raw = ""
        rev_path = None
    if rev_raw and not rev_path.is_dir():
        raise FileNotFoundError(f"Reverse input directory not found: {rev_path}")

    exts = tuple(e.lower() for e in (extensions or (".fastq.gz", ".fq.gz", ".fastq", ".fq", ".truncated.gz", ".collapsed.gz", ".bam", ".sam", ".cram")))
    if rev_raw and rev_path is not None:
        fwd_files = scan_directory(fwd_path, exts)
        rev_files = scan_directory(rev_path, exts)
        if not fwd_files or not rev_files:
            raise FileNotFoundError(f"No sequencing files matching {exts} found in directory: {fwd_path} or {rev_path}")
        if len(fwd_files) != len(rev_files):
            raise ValueError(f"Mismatched file counts between {fwd_path} ({len(fwd_files)}) and {rev_path} ({len(rev_files)})")
        return [(_clean_stem(f.name), f, r) for f, r in zip(fwd_files, rev_files)]

    all_files = scan_directory(fwd_path, exts)

    if not all_files:
        raise FileNotFoundError(f"No sequencing files (FASTQ/BAM/SAM) found in directory: {fwd_path}")

    r1_pattern = re.compile(r"^(.*?)(?:(?:_S\d+)?_L\d{3})?(?:[._-](?:R1|1|val_1|pair1|fwd))(?:_\d{3})?(\.fastq.*|\.fq.*)$", re.IGNORECASE)
    r2_pattern = re.compile(r"^(.*?)(?:(?:_S\d+)?_L\d{3})?(?:[._-](?:R2|2|val_2|pair2|rev))(?:_\d{3})?(\.fastq.*|\.fq.*)$", re.IGNORECASE)

    r1_map: dict[str, list[tuple[int, Path]]] = {}
    r2_map: dict[str, list[tuple[int, Path]]] = {}
    unpaired: list[Path] = []

    for f in all_files:
        name = f.name
        m1 = r1_pattern.match(name)
        m2 = r2_pattern.match(name)
        lane_num = _extract_lane_number(name)
        if m1 and not m2:
            key = _clean_stem(m1.group(1), is_fastq=False)
            r1_map.setdefault(key, []).append((lane_num, f))
        elif m2 and not m1:
            key = _clean_stem(m2.group(1), is_fastq=False)
            r2_map.setdefault(key, []).append((lane_num, f))
        else:
            unpaired.append(f)

    samples: List[Tuple[str, Path, Optional[Path]]] = []
    target_merge_dir: Optional[Path] = None

    for key in sorted(r1_map.keys()):
        r1_lanes = sorted(r1_map[key], key=lambda item: (item[0], item[1].name))
        r2_lanes = sorted(r2_map.get(key, []), key=lambda item: (item[0], item[1].name))

        if len(r1_lanes) == 1 and len(r2_lanes) <= 1:
            r2_f = r2_lanes[0][1] if r2_lanes else None
            samples.append((key, r1_lanes[0][1], r2_f))
            continue

        lane_labels = ", ".join(f.name for _, f in r1_lanes)
        if lane_mode == "error":
            raise ValueError(
                f"Multiple Illumina lanes detected for {key} ({lane_labels}); "
                "connect SampleSheet or CatFastq / set lane_mode='merge'"
            )

        if r2_lanes and (len(r1_lanes) != len(r2_lanes) or [ln for ln, _ in r1_lanes] != [ln for ln, _ in r2_lanes]):
            raise ValueError(
                f"Mismatched Illumina lane counts or numbers between R1 and R2 for {key}: "
                f"R1={[ln for ln, _ in r1_lanes]} vs R2={[ln for ln, _ in r2_lanes]}"
            )

        if lane_mode == "separate":
            seen_ids: set[str] = set()
            for idx, (ln, f_path) in enumerate(r1_lanes, start=1):
                sid = f"{key}_L{ln:03d}" if ln > 0 else f"{key}_lane{idx}"
                if sid in seen_ids:
                    sid = f"{sid}_{idx}"
                seen_ids.add(sid)
                r_path = r2_lanes[idx - 1][1] if r2_lanes else None
                samples.append((sid, f_path, r_path))
            continue

        # lane_mode == "merge"
        if target_merge_dir is None:
            if merge_dir is not None:
                target_merge_dir = Path(merge_dir)
            elif _CURRENT_NODE_OUT_DIR.get() is not None:
                target_merge_dir = _CURRENT_NODE_OUT_DIR.get() / "_merged_lanes"
            else:
                target_merge_dir = r1_lanes[0][1].parent / "_comfybio_merged_lanes"

        ext_r1 = ".fastq.gz" if r1_lanes[0][1].name.lower().endswith(".gz") else ".fastq"
        merged_r1 = _concat_fastq_lanes([p for _, p in r1_lanes], target_merge_dir / f"{key}_R1.merged{ext_r1}")
        merged_r2: Optional[Path] = None
        if r2_lanes:
            ext_r2 = ".fastq.gz" if r2_lanes[0][1].name.lower().endswith(".gz") else ".fastq"
            merged_r2 = _concat_fastq_lanes([p for _, p in r2_lanes], target_merge_dir / f"{key}_R2.merged{ext_r2}")
        samples.append((key, merged_r1, merged_r2))

    unmatched_r2 = [f for k, lanes in r2_map.items() if k not in r1_map for _, f in sorted(lanes, key=lambda item: (item[0], item[1].name))]
    for f in unpaired + unmatched_r2:
        stem = _clean_stem(f.name)
        samples.append((stem, f, None))

    samples.sort(key=lambda s: s[0])
    return samples


R_EXTRA_ARGS_HELPER = r"""
comfybio_parse_extra <- function(raw_str, allowed_targets = NULL) {
  if (is.null(raw_str) || !nzchar(trimws(raw_str))) return(list())
  extra <- eval(parse(text = paste0("list(", raw_str, ")")), envir = baseenv())
  if (!is.list(extra) || is.null(names(extra)) || any(!nzchar(names(extra))) || anyDuplicated(names(extra))) {
    stop("extra_command: use unique named R arguments")
  }
  if (!is.null(allowed_targets) && any(!names(extra) %in% allowed_targets)) {
    stop(paste("extra_command: unknown target/argument:", paste(setdiff(names(extra), allowed_targets), collapse = ", ")))
  }
  extra
}

comfybio_validate_args <- function(opts, fun, reserved = character()) {
  if (is.null(opts) || !length(opts)) return(list())
  if (!is.list(opts) || is.null(names(opts)) || any(!nzchar(names(opts))) || anyDuplicated(names(opts))) {
    stop("extra_command: use unique named R arguments")
  }
  f_names <- names(formals(fun))
  if (!("..." %in% f_names) && any(!names(opts) %in% f_names)) {
    stop(paste("extra_command: unknown argument(s):", paste(setdiff(names(opts), f_names), collapse = ", ")))
  }
  if (any(names(opts) %in% reserved)) {
    stop(paste("extra_command: managed argument(s):", paste(intersect(names(opts), reserved), collapse = ", ")))
  }
  opts
}
"""


def parse_python_extra_kwargs(extra_command: str, allowed_keys: set[str] | frozenset[str] | dict[str, Any]) -> dict[str, Any]:
    """Safely parse `key=value` Python kwargs from extra_command without eval()/exec()."""
    raw = (extra_command or "").strip()
    if not raw:
        return {}
    allowed = set(allowed_keys.keys()) if isinstance(allowed_keys, dict) else set(allowed_keys)
    out: dict[str, Any] = {}
    for tok in shlex.split(raw):
        if "=" not in tok:
            raise ValueError(f"extra_command: expected key=value pair, got {tok!r}")
        key, val_str = tok.split("=", 1)
        key = key.strip()
        if not key or key not in allowed:
            raise ValueError(f"extra_command: unsupported option {key!r}; allowed: {sorted(allowed)}")
        v_s = val_str.strip()
        if v_s in ("true", "TRUE"):
            parsed: Any = True
        elif v_s in ("false", "FALSE"):
            parsed = False
        elif v_s in ("none", "null", "NULL"):
            parsed = None
        else:
            try:
                parsed = ast.literal_eval(v_s)
            except (ValueError, SyntaxError):
                parsed = v_s
        if isinstance(allowed_keys, dict) and key in allowed_keys and parsed is not None:
            expected_t = allowed_keys[key]
            if not isinstance(parsed, expected_t):
                raise ValueError(f"extra_command: {key}={v_s!r} expected type {expected_t}")
        out[key] = parsed
    return out


def resolve_pair_map(pair_map_json: str) -> dict[str, str]:
    """Load `{target_id: control_or_normal_id}` mapping from JSON file or JSON string."""
    raw = resolve_repo_relative_path((pair_map_json or "").strip())
    if not raw:
        return {}
    if raw.startswith("{"):
        data = json.loads(raw)
    else:
        p = Path(raw).expanduser().resolve()
        if p.is_dir():
            cand = scan_directory(p, (".json",))
            if not cand:
                raise ValueError(f"pair_map_json: no JSON file found in {p}")
            p = cand[0]
        if not p.is_file():
            raise FileNotFoundError(f"pair_map_json: file not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("pair_map_json: expected JSON object mapping target_id -> control/normal_id")
    return {str(k).strip(): str(v).strip() for k, v in data.items() if str(k).strip() and str(v).strip()}

