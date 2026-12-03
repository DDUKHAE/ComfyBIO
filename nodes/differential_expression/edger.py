"""Differential gene expression analysis using Bioconductor edgeR.

Python packages: none
External binary: Rscript (bioconductor-edger)
"""

from pathlib import Path

try:
    from ..common import (
        R_EXTRA_ARGS_HELPER,
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        run_checked_command,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            R_EXTRA_ARGS_HELPER,
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            R_EXTRA_ARGS_HELPER,
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
        )

_MAT = (".tsv", ".csv", ".txt")

_R_SCRIPT = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
counts_path <- args[1]; meta_path <- args[2]; col <- args[3]
ref_lvl <- args[4]; tgt_lvl <- args[5]; out_csv <- args[6]
raw_extra <- if (length(args) >= 7) args[7] else ""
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
extra <- comfybio_parse_extra(raw_extra)
if (length(extra) && all(names(extra) %in% c("filter", "norm", "disp", "fit", "test"))) {
  f_opts <- comfybio_validate_args(extra$filter, filterByExpr, c("y", "group"))
  n_opts <- comfybio_validate_args(extra$norm, calcNormFactors, c("object"))
  d_opts <- comfybio_validate_args(extra$disp, estimateDisp, c("y", "design"))
  q_opts <- comfybio_validate_args(extra$fit, glmQLFit, c("y", "design"))
  t_opts <- comfybio_validate_args(extra$test, glmQLFTest, c("glmfit", "coef"))
} else {
  f_opts <- list(); n_opts <- list(); d_opts <- list(); t_opts <- list()
  q_opts <- comfybio_validate_args(extra, glmQLFit, c("y", "design"))
}
y <- DGEList(counts = raw, group = grp)
keep <- do.call(filterByExpr, c(list(y = y), f_opts))
y <- y[keep, , keep.lib.sizes = FALSE]
y <- do.call(calcNormFactors, c(list(object = y), n_opts))
design <- model.matrix(~ grp)
y <- do.call(estimateDisp, c(list(y = y, design = design), d_opts))
fit <- do.call(glmQLFit, c(list(y = y, design = design), q_opts))
qlf <- do.call(glmQLFTest, c(list(glmfit = fit, coef = ncol(design)), t_opts))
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
        out = resolve_output_dir(output_dir, "EdgeRDifferential")
        script = out / "run_edger.R"
        script.write_text(_R_SCRIPT, encoding="utf-8")
        out_csv = out / "edger_results.csv"
        argv = [exe, str(script), str(counts), str(meta), condition_col, contrast_reference, contrast_target, str(out_csv), str(extra_command or "")]
        run_checked_command(argv, out, "edgeR", expected=[out_csv])
        return (str(out_csv),)


NODE_CLASS_MAPPINGS = {"EdgeRDifferential": EdgeRDifferential}
NODE_DISPLAY_NAME_MAPPINGS = {"EdgeRDifferential": "edgeR: Differential Expression"}
