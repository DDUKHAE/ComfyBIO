"""Differential exon usage analysis with Bioconductor DEXSeq.

Python packages: none
External binary: Rscript (bioconductor-dexseq)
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

_TSV = (".tsv", ".csv", ".txt")

_R_SCRIPT = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
counts_path <- args[1]; meta_path <- args[2]; out_csv <- args[3]
raw_extra <- if (length(args) >= 4) args[4] else ""
suppressPackageStartupMessages(library(DEXSeq))
raw <- read.delim(counts_path, row.names = 1, check.names = FALSE)
meta <- read.csv(meta_path, stringsAsFactors = FALSE)
rownames(meta) <- meta[[1]]
common <- intersect(colnames(raw), rownames(meta))
ids <- rownames(raw)
gene_id <- sub(":.*", "", ids)
exon_id <- ifelse(grepl(":", ids), sub("^[^:]+:", "", ids), ids)
extra <- comfybio_parse_extra(raw_extra)
if (length(extra) && all(names(extra) %in% c("disp", "test", "results"))) {
  d_opts <- comfybio_validate_args(extra$disp, estimateDispersions, c("object"))
  t_opts <- comfybio_validate_args(extra$test, testForDEU, c("object"))
  r_opts <- comfybio_validate_args(extra$results, DEXSeqResults, c("object"))
} else {
  d_opts <- list(); r_opts <- list()
  t_opts <- comfybio_validate_args(extra, testForDEU, c("object"))
}
dxd <- DEXSeqDataSet(countData = round(as.matrix(raw[, common, drop = FALSE])),
                     sampleData = meta[common, , drop = FALSE],
                     design = ~ sample + exon + condition:exon,
                     featureID = exon_id, groupID = gene_id)
dxd <- estimateSizeFactors(dxd)
dxd <- do.call(estimateDispersions, c(list(object = dxd), d_opts))
dxd <- do.call(testForDEU, c(list(object = dxd), t_opts))
res <- as.data.frame(do.call(DEXSeqResults, c(list(object = dxd), r_opts)))
write.csv(res, file = out_csv, row.names = TRUE)
"""


class DEXSeqExonUsage:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Differential Expression"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("dexseq_results_csv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "exon_count_matrix": ("STRING", {"default": ""}),
                "sample_metadata_csv": ("STRING", {"default": ""}),
            },
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, exon_count_matrix, sample_metadata_csv, output_dir="", extra_command=""):
        check_input_format(exon_count_matrix, "exon_count_matrix", _TSV)
        check_input_format(sample_metadata_csv, "sample_metadata_csv", (".csv", ".tsv"))
        counts = discover_files(exon_count_matrix, "exon_count_matrix", _TSV)[0]
        meta = discover_files(sample_metadata_csv, "sample_metadata_csv", (".csv", ".tsv"))[0]
        exe = require_tool("Rscript", "bioconductor-dexseq")
        out = resolve_output_dir(output_dir, "DEXSeqExonUsage")
        script = out / "run_dexseq.R"
        script.write_text(_R_SCRIPT, encoding="utf-8")
        out_csv = out / "dexseq_results.csv"
        argv = [exe, str(script), str(counts), str(meta), str(out_csv), str(extra_command or "")]
        run_checked_command(argv, out, "DEXSeq", expected=[out_csv])
        return (str(out_csv),)


NODE_CLASS_MAPPINGS = {"DEXSeqExonUsage": DEXSeqExonUsage}
NODE_DISPLAY_NAME_MAPPINGS = {"DEXSeqExonUsage": "DEXSeq: Differential Exon Usage"}
