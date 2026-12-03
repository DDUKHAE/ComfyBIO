"""Gene set enrichment and over-representation pathway analysis with GSEApy.

Python packages: none (runs gseapy CLI or python inside conda env)
External binary: gseapy
"""

import csv
import math
import re
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        resolve_repo_relative_path,
        run_checked_command,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_repo_relative_path,
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_repo_relative_path,
            run_checked_command,
            safe_extra_tokens,
        )

_TAB = (".csv", ".tsv", ".rnk", ".txt")
_ENSEMBL_ID_RE = re.compile(r"^ENS[A-Z]*G\d+(?:\.\d+)?$", re.IGNORECASE)


def _extract_gene_ids_from_rnk(rnk_path: Path) -> list[str]:
    genes: list[str] = []
    for raw in rnk_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tok = line.split("\t")[0].split()[0].strip()
        if tok and tok.lower() not in ("gene", "gene_id", "id", "symbol"):
            genes.append(tok)
    return genes


class GSEAPathway:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Differential Expression"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("enrichment_tsv", "report_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"deg_or_ranked_file": ("STRING", {"default": ""})},
            "optional": {
                "gene_sets": ("STRING", {"default": "KEGG_2021_Human"}),
                "permutation_num": ("INT", {"default": 100, "min": 10, "max": 10000}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 32}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, deg_or_ranked_file, gene_sets="KEGG_2021_Human", permutation_num=100, threads=4, output_dir="", extra_command=""):
        check_input_format(deg_or_ranked_file, "deg_or_ranked_file", _TAB)
        inp = discover_files(deg_or_ranked_file, "deg_or_ranked_file", _TAB)[0]
        resolved_gs_str = resolve_repo_relative_path(str(gene_sets or "").strip())
        local_gmt = Path(resolved_gs_str).expanduser() if resolved_gs_str else None
        is_local_gmt = bool(local_gmt is not None and local_gmt.is_file())
        if not is_local_gmt and str(gene_sets or "").lower().endswith((".gmt", ".gmt.gz")) and resolved_gs_str:
            raise FileNotFoundError(f"gene_sets: local GMT file not found: {resolved_gs_str}")

        rnk_lines: list[str] = []
        if inp.suffix.lower() in (".csv", ".tsv"):
            delim = "," if inp.suffix.lower() == ".csv" else "\t"
            with inp.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.reader(fh, delimiter=delim)
                hdr = [c.strip() for c in next(reader, [])]
                lfc_idx = next((i for i, h in enumerate(hdr) if "log2foldchange" in h.lower() or "logfc" in h.lower()), 1)
                for cols in reader:
                    if len(cols) > lfc_idx:
                        gid = cols[0].strip()
                        val_s = cols[lfc_idx].strip()
                        if not gid or not val_s or val_s.lower() in ("na", "nan", "inf", "-inf", "none"):
                            continue
                        try:
                            val = float(val_s)
                        except ValueError:
                            continue
                        if math.isfinite(val):
                            rnk_lines.append(f"{gid}\t{val_s}")
            gene_ids = [ln.split("\t", 1)[0] for ln in rnk_lines]
        else:
            gene_ids = _extract_gene_ids_from_rnk(inp)

        if not is_local_gmt and gene_ids:
            n_ens = sum(1 for g in gene_ids if _ENSEMBL_ID_RE.match(g))
            if (n_ens / len(gene_ids)) > 0.5:
                raise ValueError(
                    f"Input appears to use Ensembl IDs while gene_sets={gene_sets!r} expects HGNC symbols; "
                    "insert GeneIdMapper or supply a local .gmt file."
                )

        exe = require_tool("gseapy", "gseapy")
        extra = safe_extra_tokens(extra_command, {"-o", "--outdir"})
        out = resolve_output_dir(output_dir, "GSEAPathway")
        if inp.suffix.lower() in (".csv", ".tsv"):
            rnk_path = out / "ranked_genes.rnk"
            rnk_path.write_text("\n".join(rnk_lines) + "\n", encoding="utf-8")
        else:
            rnk_path = inp

        gdir = out / "gseapy_out"
        gdir.mkdir(exist_ok=True)
        gs_arg = str(local_gmt.resolve()) if is_local_gmt and local_gmt is not None else str(gene_sets)
        argv = [exe, "prerank", "-r", str(rnk_path), "-g", gs_arg, "-o", str(gdir),
                "-n", str(permutation_num), "--threads", str(threads), *extra]
        run_checked_command(argv, out, "gseapy prerank")
        reports = sorted(gdir.rglob("*.report.csv")) + sorted(gdir.rglob("*.tsv"))
        if not reports:
            raise RuntimeError(
                f"gseapy prerank completed without generating a report (.report.csv/.tsv) under {gdir}; "
                "check gene_sets identifier matching or minimum gene set size."
            )
        return str(reports[0]), str(gdir)


NODE_CLASS_MAPPINGS = {"GSEAPathway": GSEAPathway}
NODE_DISPLAY_NAME_MAPPINGS = {"GSEAPathway": "GSEApy: Pathway Enrichment"}
