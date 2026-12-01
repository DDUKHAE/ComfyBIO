"""Differential gene expression analysis using Bioconductor edgeR.

Python packages: none
External binary: Rscript (bioconductor-edger)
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

_MAT = (".tsv", ".csv", ".txt")

_R_SCRIPT = r"""
args <- commandArgs(TRUE)
counts_path <- args[1]; meta_path <- args[2]; col <- args[3]
ref_lvl <- args[4]; tgt_lvl <- args[5]; out_csv <- args[6]
suppressPackageStartupMessages(library(edgeR))
sep_c <- if (grepl("\\.csv$", counts_path, ignore.case = TRUE)) "," else "\t"
raw <- read.delim(counts_path, sep = sep_c, row.names = 1, check.names = FALSE)
meta <- read.csv(meta_path, stringsAsFactors = FALSE)
sid_col <- colnames(meta)[1]
rownames(meta) <- as.character(meta[[sid_col]])
common <- intersect(colnames(raw), rownames(meta))
if (length(common) < 2) stop("Too few matching sample IDs between counts and metadata")
raw <- round(as.matrix(raw[, common, drop = FALSE]))
meta <- meta[common, , drop = FALSE]
grp <- factor(meta[[col]])
if (ref_lvl %in% levels(grp)) grp <- relevel(grp, ref = ref_lvl)
y <- DGEList(counts = raw, group = grp)
keep <- filterByExpr(y)
y <- y[keep, , keep.lib.sizes = FALSE]
y <- calcNormFactors(y)
design <- model.matrix(~ grp)
y <- estimateDisp(y, design)
fit <- glmQLFit(y, design)
qlf <- glmQLFTest(fit, coef = ncol(design))
tab <- topTags(qlf, n = Inf)$table
tab$gene <- rownames(tab)
write.csv(tab[, c("gene", "logFC", "logCPM", "F", "PValue", "FDR")], file = out_csv, row.names = FALSE)
"""


class EdgeRDifferential:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Differential Expression"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("deg_results_csv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "count_matrix": ("STRING", {"default": ""}),
                "sample_metadata_csv": ("STRING", {"default": ""}),
            },
            "optional": {
                "condition_col": ("STRING", {"default": "condition"}),
                "contrast_reference": ("STRING", {"default": "control"}),
                "contrast_target": ("STRING", {"default": "treated"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        count_matrix,
        sample_metadata_csv,
        condition_col="condition",
        contrast_reference="control",
        contrast_target="treated",
        output_dir="",
        extra_command="",
    ):
        check_input_format(count_matrix, "count_matrix", _MAT)
        check_input_format(sample_metadata_csv, "sample_metadata_csv", (".csv", ".tsv"))
        counts = discover_files(count_matrix, "count_matrix", _MAT)[0]
        meta = discover_files(sample_metadata_csv, "sample_metadata_csv", (".csv", ".tsv"))[0]
        exe = require_tool("Rscript", "bioconductor-edger")
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "EdgeRDifferential")
        script = out / "run_edger.R"
        script.write_text(_R_SCRIPT, encoding="utf-8")
        out_csv = out / "edger_results.csv"
        argv = [exe, str(script), str(counts), str(meta), condition_col, contrast_reference, contrast_target, str(out_csv)]
        run_checked_command(argv, out, "edgeR", expected=[out_csv])
        return (str(out_csv),)


NODE_CLASS_MAPPINGS = {"EdgeRDifferential": EdgeRDifferential}
NODE_DISPLAY_NAME_MAPPINGS = {"EdgeRDifferential": "edgeR: Differential Expression"}
