# E1 path B: DESeq2 on RSEM expected_count, written independently of the ComfyBIOWMS node.
# Usage: Rscript deseq2_reference.R <rsem_dir> <sample_metadata.csv> <out_dir>
suppressPackageStartupMessages(library(DESeq2))
args <- commandArgs(trailingOnly = TRUE)
rsem_dir <- args[1]; meta_file <- args[2]; out_dir <- args[3]

meta <- read.csv(meta_file, stringsAsFactors = FALSE)
samples <- meta$sample_id
counts <- sapply(samples, function(s) {
  g <- read.delim(file.path(rsem_dir, paste0(s, "_rsem.genes.results")), check.names = FALSE)
  setNames(g$expected_count, g$gene_id)
})
coldata <- data.frame(condition = factor(meta$condition), row.names = samples)
coldata$condition <- relevel(coldata$condition, ref = "WT")

dds <- DESeqDataSetFromMatrix(round(counts), coldata, design = ~ condition)
dds <- DESeq(dds, fitType = "parametric")
res <- results(dds, contrast = c("condition", "RAP1_IAA_30M", "WT"), alpha = 0.01)

out <- data.frame(gene_id = rownames(res), as.data.frame(res), check.names = FALSE)
write.csv(out, file.path(out_dir, "deseq2_results.csv"), row.names = FALSE)
sf <- sizeFactors(dds)
write.csv(data.frame(sample = names(sf), size_factor = sf), file.path(out_dir, "size_factors.csv"),
          row.names = FALSE)
cat("DESeq2_version:", as.character(packageVersion("DESeq2")), "\n")
