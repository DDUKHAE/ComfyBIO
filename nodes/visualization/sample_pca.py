"""Standby sample-level PCA and distance matrix QC from expression matrices using R.

Python packages: none
External binary: Rscript (bioconductor-deseq2)
"""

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
counts_path <- args[1]
out_pca <- args[2]
out_dist <- args[3]
out_png <- args[4]
meta_path <- if (length(args) >= 5) args[5] else ""
cond_col <- if (length(args) >= 6 && nzchar(args[6])) args[6] else "condition"
raw_extra <- if (length(args) >= 7) args[7] else ""

sep_c <- if (grepl("\\.csv$", counts_path, ignore.case = TRUE)) "," else "\t"
raw <- read.delim(counts_path, sep = sep_c, row.names = 1, check.names = FALSE, stringsAsFactors = FALSE)
num_cols <- vapply(raw, is.numeric, logical(1))
if (any(!num_cols)) raw <- raw[, num_cols, drop = FALSE]
mat <- log2(as.matrix(raw) + 1)
keep <- apply(mat, 1, stats::var) > 0
keep[is.na(keep)] <- FALSE
if (!any(keep)) keep <- rep(TRUE, nrow(mat))
tmat <- t(mat[keep, , drop = FALSE])
extra <- comfybio_parse_extra(raw_extra)
pca_opts <- comfybio_validate_args(extra, stats::prcomp.default, c("x"))
if (is.null(pca_opts$center)) pca_opts$center <- TRUE
if (is.null(pca_opts$scale.)) pca_opts$scale. <- FALSE
pca <- do.call(stats::prcomp, c(list(x = tmat), pca_opts))
sdev_sq <- pca$sdev^2
tot_var <- sum(sdev_sq)
pct <- if (tot_var > 0) round(100 * sdev_sq / tot_var, 2) else rep(0, length(sdev_sq))

pc1 <- as.numeric(pca$x[, 1])
pc2 <- if (ncol(pca$x) >= 2) as.numeric(pca$x[, 2]) else rep(0, nrow(pca$x))
samples <- rownames(pca$x)

groups <- rep("", length(samples))
if (nzchar(meta_path) && file.exists(meta_path)) {
  msep <- if (grepl("\\.csv$", meta_path, ignore.case = TRUE)) "," else "\t"
  meta <- tryCatch(read.delim(meta_path, sep = msep, row.names = 1, check.names = FALSE, stringsAsFactors = FALSE), error = function(e) NULL)
  if (!is.null(meta) && cond_col %in% colnames(meta)) {
    idx <- match(samples, rownames(meta))
    valid <- !is.na(idx)
    groups[valid] <- as.character(meta[[cond_col]][idx[valid]])
  }
}

coords <- data.frame(
  sample = samples,
  PC1 = round(pc1, 6),
  PC2 = round(pc2, 6),
  group = groups,
  pc1_pct = rep(pct[1], length(samples)),
  pc2_pct = rep(if (length(pct) >= 2) pct[2] else 0, length(samples)),
  stringsAsFactors = FALSE
)
write.table(coords, file = out_pca, sep = "\t", quote = FALSE, row.names = FALSE)

dmat <- as.matrix(stats::dist(tmat))
dist_df <- data.frame(sample = rownames(dmat), round(dmat, 4), check.names = FALSE)
write.table(dist_df, file = out_dist, sep = "\t", quote = FALSE, row.names = FALSE)

png(out_png, width = 800, height = 600, res = 120)
xlab_str <- if (pct[1] > 0) paste0("PC1 (", pct[1], "%)") else "PC1"
ylab_str <- if (length(pct) >= 2 && pct[2] > 0) paste0("PC2 (", pct[2], "%)") else "PC2"
plot(pc1, pc2, pch = 19, xlab = xlab_str, ylab = ylab_str, main = "Sample PCA")
text(pc1, pc2, labels = samples, pos = 3, cex = 0.8)
dev.off()
"""


class SamplePCA:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Visualization"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("pca_tsv", "distance_tsv", "pca_png")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"count_matrix": ("STRING", {"default": ""})},
            "optional": {
                "sample_metadata": ("STRING", {"default": ""}),
                "condition_col": ("STRING", {"default": "condition"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, count_matrix, sample_metadata="", condition_col="condition", output_dir="", extra_command=""):
        check_input_format(count_matrix, "count_matrix", _MAT)
        counts = discover_files(count_matrix, "count_matrix", _MAT)[0]
        meta_file = ""
        if str(sample_metadata).strip():
            check_input_format(sample_metadata, "sample_metadata", _MAT)
            meta_file = str(discover_files(sample_metadata, "sample_metadata", _MAT)[0])
        exe = require_tool("Rscript", "bioconductor-deseq2")
        out = resolve_output_dir(output_dir, "SamplePCA")
        script = out / "run_pca_qc.R"
        script.write_text(_R_SCRIPT, encoding="utf-8")
        pca_tsv = out / "sample_pca.tsv"
        dist_tsv = out / "sample_distance.tsv"
        pca_png = out / "sample_pca.png"
        run_checked_command(
            [exe, str(script), str(counts), str(pca_tsv), str(dist_tsv), str(pca_png), meta_file, str(condition_col or "condition"), str(extra_command or "")],
            out,
            "Rscript PCA",
            expected=[pca_tsv, dist_tsv, pca_png],
        )
        return str(pca_tsv), str(dist_tsv), str(pca_png)


NODE_CLASS_MAPPINGS = {"SamplePCA": SamplePCA}
NODE_DISPLAY_NAME_MAPPINGS = {"SamplePCA": "Sample PCA & Distance QC"}
