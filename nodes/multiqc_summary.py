"""Workflow-wide MultiQC General Statistics aggregator and on-demand HTML runner.

Parses persisted QC, alignment, quantification, and feature-counting reports
across node output directories using only Python stdlib, and merges metrics per
canonical sample ID for inline Result & Log tabs, full modal inspection, CSV
export, and optional MultiQC HTML report generation.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any, Optional

try:
    from .preview_plots import build_preview_url
except (ImportError, ValueError):
    from nodes.preview_plots import build_preview_url

METRIC_COLUMNS: tuple[tuple[str, str], ...] = (
    ("trim_kept_pct", "Trim Kept %"),
    ("trim_adapter_pct", "Adapter %"),
    ("q30_pct", "Q30 %"),
    ("star_reads_m", "Input (M)"),
    ("star_uniq_pct", "STAR Uniq %"),
    ("salmon_pct", "Salmon %"),
    ("mapped_pct", "Mapped %"),
    ("proper_pct", "Proper Pair %"),
    ("dup_pct", "Dup %"),
    ("assigned_pct", "Assigned %"),
    ("exonic_pct", "Exonic %"),
    ("strand_dom", "Strand"),
)

_COMPOUND_SUFFIXES = (
    ".fastq.gz_trimming_report.txt",
    ".fq.gz_trimming_report.txt",
    ".fastq_trimming_report.txt",
    ".fq_trimming_report.txt",
    "_trimming_report.txt",
    ".Aligned.sortedByCoord.out.bam",
    ".Aligned.toTranscriptome.out.bam",
    ".picard.markdup.bam",
    ".picard.markdup",
    ".markdup.metrics.txt",
    ".markdup.bam",
    ".markdup",
    ".sorted.bam",
    ".filtered.bam",
    ".Log.final.out",
    "Log.final.out",
    ".infer_experiment.txt",
    ".stats.txt",
    ".fastp.json",
    ".fastp.html",
    ".cutadapt.txt",
    ".dupradar.tsv",
    ".lc_extrap.txt",
    "_fastqc.zip",
    "_fastqc.html",
    ".fastq.gz",
    ".fq.gz",
    ".fastq",
    ".fq",
    ".bam",
    ".cram",
    ".sorted",
    ".filtered",
)


def _canonical_sample_id(raw: str) -> str:
    """Normalize tool-specific filenames/paths to a shared sample identifier."""
    name = Path(str(raw).replace("\\", "/")).name.strip().strip('"')
    low = name.lower()
    for suf in _COMPOUND_SUFFIXES:
        if low.endswith(suf.lower()):
            name = name[: -len(suf)]
            low = name.lower()
    # Strip trailing read mate tokens (_1, _2, _R1, _R2, _R1_001, _val_1, _val_2)
    name = re.sub(r"(?:_val_[12]|_R?[12](?:_001)?)$", "", name)
    name = name.rstrip("._-")
    return name or "sample"


def _add_avg(bucket: dict[str, dict[str, list[Any]]], sid: str, key: str, value: Any) -> None:
    if value is None:
        return
    bucket.setdefault(sid, {}).setdefault(key, []).append(value)


def _collapse_metric(vals: list[Any], is_numeric: bool = True) -> Any:
    if not vals:
        return None
    if is_numeric and all(isinstance(v, (int, float)) for v in vals):
        return round(sum(vals) / len(vals), 2)
    return vals[0]


def _matches_node_dir(name: str, node_class: str) -> bool:
    if not node_class:
        return False
    if name == node_class:
        return True
    prefix = f"{node_class}_"
    return name.startswith(prefix) and name[len(prefix) :].isdigit()


def _lift_scoped_dir(
    cand: Path,
    allowed_classes: set[str],
    output_root: Optional[Path],
) -> Path:
    try:
        cur = cand.resolve()
    except OSError:
        cur = cand
    root_res: Optional[Path] = None
    if output_root is not None:
        try:
            root_res = output_root.resolve()
        except OSError:
            root_res = output_root
    if root_res is not None and cur == root_res:
        return cur
    for anc in (cur, cur.parent, cur.parent.parent):
        if root_res is not None and anc == root_res:
            break
        if anc.is_dir() and any(_matches_node_dir(anc.name, nc) for nc in allowed_classes):
            return anc
    return cur


def _collect_scoped_scan_dirs(
    scoped_dirs: Optional[list[Path]],
    allowed_classes: set[str],
    output_root: Optional[Path],
) -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()
    root_res: Optional[Path] = None
    if output_root is not None:
        try:
            root_res = output_root.resolve()
        except OSError:
            root_res = output_root

    for raw in scoped_dirs or ():
        try:
            cand = Path(raw).expanduser().resolve()
        except OSError:
            continue
        if not cand.is_dir():
            continue
        if root_res is not None and cand == root_res:
            continue
        lifted = _lift_scoped_dir(cand, allowed_classes, root_res)
        if root_res is not None and lifted == root_res:
            continue
        if lifted not in seen:
            seen.add(lifted)
            dirs.append(lifted)
    return dirs


def _collect_scan_dirs(
    summaries: dict[str, Any],
    output_root: Optional[Path],
) -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()

    def _add(d: Path) -> None:
        if not d.is_dir():
            return
        try:
            rd = d.resolve()
        except OSError:
            rd = d
        if rd not in seen:
            seen.add(rd)
            dirs.append(rd)

    for summary in summaries.values():
        if not isinstance(summary, dict):
            continue
        raw_dir = str(summary.get("output_dir") or "").strip()
        if raw_dir:
            _add(Path(raw_dir))
        for item in summary.get("outputs") or ():
            if not isinstance(item, dict):
                continue
            for p_str in item.get("paths") or ():
                p = Path(str(p_str))
                if p.is_dir():
                    _add(p)
                elif p.parent.is_dir():
                    _add(p.parent)

    if output_root is not None and output_root.is_dir():
        try:
            for child in sorted(output_root.iterdir()):
                if len(dirs) >= 128:
                    break
                if (
                    child.is_dir()
                    and not child.name.startswith(".")
                    and not child.name.startswith("MultiQC")
                ):
                    _add(child)
        except OSError:
            pass
    return dirs


def _collect_qc_files(scan_dirs: list[Path]) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    budget = 400

    for root_d in scan_dirs:
        queue: list[tuple[Path, int]] = [(root_d, 0)]
        while queue and len(files) < budget:
            cur, depth = queue.pop(0)
            try:
                children = sorted(cur.iterdir())
            except OSError:
                continue
            for child in children:
                if len(files) >= budget:
                    break
                if child.is_dir():
                    if depth < 2 and not child.name.startswith("."):
                        queue.append((child, depth + 1))
                elif child.is_file():
                    name_l = child.name.lower()
                    if (
                        name_l.endswith(
                            (
                                "fastp.json",
                                ".cutadapt.txt",
                                "_trimming_report.txt",
                                "log.final.out",
                                ".summary",
                                ".stats.txt",
                                ".infer_experiment.txt",
                            )
                        )
                        or name_l.endswith("metrics.txt")
                        or name_l in ("meta_info.json", "rnaseq_qc_results.txt", "summary.json", "deg_summary.json")
                    ):
                        try:
                            rp = child.resolve()
                        except OSError:
                            rp = child
                        if rp not in seen:
                            seen.add(rp)
                            files.append(rp)
    return files


def _parse_files_into_metrics(
    files: list[Path],
    bucket: dict[str, dict[str, list[Any]]],
    fallback_stages: list[dict[str, Any]],
) -> None:
    for p in files:
        name_l = p.name.lower()
        try:
            size = p.stat().st_size
        except OSError:
            continue

        # 1. Fastp JSON
        if name_l.endswith("fastp.json") and size <= 10 * 1024 * 1024:
            try:
                data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                summ = data.get("summary", {})
                before = summ.get("before_filtering", {})
                after = summ.get("after_filtering", {})
                b_r = before.get("total_reads")
                a_r = after.get("total_reads")
                q30 = after.get("q30_rate")
                sid = _canonical_sample_id(p.name)
                if a_r is not None and b_r:
                    _add_avg(bucket, sid, "trim_kept_pct", 100.0 * float(a_r) / float(b_r))
                if isinstance(q30, (int, float)):
                    _add_avg(bucket, sid, "q30_pct", float(q30) * 100.0)
            except Exception:
                pass
            continue

        # 2. Cutadapt
        if name_l.endswith(".cutadapt.txt") and size <= 5 * 1024 * 1024:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
                m_wrt = re.search(r"(?:Pairs|Reads) written \(passing filters\):\s+[\d,]+\s+\(([\d.]+)%", txt)
                m_adp = re.search(r"(?:Pairs|Reads) with adapters:\s+[\d,]+\s+\(([\d.]+)%", txt)
                sid = _canonical_sample_id(p.name)
                if m_wrt:
                    _add_avg(bucket, sid, "trim_kept_pct", float(m_wrt.group(1)))
                if m_adp:
                    _add_avg(bucket, sid, "trim_adapter_pct", float(m_adp.group(1)))
            except Exception:
                pass
            continue

        # 3. TrimGalore
        if name_l.endswith("_trimming_report.txt") and size <= 2 * 1024 * 1024:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
                m_wrt = re.search(r"Reads written \(passing filters\):\s+[\d,]+\s+\(([\d.]+)%", txt)
                m_adp = re.search(r"Reads with adapters:\s+[\d,]+\s+\(([\d.]+)%", txt)
                sid = _canonical_sample_id(p.name)
                if m_wrt:
                    _add_avg(bucket, sid, "trim_kept_pct", float(m_wrt.group(1)))
                if m_adp:
                    _add_avg(bucket, sid, "trim_adapter_pct", float(m_adp.group(1)))
            except Exception:
                pass
            continue

        # 4. STAR Log.final.out
        if name_l.endswith("log.final.out") and size <= 2 * 1024 * 1024:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
                m_in = re.search(r"Number of input reads\s*\|\s*(\d+)", txt)
                m_up = re.search(r"Uniquely mapped reads %\s*\|\s*([0-9.]+)%?", txt)
                sid = _canonical_sample_id(p.name)
                if m_in:
                    _add_avg(bucket, sid, "star_reads_m", int(m_in.group(1)) / 1e6)
                if m_up:
                    _add_avg(bucket, sid, "star_uniq_pct", float(m_up.group(1)))
            except Exception:
                pass
            continue

        # 5. Salmon aux_info/meta_info.json
        if name_l == "meta_info.json" and size <= 5 * 1024 * 1024:
            try:
                data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                pct = data.get("percent_mapped")
                if pct is None and data.get("num_processed") and data.get("num_mapped") is not None:
                    pct = 100.0 * float(data["num_mapped"]) / max(float(data["num_processed"]), 1.0)
                if isinstance(pct, (int, float)):
                    raw_sid = p.parent.parent.name if p.parent.name == "aux_info" else p.name
                    _add_avg(bucket, _canonical_sample_id(raw_sid), "salmon_pct", float(pct))
            except Exception:
                pass
            continue

        # 6. Samtools stats
        if name_l.endswith(".stats.txt") and size <= 10 * 1024 * 1024:
            try:
                sn: dict[str, float] = {}
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line.startswith("SN\t"):
                        continue
                    cols = line.split("\t")
                    if len(cols) >= 3:
                        try:
                            sn[cols[1].rstrip(":").strip()] = float(cols[2])
                        except ValueError:
                            pass
                raw_tot = sn.get("raw total sequences")
                mapped = sn.get("reads mapped")
                sid = _canonical_sample_id(p.name)
                if raw_tot and raw_tot > 0 and mapped is not None:
                    _add_avg(bucket, sid, "mapped_pct", 100.0 * mapped / raw_tot)
                    if sn.get("reads paired", 0) > 0 and sn.get("reads properly paired") is not None:
                        _add_avg(bucket, sid, "proper_pct", 100.0 * sn["reads properly paired"] / raw_tot)
            except Exception:
                pass
            continue

        # 7. Picard MarkDuplicates metrics
        if name_l.endswith("metrics.txt") and size <= 5 * 1024 * 1024:
            try:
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
                    _add_avg(bucket, _canonical_sample_id(p.name), "dup_pct", float(rec["PERCENT_DUPLICATION"]) * 100.0)
            except Exception:
                pass
            continue

        # 8. FeatureCounts .summary
        if name_l.endswith(".summary") and size <= 5 * 1024 * 1024:
            try:
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                if len(lines) >= 2:
                    hdr = lines[0].split("\t")
                    sids = [_canonical_sample_id(h) for h in hdr[1:]]
                    assigned = [0.0] * len(sids)
                    total = [0.0] * len(sids)
                    for line in lines[1:]:
                        cols = line.split("\t")
                        if len(cols) < 2:
                            continue
                        st = cols[0].strip()
                        for idx in range(min(len(sids), len(cols) - 1)):
                            try:
                                val = float(cols[idx + 1])
                            except ValueError:
                                continue
                            total[idx] += val
                            if st == "Assigned":
                                assigned[idx] += val
                    for idx, sid in enumerate(sids):
                        if total[idx] > 0:
                            _add_avg(bucket, sid, "assigned_pct", 100.0 * assigned[idx] / total[idx])
            except Exception:
                pass
            continue

        # 9. RSeQC infer_experiment
        if name_l.endswith(".infer_experiment.txt") and size <= 2 * 1024 * 1024:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
                best_lbl = ""
                best_pct = -1.0
                for m in re.finditer(r'Fraction of reads explained by "([^"]+)":\s*([0-9.]+)', txt):
                    pct = float(m.group(2)) * 100.0
                    if pct > best_pct:
                        best_pct = pct
                        best_lbl = m.group(1)
                if best_pct >= 0:
                    short_pat = best_lbl.split(",")[0]
                    _add_avg(bucket, _canonical_sample_id(p.name), "strand_dom", f"{best_pct:.0f}% ({short_pat})")
            except Exception:
                pass
            continue

        # 10. Qualimap rnaseq_qc_results.txt
        if name_l == "rnaseq_qc_results.txt" and size <= 2 * 1024 * 1024:
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
                m_exo = re.search(r"exonic\s*=\s*[\d,]+\s*\(([\d.]+)%", txt)
                if m_exo:
                    sid = _canonical_sample_id(p.parent.name or p.name)
                    _add_avg(bucket, sid, "exonic_pct", float(m_exo.group(1)))
            except Exception:
                pass
            continue

        # 11. DEG summary.json for stage highlight
        if name_l in ("summary.json", "deg_summary.json") and size <= 2 * 1024 * 1024:
            try:
                meta = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                if isinstance(meta, dict) and ("total_genes_tested" in meta or "total_significant_degs" in meta):
                    tot = meta.get("total_genes_tested", "?")
                    sig = meta.get("total_significant_degs", "?")
                    up = meta.get("significant_upregulated", "?")
                    dn = meta.get("significant_downregulated", "?")
                    tgt = meta.get("contrast_target", "?")
                    ref = meta.get("contrast_reference", "?")
                    fallback_stages.append(
                        {
                            "node_class": p.parent.name or "DESeq2",
                            "status": "DISK",
                            "highlights": [f"DEG ({tgt} vs {ref}): {sig}/{tot} sig (up={up}, down={dn})"],
                        }
                    )
            except Exception:
                pass


def build_multiqc_summary(
    summaries: dict[str, Any],
    output_root: Optional[Path] = None,
    scoped: bool = False,
    scoped_dirs: Optional[list[Path]] = None,
    scoped_node_classes: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Aggregate per-sample MultiQC-style metrics and stage highlights across the workflow."""
    explicit_classes = {c.strip() for c in (scoped_node_classes or ()) if c and c.strip()}
    known_classes = explicit_classes | {
        str(s.get("node_class") or "").strip()
        for s in summaries.values()
        if isinstance(s, dict) and s.get("node_class")
    }
    if scoped:
        scan_dirs = _collect_scoped_scan_dirs(scoped_dirs, known_classes, output_root)
        files = _collect_qc_files(scan_dirs) if scan_dirs else []
    else:
        scan_dirs = _collect_scan_dirs(summaries, output_root)
        files = _collect_qc_files(scan_dirs)

    bucket: dict[str, dict[str, list[Any]]] = {}
    fallback_stages: list[dict[str, Any]] = []

    if files:
        _parse_files_into_metrics(files, bucket, fallback_stages)

    # Keep only active columns that have at least one value
    active_metric_cols = [
        (key, label)
        for key, label in METRIC_COLUMNS
        if any(key in metrics for metrics in bucket.values())
    ]
    columns = [{"key": "sample", "label": "Sample"}] + [
        {"key": key, "label": label, "is_pct": key.endswith("_pct")} for key, label in active_metric_cols
    ]

    rows: list[dict[str, Any]] = []
    for sid in sorted(bucket):
        metrics = bucket[sid]
        row: dict[str, Any] = {"sample": sid}
        for key, _ in active_metric_cols:
            if key in metrics:
                row[key] = _collapse_metric(metrics[key], is_numeric=(key != "strand_dom"))
            else:
                row[key] = None
        rows.append(row)

    stages: list[dict[str, Any]] = []
    seen_stages: set[tuple[str, str, str]] = set()
    scan_dir_set = set(scan_dirs)
    if not (scoped and not scan_dirs):
        for s in summaries.values():
            if not isinstance(s, dict):
                continue
            nc = str(s.get("node_class") or "")
            nid = str(s.get("node_id") or "")
            raw_out = str(s.get("output_dir") or "").strip()
            if scoped:
                if explicit_classes and nc not in explicit_classes:
                    continue
                if not raw_out:
                    continue
                try:
                    lifted_s_dir = _lift_scoped_dir(Path(raw_out), known_classes, output_root)
                except OSError:
                    continue
                if lifted_s_dir not in scan_dir_set and not any(
                    lifted_s_dir.is_relative_to(sd) for sd in scan_dirs
                ):
                    continue
            stage_key = (nc, nid, raw_out)
            if stage_key in seen_stages:
                continue
            seen_stages.add(stage_key)
            hl = [str(line).strip() for line in (s.get("analysis_lines") or ()) if str(line).strip()]
            stages.append(
                {
                    "node_class": nc,
                    "node_id": nid,
                    "status": str(s.get("status") or ""),
                    "duration_s": s.get("duration_s"),
                    "highlights": hl,
                }
            )
    if not stages and not scoped:
        stages = fallback_stages

    # Detect existing HTML report on disk (unscoped overview only; scoped workflows run on-demand)
    existing_html_url = ""
    if not scoped and output_root is not None and output_root.is_dir():
        for cand in (
            output_root / "MultiQC_Auto" / "multiqc_report.html",
            output_root / "MultiQC" / "multiqc_report.html",
        ):
            if cand.is_file():
                existing_html_url = build_preview_url(cand.resolve(), download=False)
                break

    # CSV export text
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow([col["label"] for col in columns])
    for row in rows:
        writer.writerow(["" if row.get(col["key"]) is None else row.get(col["key"]) for col in columns])

    # Compact plaintext table
    text_lines: list[str] = []
    if rows:
        headers = [col["label"] for col in columns]
        str_rows = [
            [str("-" if row.get(col["key"]) is None else row.get(col["key"])) for col in columns]
            for row in rows
        ]
        widths = [
            max(len(headers[i]), max((len(sr[i]) for sr in str_rows), default=0))
            for i in range(len(columns))
        ]
        text_lines.append(" | ".join(headers[i].ljust(widths[i]) for i in range(len(columns))))
        text_lines.append("-+-".join("-" * widths[i] for i in range(len(columns))))
        for sr in str_rows:
            text_lines.append(" | ".join(sr[i].ljust(widths[i]) for i in range(len(columns))))

    return {
        "columns": columns,
        "rows": rows,
        "stages": stages,
        "scan_dirs": [str(d) for d in scan_dirs],
        "existing_html_url": existing_html_url,
        "csv_text": csv_buf.getvalue(),
        "text_table": "\n".join(text_lines),
    }


def run_multiqc_html_report(scan_dirs: list[Path], out_root: Path) -> Path:
    """Invoke MultiQC CLI on discovered output directories to produce MultiQC_Auto/multiqc_report.html."""
    from nodes.common import find_tool, run_tool

    exe = find_tool("multiqc", required_pkg="multiqc")
    if not exe:
        raise RuntimeError("multiqc executable not found in active or conda environments")
    valid_dirs = [d for d in scan_dirs if d.is_dir() and not d.name.startswith("MultiQC")]
    if not valid_dirs:
        raise ValueError("No valid output directories available for MultiQC scan")

    target_dir = out_root / "MultiQC_Auto"
    target_dir.mkdir(parents=True, exist_ok=True)
    report = target_dir / "multiqc_report.html"
    argv = [
        exe,
        "--force",
        "--outdir",
        str(target_dir),
        "--filename",
        "multiqc_report.html",
        "--title",
        "ComfyBIO MultiQC Report",
        *[str(d) for d in valid_dirs],
    ]
    proc = run_tool(argv, capture_output=True, text=True)
    if proc.returncode != 0 or not report.is_file():
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        raise RuntimeError(f"MultiQC failed: {err[-400:]}")
    return report.resolve()
