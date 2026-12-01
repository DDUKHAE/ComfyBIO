"""Sample-level PCA and distance matrix QC from expression matrices using R.

Python packages: none
External binary: Rscript (bioconductor-deseq2)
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
counts_path <- args[1]; out_pca <- args[2]; out_png <- args[3]
sep_c <- if (grepl("\\.csv$", counts_path, ignore.case = TRUE)) "," else "\t"
raw <- read.delim(counts_path, sep = sep_c, row.names = 1, check.names = FALSE)
num_cols <- vapply(raw, is.numeric, logical(1))
if (any(!num_cols)) raw <- raw[, num_cols, drop = FALSE]
mat <- log2(as.matrix(raw) + 1)
keep <- apply(mat, 1, stats::var) > 0
keep[is.na(keep)] <- FALSE
if (!any(keep)) keep <- rep(TRUE, nrow(mat))
mat <- t(mat[keep, , drop = FALSE])
pca <- stats::prcomp(mat, center = TRUE, scale. = FALSE)
coords <- as.data.frame(pca$x[, seq_len(min(2, ncol(pca$x))), drop = FALSE])
coords$sample <- rownames(coords)
write.table(coords, file = out_pca, sep = "\t", quote = FALSE, row.names = FALSE)
png(out_png, width = 800, height = 600, res = 120)
plot(coords[[1]], if (ncol(coords) >= 3) coords[[2]] else rep(0, nrow(coords)),
     pch = 19, xlab = "PC1", ylab = "PC2", main = "Sample PCA")
text(coords[[1]], if (ncol(coords) >= 3) coords[[2]] else rep(0, nrow(coords)),
     labels = coords$sample, pos = 3, cex = 0.8)
dev.off()
"""


class DESeq2SampleQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Differential Expression"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("pca_tsv", "pca_png")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"count_matrix": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, count_matrix, output_dir="", extra_command=""):
        check_input_format(count_matrix, "count_matrix", _MAT)
        counts = discover_files(count_matrix, "count_matrix", _MAT)[0]
        exe = require_tool("Rscript", "bioconductor-deseq2")
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "DESeq2SampleQC")
        script = out / "run_pca_qc.R"
        script.write_text(_R_SCRIPT, encoding="utf-8")
        pca_tsv = out / "sample_pca.tsv"
        pca_png = out / "sample_pca.png"
        run_checked_command([exe, str(script), str(counts), str(pca_tsv), str(pca_png)], out, "Rscript PCA", expected=[pca_tsv, pca_png])
        return str(pca_tsv), str(pca_png)


NODE_CLASS_MAPPINGS = {"DESeq2SampleQC": DESeq2SampleQC}
NODE_DISPLAY_NAME_MAPPINGS = {"DESeq2SampleQC": "DESeq2 Sample QC: PCA & Clustering"}
