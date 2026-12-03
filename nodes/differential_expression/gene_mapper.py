"""Map Ensembl / transcript gene IDs to gene symbols using GTF or two/three-column annotation TSV.

Python packages: none
External binary: none
"""

from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path
import re

try:
    from ..common import (
        check_input_format,
        discover_files,
        resolve_output_dir,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            resolve_output_dir,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            resolve_output_dir,
        )

_TAB = (".csv", ".tsv", ".txt", ".csv.gz", ".tsv.gz")
_ANNOT = (".tsv", ".csv", ".txt", ".gtf", ".gtf.gz", ".gff", ".gff3", ".gff3.gz")
_ATTR_RE = re.compile(r'([A-Za-z0-9_]+)\s+"([^"]*)"|([A-Za-z0-9_]+)=([^;\s]+)')


def _strip_ver(gid: str, do_strip: bool) -> str:
    if do_strip and gid.startswith(("ENS", "NM_", "NR_", "XM_", "XR_")) and "." in gid:
        return gid.split(".", 1)[0]
    return gid


def _load_id_to_symbol(path: Path, strip_version: bool) -> dict[str, str]:
    mapping: dict[str, str] = {}
    opener = gzip.open if str(path).lower().endswith(".gz") else open
    is_gtf = ".gtf" in path.name.lower() or ".gff" in path.name.lower()

    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        if is_gtf:
            for line in fh:
                if not line or line.startswith("#"):
                    continue
                cols = line.rstrip("\r\n").split("\t")
                if len(cols) < 9:
                    continue
                attrs = {}
                for m in _ATTR_RE.finditer(cols[8]):
                    k = m.group(1) or m.group(3)
                    v = m.group(2) if m.group(1) else m.group(4)
                    if k:
                        attrs[k] = v.strip('"')
                gid = _strip_ver(attrs.get("gene_id") or "", strip_version)
                gname = (attrs.get("gene_name") or attrs.get("Name") or "").strip()
                if gid and gname and gid not in mapping:
                    mapping[gid] = gname
        else:
            head = fh.readline()
            fh.seek(0)
            delim = "," if (path.suffix.lower() == ".csv" or ("," in head and "\t" not in head)) else "\t"
            for idx, row in enumerate(csv.reader(fh, delimiter=delim)):
                if len(row) < 2:
                    continue
                k_raw, v_raw = row[0].strip(), row[1].strip()
                if idx == 0 and k_raw.lower() in ("gene_id", "ensembl_id", "id", "transcript_id"):
                    continue
                k = _strip_ver(k_raw, strip_version)
                if k and v_raw and k not in mapping:
                    mapping[k] = v_raw
    return mapping


def _safe_float(val: str) -> float | None:
    try:
        v = float(val)
        return v
    except (TypeError, ValueError):
        return None


class GeneIdMapper:
    """Map Ensembl/database gene IDs in DEG or expression CSV/TSV tables to gene symbols."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Differential Expression"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("mapped_csv", "mapping_summary_json")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "deg_or_matrix_csv": ("STRING", {"default": ""}),
                "annotation_tsv_or_gtf": ("STRING", {"default": ""}),
            },
            "optional": {
                "id_column": ("STRING", {"default": "gene_id"}),
                "strip_version": ("BOOLEAN", {"default": True}),
                "duplicate_policy": (["keep_highest_stat", "sum", "keep_first"], {"default": "keep_highest_stat"}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(
        self,
        deg_or_matrix_csv,
        annotation_tsv_or_gtf,
        id_column="gene_id",
        strip_version=True,
        duplicate_policy="keep_highest_stat",
        output_dir="",
    ):
        check_input_format(deg_or_matrix_csv, "deg_or_matrix_csv", _TAB)
        check_input_format(annotation_tsv_or_gtf, "annotation_tsv_or_gtf", _ANNOT)
        src = discover_files(deg_or_matrix_csv, "deg_or_matrix_csv", _TAB)[0]
        ann = discover_files(annotation_tsv_or_gtf, "annotation_tsv_or_gtf", _ANNOT)[0]
        id_map = _load_id_to_symbol(ann, bool(strip_version))

        opener = gzip.open if str(src).lower().endswith(".gz") else open
        with opener(src, "rt", encoding="utf-8", errors="replace") as fh:
            first = fh.readline()
            fh.seek(0)
            delim = "\t" if (".tsv" in src.name.lower() or ("\t" in first and "," not in first)) else ","
            reader = list(csv.reader(fh, delimiter=delim))

        if len(reader) < 2:
            raise ValueError(f"GeneIdMapper: table is empty or missing rows: {src}")

        header = [h.strip() for h in reader[0]]
        id_idx = header.index(id_column) if id_column in header else 0
        stat_idx = next((i for i, col in enumerate(header) if col.lower() in ("stat", "log2foldchange", "logfc")), None)
        padj_idx = next((i for i, col in enumerate(header) if col.lower() in ("padj", "fdr", "pvalue")), None)

        out_header = [header[id_idx]] + [c for i, c in enumerate(header) if i != id_idx]
        grouped: dict[str, list[list[str]]] = {}
        mapped_rows = 0
        unmapped_rows = 0

        for row in reader[1:]:
            if not row:
                continue
            raw_id = row[id_idx].strip()
            clean_id = _strip_ver(raw_id, bool(strip_version))
            sym = id_map.get(clean_id)
            if sym:
                mapped_rows += 1
                target_id = sym
            else:
                unmapped_rows += 1
                target_id = clean_id
            reordered = [target_id] + [row[i] if i < len(row) else "" for i in range(len(header)) if i != id_idx]
            grouped.setdefault(target_id, []).append(reordered)

        final_rows: list[list[str]] = []
        for sym, candidates in grouped.items():
            if len(candidates) == 1 or duplicate_policy == "keep_first":
                final_rows.append(candidates[0])
            elif duplicate_policy == "sum":
                merged = [sym]
                for c_idx in range(1, len(out_header)):
                    nums = [_safe_float(r[c_idx]) for r in candidates]
                    if all(n is not None for n in nums):
                        total = sum(float(n) for n in nums if n is not None)
                        merged.append(str(int(total)) if total.is_integer() else f"{total:.6g}")
                    else:
                        merged.append(candidates[0][c_idx])
                final_rows.append(merged)
            else:  # keep_highest_stat
                def _score(r: list[str]) -> tuple[float, float]:
                    orig_idx_stat = out_header.index(header[stat_idx]) if stat_idx is not None and header[stat_idx] in out_header else None
                    orig_idx_padj = out_header.index(header[padj_idx]) if padj_idx is not None and header[padj_idx] in out_header else None
                    sval = abs(_safe_float(r[orig_idx_stat]) or 0.0) if orig_idx_stat is not None else 0.0
                    pval = _safe_float(r[orig_idx_padj]) if orig_idx_padj is not None else None
                    p_bonus = -(pval if pval is not None else 1.0)
                    return (p_bonus, sval)
                final_rows.append(max(candidates, key=_score))

        out = resolve_output_dir(output_dir, "GeneIdMapper")
        dest_csv = out / f"{src.stem.replace('.csv', '').replace('.tsv', '')}.mapped.csv"
        with dest_csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(out_header)
            writer.writerows(final_rows)

        summary = {
            "source_table": str(src),
            "annotation_source": str(ann),
            "input_rows": len(reader) - 1,
            "output_rows": len(final_rows),
            "mapped_ids": mapped_rows,
            "unmapped_ids": unmapped_rows,
            "duplicate_policy": duplicate_policy,
        }
        summary_json = out / "mapping_summary.json"
        summary_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return str(dest_csv), str(summary_json)


NODE_CLASS_MAPPINGS = {"GeneIdMapper": GeneIdMapper}
NODE_DISPLAY_NAME_MAPPINGS = {"GeneIdMapper": "Gene ID Mapper (Ensembl -> Symbol)"}
