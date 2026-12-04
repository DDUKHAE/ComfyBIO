"""SampleSheet node: validate nf-core CSV/TSV sample sheets, merge lanes, and build metadata + pair maps.

Python packages: none
External binary: none
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
from typing import Any

try:
    from ..common import (
        discover_samples,
        resolve_output_dir,
        resolve_repo_relative_path,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            discover_samples,
            resolve_output_dir,
            resolve_repo_relative_path,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            discover_samples,
            resolve_output_dir,
            resolve_repo_relative_path,
        )

_FASTQ_EXTS = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_BAD_ID_RE = re.compile(r"[.,\s]")


def _load_rows(raw_input: str) -> tuple[list[str], list[dict[str, str]], Path]:
    """Read CSV/TSV from file path or inline multiline text and return (columns, rows, anchor_dir)."""
    stripped = (raw_input or "").strip()
    if not stripped:
        return [], [], Path.cwd()
    first_line = stripped.splitlines()[0]
    looks_inline = "\n" in stripped or ("," in first_line and not Path(resolve_repo_relative_path(first_line)).expanduser().exists())
    if looks_inline:
        delim = "\t" if ("\t" in first_line and "," not in first_line) else ","
        reader = csv.DictReader(io.StringIO(stripped), delimiter=delim)
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader if any((v or "").strip() for v in r.values())]
        return list(reader.fieldnames or []), rows, Path.cwd()

    p = Path(resolve_repo_relative_path(stripped)).expanduser().resolve()
    if p.is_dir():
        cands = sorted(list(p.glob("*.csv")) + list(p.glob("*.tsv")))
        if not cands:
            raise FileNotFoundError(f"SampleSheet: no CSV/TSV files found in {p}")
        p = cands[0]
    if not p.is_file():
        raise FileNotFoundError(f"SampleSheet: sample sheet not found: {p}")
    text = p.read_text(encoding="utf-8", errors="replace")
    head = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim = "\t" if (p.suffix.lower() in (".tsv", ".tab") or ("\t" in head and "," not in head)) else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader if any((v or "").strip() for v in r.values())]
    return list(reader.fieldnames or []), rows, p.parent


def _resolve_fastq_field(val: str, anchor: Path, reads_dir: Path | None) -> Path:
    raw = (val or "").strip()
    if not raw:
        raise ValueError("Empty FASTQ path")
    resolved = resolve_repo_relative_path(raw)
    cand = Path(resolved).expanduser()
    if cand.is_absolute() and cand.exists():
        return cand.resolve()
    for base in [b for b in (reads_dir, anchor, Path.cwd()) if b is not None]:
        joined = (base / raw).expanduser()
        if joined.exists():
            return joined.resolve()
    if cand.exists():
        return cand.resolve()
    raise FileNotFoundError(f"FASTQ file not found: {raw}")


class SampleSheet:
    """Parse, validate, and normalize nf-core CSV sample sheets and FASTQ directories."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Inputs"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1_paths", "read2_paths", "metadata_csv", "pair_map_json", "validation_summary")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "samplesheet_csv": ("STRING", {"default": "", "multiline": True}),
            },
            "optional": {
                "reads_dir": ("STRING", {"default": ""}),
                "lane_mode": (["merge", "separate", "error"], {"default": "merge"}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, samplesheet_csv="", reads_dir="", lane_mode="merge", output_dir=""):
        out = resolve_output_dir(output_dir, "SampleSheet")
        rdir_raw = resolve_repo_relative_path((reads_dir or "").strip())
        rdir = Path(rdir_raw).expanduser().resolve() if rdir_raw else None
        if rdir is not None and not rdir.exists():
            raise FileNotFoundError(f"SampleSheet reads_dir not found: {rdir}")

        warnings: list[str] = []
        r1_list: list[str] = []
        r2_list: list[str] = []
        meta_rows: list[dict[str, str]] = []
        pair_map: dict[str, str] = {}

        if not (samplesheet_csv or "").strip():
            if rdir is None:
                raise ValueError("SampleSheet: provide either samplesheet_csv or reads_dir")
            discovered = discover_samples(
                str(rdir),
                extensions=_FASTQ_EXTS,
                lane_mode=lane_mode,
                merge_dir=out / "merged_fastqs",
            )
            for sid, fwd, rev in discovered:
                if _BAD_ID_RE.search(sid):
                    warnings.append(f"Sample ID {sid!r} contains characters ('.', ',', whitespace) incompatible with R/DESeq2")
                r1_list.append(str(fwd))
                if rev is not None:
                    r2_list.append(str(rev))
                meta_rows.append({"sample_id": sid, "condition": "unknown"})
            schema = "auto_discovered"
        else:
            cols, rows, anchor = _load_rows(samplesheet_csv)
            if not rows:
                raise ValueError("SampleSheet: sample sheet contains no data rows")
            col_set = set(cols)
            id_col = "sample" if "sample" in col_set else ("sample_id" if "sample_id" in col_set else cols[0])
            is_somatic = {"patient", "status"}.issubset(col_set)
            is_chip = "control" in col_set
            schema = "somatic" if is_somatic else ("epigenomics" if is_chip else "rnaseq_general")

            # Auto-pair reads_dir FASTQs when CSV is a metadata-only table lacking FASTQ path columns
            has_fastq_col = bool({"fastq_1", "read1", "r1"} & col_set)
            disc_map: dict[str, tuple[Path, Path | None]] = {}
            if not has_fastq_col and rdir is not None:
                discovered = discover_samples(
                    str(rdir),
                    extensions=_FASTQ_EXTS,
                    lane_mode=lane_mode,
                    merge_dir=out / "merged_fastqs",
                )
                for d_sid, fwd, rev in discovered:
                    disc_map[d_sid] = (fwd, rev)

            # Group multi-lane rows by sample_id (or sample_lane when lane_mode == separate)
            grouped: dict[str, list[dict[str, Any]]] = {}
            for idx, row in enumerate(rows, 1):
                sid = (row.get(id_col) or "").strip()
                if not sid:
                    raise ValueError(f"SampleSheet row {idx}: empty sample ID in column {id_col!r}")
                if _BAD_ID_RE.search(sid):
                    warnings.append(f"Sample ID {sid!r} contains '.', ',' or spaces; DESeq2/edgeR require clean identifiers")
                lane = (row.get("lane") or "").strip()
                key = f"{sid}_{lane}" if (lane_mode == "separate" and lane) else sid
                f1_raw = row.get("fastq_1") or row.get("read1") or row.get("r1") or ""
                f2_raw = row.get("fastq_2") or row.get("read2") or row.get("r2") or ""
                f1 = _resolve_fastq_field(f1_raw, anchor, rdir) if f1_raw else None
                f2 = _resolve_fastq_field(f2_raw, anchor, rdir) if f2_raw else None
                grouped.setdefault(key, []).append({"row": row, "f1": f1, "f2": f2, "lane": lane})

            somatic_patients: dict[str, dict[str, list[str]]] = {}
            cond_counts: dict[str, int] = {}
            extra_meta_cols = [c for c in cols if c not in {id_col, "fastq_1", "fastq_2", "read1", "read2", "r1", "r2", "lane"}]

            for sid, items in grouped.items():
                f1s = [it["f1"] for it in items if it["f1"] is not None]
                f2s = [it["f2"] for it in items if it["f2"] is not None]
                if not f1s and not has_fastq_col and rdir is not None:
                    if sid not in disc_map:
                        raise FileNotFoundError(
                            f"SampleSheet: sample {sid!r} from metadata not found in reads_dir {rdir}"
                        )
                    d_f1, d_f2 = disc_map[sid]
                    f1s = [d_f1]
                    f2s = [d_f2] if d_f2 is not None else []
                if f2s and len(f2s) != len(f1s):
                    raise ValueError(f"SampleSheet sample {sid!r}: mismatched single/paired lanes across rows")
                if len(f1s) > 1:
                    if lane_mode == "error":
                        raise ValueError(f"SampleSheet sample {sid!r} has {len(f1s)} lanes; set lane_mode='merge' or 'separate'")
                    merge_dir = out / "merged_fastqs"
                    merge_dir.mkdir(parents=True, exist_ok=True)
                    suf1 = "".join(f1s[0].suffixes[-2:]) if f1s[0].name.endswith(".gz") else f1s[0].suffix
                    out1 = merge_dir / f"{sid}_R1{suf1}"
                    with out1.open("wb") as wfh:
                        for p in f1s:
                            wfh.write(p.read_bytes())
                    r1_list.append(str(out1))
                    if f2s:
                        suf2 = "".join(f2s[0].suffixes[-2:]) if f2s[0].name.endswith(".gz") else f2s[0].suffix
                        out2 = merge_dir / f"{sid}_R2{suf2}"
                        with out2.open("wb") as wfh:
                            for p in f2s:
                                wfh.write(p.read_bytes())
                        r2_list.append(str(out2))
                    warnings.append(f"Merged {len(f1s)} lanes for sample {sid}")
                elif f1s:
                    r1_list.append(str(f1s[0]))
                    if f2s:
                        r2_list.append(str(f2s[0]))

                first_row = items[0]["row"]
                meta_rec = {"sample_id": sid}
                for mc in extra_meta_cols:
                    meta_rec[mc] = first_row.get(mc, "")
                if "condition" not in meta_rec and "group" in meta_rec:
                    meta_rec["condition"] = meta_rec["group"]
                cond_val = meta_rec.get("condition", "")
                if cond_val:
                    cond_counts[cond_val] = cond_counts.get(cond_val, 0) + 1
                meta_rows.append(meta_rec)

                if is_somatic:
                    pat = (first_row.get("patient") or "default").strip()
                    status = (first_row.get("status") or "").strip().lower()
                    bucket = somatic_patients.setdefault(pat, {"tumor": [], "normal": []})
                    if status in ("0", "normal", "ctrl", "control"):
                        bucket["normal"].append(sid)
                    elif status in ("1", "tumor", "tumour", "case"):
                        bucket["tumor"].append(sid)
                elif is_chip:
                    ctrl = (first_row.get("control") or "").strip()
                    if ctrl and ctrl != sid:
                        if ctrl not in grouped and not any(r.get("sample") == ctrl for r in rows):
                            warnings.append(f"Sample {sid!r} references control {ctrl!r} not present in samplesheet")
                        pair_map[sid] = ctrl

            if is_somatic:
                for pat, grp in somatic_patients.items():
                    if grp["tumor"] and not grp["normal"]:
                        warnings.append(f"Patient {pat!r} has tumor samples {grp['tumor']} without a matched normal (status=0)")
                    elif grp["normal"]:
                        norm_id = grp["normal"][0]
                        for t_id in grp["tumor"]:
                            pair_map[t_id] = norm_id

            for cond, cnt in cond_counts.items():
                if cnt < 2:
                    warnings.append(f"Condition {cond!r} has only {cnt} replicate (< 2 may fail dispersion estimation in DESeq2/edgeR)")

        meta_csv = out / "sample_metadata.csv"
        if meta_rows:
            fieldnames = list(dict.fromkeys(k for r in meta_rows for k in r.keys()))
            with meta_csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(meta_rows)
        else:
            meta_csv.write_text("sample_id,condition\n", encoding="utf-8")

        pair_json_path = out / "pair_map.json"
        pair_json_path.write_text(json.dumps(pair_map, indent=2) + "\n", encoding="utf-8")

        summary = {
            "schema": schema,
            "sample_count": len(meta_rows),
            "paired_end": bool(r2_list),
            "pair_count": len(pair_map),
            "warnings": warnings,
        }
        summary_json = json.dumps(summary, indent=2)
        (out / "validation_summary.json").write_text(summary_json + "\n", encoding="utf-8")

        return (
            ",".join(r1_list),
            ",".join(r2_list),
            str(meta_csv),
            str(pair_json_path) if pair_map else "",
            summary_json,
        )


NODE_CLASS_MAPPINGS = {"SampleSheet": SampleSheet}
NODE_DISPLAY_NAME_MAPPINGS = {"SampleSheet": "SampleSheet: Validate Sheet & Sample Pairs"}
