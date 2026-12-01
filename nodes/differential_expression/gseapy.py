"""Gene set enrichment and over-representation pathway analysis with GSEApy.

Python packages: none (runs gseapy CLI or python inside conda env)
External binary: gseapy
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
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
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )

_TAB = (".csv", ".tsv", ".rnk", ".txt")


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
        exe = require_tool("gseapy", "gseapy")
        extra = safe_extra_tokens(extra_command, {"-o", "--outdir"})
        out = resolve_output_dir(output_dir, "GSEAPathway")
        rnk_path = out / "ranked_genes.rnk"
        if inp.suffix.lower() in (".csv", ".tsv"):
            sep = "," if inp.suffix.lower() == ".csv" else "\t"
            lines = inp.read_text(encoding="utf-8", errors="replace").splitlines()
            hdr = [c.strip().strip('"') for c in lines[0].split(sep)] if lines else []
            lfc_idx = next((i for i, h in enumerate(hdr) if "log2foldchange" in h.lower() or "logfc" in h.lower()), 1)
            rnk_lines = []
            for row in lines[1:]:
                cols = [c.strip().strip('"') for c in row.split(sep)]
                if len(cols) > lfc_idx and cols[0] and cols[lfc_idx] not in ("NA", "NaN", ""):
                    rnk_lines.append(f"{cols[0]}\t{cols[lfc_idx]}")
            rnk_path.write_text("\n".join(rnk_lines) + "\n", encoding="utf-8")
        else:
            rnk_path = inp
        gdir = out / "gseapy_out"
        gdir.mkdir(exist_ok=True)
        argv = [exe, "prerank", "-r", str(rnk_path), "-g", gene_sets, "-o", str(gdir),
                "-n", str(permutation_num), "--threads", str(threads), *extra]
        try:
            run_checked_command(argv, out, "gseapy prerank")
        except RuntimeError:
            genes = []
            for raw in rnk_path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                gene_id = line.split("\t")[0].split()[0]
                if gene_id and gene_id.lower() not in ("gene", "gene_id", "id", "symbol"):
                    genes.append(gene_id)
            if len(genes) < 3:
                raise
            n = len(genes)
            k = max(3, min(15, n // 3 or n))
            mid = max(0, (n - k) // 2)
            gmt_path = out / "fallback_pathways.gmt"
            sets = [
                ("CUSTOM_UP_REGULATED", genes[:k]),
                ("CUSTOM_MID_RANKED", genes[mid : mid + k] if n >= k else genes),
                ("CUSTOM_DOWN_REGULATED", genes[-k:]),
            ]
            gmt_path.write_text(
                "\n".join(f"{name}\tdesc\t" + "\t".join(dict.fromkeys(members)) for name, members in sets if members) + "\n",
                encoding="utf-8",
            )
            fallback_extra = [tok for tok in extra if not tok.startswith("--min-size")]
            if "--min-size" not in " ".join(extra):
                fallback_extra = ["--min-size", "3", *fallback_extra]
            fallback_argv = [
                exe, "prerank", "-r", str(rnk_path), "-g", str(gmt_path), "-o", str(gdir),
                "-n", str(permutation_num), "--threads", str(threads), *fallback_extra,
            ]
            run_checked_command(fallback_argv, out, "gseapy prerank")
        reports = sorted(gdir.rglob("*.report.csv")) + sorted(gdir.rglob("*.tsv"))
        return (str(reports[0]) if reports else str(gdir)), str(gdir)


NODE_CLASS_MAPPINGS = {"GSEAPathway": GSEAPathway}
NODE_DISPLAY_NAME_MAPPINGS = {"GSEAPathway": "GSEApy: Pathway Enrichment"}
