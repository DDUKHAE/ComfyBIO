"""Pure-Python output directory & tool result file inspector for ComfyBIO nodes.

Resolves per-node output directories on disk (lifting multi-sample runs to their
parent `<node_class>[_N]` folder), extracts structured KPI cards and per-sample
result tables from real tool outputs (tabular reports, JSON summaries, BAM/BigWig
binary headers, BedGraph tracks, GTF/FASTQ/H5AD), and serves bounded file
previews for interactive inspection in the UI.
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import os
import re
import struct
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any, Optional

try:
    from .multiqc_summary import _canonical_sample_id
    from .preview_plots import build_preview_url
except (ImportError, ValueError):
    from nodes.multiqc_summary import _canonical_sample_id
    from nodes.preview_plots import build_preview_url


_IGNORE_DIR_NAMES = frozenset({"css", "images_qualimapReport", "__pycache__"})
_IGNORE_FILE_NAMES = frozenset({"commands.jsonl", ".comfybio_cache.json"})
_IGNORE_FILE_SUFFIXES = (
    ".summary.json",
    ".summary.txt",
    ".comfybio_preview.svg",
    ".comfybio_preview.png",
)

_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg"})
_HTML_EXTS = frozenset({".html", ".htm"})
_TABLE_EXTS = frozenset({
    ".tsv",
    ".csv",
    ".tab",
    ".sf",
    ".bed",
    ".bedgraph",
    ".gtf",
    ".gff",
    ".gff3",
    ".narrowpeak",
    ".broadpeak",
    ".vcf",
    ".summary",
})
_TEXT_EXTS = frozenset({
    ".txt",
    ".out",
    ".log",
    ".fa",
    ".fasta",
    ".fna",
    ".sam",
    ".yaml",
    ".yml",
    ".md",
    ".r",
    ".py",
    ".sh",
})

_MAX_PREVIEW_TABLE_SCAN = 200_000


def _fmt_bytes(num_bytes: int) -> str:
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{num_bytes} B"


def build_file_preview_url(path: Path, download: bool = False) -> str:
    """Build relative ComfyUI API URL for structured file preview or download."""
    url = f"/comfybio/file_preview?path={urllib.parse.quote(str(path), safe='')}"
    return f"{url}&download=1" if download else url


def _is_node_dir_name(dir_name: str, node_class: str) -> bool:
    if not node_class:
        return False
    if dir_name == node_class:
        return True
    prefix = f"{node_class}_"
    return dir_name.startswith(prefix) and dir_name[len(prefix) :].isdigit()


def _maybe_lift_node_dir(
    candidate: Path,
    node_class: str,
    output_root: Optional[Path],
) -> Path:
    """Lift a sample-level subdir (e.g. `STARAlignReads_3/SRR1`) to `<node_class>[_N]`."""
    try:
        cur = candidate.resolve()
    except OSError:
        cur = candidate
    root_res: Optional[Path] = None
    if output_root is not None:
        try:
            root_res = output_root.resolve()
        except OSError:
            root_res = output_root

    if root_res is not None and cur == root_res:
        return cur
    if _is_node_dir_name(cur.name, node_class):
        return cur

    ancestors = [cur.parent, cur.parent.parent]
    for anc in ancestors:
        if root_res is not None and anc == root_res:
            break
        if anc.is_dir() and _is_node_dir_name(anc.name, node_class):
            return anc
    return cur


def _find_latest_node_dir(output_root: Path, node_class: str) -> Optional[Path]:
    if not output_root.is_dir() or not node_class:
        return None
    candidates: list[tuple[int, float, Path]] = []
    exact = output_root / node_class
    if exact.is_dir():
        try:
            candidates.append((1, exact.stat().st_mtime, exact.resolve()))
        except OSError:
            pass
    prefix = f"{node_class}_"
    try:
        for child in output_root.iterdir():
            if child.is_dir() and child.name.startswith(prefix):
                suf = child.name[len(prefix) :]
                if suf.isdigit():
                    try:
                        candidates.append((int(suf), child.stat().st_mtime, child.resolve()))
                    except OSError:
                        pass
    except OSError:
        return None
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return candidates[0][2]


def resolve_node_output_dir(
    node_class: str,
    summary: Optional[dict[str, Any]],
    output_root: Optional[Path],
    explicit_dir: str = "",
    allow_latest_fallback: bool = True,
) -> Optional[Path]:
    """Resolve the best on-disk output directory for a node invocation."""
    if explicit_dir and explicit_dir.strip():
        try:
            p = Path(explicit_dir.strip()).expanduser().resolve()
        except OSError:
            p = None
        if p is not None:
            cand = p.parent if p.is_file() else p
            if cand.is_dir():
                return _maybe_lift_node_dir(cand, node_class, output_root)

    if isinstance(summary, dict):
        raw_out_dir = str(summary.get("output_dir") or "").strip()
        if raw_out_dir:
            try:
                p = Path(raw_out_dir).expanduser().resolve()
            except OSError:
                p = None
            if p is not None and p.is_dir():
                return _maybe_lift_node_dir(p, node_class, output_root)

        collected_parents: list[Path] = []
        for item in summary.get("outputs") or ():
            if not isinstance(item, dict):
                continue
            for raw_path in item.get("paths") or ():
                try:
                    p = Path(str(raw_path)).expanduser().resolve()
                except OSError:
                    continue
                if p.exists():
                    collected_parents.append(p if p.is_dir() else p.parent)
        if collected_parents:
            try:
                common = Path(os.path.commonpath([str(x) for x in collected_parents]))
            except ValueError:
                common = collected_parents[0]
            if common.is_dir():
                lifted = _maybe_lift_node_dir(common, node_class, output_root)
                if output_root is None or lifted != output_root.resolve():
                    return lifted
            return _maybe_lift_node_dir(collected_parents[0], node_class, output_root)

    if allow_latest_fallback and output_root is not None:
        return _find_latest_node_dir(output_root, node_class)
    return None


def _classify_and_prioritize(path: Path, rel_path: str) -> tuple[str, int, bool]:
    """Return `(category, priority_score, previewable)` for an artifact path."""
    name_l = path.name.lower()
    rel_l = rel_path.lower()
    suf_l = path.suffix.lower()

    # Non-previewable companion indexes / compiled binaries
    if (
        name_l.endswith((".bai", ".csi", ".fai", ".rds", ".bin", ".ssi", ".mphf", ".ectab", ".tdct", ".tct", ".ctab"))
        or name_l in ("sa", "saindex", "genome")
    ):
        return "binary", 20, False

    if suf_l in _HTML_EXTS:
        return "html", 75, True
    if suf_l in _IMAGE_EXTS:
        return "image", 70, True
    if suf_l == ".h5ad":
        return "h5ad", 62, True
    if suf_l in (".bw", ".bigwig"):
        return "track", 60, True
    if suf_l in (".bam", ".cram"):
        return "alignment", 55, (suf_l == ".bam")
    if name_l.endswith((".fastq.gz", ".fq.gz", ".fastq", ".fq")):
        return "sequence", 40, True
    if name_l.endswith("_fastqc.zip"):
        return "archive", 45, False

    # High-signal structured reports
    if (
        ("results" in name_l and suf_l in (".csv", ".tsv"))
        or name_l == "deg_summary.json"
        or name_l == "featurecounts.txt.summary"
        or name_l in ("gene_counts.tsv", "strandedness_summary.tsv", "rnaseq_qc_results.txt", "meta_info.json", "quant.json", "simpleaf_quant_log.json", "report.tsv")
        or name_l.endswith(("log.final.out", "_trimming_report.txt", ".stats.txt", "metrics.txt"))
    ):
        cat = "json" if suf_l == ".json" else ("table" if suf_l in _TABLE_EXTS or name_l.endswith("metrics.txt") or name_l.endswith(".stats.txt") else "report")
        return cat, 100, True

    if (
        name_l in ("normalized_counts.csv", "gene_abundance.tsv", "quant.sf", "featurecounts.txt", "chrnamelength.txt", "summary.json", "statistics.tsv")
        or name_l.endswith((".gene_abund.tsv", ".flagstat.txt", ".infer_experiment.txt", ".dupradar.tsv", ".lc_extrap.txt", "fastp.json", ".cutadapt.txt"))
    ):
        cat = "json" if suf_l == ".json" else ("table" if suf_l in _TABLE_EXTS or suf_l == ".txt" and name_l.endswith(("chrnamelength.txt", ".lc_extrap.txt")) else "report")
        return cat, 90, True

    if (
        suf_l in (".vcf", ".narrowpeak", ".broadpeak", ".bed", ".gtf", ".gff", ".gff3")
        or name_l.endswith((".readspergene.out.tab", ".sj.out.tab", ".trimgalore.txt", "_trimming_report.json"))
        or name_l in ("genomeparameters.txt", "info.json", "simpleaf_index.json", "map_info.json")
    ):
        cat = "json" if suf_l == ".json" else ("table" if suf_l in _TABLE_EXTS else "report")
        return cat, 80, True

    if suf_l == ".bedgraph":
        return "track", 60, True
    if suf_l in _TABLE_EXTS:
        return "table", 65, True
    if suf_l == ".json":
        return "json", 65, True
    if suf_l in (".stderr.log", ".progress.out", ".out", ".log") or suf_l in (".r", ".py", ".sh") or "/logs/" in rel_l:
        return "report", 30, True
    if suf_l in _TEXT_EXTS:
        return "report", 50, True
    if suf_l == ".gz":
        return "binary", 25, False
    return "binary", 22, False


def _quick_metric(path: Path, category: str, size: int) -> str:
    if size <= 0 or size > 1_000_000:
        return ""
    suf_l = path.suffix.lower()
    if category == "table" and suf_l in (".tsv", ".csv", ".tab", ".sf", ".summary"):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            non_comment = sum(1 for ln in lines if ln.strip() and not ln.startswith("#"))
            rows = max(0, non_comment - 1) if suf_l in (".tsv", ".csv", ".tab", ".sf") else non_comment
            return f"{rows:,} rows"
        except OSError:
            return ""
    return ""


def discover_tool_files(
    root_dir: Path,
    max_depth: int = 3,
    max_files: int = 250,
) -> list[dict[str, Any]]:
    """Discover real output artifacts inside *root_dir*, ordered by analytical priority."""
    if not root_dir.is_dir():
        return []
    try:
        root_res = root_dir.resolve()
    except OSError:
        root_res = root_dir

    raw_paths: list[Path] = []
    queue: list[tuple[Path, int]] = [(root_res, 0)]
    seen: set[Path] = set()

    while queue and len(raw_paths) < max_files * 2:
        cur, depth = queue.pop(0)
        try:
            children = sorted(cur.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for child in children:
            name = child.name
            if name.startswith("."):
                continue
            if child.is_dir():
                if name in _IGNORE_DIR_NAMES or depth >= max_depth:
                    continue
                queue.append((child, depth + 1))
            elif child.is_file():
                name_l = name.lower()
                if name in _IGNORE_FILE_NAMES or name_l.endswith(_IGNORE_FILE_SUFFIXES):
                    continue
                try:
                    rp = child.resolve()
                except OSError:
                    rp = child
                if rp not in seen:
                    seen.add(rp)
                    raw_paths.append(rp)

    entries: list[dict[str, Any]] = []
    for rp in raw_paths:
        try:
            rel = str(rp.relative_to(root_res)).replace("\\", "/")
        except ValueError:
            rel = rp.name
        try:
            size = rp.stat().st_size
        except OSError:
            continue
        category, priority, previewable = _classify_and_prioritize(rp, rel)
        item: dict[str, Any] = {
            "name": rp.name,
            "rel_path": rel,
            "path": str(rp),
            "size": size,
            "size_human": _fmt_bytes(size),
            "category": category,
            "priority": priority,
            "previewable": previewable,
            "metric": _quick_metric(rp, category, size),
            "download_url": build_file_preview_url(rp, download=True),
        }
        if category in ("html", "image"):
            item["open_url"] = build_preview_url(rp, download=False)
        entries.append(item)

    entries.sort(key=lambda e: (-e["priority"], e["rel_path"].lower()))
    return entries[:max_files]


def _parse_bam_header(path: Path) -> dict[str, Any]:
    """Read BAM BGZF magic + SAM header text + binary reference table without samtools."""
    has_index = (
        Path(f"{path}.bai").is_file()
        or path.with_suffix(".bai").is_file()
        or Path(f"{path}.csi").is_file()
    )
    info: dict[str, Any] = {
        "kind": "bam",
        "filename": path.name,
        "size_human": _fmt_bytes(path.stat().st_size),
        "has_index": has_index,
        "sort_order": "unknown",
        "sam_version": "",
        "n_refs": 0,
        "total_ref_bp": 0,
        "refs": [],
        "programs": [],
        "read_groups": [],
        "read_group_samples": [],
        "header_lines": [],
    }
    try:
        with gzip.open(path, "rb") as fh:
            magic = fh.read(4)
            if magic != b"BAM\x01":
                info["error"] = f"Invalid BAM magic: {magic!r}"
                return info
            raw_len = fh.read(4)
            if len(raw_len) < 4:
                info["error"] = "Truncated BAM header"
                return info
            l_text = struct.unpack("<I", raw_len)[0]
            max_header_skip = 64 * 1024 * 1024
            capped = min(l_text, 2 * 1024 * 1024)
            text_bytes = fh.read(capped) if capped > 0 else b""
            header_too_large = l_text > max_header_skip
            if not header_too_large and l_text > capped:
                rem = l_text - capped
                while rem > 0:
                    chunk = fh.read(min(rem, 65536))
                    if not chunk:
                        break
                    rem -= len(chunk)

            header_text = text_bytes.rstrip(b"\x00").decode("utf-8", errors="replace")
            lines = [ln for ln in header_text.splitlines() if ln.strip()]
            info["header_lines"] = lines[:120]
            for ln in lines:
                if ln.startswith("@HD"):
                    m_so = re.search(r"\tSO:([^\t\x00]+)", ln)
                    m_vn = re.search(r"\tVN:([^\t\x00]+)", ln)
                    if m_so:
                        info["sort_order"] = m_so.group(1)
                    if m_vn:
                        info["sam_version"] = m_vn.group(1)
                elif ln.startswith("@PG"):
                    m_pn = re.search(r"\tPN:([^\t\x00]+)", ln) or re.search(r"\tID:([^\t\x00]+)", ln)
                    m_vn = re.search(r"\tVN:([^\t\x00]+)", ln)
                    if m_pn:
                        label = m_pn.group(1) + (f" {m_vn.group(1)}" if m_vn else "")
                        if label not in info["programs"]:
                            info["programs"].append(label)
                elif ln.startswith("@RG"):
                    m_id = re.search(r"\tID:([^\t\x00]+)", ln)
                    m_sm = re.search(r"\tSM:([^\t\x00]+)", ln)
                    if m_sm:
                        sm_val = m_sm.group(1).strip()
                        if sm_val and sm_val not in info["read_group_samples"]:
                            info["read_group_samples"].append(sm_val)
                    if (m_id or m_sm) and len(info["read_groups"]) < 500:
                        rg_lbl = f"{m_id.group(1) if m_id else '?'}" + (f" ({m_sm.group(1)})" if m_sm else "")
                        info["read_groups"].append(rg_lbl)

            if header_too_large:
                info["header_truncated"] = True
                return info

            raw_nref = fh.read(4)
            if len(raw_nref) == 4:
                n_ref = struct.unpack("<i", raw_nref)[0]
                if 0 <= n_ref <= 1_000_000:
                    info["n_refs"] = n_ref
                    total_bp = 0
                    refs: list[dict[str, Any]] = []
                    for _ in range(min(n_ref, 5000)):
                        b_lname = fh.read(4)
                        if len(b_lname) < 4:
                            break
                        l_name = struct.unpack("<I", b_lname)[0]
                        if l_name > 4096:
                            break
                        raw_name = fh.read(l_name)
                        if len(raw_name) < l_name:
                            break
                        b_lref = fh.read(4)
                        if len(b_lref) < 4:
                            break
                        l_ref = struct.unpack("<i", b_lref)[0]
                        ref_name = raw_name.rstrip(b"\x00").decode("utf-8", errors="replace")
                        total_bp += max(0, l_ref)
                        if len(refs) < 50:
                            refs.append({"name": ref_name, "length": l_ref})
                    info["total_ref_bp"] = total_bp
                    info["refs"] = refs
    except Exception as exc:
        info["error"] = str(exc)
    return info


def extract_bam_sample_names(bam_path: str | Path) -> list[str]:
    """Extract unique @RG SM sample names from a BAM file using pure-Python BGZF header parsing."""
    p = Path(bam_path).expanduser().resolve()
    if not p.is_file():
        return []
    info = _parse_bam_header(p)
    return list(info.get("read_group_samples") or [])


def _parse_bigwig_header(path: Path) -> dict[str, Any]:
    """Read BigWig 64-byte header + 40-byte totalSummary via struct."""
    info: dict[str, Any] = {
        "kind": "bigwig",
        "filename": path.name,
        "size_human": _fmt_bytes(path.stat().st_size),
        "version": None,
        "zoom_levels": 0,
        "bases_covered": 0,
        "min": None,
        "mean": None,
        "max": None,
        "std": None,
    }
    try:
        with path.open("rb") as fh:
            hdr = fh.read(64)
            if len(hdr) < 64:
                info["error"] = "File shorter than 64-byte BigWig header"
                return info
            if struct.unpack("<I", hdr[:4])[0] == 0x888FFC26:
                endian = "<"
            elif struct.unpack(">I", hdr[:4])[0] == 0x888FFC26:
                endian = ">"
            else:
                info["error"] = "Invalid BigWig magic bytes"
                return info

            (
                _magic,
                version,
                zoom_levels,
                _chrom_off,
                _data_off,
                _idx_off,
                _field_cnt,
                _def_cnt,
                _autosql_off,
                total_summary_off,
                uncompress_buf,
                _reserved,
            ) = struct.unpack(f"{endian}IHHQQQHHQQIQ", hdr)
            info["version"] = int(version)
            info["zoom_levels"] = int(zoom_levels)
            info["compressed"] = uncompress_buf > 0

            if total_summary_off > 0:
                fh.seek(total_summary_off)
                ts_bytes = fh.read(40)
                if len(ts_bytes) == 40:
                    bases_cov, min_v, max_v, sum_data, sum_sq = struct.unpack(f"{endian}Qdddd", ts_bytes)
                    info["bases_covered"] = int(bases_cov)
                    info["min"] = round(float(min_v), 4)
                    info["max"] = round(float(max_v), 4)
                    if bases_cov > 0:
                        mean_v = sum_data / bases_cov
                        var_v = max(0.0, (sum_sq / bases_cov) - (mean_v * mean_v))
                        info["mean"] = round(float(mean_v), 4)
                        info["std"] = round(float(math.sqrt(var_v)), 4)
    except Exception as exc:
        info["error"] = str(exc)
    return info


def _parse_h5ad_info(path: Path) -> Optional[dict[str, Any]]:
    """Inspect AnnData ``.h5ad`` metadata when optional ``h5py`` is installed."""
    try:
        import h5py  # type: ignore
    except Exception:
        return None
    try:
        with h5py.File(str(path), "r") as fh:
            obs_grp = fh.get("obs")
            var_grp = fh.get("var")
            n_obs = 0
            n_vars = 0
            obs_cols: list[str] = []
            var_cols: list[str] = []
            if obs_grp is not None:
                obs_cols = [k for k in obs_grp.keys() if not k.startswith("_")][:20]
                idx_key = obs_grp.attrs.get("_index") or "_index"
                if idx_key in obs_grp:
                    n_obs = len(obs_grp[idx_key])
                elif obs_cols:
                    first = obs_grp[obs_cols[0]]
                    if hasattr(first, "shape"):
                        n_obs = int(first.shape[0])
            if var_grp is not None:
                var_cols = [k for k in var_grp.keys() if not k.startswith("_")][:20]
                idx_key = var_grp.attrs.get("_index") or "_index"
                if idx_key in var_grp:
                    n_vars = len(var_grp[idx_key])
                elif var_cols:
                    first = var_grp[var_cols[0]]
                    if hasattr(first, "shape"):
                        n_vars = int(first.shape[0])
            x_obj = fh.get("X")
            if (n_obs == 0 or n_vars == 0) and x_obj is not None:
                shape_attr = x_obj.attrs.get("shape")
                if shape_attr is not None and len(shape_attr) == 2:
                    n_obs = int(shape_attr[0])
                    n_vars = int(shape_attr[1])
                elif hasattr(x_obj, "shape") and len(x_obj.shape) == 2:
                    n_obs, n_vars = int(x_obj.shape[0]), int(x_obj.shape[1])

            obsm = list(fh["obsm"].keys())[:12] if "obsm" in fh else []
            layers = list(fh["layers"].keys())[:12] if "layers" in fh else []
            uns = list(fh["uns"].keys())[:15] if "uns" in fh else []
            return {
                "n_obs": n_obs,
                "n_vars": n_vars,
                "obs_cols": obs_cols,
                "var_cols": var_cols,
                "obsm": obsm,
                "layers": layers,
                "uns": uns,
            }
    except Exception:
        return None


def _read_tabular_file(
    path: Path,
    max_rows: int = 100,
    max_bytes: int = 128_000,
) -> dict[str, Any]:
    """Stream tabular text into headers + rows without blowing memory on large matrices."""
    name_l = path.name.lower()
    suf_l = path.suffix.lower()
    delim = "," if suf_l == ".csv" else "\t"

    # Special case Picard MarkDuplicates metrics.txt (contains ## comments + 2 separate tables)
    if name_l.endswith("metrics.txt"):
        meta_lines: list[str] = []
        headers: list[str] = []
        rows: list[list[str]] = []
        total_rows = 0
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                s = ln.rstrip("\r\n")
                if not s.strip():
                    continue
                if s.startswith("#"):
                    if len(meta_lines) < 10:
                        meta_lines.append(s)
                    continue
                cols = s.split("\t")
                if not headers:
                    headers = cols
                    continue
                if headers and cols == headers:
                    continue
                # Stop before histogram section header if we reached HISTOGRAM
                if cols[0].strip().upper() == "BIN":
                    break
                total_rows += 1
                if len(rows) < max_rows:
                    rows.append(cols)
        return {
            "kind": "table",
            "filename": path.name,
            "columns": headers,
            "rows": rows,
            "total_rows": total_rows,
            "shown_rows": len(rows),
            "truncated": total_rows > len(rows),
            "meta_lines": meta_lines,
        }

    meta_lines = []
    headers = []
    rows = []
    total_rows = 0
    headerless = False
    fixed_headers: Optional[list[str]] = None

    if suf_l in (".gtf", ".gff", ".gff3"):
        fixed_headers = ["seqname", "source", "feature", "start", "end", "score", "strand", "frame", "attributes"]
        headerless = True
    elif suf_l == ".bedgraph":
        fixed_headers = ["chrom", "start", "end", "value"]
        headerless = True
    elif suf_l == ".bed":
        headerless = True
    elif suf_l == ".narrowpeak":
        fixed_headers = ["chrom", "start", "end", "name", "score", "strand", "signalValue", "pValue", "qValue", "peak"]
        headerless = True
    elif suf_l == ".broadpeak":
        fixed_headers = ["chrom", "start", "end", "name", "score", "strand", "signalValue", "pValue", "qValue"]
        headerless = True
    elif name_l == "chrnamelength.txt":
        fixed_headers = ["contig", "length_bp"]
        headerless = True
    elif name_l.endswith(".readspergene.out.tab"):
        fixed_headers = ["gene_id", "unstranded", "strand_1", "strand_2"]
        headerless = True
    elif name_l.endswith(".sj.out.tab"):
        fixed_headers = ["chrom", "start", "end", "strand", "motif", "annotated", "uniq_reads", "multi_reads", "overhang"]
        headerless = True

    bytes_seen = 0
    is_vcf = suf_l == ".vcf"
    count_capped = False
    with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        for raw_line in fh:
            s = raw_line.rstrip("\r\n")
            if not s:
                continue
            if is_vcf and s.startswith("##"):
                if len(meta_lines) < 10:
                    meta_lines.append(s)
                continue
            if is_vcf and s.startswith("#CHROM"):
                headers = s.lstrip("#").split("\t")
                continue
            if not is_vcf and (s.startswith("##") or (s.startswith("#") and headers)):
                if len(meta_lines) < 10:
                    meta_lines.append(s)
                continue
            if not is_vcf and s.startswith("#") and not headers and not headerless:
                # Some files like featureCounts.txt start with a "# Program:..." comment line!
                if ":" in s or " " in s.strip("#").strip():
                    if len(meta_lines) < 10:
                        meta_lines.append(s)
                    continue
                headers = s.lstrip("#").strip().split(delim)
                continue

            if headerless:
                cols = s.split(delim)
                if not headers:
                    headers = fixed_headers or [f"col_{i + 1}" for i in range(len(cols))]
                total_rows += 1
                if len(rows) < max_rows and bytes_seen < max_bytes:
                    trimmed = [c[:240] for c in cols[:25]]
                    rows.append(trimmed)
                    bytes_seen += len(s)
            else:
                cols = next(csv.reader([s], delimiter=delim)) if delim == "," else s.split(delim)
                if not headers:
                    headers = [c.strip() or f"col_{i + 1}" for i, c in enumerate(cols[:30])]
                    continue
                total_rows += 1
                if len(rows) < max_rows and bytes_seen < max_bytes:
                    rows.append([c[:240] for c in cols[: len(headers)]])
                    bytes_seen += len(s)

            if total_rows >= _MAX_PREVIEW_TABLE_SCAN:
                count_capped = True
                break

    return {
        "kind": "table",
        "filename": path.name,
        "columns": headers,
        "rows": rows,
        "total_rows": total_rows,
        "total_rows_capped": count_capped,
        "shown_rows": len(rows),
        "truncated": total_rows > len(rows) or count_capped,
        "meta_lines": meta_lines,
    }


def _sample_from_path(p: Path, root_dir: Optional[Path] = None) -> str:
    if p.name.lower() == "rnaseq_qc_results.txt" and p.parent.name:
        return _canonical_sample_id(p.parent.name)
    if p.name.lower() == "meta_info.json" and p.parent.name == "aux_info":
        return _canonical_sample_id(p.parent.parent.name)
    if p.name.lower() in ("summary.json", "quant.json") and root_dir is not None:
        try:
            rel_parts = p.relative_to(root_dir).parts
            if len(rel_parts) >= 2:
                return _canonical_sample_id(rel_parts[0])
        except ValueError:
            pass
    return _canonical_sample_id(p.name)


def _extract_structured_results(
    node_class: str,
    file_entries: list[dict[str, Any]],
    root_dir: Optional[Path],
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """Parse real on-disk tool outputs into KPI cards and multi-sample result tables."""
    del node_class  # Drive extraction directly from real artifacts present on disk.
    paths = [Path(e["path"]) for e in file_entries]
    kpis: list[dict[str, str]] = []
    tables: list[dict[str, Any]] = []

    def _add_kpi(label: str, value: str, tone: str = "neutral") -> None:
        if label and value and len(kpis) < 6:
            kpis.append({"label": label, "value": value, "tone": tone})

    # 1. DESeq2 / edgeR DEG results + summary.json
    deg_sum_files = [
        p for p in paths
        if p.name.lower() in ("summary.json", "deg_summary.json") and p.stat().st_size <= 2 * 1024 * 1024
    ]
    for p in deg_sum_files[:1]:
        try:
            meta = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            meta = {}
        if isinstance(meta, dict) and ("total_genes_tested" in meta or "total_significant_degs" in meta):
            tot = meta.get("total_genes_tested")
            sig = meta.get("total_significant_degs")
            up = meta.get("significant_upregulated")
            dn = meta.get("significant_downregulated")
            ref = meta.get("contrast_reference", "")
            tgt = meta.get("contrast_target", "")
            alpha = meta.get("alpha", "")
            if tgt or ref:
                _add_kpi("Contrast", f"{tgt} vs {ref}", "info")
            if tot is not None:
                _add_kpi("Genes Tested", f"{int(tot):,}")
            if sig is not None:
                _add_kpi("Significant DEGs", f"{int(sig):,}", "ok" if int(sig) > 0 else "neutral")
            if up is not None or dn is not None:
                _add_kpi("Up / Down", f"↑{up if up is not None else 0} / ↓{dn if dn is not None else 0}", "info")
            if alpha != "":
                _add_kpi("Alpha Cutoff", str(alpha))

    deg_res_files = [
        p for p in paths
        if "results" in p.name.lower() and p.suffix.lower() in (".csv", ".tsv") and p.stat().st_size <= 15 * 1024 * 1024
    ]
    for p in deg_res_files[:1]:
        try:
            delim = "\t" if p.suffix.lower() == ".tsv" else ","
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter=delim)
                fields = reader.fieldnames or []
                p_col = next((c for c in ("padj", "FDR", "adj.P.Val") if c in fields), None)
                l_col = next((c for c in ("log2FoldChange", "logFC") if c in fields), None)
                bm_col = next((c for c in ("baseMean", "AveExpr", "logCPM") if c in fields), None)
                pv_col = next((c for c in ("pvalue", "PValue", "P.Value") if c in fields), None)
                g_col = fields[0] if fields else None
                if p_col and l_col and g_col:
                    ranked: list[tuple[float, list[str]]] = []
                    for i, row in enumerate(reader):
                        if i >= 50000:
                            break
                        try:
                            padj = float(row[p_col])
                            lfc = float(row[l_col])
                        except (TypeError, ValueError):
                            continue
                        if math.isnan(padj) or math.isnan(lfc):
                            continue
                        bm_str = f"{float(row[bm_col]):.1f}" if bm_col and row.get(bm_col) else "—"
                        pv_str = f"{float(row[pv_col]):.2e}" if pv_col and row.get(pv_col) else "—"
                        ranked.append((padj, [str(row[g_col]), bm_str, f"{lfc:+.3f}", pv_str, f"{padj:.2e}"]))
                    if ranked:
                        ranked.sort(key=lambda item: item[0])
                        tables.append({
                            "title": f"Top Differentially Expressed Genes ({p.name})",
                            "columns": ["Gene", bm_col or "baseMean", l_col, pv_col or "pvalue", p_col],
                            "rows": [r for _, r in ranked[:25]],
                        })
        except Exception:
            pass

    # 2. TrimGalore trimming reports
    tg_files = sorted(p for p in paths if p.name.lower().endswith("_trimming_report.txt") and p.stat().st_size <= 2 * 1024 * 1024)
    if tg_files:
        tg_rows: list[list[str]] = []
        kept_vals: list[float] = []
        adp_vals: list[float] = []
        tot_reads = 0
        for p in tg_files[:40]:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            m_tot = re.search(r"Total reads processed:\s+([\d,]+)", txt)
            m_adp = re.search(r"Reads with adapters:\s+([\d,]+)\s+\(([\d.]+)%\)", txt)
            m_wrt = re.search(r"Reads written \(passing filters\):\s+([\d,]+)\s+\(([\d.]+)%\)", txt)
            if m_tot:
                n_in = int(m_tot.group(1).replace(",", ""))
                tot_reads += n_in
                sid = _sample_from_path(p, root_dir)
                mate = "R2" if "_2." in p.name or "_R2" in p.name else ("R1" if "_1." in p.name or "_R1" in p.name else "SE")
                adp_s = f"{m_adp.group(1)} ({m_adp.group(2)}%)" if m_adp else "—"
                wrt_s = m_wrt.group(1) if m_wrt else "—"
                kept_s = f"{m_wrt.group(2)}%" if m_wrt else "—"
                if m_wrt:
                    kept_vals.append(float(m_wrt.group(2)))
                if m_adp:
                    adp_vals.append(float(m_adp.group(2)))
                tg_rows.append([sid, mate, f"{n_in:,}", adp_s, wrt_s, kept_s])
        if tg_rows:
            _add_kpi("Samples", str(len({r[0] for r in tg_rows})), "info")
            _add_kpi("Total Reads In", f"{tot_reads:,}")
            if kept_vals:
                _add_kpi("Avg Reads Kept", f"{sum(kept_vals) / len(kept_vals):.2f}%", "ok")
            if adp_vals:
                _add_kpi("Avg Adapter %", f"{sum(adp_vals) / len(adp_vals):.2f}%")
            tables.append({
                "title": "TrimGalore Per-Read Trimming Results",
                "columns": ["Sample", "Mate", "Reads Processed", "With Adapters", "Reads Written", "Kept %"],
                "rows": tg_rows,
            })

    # 3. Fastp / Cutadapt
    fp_files = sorted(p for p in paths if p.name.lower().endswith("fastp.json") and p.stat().st_size <= 10 * 1024 * 1024)
    if fp_files:
        fp_rows: list[list[str]] = []
        q30_vals: list[float] = []
        for p in fp_files[:40]:
            try:
                data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            summ = data.get("summary", {})
            before = summ.get("before_filtering", {})
            after = summ.get("after_filtering", {})
            b_r = before.get("total_reads")
            a_r = after.get("total_reads")
            q30 = after.get("q30_rate")
            gc = after.get("gc_content")
            if a_r is not None:
                kept = f"{100.0 * a_r / b_r:.1f}%" if b_r else "—"
                q30_s = f"{q30 * 100:.1f}%" if isinstance(q30, (int, float)) else "—"
                gc_s = f"{gc * 100:.1f}%" if isinstance(gc, (int, float)) else "—"
                if isinstance(q30, (int, float)):
                    q30_vals.append(q30 * 100.0)
                fp_rows.append([_sample_from_path(p, root_dir), f"{int(b_r):,}" if b_r else "—", f"{int(a_r):,}", kept, q30_s, gc_s])
        if fp_rows:
            _add_kpi("Fastp Samples", str(len(fp_rows)), "info")
            if q30_vals:
                _add_kpi("Avg Q30", f"{sum(q30_vals) / len(q30_vals):.1f}%", "ok")
            tables.append({
                "title": "Fastp Filtering Results",
                "columns": ["Sample", "Reads Before", "Reads After", "Kept %", "Q30 %", "GC %"],
                "rows": fp_rows,
            })

    cut_files = sorted(p for p in paths if p.name.lower().endswith(".cutadapt.txt") and p.stat().st_size <= 5 * 1024 * 1024)
    if cut_files:
        cut_rows: list[list[str]] = []
        for p in cut_files[:40]:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            m_tot = re.search(r"Total (?:read pairs|reads) processed:\s+([\d,]+)", txt)
            m_wrt = re.search(r"(?:Pairs|Reads) written \(passing filters\):\s+([\d,]+)\s+\(([^)]+)\)", txt)
            if m_tot and m_wrt:
                cut_rows.append([_sample_from_path(p, root_dir), m_tot.group(1), m_wrt.group(1), m_wrt.group(2)])
        if cut_rows:
            _add_kpi("Cutadapt Samples", str(len(cut_rows)), "info")
            tables.append({
                "title": "Cutadapt Trimming Summary",
                "columns": ["Sample", "Total Processed", "Written", "Kept %"],
                "rows": cut_rows,
            })

    # 4. STAR alignment Log.final.out
    star_files = sorted(p for p in paths if p.name.lower().endswith("log.final.out") and p.stat().st_size <= 2 * 1024 * 1024)
    if star_files:
        star_rows: list[list[str]] = []
        uniq_pcts: list[float] = []
        tot_in = 0
        for p in star_files[:40]:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            m_in = re.search(r"Number of input reads\s*\|\s*(\d+)", txt)
            m_un = re.search(r"Uniquely mapped reads number\s*\|\s*(\d+)", txt)
            m_up = re.search(r"Uniquely mapped reads %\s*\|\s*([0-9.]+)%", txt)
            m_mp = re.search(r"% of reads mapped to multiple loci\s*\|\s*([0-9.]+)%", txt)
            m_toomany = re.search(r"% of reads mapped to too many loci\s*\|\s*([0-9.]+)%", txt)
            m_unm1 = re.search(r"% of reads unmapped: too short\s*\|\s*([0-9.]+)%", txt)
            m_unm2 = re.search(r"% of reads unmapped: other\s*\|\s*([0-9.]+)%", txt)
            m_len = re.search(r"Average mapped length\s*\|\s*([0-9.]+)", txt)
            if m_in and m_up:
                n_in = int(m_in.group(1))
                tot_in += n_in
                up = float(m_up.group(1))
                uniq_pcts.append(up)
                unm = (float(m_unm1.group(1)) if m_unm1 else 0.0) + (float(m_unm2.group(1)) if m_unm2 else 0.0)
                multi = (float(m_mp.group(1)) if m_mp else 0.0) + (float(m_toomany.group(1)) if m_toomany else 0.0)
                star_rows.append([
                    _sample_from_path(p, root_dir),
                    f"{n_in:,}",
                    f"{int(m_un.group(1)):,}" if m_un else "—",
                    f"{up:.2f}%",
                    f"{multi:.2f}%",
                    f"{unm:.2f}%",
                    m_len.group(1) if m_len else "—",
                ])
        if star_rows:
            _add_kpi("Samples Aligned", str(len(star_rows)), "info")
            _add_kpi("Total Input Reads", f"{tot_in:,}")
            _add_kpi("Avg Uniquely Mapped", f"{sum(uniq_pcts) / len(uniq_pcts):.2f}%", "ok")
            tables.append({
                "title": "STAR Alignment Results",
                "columns": ["Sample", "Input Reads", "Uniquely Mapped", "Uniq %", "Multi %", "Unmapped %", "Avg Len"],
                "rows": star_rows,
            })

    # 5. STAR genome index (chrNameLength.txt + genomeParameters.txt)
    chr_len_files = [p for p in paths if p.name.lower() == "chrnamelength.txt" and p.stat().st_size <= 5 * 1024 * 1024]
    if chr_len_files:
        p = chr_len_files[0]
        contig_rows: list[list[str]] = []
        total_bp = 0
        n_contigs = 0
        try:
            for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
                cols = ln.split("\t")
                if len(cols) >= 2 and cols[1].strip().isdigit():
                    n_contigs += 1
                    bp = int(cols[1].strip())
                    total_bp += bp
                    if len(contig_rows) < 25:
                        contig_rows.append([cols[0].strip(), f"{bp:,}"])
        except OSError:
            pass
        if n_contigs > 0:
            _add_kpi("Contigs / Chroms", f"{n_contigs:,}", "info")
            _add_kpi("Reference Length", f"{total_bp:,} bp")
            gp = next((x for x in paths if x.name.lower() == "genomeparameters.txt"), None)
            if gp:
                m_oh = re.search(r"sjdbOverhang\s+(\d+)", gp.read_text(encoding="utf-8", errors="replace"))
                if m_oh:
                    _add_kpi("sjdbOverhang", m_oh.group(1))
            tables.append({
                "title": "Indexed Reference Contigs",
                "columns": ["Contig", "Length (bp)"],
                "rows": contig_rows,
            })

    # 6. Salmon quant meta_info.json
    sal_metas = sorted(p for p in paths if p.name == "meta_info.json" and p.stat().st_size <= 5 * 1024 * 1024)
    if sal_metas:
        sal_rows: list[list[str]] = []
        pcts: list[float] = []
        for p in sal_metas[:40]:
            try:
                data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            proc = data.get("num_processed")
            mapped = data.get("num_mapped")
            pct = data.get("percent_mapped")
            libs = data.get("library_types") or []
            n_tgt = data.get("num_targets")
            if proc is not None and mapped is not None:
                pct_val = float(pct) if isinstance(pct, (int, float)) else (100.0 * float(mapped) / max(float(proc), 1.0))
                pcts.append(pct_val)
                sal_rows.append([
                    _sample_from_path(p, root_dir),
                    f"{int(proc):,}",
                    f"{int(mapped):,}",
                    f"{pct_val:.2f}%",
                    str(libs[0]) if libs else "—",
                    f"{int(n_tgt):,}" if n_tgt else "—",
                ])
        if sal_rows:
            _add_kpi("Samples Quantified", str(len(sal_rows)), "info")
            _add_kpi("Avg Mapping Rate", f"{sum(pcts) / len(pcts):.2f}%", "ok")
            _add_kpi("Library Type", sal_rows[0][4])
            tables.append({
                "title": "Salmon Quantification Summary",
                "columns": ["Sample", "Processed", "Mapped", "Mapped %", "Lib Type", "Targets"],
                "rows": sal_rows,
            })

    # 7. Salmon / Simpleaf index & quant JSONs (when not handled above)
    if not sal_metas:
        for idx_name, title in (
            ("info.json", "Salmon Index Metadata"),
            ("simpleaf_index.json", "Simpleaf Index Metadata"),
            ("simpleaf_quant_log.json", "Simpleaf Quantification Summary"),
            ("quant.json", "Simpleaf Alevin-fry Quant Stats"),
            ("map_info.json", "Simpleaf Mapping Stats"),
        ):
            cand = next((p for p in paths if p.name.lower() == idx_name and p.stat().st_size <= 2 * 1024 * 1024), None)
            if not cand:
                continue
            try:
                data = json.loads(cand.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            if isinstance(data, dict) and data:
                kv_rows = [
                    [str(k), json.dumps(v) if isinstance(v, (dict, list)) else str(v)]
                    for k, v in list(data.items())[:24]
                ]
                for k, label in (
                    ("num_targets", "Targets"),
                    ("num_kmers", "K-mers"),
                    ("num_reads", "Total Reads"),
                    ("num_mapped", "Mapped Reads"),
                    ("mapping_rate", "Mapping Rate"),
                    ("num_barcodes", "Barcodes"),
                    ("num_quantified_cells", "Cells"),
                ):
                    if k in data and not isinstance(data[k], (dict, list)):
                        val = data[k]
                        _add_kpi(label, f"{val:,}" if isinstance(val, int) else str(val), "ok")
                tables.append({"title": title, "columns": ["Key", "Value"], "rows": kv_rows})

    # 8. Picard MarkDuplicates metrics
    pic_files = sorted(p for p in paths if p.name.lower().endswith("metrics.txt") and p.stat().st_size <= 5 * 1024 * 1024)
    if pic_files:
        pic_rows: list[list[str]] = []
        dup_vals: list[float] = []
        tot_pairs = 0
        for p in pic_files[:40]:
            hdr_cols: list[str] = []
            val_cols: list[str] = []
            try:
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    s = line.strip()
                    if not s or s.startswith("#"):
                        continue
                    if "PERCENT_DUPLICATION" in s and not hdr_cols:
                        hdr_cols = s.split("\t")
                    elif hdr_cols:
                        val_cols = s.split("\t")
                        break
            except OSError:
                continue
            if hdr_cols and len(val_cols) >= len(hdr_cols):
                rec = dict(zip(hdr_cols, val_cols))
                try:
                    dup_pct = float(rec["PERCENT_DUPLICATION"]) * 100.0
                    pairs = int(float(rec.get("READ_PAIRS_EXAMINED") or rec.get("UNPAIRED_READS_EXAMINED") or 0))
                    pair_dups = int(float(rec.get("READ_PAIR_DUPLICATES") or rec.get("UNPAIRED_READ_DUPLICATES") or 0))
                    opt_dups = int(float(rec.get("READ_PAIR_OPTICAL_DUPLICATES") or 0))
                    unmapped = int(float(rec.get("UNMAPPED_READS") or 0))
                    est_lib = rec.get("ESTIMATED_LIBRARY_SIZE") or "—"
                    tot_pairs += pairs
                    dup_vals.append(dup_pct)
                    pic_rows.append([
                        _sample_from_path(p, root_dir),
                        rec.get("LIBRARY") or "lib",
                        f"{pairs:,}",
                        f"{unmapped:,}",
                        f"{pair_dups:,}",
                        f"{opt_dups:,}",
                        f"{dup_pct:.2f}%",
                        f"{int(float(est_lib)):,}" if str(est_lib).isdigit() else str(est_lib),
                    ])
                except (KeyError, TypeError, ValueError):
                    pass
        if pic_rows:
            _add_kpi("Samples Checked", str(len(pic_rows)), "info")
            _add_kpi("Total Pairs Examined", f"{tot_pairs:,}")
            _add_kpi("Avg Duplication", f"{sum(dup_vals) / len(dup_vals):.2f}%", "warn" if max(dup_vals) > 50 else "ok")
            tables.append({
                "title": "Picard MarkDuplicates Metrics",
                "columns": ["Sample", "Library", "Pairs Examined", "Unmapped", "Pair Dups", "Optical Dups", "Dup %", "Est. Lib Size"],
                "rows": pic_rows,
            })

    # 9. Samtools stats
    st_files = sorted(p for p in paths if p.name.lower().endswith(".stats.txt") and p.stat().st_size <= 10 * 1024 * 1024)
    if st_files:
        st_rows: list[list[str]] = []
        map_vals: list[float] = []
        tot_seq = 0
        for p in st_files[:40]:
            sn: dict[str, float] = {}
            try:
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line.startswith("SN\t"):
                        continue
                    cols = line.split("\t")
                    if len(cols) >= 3:
                        try:
                            sn[cols[1].rstrip(":").strip()] = float(cols[2])
                        except ValueError:
                            pass
            except OSError:
                continue
            raw_tot = sn.get("raw total sequences")
            mapped = sn.get("reads mapped")
            if raw_tot and raw_tot > 0 and mapped is not None:
                tot_seq += int(raw_tot)
                m_pct = 100.0 * mapped / raw_tot
                map_vals.append(m_pct)
                prop = sn.get("reads properly paired")
                prop_s = f"{100.0 * prop / raw_tot:.1f}%" if prop is not None and sn.get("reads paired", 0) > 0 else "—"
                dups = sn.get("reads duplicated")
                dup_s = f"{100.0 * dups / raw_tot:.1f}%" if dups is not None else "—"
                avg_len = sn.get("average length")
                err_r = sn.get("error rate")
                st_rows.append([
                    _sample_from_path(p, root_dir),
                    f"{int(raw_tot):,}",
                    f"{int(mapped):,}",
                    f"{m_pct:.1f}%",
                    prop_s,
                    dup_s,
                    f"{avg_len:.0f}" if avg_len is not None else "—",
                    f"{err_r:.4g}" if err_r is not None else "—",
                ])
        if st_rows:
            _add_kpi("Samples", str(len(st_rows)), "info")
            _add_kpi("Total Sequences", f"{tot_seq:,}")
            _add_kpi("Avg Mapped", f"{sum(map_vals) / len(map_vals):.1f}%", "ok")
            tables.append({
                "title": "Samtools Alignment Statistics",
                "columns": ["Sample", "Total Seqs", "Mapped", "Mapped %", "Proper Pair %", "Dup %", "Avg Len", "Error Rate"],
                "rows": st_rows,
            })

    # 10. featureCounts .summary
    fc_files = sorted(p for p in paths if p.name.lower().endswith(".summary") and p.stat().st_size <= 5 * 1024 * 1024)
    if fc_files:
        fc_rows: list[list[str]] = []
        tot_assigned = 0
        tot_all = 0
        for p in fc_files[:10]:
            try:
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            if len(lines) < 2 or not lines[0].startswith("Status\t"):
                continue
            hdr = lines[0].split("\t")[1:]
            sids = [_canonical_sample_id(h) for h in hdr]
            counts_by_status: dict[str, list[int]] = {}
            for line in lines[1:]:
                cols = line.split("\t")
                if len(cols) < 2:
                    continue
                vals: list[int] = []
                for v in cols[1:]:
                    try:
                        vals.append(int(float(v)))
                    except ValueError:
                        vals.append(0)
                counts_by_status[cols[0].strip()] = vals
            for idx, sid in enumerate(sids):
                assigned = counts_by_status.get("Assigned", [0] * len(sids))[idx] if idx < len(counts_by_status.get("Assigned", [])) else 0
                ambig = counts_by_status.get("Unassigned_Ambiguity", [0] * len(sids))[idx] if idx < len(counts_by_status.get("Unassigned_Ambiguity", [])) else 0
                multi = counts_by_status.get("Unassigned_MultiMapping", [0] * len(sids))[idx] if idx < len(counts_by_status.get("Unassigned_MultiMapping", [])) else 0
                nofeat = counts_by_status.get("Unassigned_NoFeatures", [0] * len(sids))[idx] if idx < len(counts_by_status.get("Unassigned_NoFeatures", [])) else 0
                row_tot = sum(vs[idx] for vs in counts_by_status.values() if idx < len(vs))
                tot_assigned += assigned
                tot_all += row_tot
                pct = f"{100.0 * assigned / row_tot:.1f}%" if row_tot > 0 else "—"
                fc_rows.append([sid, f"{assigned:,}", pct, f"{ambig:,}", f"{multi:,}", f"{nofeat:,}", f"{row_tot:,}"])
        if fc_rows:
            _add_kpi("Samples Counted", str(len(fc_rows)), "info")
            _add_kpi("Total Assigned", f"{tot_assigned:,}")
            if tot_all > 0:
                _add_kpi("Assigned %", f"{100.0 * tot_assigned / tot_all:.1f}%", "ok")
            tables.append({
                "title": "featureCounts Assignment Breakdown",
                "columns": ["Sample", "Assigned", "Assigned %", "Ambiguity", "MultiMap", "NoFeatures", "Total"],
                "rows": fc_rows,
            })

    # 11. StringTie gene_abund.tsv & transcripts.gtf
    abund_files = sorted(p for p in paths if p.name.lower().endswith(".gene_abund.tsv") and p.stat().st_size <= 15 * 1024 * 1024)
    if abund_files:
        stie_rows: list[list[str]] = []
        gtf_by_sid = {_sample_from_path(p, root_dir): p for p in paths if p.name.lower().endswith(".transcripts.gtf")}
        total_tx = 0
        for p in abund_files[:40]:
            sid = _sample_from_path(p, root_dir)
            n_genes = 0
            expressed = 0
            top_gene = ""
            top_tpm = -1.0
            try:
                with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                    reader = csv.DictReader(fh, delimiter="\t")
                    for row in reader:
                        n_genes += 1
                        try:
                            tpm = float(row.get("TPM") or 0.0)
                        except ValueError:
                            tpm = 0.0
                        if tpm > 0:
                            expressed += 1
                        if tpm > top_tpm:
                            top_tpm = tpm
                            top_gene = row.get("Gene Name") or row.get("Gene ID") or ""
            except OSError:
                continue
            tx_cnt = 0
            exon_cnt = 0
            gtf_p = gtf_by_sid.get(sid)
            if gtf_p and gtf_p.stat().st_size <= 25 * 1024 * 1024:
                try:
                    with gtf_p.open("r", encoding="utf-8", errors="replace") as fh:
                        for ln in fh:
                            if not ln or ln.startswith("#"):
                                continue
                            cols = ln.split("\t", 4)
                            if len(cols) >= 3:
                                if cols[2] == "transcript":
                                    tx_cnt += 1
                                elif cols[2] == "exon":
                                    exon_cnt += 1
                except OSError:
                    pass
            total_tx += tx_cnt
            top_str = f"{top_gene} ({top_tpm:.1f})" if top_gene and top_tpm >= 0 else "—"
            stie_rows.append([sid, f"{n_genes:,}", f"{expressed:,}", f"{tx_cnt:,}" if gtf_p else "—", f"{exon_cnt:,}" if gtf_p else "—", top_str])
        if stie_rows:
            _add_kpi("Samples Assembled", str(len(stie_rows)), "info")
            if total_tx > 0:
                _add_kpi("Total Transcripts", f"{total_tx:,}", "ok")
            tables.append({
                "title": "StringTie Transcript & Gene Abundance Summary",
                "columns": ["Sample", "Genes", "Expressed (TPM>0)", "Transcripts", "Exons", "Top Gene (TPM)"],
                "rows": stie_rows,
            })

    # 12. RSeQC infer_experiment / strandedness_summary.tsv
    strand_tsv = next((p for p in paths if p.name.lower() == "strandedness_summary.tsv" and p.stat().st_size <= 2 * 1024 * 1024), None)
    rseqc_files = sorted(p for p in paths if p.name.lower().endswith(".infer_experiment.txt") and p.stat().st_size <= 2 * 1024 * 1024)
    if strand_tsv:
        t = _read_tabular_file(strand_tsv, max_rows=50)
        if t["rows"]:
            _add_kpi("Strandedness Rows", str(len(t["rows"])), "info")
            tables.append({"title": "Inferred Library Strandedness", "columns": t["columns"], "rows": t["rows"]})
    elif rseqc_files:
        rs_rows: list[list[str]] = []
        for p in rseqc_files[:40]:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            layout = "PairEnd" if "PairEnd" in txt else ("SingleEnd" if "SingleEnd" in txt else "Unknown")
            failed_m = re.search(r"Fraction of reads failed to determine:\s*([0-9.]+)", txt)
            explained = re.findall(r'Fraction of reads explained by "([^"]+)":\s*([0-9.]+)', txt)
            exp1 = f"{explained[0][0]}: {float(explained[0][1]):.1%}" if len(explained) >= 1 else "—"
            exp2 = f"{explained[1][0]}: {float(explained[1][1]):.1%}" if len(explained) >= 2 else "—"
            rs_rows.append([
                _sample_from_path(p, root_dir),
                layout,
                f"{float(failed_m.group(1)):.1%}" if failed_m else "—",
                exp1,
                exp2,
            ])
        if rs_rows:
            _add_kpi("Samples Checked", str(len(rs_rows)), "info")
            _add_kpi("Layout", rs_rows[0][1])
            tables.append({
                "title": "RSeQC Strandedness Results",
                "columns": ["Sample", "Layout", "Undetermined", "Orientation 1", "Orientation 2"],
                "rows": rs_rows,
            })

    # 13. Qualimap RNA-seq QC
    qm_files = sorted(p for p in paths if p.name.lower() == "rnaseq_qc_results.txt" and p.stat().st_size <= 2 * 1024 * 1024)
    if qm_files:
        qm_rows: list[list[str]] = []
        exo_vals: list[float] = []
        for p in qm_files[:40]:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            m_aln = re.search(r"total alignments\s*=\s*([\d,]+)", txt)
            m_exo = re.search(r"exonic\s*=\s*[\d,]+\s*\(([\d.]+)%\)", txt)
            m_int = re.search(r"intronic\s*=\s*[\d,]+\s*\(([\d.]+)%\)", txt)
            m_itr = re.search(r"intergenic\s*=\s*[\d,]+\s*\(([\d.]+)%\)", txt)
            m_bias = re.search(r"5'-3'\s*bias\s*=\s*([0-9.]+)", txt)
            if m_exo:
                exo_vals.append(float(m_exo.group(1)))
                qm_rows.append([
                    _sample_from_path(p, root_dir),
                    m_aln.group(1) if m_aln else "—",
                    f"{m_exo.group(1)}%",
                    f"{m_int.group(1)}%" if m_int else "—",
                    f"{m_itr.group(1)}%" if m_itr else "—",
                    m_bias.group(1) if m_bias else "—",
                ])
        if qm_rows:
            _add_kpi("Qualimap Samples", str(len(qm_rows)), "info")
            _add_kpi("Avg Exonic %", f"{sum(exo_vals) / len(exo_vals):.1f}%", "ok")
            tables.append({
                "title": "Qualimap RNA-seq Genomic Origin",
                "columns": ["Sample", "Alignments", "Exonic %", "Intronic %", "Intergenic %", "5'-3' Bias"],
                "rows": qm_rows,
            })

    # 14. DupRadar & Preseq
    dup_files = sorted(p for p in paths if p.name.lower().endswith(".dupradar.tsv") and p.stat().st_size <= 10 * 1024 * 1024)
    if dup_files:
        dr_rows: list[list[str]] = []
        for p in dup_files[:40]:
            n_genes = 0
            sum_dupr = 0.0
            sum_rpkm = 0.0
            try:
                with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                    reader = csv.DictReader(fh, delimiter="\t")
                    for row in reader:
                        try:
                            dupr = float(row.get("dupRate") or row.get("duprate") or 0.0)
                            rpkm = float(row.get("RPKM") or row.get("rpkm") or 0.0)
                        except ValueError:
                            continue
                        n_genes += 1
                        sum_dupr += dupr
                        sum_rpkm += rpkm
            except OSError:
                continue
            if n_genes > 0:
                dr_rows.append([
                    _sample_from_path(p, root_dir),
                    f"{n_genes:,}",
                    f"{100.0 * sum_dupr / n_genes:.1f}%",
                    f"{sum_rpkm / n_genes:.1f}",
                ])
        if dr_rows:
            _add_kpi("DupRadar Samples", str(len(dr_rows)), "info")
            tables.append({
                "title": "dupRadar Duplication Summary",
                "columns": ["Sample", "Genes Evaluated", "Mean Dup Rate", "Mean RPKM"],
                "rows": dr_rows,
            })

    preseq_files = sorted(p for p in paths if p.name.lower().endswith(".lc_extrap.txt") and p.stat().st_size <= 5 * 1024 * 1024)
    if preseq_files:
        pr_rows: list[list[str]] = []
        for p in preseq_files[:40]:
            pts = 0
            max_tot = ""
            max_exp = ""
            try:
                with p.open("r", encoding="utf-8", errors="replace") as fh:
                    hdr = fh.readline()
                    if hdr:
                        for ln in fh:
                            cols = ln.strip().split("\t")
                            if len(cols) >= 2:
                                pts += 1
                                max_tot = cols[0]
                                max_exp = cols[1]
            except OSError:
                continue
            if pts > 0:
                pr_rows.append([_sample_from_path(p, root_dir), str(pts), max_tot, max_exp])
        if pr_rows:
            _add_kpi("Preseq Curves", str(len(pr_rows)), "info")
            tables.append({
                "title": "Preseq Library Complexity Extrapolation",
                "columns": ["Sample", "Curve Points", "Max Total Reads", "Expected Distinct"],
                "rows": pr_rows,
            })

    # 15. Tximport summary & count matrix overview
    tx_counts = next((p for p in paths if p.name.lower() == "gene_counts.tsv" and p.stat().st_size <= 15 * 1024 * 1024), None)
    if tx_counts:
        try:
            with tx_counts.open("r", encoding="utf-8", errors="replace") as fh:
                hdr_line = fh.readline().rstrip("\r\n")
                sids = hdr_line.split("\t")[1:] if hdr_line else []
                n_genes = 0
                sample_totals = [0.0] * len(sids)
                sample_nonzero = [0] * len(sids)
                for ln in fh:
                    if not ln.strip():
                        continue
                    cols = ln.rstrip("\r\n").split("\t")[1:]
                    n_genes += 1
                    for idx in range(min(len(sids), len(cols))):
                        try:
                            val = float(cols[idx])
                        except ValueError:
                            val = 0.0
                        sample_totals[idx] += val
                        if val > 0:
                            sample_nonzero[idx] += 1
            if sids:
                _add_kpi("Genes Quantified", f"{n_genes:,}", "ok")
                _add_kpi("Samples Merged", str(len(sids)), "info")
                tables.append({
                    "title": "Tximport Per-Sample Count Totals",
                    "columns": ["Sample", "Total Estimated Counts", "Detected Genes (>0)"],
                    "rows": [
                        [sids[i], f"{sample_totals[i]:,.1f}", f"{sample_nonzero[i]:,}"]
                        for i in range(len(sids))
                    ],
                })
        except OSError:
            pass

    # 16. BedGraph coverage tracks
    bg_files = sorted(p for p in paths if p.suffix.lower() == ".bedgraph")
    if bg_files:
        bg_rows: list[list[str]] = []
        for p in bg_files[:40]:
            intervals = 0
            chroms: set[str] = set()
            max_depth = 0.0
            capped = False
            try:
                with p.open("r", encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        if not ln or ln.startswith(("#", "track", "browser")):
                            continue
                        cols = ln.split("\t")
                        if len(cols) >= 4:
                            intervals += 1
                            chroms.add(cols[0])
                            try:
                                v = float(cols[3])
                                if v > max_depth:
                                    max_depth = v
                            except ValueError:
                                pass
                            if intervals >= _MAX_PREVIEW_TABLE_SCAN:
                                capped = True
                                break
            except OSError:
                continue
            bg_rows.append([
                _sample_from_path(p, root_dir),
                p.name,
                f"{intervals:,}{'+' if capped else ''}",
                str(len(chroms)),
                f"{max_depth:.2f}",
                _fmt_bytes(p.stat().st_size),
            ])
        if bg_rows:
            _add_kpi("BedGraph Tracks", str(len(bg_rows)), "info")
            tables.append({
                "title": "BedGraph Genome Coverage Tracks",
                "columns": ["Sample", "File", "Intervals", "Chroms", "Max Value", "Size"],
                "rows": bg_rows,
            })

    # 17. BigWig binary tracks
    bw_files = sorted(p for p in paths if p.suffix.lower() in (".bw", ".bigwig"))
    if bw_files:
        bw_rows: list[list[str]] = []
        for p in bw_files[:40]:
            bw = _parse_bigwig_header(p)
            if "error" in bw:
                continue
            bw_rows.append([
                _sample_from_path(p, root_dir),
                p.name,
                bw["size_human"],
                str(bw["zoom_levels"]),
                f"{bw['bases_covered']:,}",
                str(bw["min"]) if bw["min"] is not None else "—",
                str(bw["mean"]) if bw["mean"] is not None else "—",
                str(bw["max"]) if bw["max"] is not None else "—",
            ])
        if bw_rows:
            _add_kpi("BigWig Tracks", str(len(bw_rows)), "info")
            tables.append({
                "title": "BigWig Track Signal Summary",
                "columns": ["Sample", "File", "Size", "Zooms", "Bases Covered", "Min", "Mean", "Max"],
                "rows": bw_rows,
            })

    # 18. BAM alignments (when BAMs exist and no stats/markdup/STAR table already summarized them, or alongside)
    bam_files = sorted(p for p in paths if p.suffix.lower() == ".bam")
    if bam_files and not tables:
        bam_rows: list[list[str]] = []
        for p in bam_files[:30]:
            bh = _parse_bam_header(p)
            if "error" in bh:
                continue
            bam_rows.append([
                _sample_from_path(p, root_dir),
                p.name,
                bh["size_human"],
                bh["sort_order"],
                str(bh["n_refs"]),
                "Yes (.bai/.csi)" if bh["has_index"] else "No",
                ", ".join(bh["programs"][:3]) or "—",
            ])
        if bam_rows:
            _add_kpi("BAM Files", str(len(bam_rows)), "info")
            _add_kpi("Sort Order", bam_rows[0][3])
            _add_kpi("Indexed", sum(1 for r in bam_rows if r[5].startswith("Yes")) and f"{sum(1 for r in bam_rows if r[5].startswith('Yes'))}/{len(bam_rows)}" or "0", "ok")
            tables.append({
                "title": "BAM Header & Index Summary",
                "columns": ["Sample", "File", "Size", "Sort Order", "Contigs", "Index", "Programs"],
                "rows": bam_rows,
            })

    # 19. FastQC zip archives
    fqc_zips = sorted(p for p in paths if p.name.lower().endswith("_fastqc.zip"))
    if fqc_zips:
        fqc_rows: list[list[str]] = []
        tot_pass = tot_warn = tot_fail = 0
        for zp in fqc_zips[:40]:
            p_cnt = w_cnt = f_cnt = 0
            fails: list[str] = []
            try:
                with zipfile.ZipFile(zp, "r") as zf:
                    sum_name = next((n for n in zf.namelist() if n.endswith("summary.txt")), None)
                    if sum_name:
                        for ln in zf.read(sum_name).decode("utf-8", errors="replace").splitlines():
                            cols = ln.split("\t")
                            if len(cols) >= 2:
                                st = cols[0].strip().upper()
                                if st == "PASS":
                                    p_cnt += 1
                                elif st == "WARN":
                                    w_cnt += 1
                                elif st == "FAIL":
                                    f_cnt += 1
                                    fails.append(cols[1])
            except Exception:
                continue
            tot_pass += p_cnt
            tot_warn += w_cnt
            tot_fail += f_cnt
            fqc_rows.append([_canonical_sample_id(zp.name), zp.name, str(p_cnt), str(w_cnt), str(f_cnt), ", ".join(fails[:3]) or "—"])
        if fqc_rows:
            _add_kpi("FastQC Archives", str(len(fqc_rows)), "info")
            _add_kpi("PASS / WARN / FAIL", f"{tot_pass} / {tot_warn} / {tot_fail}", "ok" if tot_fail == 0 else "warn")
            tables.append({
                "title": "FastQC Module Checks",
                "columns": ["Sample", "Archive", "PASS", "WARN", "FAIL", "Failed Modules"],
                "rows": fqc_rows,
            })

    # 20. AnnData .h5ad files
    h5ad_files = sorted(p for p in paths if p.suffix.lower() == ".h5ad")
    if h5ad_files and not tables:
        h5_rows: list[list[str]] = []
        for p in h5ad_files[:10]:
            meta = _parse_h5ad_info(p)
            if meta:
                _add_kpi("Cells (obs)", f"{meta['n_obs']:,}", "info")
                _add_kpi("Genes (var)", f"{meta['n_vars']:,}", "ok")
                h5_rows.append([
                    p.name,
                    f"{meta['n_obs']:,}",
                    f"{meta['n_vars']:,}",
                    ", ".join(meta["obs_cols"][:6]) or "—",
                    ", ".join(meta["obsm"][:5]) or "—",
                    ", ".join(meta["layers"][:5]) or "—",
                ])
        if h5_rows:
            tables.append({
                "title": "AnnData (.h5ad) Structure",
                "columns": ["File", "Cells (obs)", "Genes (var)", "Obs Columns", "Embeddings (obsm)", "Layers"],
                "rows": h5_rows,
            })

    # 21. VCF summary
    vcf_files = sorted(p for p in paths if p.suffix.lower() == ".vcf" and p.stat().st_size <= 25 * 1024 * 1024)
    if vcf_files and not tables:
        vcf_rows: list[list[str]] = []
        for p in vcf_files[:20]:
            tot_v = snps = indels = 0
            try:
                with p.open("r", encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        if not ln or ln.startswith("#"):
                            continue
                        cols = ln.split("\t", 6)
                        if len(cols) < 5:
                            continue
                        tot_v += 1
                        ref = cols[3].strip()
                        alts = [a.strip() for a in cols[4].split(",") if a.strip()]
                        if len(ref) == 1 and alts and all(len(a) == 1 for a in alts):
                            snps += 1
                        else:
                            indels += 1
            except OSError:
                continue
            vcf_rows.append([_sample_from_path(p, root_dir), p.name, f"{tot_v:,}", f"{snps:,}", f"{indels:,}"])
        if vcf_rows:
            _add_kpi("VCF Files", str(len(vcf_rows)), "info")
            tables.append({
                "title": "VCF Variant Summary",
                "columns": ["Sample", "File", "Variants", "SNPs", "Indels"],
                "rows": vcf_rows,
            })

    # Generic fallback KPIs if no specialized parser fired
    if not kpis and file_entries:
        total_sz = sum(int(e.get("size") or 0) for e in file_entries)
        _add_kpi("Output Files", str(len(file_entries)), "info")
        _add_kpi("Total Size", _fmt_bytes(total_sz))
        _add_kpi("Primary File", file_entries[0]["rel_path"])

    return kpis, tables


def preview_output_file(
    path: Path,
    max_rows: int = 100,
    max_bytes: int = 65536,
) -> dict[str, Any]:
    """Generate a bounded JSON-serializable preview payload for any real tool output file."""
    max_rows = max(10, min(500, int(max_rows)))
    name_l = path.name.lower()
    suf_l = path.suffix.lower()

    if not path.is_file():
        return {"kind": "binary", "filename": path.name, "error": "File not found"}

    size = path.stat().st_size
    size_human = _fmt_bytes(size)
    category, _, _ = _classify_and_prioritize(path, path.name)

    if suf_l in _HTML_EXTS:
        return {
            "kind": "html",
            "filename": path.name,
            "size_human": size_human,
            "open_url": build_preview_url(path, download=False),
            "download_url": build_file_preview_url(path, download=True),
        }

    if suf_l in _IMAGE_EXTS:
        return {
            "kind": "image",
            "filename": path.name,
            "size_human": size_human,
            "url": build_preview_url(path, download=False),
            "download_url": build_file_preview_url(path, download=True),
        }

    if suf_l == ".bam":
        bh = _parse_bam_header(path)
        bh["download_url"] = build_file_preview_url(path, download=True)
        return bh

    if suf_l in (".bw", ".bigwig"):
        bw = _parse_bigwig_header(path)
        bw["download_url"] = build_file_preview_url(path, download=True)
        return bw

    if suf_l == ".h5ad":
        meta = _parse_h5ad_info(path)
        return {
            "kind": "h5ad",
            "filename": path.name,
            "size_human": size_human,
            "metadata": meta,
            "message": "AnnData HDF5 file" if meta else "AnnData .h5ad archive (install h5py to inspect dimensions inline)",
            "download_url": build_file_preview_url(path, download=True),
        }

    if suf_l == ".json":
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
            if len(raw) <= 2 * 1024 * 1024:
                pretty = json.dumps(json.loads(raw), indent=2, ensure_ascii=False)
            else:
                pretty = raw[:max_bytes]
        except Exception:
            pretty = path.read_text(encoding="utf-8", errors="replace")[:max_bytes]
        truncated = len(pretty) > max_bytes
        return {
            "kind": "json",
            "filename": path.name,
            "size_human": size_human,
            "text": pretty[:max_bytes],
            "truncated": truncated,
            "download_url": build_file_preview_url(path, download=True),
        }

    # Tabular files (including chrNameLength.txt, .lc_extrap.txt, metrics.txt, .ReadsPerGene.out.tab, .SJ.out.tab)
    if (
        category == "table"
        or suf_l in _TABLE_EXTS
        or suf_l == ".bedgraph"
        or name_l.endswith(("metrics.txt", "chrnamelength.txt", ".lc_extrap.txt", ".readspergene.out.tab", ".sj.out.tab"))
    ):
        payload = _read_tabular_file(path, max_rows=max_rows, max_bytes=max_bytes)
        payload["size_human"] = size_human
        payload["download_url"] = build_file_preview_url(path, download=True)
        return payload

    # FASTQ (.fastq/.fq/.fastq.gz/.fq.gz) -> first 40 lines (10 reads)
    if name_l.endswith((".fastq.gz", ".fq.gz", ".fastq", ".fq")):
        lines: list[str] = []
        opener = gzip.open if name_l.endswith(".gz") else Path.open
        try:
            with opener(path, "rt", encoding="utf-8", errors="replace") as fh:  # type: ignore[call-overload]
                for _ in range(40):
                    ln = fh.readline()
                    if not ln:
                        break
                    lines.append(ln.rstrip("\r\n"))
        except Exception as exc:
            return {
                "kind": "text",
                "filename": path.name,
                "size_human": size_human,
                "text": f"Could not read FASTQ preview: {exc}",
                "truncated": False,
            }
        return {
            "kind": "text",
            "filename": path.name,
            "size_human": size_human,
            "text": "\n".join(lines),
            "truncated": True,
            "note": f"Showing first {len(lines) // 4} FASTQ read records ({size_human})",
            "download_url": build_file_preview_url(path, download=True),
        }

    # Plain text / reports / logs / FASTA / scripts
    if category == "report" or suf_l in _TEXT_EXTS or name_l.endswith(("log.final.out", ".stats.txt", ".flagstat.txt")):
        lines = []
        bytes_read = 0
        truncated = False
        try:
            with path.open("r", encoding="utf-8", errors="replace") as fh:
                for idx, ln in enumerate(fh):
                    if idx >= 200 or bytes_read >= max_bytes:
                        truncated = True
                        break
                    clean = ln.rstrip("\r\n")
                    lines.append(clean)
                    bytes_read += len(clean) + 1
        except Exception as exc:
            return {"kind": "text", "filename": path.name, "size_human": size_human, "text": str(exc), "truncated": False}
        return {
            "kind": "text",
            "filename": path.name,
            "size_human": size_human,
            "text": "\n".join(lines),
            "truncated": truncated,
            "download_url": build_file_preview_url(path, download=True),
        }

    return {
        "kind": "binary",
        "filename": path.name,
        "size_human": size_human,
        "message": f"Binary output file ({size_human}). Use Download to save or inspect externally.",
        "download_url": build_file_preview_url(path, download=True),
    }


def inspect_node_results(
    node_class: str,
    summary: Optional[dict[str, Any]],
    output_root: Optional[Path],
    explicit_dir: str = "",
    allow_latest_fallback: bool = True,
) -> dict[str, Any]:
    """Return structured KPIs, per-sample tables, discovered files, and default preview."""
    out_dir = resolve_node_output_dir(
        node_class,
        summary,
        output_root,
        explicit_dir=explicit_dir,
        allow_latest_fallback=allow_latest_fallback,
    )
    if out_dir is None or not out_dir.is_dir():
        return {
            "node_class": node_class,
            "output_dir": "",
            "kpis": [],
            "tables": [],
            "files": [],
            "default_file": None,
            "default_preview": None,
        }

    files = discover_tool_files(out_dir)
    kpis, tables = _extract_structured_results(node_class, files, out_dir)

    default_entry = next((f for f in files if f.get("previewable")), files[0] if files else None)
    default_preview = preview_output_file(Path(default_entry["path"])) if default_entry else None

    return {
        "node_class": node_class,
        "output_dir": str(out_dir),
        "kpis": kpis,
        "tables": tables,
        "files": files,
        "default_file": default_entry,
        "default_preview": default_preview,
    }
