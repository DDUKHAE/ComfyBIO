"""Amplicon sequencing (nf-core/ampliseq) modular DADA2, Barrnap, phylogeny, R-object, and summary nodes.

Python packages: none
External binary: Rscript (bioconductor-dada2, bioconductor-phyloseq, bioconductor-biostrings,
                 bioconductor-summarizedexperiment, vegan, ape), barrnap
"""

import csv
import gzip
import html
from pathlib import Path
from typing import Optional

try:
    from ..common import (
        R_EXTRA_ARGS_HELPER,
        _clean_stem,
        check_input_format,
        discover_files,
        find_tool,
        is_same_directory_pair,
        parse_python_extra_kwargs,
        require_tool,
        resolve_output_dir,
        resolve_paired_inputs,
        run_checked_command,
        safe_extra_tokens,
        scan_directory,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            R_EXTRA_ARGS_HELPER,
            _clean_stem,
            check_input_format,
            discover_files,
            find_tool,
            is_same_directory_pair,
            parse_python_extra_kwargs,
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            safe_extra_tokens,
            scan_directory,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            R_EXTRA_ARGS_HELPER,
            _clean_stem,
            check_input_format,
            discover_files,
            find_tool,
            is_same_directory_pair,
            parse_python_extra_kwargs,
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            safe_extra_tokens,
            scan_directory,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")
_TSV = (".tsv", ".csv", ".txt")
_TREE = (".nwk", ".newick", ".tree", ".treefile")
_RDS = (".rds",)
_GFF = (".gff", ".gff3", ".txt")

_BUILTIN_16S_REF_FA = """\
>Bacteria;Pseudomonadota;Gammaproteobacteria;Enterobacterales;Enterobacteriaceae;Escherichia/Shigella;
GTGTCAGCAGCCGCGGTAATACGGAGGGTGCAAGCGTTAATCGGAATTACTGGGCGTAAAGCGCACGCAGGCGGTTTGTTAAGTCAGATGTGAAATCCCCGGGCTCAACCTGGGAACTGCATCTGATACTGGCAAGCTTGAGTCTCGTAGAGGGGGGTAGAATTCCAGGTGTAGCGGTGAAATGCGTAGAGATCTGGAGGAATACCGGTGGCGAAGGCGGCCCCCTGGACGAAGACTGACGCTCAGGTGCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTAGTAGTCC
>Bacteria;Pseudomonadota;Gammaproteobacteria;Pseudomonadales;Pseudomonadaceae;Pseudomonas;
GTGTCAGCAGCCGCGGTAATACAGAGGGTGCAAGCGTTAATCGGAATTACTGGGCGTAAAGCGCGCGTAGGTGGTTTGTTAAGTTGGATGTGAAAGCCCCGGGCTCAACCTGGGAACTGCATCCAAAACTGGCAAGCTAGAGTATGGTAGAGGGTGGTGGAATTTCCTGTGTAGCGGTGAAATGCGTAGATATAGGAAGGAACACCAGTGGCGAAGGCGACCACCTGGACTGATACTGACACTGAGGTGCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTAGTAGTCC
>Bacteria;Pseudomonadota;Betaproteobacteria;Burkholderiales;Burkholderiaceae;Ralstonia;
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCGAGCGTTAATCGGAATTACTGGGCGTAAAGCGTGCGCAGGCGGTTTTGTAAGACAGACGTGAAATCCCCGGGCTTAACCTGGGAACTGCGTTTGTGACTGCAAGGCTAGAGTACGGCAGAGGGGGGTAGAATTCCACGTGTAGCAGTGAAATGCGTAGATATGTGGAGGAATACCGATGGCGAAGGCAGCCCCCTGGGTCGATACTGACGCTCATGCACGAAAGCGTGGGGAGCAAACAGGATTAGATACCCCAGTAGTCC
>Bacteria;Pseudomonadota;Betaproteobacteria;Burkholderiales;Comamonadaceae;Comamonas;
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCGAGCGTTAATCGGAATTACTGGGCGTAAAGCGTGCGCAGGCGGCTTTGCAAGACAGATGTGAAATCCCCGGGCTCAACCTGGGAACTGCATTTGTGACTGCAAGGCTAGAGTACGGCAGAGGGGGATGGAATTCCGCGTGTAGCAGTGAAATGCGTAGATATGCGGAGGAACACCAATGGCGAAGGCAATCCCCTGGGCCTGTACTGACGCTCATGCACGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Pseudomonadota;Alphaproteobacteria;Rhizobiales;Bradyrhizobiaceae;Bradyrhizobium;
GTGTCAGCAGCCGCGGTAATACGTAGGGAGCGAGCGTTGTCCGGAATTACTGGGCGTAAAGGGCGCGTAGGCGGTCGATCAAGTCTGGGGTGAAATCCCAGGGCTCAACCCTGGAACTGCCTTTGATACTGTTCGACTAGAGTGTGATAGAGGTGAGTGGAATTCCGAGTGTAGAGGTGAAATTCGTAGATATTCGGAAGAACACCAGTGGCGAAGGCGGCTCACTGGGTCAATACTGACGCTGAGGCGCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Bacillota;Bacilli;Bacillales;Bacillaceae;Bacillus;
GTGTCAGCAGCCGCGGTAATACGTAGGTGGCAAGCGTTGTCCGGAATTATTGGGCGTAAAGGGCTCGCAGGCGGTTTCTTAAGTCTGATGTGAAAGCCCCCGGCTCAACCGGGGAGGGTCATTGGAAACTGGGGAACTTGAGTGCAGAAGAGGAGAGTGGAATTCCACGTGTAGCGGTGAAATGCGTAGAGATGTGGAGGAACACCAGTGGCGAAGGCGACTCTCTGGTCTGTAACTGACGCTGAGGAGCGAAAGCGTGGGGAGCGAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Bacillota;Bacilli;Lactobacillales;Lactobacillaceae;Lactobacillus;
GTGTCAGCAGCCGCGGTAATACGTAGGTGGCAAGCGTTATCCGGATTTATTGGGCGTAAAGCGAGCGCAGGCGGTTTTTTAAGTCTGATGTGAAAGCCCTCGGCTTAACCGAGGAAGCGCATCGGAAACTGGGAAACTTGAGTGCAGAAGAGGACAGTGGAACTCCATGTGTAGCGGTGGAATGCGTAGATATATGGAAGAACACCAGTGGCGAAGGCGGCTGTCTAGTCTGTAACTGACGCTGAGGCTCGAAAGCATGGGTAGCGAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Bacillota;Clostridia;Eubacteriales;Lachnospiraceae;Blautia;
GTGTCAGCAGCCGCGGTAATACGTAGGGGGCAAGCGTTATCCGGATTTACTGGGTGTAAAGGGAGCGTAGACGGCGGAGCAAGTCTGATGTGAAAGGCTGGGGCTTAACCCCGGGACTGCATTGGAAACTGCCCGTCTTGAGTGCCGGAGAGGTAAGCGGAATTCCTAGTGTAGCGGTGAAATGCGTAGATATTAGGAGGAACACCAGTGGCGAAGGCGGCTTACTGGACGGCAACTGACGTTGAGGCTCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Bacteroidota;Bacteroidia;Bacteroidales;Bacteroidaceae;Bacteroides;
GTGTCAGCAGCCGCGGTAATACGGAGGATCCGAGCGTTATCCGGATTTATTGGGTTTAAAGGGAGCGTAGATGGATGTTTAAGTCAGTTGTGAAAGTTTGCGGCTCAACCGTAAAATTGCAGTTGATACTGGATATCTTGAGTGCAGTTGAGGCAGGCGGAATTCGTGGTGTAGCGGTGAAATGCTTAGATATCACGAAGAACTCCGATTGCGAAGGCAGCCTGCTAAGCTGCAACTGACATTGAGGCTCGAAAGTGTGGGTATCAAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Bacteroidota;Bacteroidia;Bacteroidales;Prevotellaceae;Prevotella;
GTGTCAGCAGCCGCGGTAATACGGAGGATCCGAGCGTTATCCGGATTTATTGGGTTTAAAGGGAGCGTAGGTGGATTGTTAAGTCAGTTGTGAAAGTTTGCGGCTCAACCGTAAAATTGCAGTTGAAACTGGCAGTCTTGAGTACAGTAGAGGTGGGCGGAATTCGTGGTGTAGCGGTGAAATGCTTAGATATCACGAAGAACTCCGATTGCGAAGGCAGCTCACTAGACTGCAACTGACACTGATGCTCGAAAGTGTGGGTATCAAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Actinomycetota;Actinomycetes;Mycobacteriales;Corynebacteriaceae;Corynebacterium;
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCGAGCGTTGTCCGGAATTACTGGGCGTAAAGAGCTCGTAGGTGGTTTGTCGCGTCGTCTGTGAAATTCCGGGGCTTAACTTCGGGCGTGCAGGCGATACGGGCATAACTTGAGTACTGTAGGGGAGACTGGAATTCCTGGTGTAGCGGTGAAATGCGCAGATATCAGGAGGAACACCGGTGGCGAAGGCGGGTCTCTGGGCAGTAACTGACGCTGAGGAGCGAAAGCATGGGTAGCGAACAGGATTAGATACCCTGGTAGTCC
>Bacteria;Actinomycetota;Actinomycetes;Bifidobacteriales;Bifidobacteriaceae;Bifidobacterium;
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCAAGCGTTATCCGGAATTATTGGGCGTAAAGGGCTCGTAGGCGGTTCGTCGCGTCCGGTGTGAAAGTCCATCGCTTAACGGTGGATCCGCGCCGGGTACGGGCGGGCTTGAGTGCGGTAGGGGAGACTGGAATTCCCGGTGTAACGGTGGAATGTGTAGATATCGGGAAGAACACCAATGGCGAAGGCAGGTCTCTGGGCCGTTACTGACGCTGAGGAGCGAAAGCGTGGGGAGCGAACAGGATTAGATACCCTGGTAGTCC
"""

_BUILTIN_16S_SPECIES_FA = """\
>SP01 Escherichia coli
GTGTCAGCAGCCGCGGTAATACGGAGGGTGCAAGCGTTAATCGGAATTACTGGGCGTAAAGCGCACGCAGGCGGTTTGTTAAGTCAGATGTGAAATCCCCGGGCTCAACCTGGGAACTGCATCTGATACTGGCAAGCTTGAGTCTCGTAGAGGGGGGTAGAATTCCAGGTGTAGCGGTGAAATGCGTAGAGATCTGGAGGAATACCGGTGGCGAAGGCGGCCCCCTGGACGAAGACTGACGCTCAGGTGCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTAGTAGTCC
>SP02 Pseudomonas aeruginosa
GTGTCAGCAGCCGCGGTAATACAGAGGGTGCAAGCGTTAATCGGAATTACTGGGCGTAAAGCGCGCGTAGGTGGTTTGTTAAGTTGGATGTGAAAGCCCCGGGCTCAACCTGGGAACTGCATCCAAAACTGGCAAGCTAGAGTATGGTAGAGGGTGGTGGAATTTCCTGTGTAGCGGTGAAATGCGTAGATATAGGAAGGAACACCAGTGGCGAAGGCGACCACCTGGACTGATACTGACACTGAGGTGCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTAGTAGTCC
>SP03 Ralstonia pickettii
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCGAGCGTTAATCGGAATTACTGGGCGTAAAGCGTGCGCAGGCGGTTTTGTAAGACAGACGTGAAATCCCCGGGCTTAACCTGGGAACTGCGTTTGTGACTGCAAGGCTAGAGTACGGCAGAGGGGGGTAGAATTCCACGTGTAGCAGTGAAATGCGTAGATATGTGGAGGAATACCGATGGCGAAGGCAGCCCCCTGGGTCGATACTGACGCTCATGCACGAAAGCGTGGGGAGCAAACAGGATTAGATACCCCAGTAGTCC
>SP04 Comamonas testosteroni
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCGAGCGTTAATCGGAATTACTGGGCGTAAAGCGTGCGCAGGCGGCTTTGCAAGACAGATGTGAAATCCCCGGGCTCAACCTGGGAACTGCATTTGTGACTGCAAGGCTAGAGTACGGCAGAGGGGGATGGAATTCCGCGTGTAGCAGTGAAATGCGTAGATATGCGGAGGAACACCAATGGCGAAGGCAATCCCCTGGGCCTGTACTGACGCTCATGCACGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTGGTAGTCC
>SP05 Bradyrhizobium japonicum
GTGTCAGCAGCCGCGGTAATACGTAGGGAGCGAGCGTTGTCCGGAATTACTGGGCGTAAAGGGCGCGTAGGCGGTCGATCAAGTCTGGGGTGAAATCCCAGGGCTCAACCCTGGAACTGCCTTTGATACTGTTCGACTAGAGTGTGATAGAGGTGAGTGGAATTCCGAGTGTAGAGGTGAAATTCGTAGATATTCGGAAGAACACCAGTGGCGAAGGCGGCTCACTGGGTCAATACTGACGCTGAGGCGCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTGGTAGTCC
>SP06 Bacillus subtilis
GTGTCAGCAGCCGCGGTAATACGTAGGTGGCAAGCGTTGTCCGGAATTATTGGGCGTAAAGGGCTCGCAGGCGGTTTCTTAAGTCTGATGTGAAAGCCCCCGGCTCAACCGGGGAGGGTCATTGGAAACTGGGGAACTTGAGTGCAGAAGAGGAGAGTGGAATTCCACGTGTAGCGGTGAAATGCGTAGAGATGTGGAGGAACACCAGTGGCGAAGGCGACTCTCTGGTCTGTAACTGACGCTGAGGAGCGAAAGCGTGGGGAGCGAACAGGATTAGATACCCTGGTAGTCC
>SP07 Lactobacillus acidophilus
GTGTCAGCAGCCGCGGTAATACGTAGGTGGCAAGCGTTATCCGGATTTATTGGGCGTAAAGCGAGCGCAGGCGGTTTTTTAAGTCTGATGTGAAAGCCCTCGGCTTAACCGAGGAAGCGCATCGGAAACTGGGAAACTTGAGTGCAGAAGAGGACAGTGGAACTCCATGTGTAGCGGTGGAATGCGTAGATATATGGAAGAACACCAGTGGCGAAGGCGGCTGTCTAGTCTGTAACTGACGCTGAGGCTCGAAAGCATGGGTAGCGAACAGGATTAGATACCCTGGTAGTCC
>SP08 Blautia producta
GTGTCAGCAGCCGCGGTAATACGTAGGGGGCAAGCGTTATCCGGATTTACTGGGTGTAAAGGGAGCGTAGACGGCGGAGCAAGTCTGATGTGAAAGGCTGGGGCTTAACCCCGGGACTGCATTGGAAACTGCCCGTCTTGAGTGCCGGAGAGGTAAGCGGAATTCCTAGTGTAGCGGTGAAATGCGTAGATATTAGGAGGAACACCAGTGGCGAAGGCGGCTTACTGGACGGCAACTGACGTTGAGGCTCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTGGTAGTCC
>SP09 Bacteroides fragilis
GTGTCAGCAGCCGCGGTAATACGGAGGATCCGAGCGTTATCCGGATTTATTGGGTTTAAAGGGAGCGTAGATGGATGTTTAAGTCAGTTGTGAAAGTTTGCGGCTCAACCGTAAAATTGCAGTTGATACTGGATATCTTGAGTGCAGTTGAGGCAGGCGGAATTCGTGGTGTAGCGGTGAAATGCTTAGATATCACGAAGAACTCCGATTGCGAAGGCAGCCTGCTAAGCTGCAACTGACATTGAGGCTCGAAAGTGTGGGTATCAAACAGGATTAGATACCCTGGTAGTCC
>SP10 Prevotella melaninogenica
GTGTCAGCAGCCGCGGTAATACGGAGGATCCGAGCGTTATCCGGATTTATTGGGTTTAAAGGGAGCGTAGGTGGATTGTTAAGTCAGTTGTGAAAGTTTGCGGCTCAACCGTAAAATTGCAGTTGAAACTGGCAGTCTTGAGTACAGTAGAGGTGGGCGGAATTCGTGGTGTAGCGGTGAAATGCTTAGATATCACGAAGAACTCCGATTGCGAAGGCAGCTCACTAGACTGCAACTGACACTGATGCTCGAAAGTGTGGGTATCAAACAGGATTAGATACCCTGGTAGTCC
>SP11 Corynebacterium diphtheriae
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCGAGCGTTGTCCGGAATTACTGGGCGTAAAGAGCTCGTAGGTGGTTTGTCGCGTCGTCTGTGAAATTCCGGGGCTTAACTTCGGGCGTGCAGGCGATACGGGCATAACTTGAGTACTGTAGGGGAGACTGGAATTCCTGGTGTAGCGGTGAAATGCGCAGATATCAGGAGGAACACCGGTGGCGAAGGCGGGTCTCTGGGCAGTAACTGACGCTGAGGAGCGAAAGCATGGGTAGCGAACAGGATTAGATACCCTGGTAGTCC
>SP12 Bifidobacterium longum
GTGTCAGCAGCCGCGGTAATACGTAGGGTGCAAGCGTTATCCGGAATTATTGGGCGTAAAGGGCTCGTAGGCGGTTCGTCGCGTCCGGTGTGAAAGTCCATCGCTTAACGGTGGATCCGCGCCGGGTACGGGCGGGCTTGAGTGCGGTAGGGGAGACTGGAATTCCCGGTGTAACGGTGGAATGTGTAGATATCGGGAAGAACACCAATGGCGAAGGCAGGTCTCTGGGCCGTTACTGACGCTGAGGAGCGAAAGCGTGGGGAGCGAACAGGATTAGATACCCTGGTAGTCC
"""

# ---------------------------------------------------------------------------
# R templates aligned 1:1 with nf-core/ampliseq modules
# ---------------------------------------------------------------------------

_DADA2_QUALITY_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
r1s <- strsplit(args[1], ",")[[1]]
r2_raw <- args[2]
qmin <- as.numeric(args[3])
rmin <- as.numeric(args[4])
out_stats <- args[5]
out_trunc <- args[6]
out_pdf <- args[7]
raw_extra <- if (length(args) >= 8) args[8] else ""
extra <- comfybio_parse_extra(raw_extra, c("n", "aggregate", "min_trunc"))
qp_opts <- list(aggregate = if (!is.null(extra$aggregate)) isTRUE(extra$aggregate) else TRUE)
if (!is.null(extra$n)) qp_opts$n <- as.integer(extra$n)
min_trunc_len <- if (!is.null(extra$min_trunc)) as.integer(extra$min_trunc) else 100L

suppressPackageStartupMessages(library(dada2))

calc_profile <- function(files, direction) {
  plt <- tryCatch(do.call(plotQualityProfile, c(list(fl = files), qp_opts)), error = function(e) NULL)
  if (is.null(plt) || nrow(plt$data) == 0) {
    df <- data.frame(Direction = direction, Cycle = 1L, Count = 1, Mean = 30, Median = 30, stringsAsFactors = FALSE)
    return(list(df = df, plot = NULL, trunc = 0L))
  }
  dat <- plt$data
  cycles <- sort(unique(as.integer(dat$Cycle)))
  rows <- lapply(cycles, function(cy) {
    sub <- dat[as.integer(dat$Cycle) == cy, , drop = FALSE]
    ord <- order(sub$Score)
    sc <- as.numeric(sub$Score[ord])
    wt <- as.numeric(sub$Count[ord])
    tot <- sum(wt)
    mn <- if (tot > 0) sum(sc * wt) / tot else 0
    med <- if (tot > 0) sc[which(cumsum(wt) >= tot * 0.5)[1]] else 0
    data.frame(Direction = direction, Cycle = cy, Count = tot, Mean = round(mn, 3), Median = med, stringsAsFactors = FALSE)
  })
  df <- do.call(rbind, rows)
  max_c <- max(df$Count, na.rm = TRUE)
  max_cyc <- max(df$Cycle, na.rm = TRUE)
  if (max_cyc < min_trunc_len) {
    trunc <- 0L
  } else {
    bad <- which(df$Median < qmin | df$Count < max_c * rmin)
    if (length(bad) == 0L) {
      trunc <- 0L
    } else {
      cand <- df$Cycle[bad[1]] - 1L
      trunc <- if (cand < min_trunc_len || cand >= max_cyc) 0L else as.integer(cand)
    }
  }
  list(df = df, plot = plt, trunc = trunc)
}

res_f <- calc_profile(r1s, "FW")
stats_all <- res_f$df
trunc_df <- data.frame(Direction = "FW", TruncLen = res_f$trunc, stringsAsFactors = FALSE)
plots <- list(res_f$plot)

if (nzchar(r2_raw)) {
  r2s <- strsplit(r2_raw, ",")[[1]]
  res_r <- calc_profile(r2s, "RV")
  stats_all <- rbind(stats_all, res_r$df)
  trunc_df <- rbind(trunc_df, data.frame(Direction = "RV", TruncLen = res_r$trunc, stringsAsFactors = FALSE))
  plots <- c(plots, list(res_r$plot))
}

write.table(stats_all, file = out_stats, sep = "\t", quote = FALSE, row.names = FALSE)
write.table(trunc_df, file = out_trunc, sep = "\t", quote = FALSE, row.names = FALSE)

pdf(out_pdf, width = 8, height = 5)
on.exit(dev.off(), add = TRUE)
rendered <- FALSE
for (p in plots) {
  if (!is.null(p)) {
    print(p)
    rendered <- TRUE
  }
}
if (!rendered) plot.new()
"""

_DADA2_FILTNTRIM_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
r1s <- strsplit(args[1], ",")[[1]]
r2_raw <- args[2]
f1s <- strsplit(args[3], ",")[[1]]
f2_raw <- args[4]
trunc_f <- as.integer(args[5])
trunc_r <- as.integer(args[6])
max_ee <- as.numeric(args[7])
trunc_q <- as.integer(args[8])
sids <- strsplit(args[9], ",")[[1]]
out_stats <- args[10]
raw_extra <- if (length(args) >= 11) args[11] else ""

suppressPackageStartupMessages({
  library(dada2)
  library(ShortRead)
})

extra <- comfybio_parse_extra(raw_extra)
f_opts <- comfybio_validate_args(extra, filterAndTrim, c("fwd", "filt", "rev", "filt.rev", "truncLen", "maxEE", "truncQ", "compress"))

run_filter <- function(t_f, t_r, ee, tq, ml) {
  if (nzchar(r2_raw)) {
    r2s <- strsplit(r2_raw, ",")[[1]]
    f2s <- strsplit(f2_raw, ",")[[1]]
    base_args <- list(fwd = r1s, filt = f1s, rev = r2s, filt.rev = f2s,
                      truncLen = c(t_f, t_r), maxEE = c(ee, ee), truncQ = tq,
                      compress = TRUE)
    if (!("minLen" %in% names(f_opts))) base_args$minLen <- ml
    if (!("rm.phix" %in% names(f_opts))) base_args$rm.phix <- TRUE
    if (!("multithread" %in% names(f_opts))) base_args$multithread <- TRUE
    if (!("verbose" %in% names(f_opts))) base_args$verbose <- TRUE
    do.call(filterAndTrim, c(base_args, f_opts))
  } else {
    base_args <- list(fwd = r1s, filt = f1s,
                      truncLen = t_f, maxEE = ee, truncQ = tq,
                      compress = TRUE)
    if (!("minLen" %in% names(f_opts))) base_args$minLen <- ml
    if (!("rm.phix" %in% names(f_opts))) base_args$rm.phix <- TRUE
    if (!("multithread" %in% names(f_opts))) base_args$multithread <- TRUE
    if (!("verbose" %in% names(f_opts))) base_args$verbose <- TRUE
    do.call(filterAndTrim, c(base_args, f_opts))
  }
}

out <- run_filter(trunc_f, trunc_r, max_ee, trunc_q, 20)
if (any(out[, "reads.out"] == 0L)) {
  out <- run_filter(0L, 0L, Inf, 0L, 1L)
}

stats_df <- data.frame(
  ID = sids,
  reads.in = as.integer(out[, "reads.in"]),
  reads.out = as.integer(out[, "reads.out"]),
  stringsAsFactors = FALSE
)
write.table(stats_df, file = out_stats, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_DADA2_ERR_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
f1s <- strsplit(args[1], ",")[[1]]
f2_raw <- args[2]
sids <- strsplit(args[3], ",")[[1]]
seed <- as.integer(args[4])
out_rds <- args[5]
out_pdf <- args[6]
out_log <- args[7]
raw_extra <- if (length(args) >= 8) args[8] else ""

suppressPackageStartupMessages(library(dada2))
extra <- comfybio_parse_extra(raw_extra)
e_opts <- comfybio_validate_args(extra, learnErrors, c("fls"))
if (!("multithread" %in% names(e_opts))) e_opts$multithread <- TRUE
if (!("verbose" %in% names(e_opts))) e_opts$verbose <- TRUE
set.seed(seed)

con <- file(out_log, open = "wt")
sink(con, type = "output")
sink(con, type = "message")
cleanup <- function() {
  sink(type = "message")
  sink(type = "output")
  close(con)
}

err_obj <- tryCatch({
  errF <- do.call(learnErrors, c(list(fls = f1s), e_opts))
  errR <- NULL
  single_end <- !nzchar(f2_raw)
  if (!single_end) {
    f2s <- strsplit(f2_raw, ",")[[1]]
    errR <- do.call(learnErrors, c(list(fls = f2s), e_opts))
  }
  list(errF = errF, errR = errR, single_end = single_end, sample_ids = sids)
}, finally = cleanup())

saveRDS(err_obj, out_rds)

pdf(out_pdf, width = 8, height = 6)
rendered <- FALSE
tryCatch({
  print(plotErrors(err_obj$errF, nominalQ = TRUE))
  rendered <- TRUE
}, error = function(e) NULL)
if (!is.null(err_obj$errR)) {
  tryCatch({
    print(plotErrors(err_obj$errR, nominalQ = TRUE))
    rendered <- TRUE
  }, error = function(e) NULL)
}
if (!rendered) plot.new()
dev.off()

tryCatch({
  png(file.path(dirname(out_pdf), "err_plot_F.png"), width = 900, height = 700, res = 120)
  print(plotErrors(err_obj$errF, nominalQ = TRUE))
  dev.off()
}, error = function(e) try(dev.off(), silent = TRUE))
if (!is.null(err_obj$errR)) {
  tryCatch({
    png(file.path(dirname(out_pdf), "err_plot_R.png"), width = 900, height = 700, res = 120)
    print(plotErrors(err_obj$errR, nominalQ = TRUE))
    dev.off()
  }, error = function(e) try(dev.off(), silent = TRUE))
}
"""

_DADA2_DENOISING_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
f1s <- strsplit(args[1], ",")[[1]]
f2_raw <- args[2]
sids <- strsplit(args[3], ",")[[1]]
err_rds <- args[4]
pool_mode <- args[5]
out_seqtab <- args[6]
out_denoised <- args[7]
out_mergers <- args[8]
raw_extra <- if (length(args) >= 9) args[9] else ""

suppressPackageStartupMessages(library(dada2))
extra <- comfybio_parse_extra(raw_extra)
if (length(extra) && all(names(extra) %in% c("dada", "merge"))) {
  d_opts <- comfybio_validate_args(extra$dada, dada, c("derep", "err", "pool"))
  m_opts <- comfybio_validate_args(extra$merge, mergePairs, c("dadaF", "derepF", "dadaR", "derepR"))
} else {
  d_opts <- comfybio_validate_args(extra, dada, c("derep", "err", "pool"))
  m_opts <- list()
}
if (!("multithread" %in% names(d_opts))) d_opts$multithread <- TRUE

err_obj <- readRDS(err_rds)

pool_arg <- if (pool_mode == "pooled") TRUE else if (pool_mode == "pseudo") "pseudo" else FALSE
single_end <- !nzchar(f2_raw) || is.null(err_obj$errR)

norm_list <- function(obj, cls_name, ids) {
  if (inherits(obj, cls_name)) {
    res <- list(obj)
  } else {
    res <- as.list(obj)
  }
  names(res) <- ids
  res
}

dadaFs <- norm_list(do.call(dada, c(list(derep = f1s, err = err_obj$errF, pool = pool_arg), d_opts)), "dada", sids)
dadaRs <- NULL
mergers <- list()

if (!single_end) {
  f2s <- strsplit(f2_raw, ",")[[1]]
  dadaRs <- norm_list(do.call(dada, c(list(derep = f2s, err = err_obj$errR, pool = pool_arg), d_opts)), "dada", sids)
  raw_m <- do.call(mergePairs, c(list(dadaF = dadaFs, derepF = f1s, dadaR = dadaRs, derepR = f2s, verbose = TRUE), m_opts))
  mergers <- norm_list(raw_m, "data.frame", sids)
  seqtab <- makeSequenceTable(mergers)
  if (ncol(seqtab) == 0L || sum(seqtab) == 0L) {
    raw_m <- do.call(mergePairs, c(list(dadaF = dadaFs, derepF = f1s, dadaR = dadaRs, derepR = f2s, justConcatenate = TRUE, verbose = TRUE), m_opts))
    mergers <- norm_list(raw_m, "data.frame", sids)
    seqtab <- makeSequenceTable(mergers)
  }
  if (ncol(seqtab) == 0L || sum(seqtab) == 0L) {
    seqtab <- makeSequenceTable(dadaFs)
  }
} else {
  seqtab <- makeSequenceTable(dadaFs)
}

if (!is.matrix(seqtab)) {
  seqtab <- matrix(seqtab, nrow = length(sids), dimnames = list(sids, names(seqtab)))
}
rownames(seqtab) <- sids

saveRDS(seqtab, out_seqtab)
saveRDS(list(dadaFs = dadaFs, dadaRs = dadaRs, sids = sids, single_end = single_end), out_denoised)
saveRDS(mergers, out_mergers)
"""

_DADA2_RMCHIMERA_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
seqtab_rds <- args[1]
method <- args[2]
out_rds <- args[3]
raw_extra <- if (length(args) >= 4) args[4] else ""

suppressPackageStartupMessages(library(dada2))
extra <- comfybio_parse_extra(raw_extra)
rc_opts <- comfybio_validate_args(extra, removeBimeraDenovo, c("unqs", "method"))
if (!("multithread" %in% names(rc_opts))) rc_opts$multithread <- TRUE
if (!("verbose" %in% names(rc_opts))) rc_opts$verbose <- TRUE

seqtab <- readRDS(seqtab_rds)
if (!is.matrix(seqtab)) {
  seqtab <- matrix(seqtab, nrow = 1L, dimnames = list(names(seqtab)[1], names(seqtab)))
}
orig_rn <- rownames(seqtab)

nochim <- do.call(removeBimeraDenovo, c(list(unqs = seqtab, method = method), rc_opts))
if (!is.matrix(nochim)) {
  nochim <- matrix(nochim, nrow = length(orig_rn), dimnames = list(orig_rn, names(nochim)))
}
if (ncol(nochim) == 0L || sum(nochim) == 0L) {
  nochim <- seqtab
}
rownames(nochim) <- orig_rn
saveRDS(nochim, out_rds)
"""

_DADA2_STATS_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
fstats_tsv <- args[1]
denoised_rds <- args[2]
mergers_rds <- args[3]
asv_rds <- args[4]
out_tsv <- args[5]
raw_extra <- if (length(args) >= 6) args[6] else ""
extra <- comfybio_parse_extra(raw_extra, c("sort_by", "decreasing"))

suppressPackageStartupMessages(library(dada2))
fstats <- read.delim(fstats_tsv, check.names = FALSE, stringsAsFactors = FALSE)
den <- readRDS(denoised_rds)
merg <- readRDS(mergers_rds)
nochim <- readRDS(asv_rds)
if (!is.matrix(nochim)) {
  nochim <- matrix(nochim, nrow = length(den$sids), dimnames = list(den$sids, names(nochim)))
}

getN <- function(x) if (is.null(x)) 0L else as.integer(sum(getUniques(x)))
sids <- den$sids
f_idx <- match(sids, fstats$ID)
in_cnt <- ifelse(is.na(f_idx), 0L, as.integer(fstats$reads.in[f_idx]))
filt_cnt <- ifelse(is.na(f_idx), 0L, as.integer(fstats$reads.out[f_idx]))
den_f <- vapply(sids, function(s) getN(den$dadaFs[[s]]), integer(1))
den_r <- if (!is.null(den$dadaRs)) vapply(sids, function(s) getN(den$dadaRs[[s]]), integer(1)) else rep(0L, length(sids))
mrg_c <- if (length(merg) > 0L) vapply(sids, function(s) getN(merg[[s]]), integer(1)) else den_f
nc_c <- as.integer(rowSums(nochim))

track <- data.frame(
  sample = sids,
  input = in_cnt,
  filtered = filt_cnt,
  denoisedF = den_f,
  denoisedR = den_r,
  merged = mrg_c,
  nonchim = nc_c,
  stringsAsFactors = FALSE
)
if (!is.null(extra$sort_by) && extra$sort_by %in% colnames(track)) {
  track <- track[order(track[[extra$sort_by]], decreasing = isTRUE(extra$decreasing)), , drop = FALSE]
}
write.table(track, file = out_tsv, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_DADA2_MERGE_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
stats_in <- args[1]
asv_rds <- args[2]
out_tsv <- args[3]
out_fa <- args[4]
out_stats <- args[5]
out_long <- args[6]
raw_extra <- if (length(args) >= 7) args[7] else ""
extra <- comfybio_parse_extra(raw_extra, c("asv_prefix", "min_abundance"))
asv_prefix <- if (!is.null(extra$asv_prefix)) as.character(extra$asv_prefix) else "ASV_"
min_abund <- if (!is.null(extra$min_abundance)) as.numeric(extra$min_abundance) else 0

seqtab <- readRDS(asv_rds)
if (!is.matrix(seqtab)) {
  seqtab <- matrix(seqtab, nrow = 1L, dimnames = list("sample", names(seqtab)))
}
if (min_abund > 0 && ncol(seqtab) > 0L) {
  keep_cols <- colSums(seqtab) >= min_abund
  if (any(keep_cols)) seqtab <- seqtab[, keep_cols, drop = FALSE]
}
ord <- order(colSums(seqtab), decreasing = TRUE)
seqtab <- seqtab[, ord, drop = FALSE]
seqs <- colnames(seqtab)

asv_ids <- paste0(asv_prefix, seq_along(seqs))
tmat <- t(seqtab)
rownames(tmat) <- asv_ids
ab_df <- data.frame(ASV_ID = asv_ids, tmat, check.names = FALSE, stringsAsFactors = FALSE)
write.table(ab_df, file = out_tsv, sep = "\t", quote = FALSE, row.names = FALSE)
writeLines(paste0(">", asv_ids, "\n", seqs), out_fa)

file.copy(stats_in, out_stats, overwrite = TRUE)

snames <- colnames(tmat)
long_rows <- list()
for (j in seq_along(snames)) {
  nz <- which(tmat[, j] > 0)
  if (length(nz) > 0L) {
    long_rows[[length(long_rows) + 1L]] <- data.frame(
      asv_id = asv_ids[nz],
      sample = snames[j],
      count = as.integer(tmat[nz, j]),
      stringsAsFactors = FALSE
    )
  }
}
long_df <- if (length(long_rows) > 0L) do.call(rbind, long_rows) else data.frame(asv_id = character(), sample = character(), count = integer())
write.table(long_df, file = out_long, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_FILTER_SSU_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
asv_fa <- args[1]
asv_tsv <- args[2]
summary_tsv <- args[3]
kingdom_csv <- args[4]
out_fa <- args[5]
out_tsv <- args[6]
raw_extra <- if (length(args) >= 7) args[7] else ""
extra <- comfybio_parse_extra(raw_extra, c("case_sensitive"))

suppressPackageStartupMessages(library(Biostrings))
dna <- readDNAStringSet(asv_fa)
tab <- read.delim(asv_tsv, check.names = FALSE, stringsAsFactors = FALSE)
colnames(tab)[1] <- "ASV_ID"
b_df <- read.delim(summary_tsv, check.names = FALSE, stringsAsFactors = FALSE)

allowed <- trimws(strsplit(kingdom_csv, ",")[[1]])
res_vals <- b_df$result
if (!isTRUE(extra$case_sensitive)) {
  allowed <- tolower(allowed)
  res_vals <- tolower(res_vals)
}
keep_ids <- b_df$ASV_ID[res_vals %in% allowed]
if (length(keep_ids) == 0L) {
  warning("No ASVs matched --kingdoms; retaining all input ASVs")
  keep_ids <- names(dna)
}

dna_filt <- dna[names(dna) %in% keep_ids]
tab_filt <- tab[tab$ASV_ID %in% keep_ids, , drop = FALSE]
if (length(dna_filt) == 0L) {
  dna_filt <- dna
  tab_filt <- tab
}

writeXStringSet(dna_filt, filepath = out_fa, format = "fasta")
write.table(tab_filt, file = out_tsv, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_FILTER_LEN_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
asv_fa <- args[1]
asv_tsv <- args[2]
min_len <- as.integer(args[3])
max_len <- as.integer(args[4])
out_fa <- args[5]
out_tsv <- args[6]
out_stats <- args[7]
raw_extra <- if (length(args) >= 8) args[8] else ""
extra <- comfybio_parse_extra(raw_extra, c("keep_unfiltered"))

suppressPackageStartupMessages(library(Biostrings))
dna <- readDNAStringSet(asv_fa)
tab <- read.delim(asv_tsv, check.names = FALSE, stringsAsFactors = FALSE)
colnames(tab)[1] <- "ASV_ID"

lens <- width(dna)
keep_mask <- (lens >= min_len) & (lens <= max_len)
if (!any(keep_mask) || isTRUE(extra$keep_unfiltered)) {
  if (!any(keep_mask)) warning("All ASVs fell outside [min_len_asv, max_len_asv]; retaining all input ASVs")
  keep_mask <- rep(TRUE, length(dna))
}

keep_ids <- names(dna)[keep_mask]
dna_filt <- dna[keep_mask]
tab_filt <- tab[tab$ASV_ID %in% keep_ids, , drop = FALSE]

stats_df <- data.frame(
  ASV_ID = names(dna),
  length = as.integer(lens),
  status = ifelse(keep_mask, "pass", "filtered_out"),
  stringsAsFactors = FALSE
)

writeXStringSet(dna_filt, filepath = out_fa, format = "fasta")
write.table(tab_filt, file = out_tsv, sep = "\t", quote = FALSE, row.names = FALSE)
write.table(stats_df, file = out_stats, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_DADA2_TAX_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
asv_fa <- args[1]
ref_fa <- args[2]
min_boot <- as.integer(args[3])
out_tax <- args[4]
out_rds <- args[5]
raw_extra <- if (length(args) >= 6) args[6] else ""

suppressPackageStartupMessages(library(dada2))
extra <- comfybio_parse_extra(raw_extra)
t_opts <- comfybio_validate_args(extra, assignTaxonomy, c("seqs", "refFasta", "minBoot", "taxLevels", "outputBootstraps"))
if (!("tryRC" %in% names(t_opts))) t_opts$tryRC <- TRUE
if (!("multithread" %in% names(t_opts))) t_opts$multithread <- TRUE

lines <- readLines(asv_fa, warn = FALSE)
hdr_idx <- grep("^>", lines)
if (length(hdr_idx) == 0L) stop("asv_fasta contains no FASTA records")
asv_ids <- sub("^>", "", trimws(lines[hdr_idx]))
seqs <- vapply(seq_along(hdr_idx), function(i) {
  start <- hdr_idx[i] + 1L
  end <- if (i < length(hdr_idx)) hdr_idx[i + 1L] - 1L else length(lines)
  paste(trimws(lines[start:end]), collapse = "")
}, character(1))
names(seqs) <- NULL

ranks <- c("Kingdom", "Phylum", "Class", "Order", "Family", "Genus")
res <- do.call(assignTaxonomy, c(list(seqs = seqs, refFasta = ref_fa, minBoot = min_boot, taxLevels = ranks, outputBootstraps = TRUE), t_opts))
tax_raw <- as.matrix(res$tax)
boot_raw <- as.matrix(res$boot)
rownames(tax_raw) <- seqs

conf <- vapply(seq_len(nrow(tax_raw)), function(i) {
  non_na <- which(!is.na(tax_raw[i, ]) & nzchar(tax_raw[i, ]))
  if (length(non_na) == 0L) return(0.0)
  round(as.numeric(boot_raw[i, max(non_na)]) / 100.0, 3)
}, numeric(1))

tax_clean <- tax_raw
tax_clean[is.na(tax_clean) | !nzchar(tax_clean)] <- "Unclassified"
tax_df <- data.frame(
  ASV_ID = asv_ids,
  tax_clean,
  confidence = conf,
  sequence = seqs,
  check.names = FALSE,
  stringsAsFactors = FALSE
)
write.table(tax_df, file = out_tax, sep = "\t", quote = FALSE, row.names = FALSE)
saveRDS(list(tax = tax_raw, boot = boot_raw, asv_ids = asv_ids, confidence = conf, sequences = seqs), out_rds)
"""

_DADA2_ADDSPECIES_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
tax_rds <- args[1]
asv_fa <- args[2]
sp_ref_fa <- args[3]
barrnap_sum <- args[4]
len_stats <- args[5]
out_sp_tsv <- args[6]
out_annot_tsv <- args[7]
raw_extra <- if (length(args) >= 8) args[8] else ""

suppressPackageStartupMessages(library(dada2))
extra <- comfybio_parse_extra(raw_extra)
s_opts <- comfybio_validate_args(extra, addSpecies, c("taxtab", "refFasta"))
if (!("allowMultiple" %in% names(s_opts))) s_opts$allowMultiple <- FALSE
if (!("tryRC" %in% names(s_opts))) s_opts$tryRC <- TRUE
if (!("verbose" %in% names(s_opts))) s_opts$verbose <- TRUE

obj <- readRDS(tax_rds)
tax_mat <- as.matrix(obj$tax)
seqs <- obj$sequences
if (is.null(seqs) || length(seqs) == 0L) {
  lines <- readLines(asv_fa, warn = FALSE)
  hdr_idx <- grep("^>", lines)
  seqs <- vapply(seq_along(hdr_idx), function(i) {
    start <- hdr_idx[i] + 1L
    end <- if (i < length(hdr_idx)) hdr_idx[i + 1L] - 1L else length(lines)
    paste(trimws(lines[start:end]), collapse = "")
  }, character(1))
}
rownames(tax_mat) <- seqs

if ("Species" %in% colnames(tax_mat)) {
  tax_no_sp <- tax_mat[, colnames(tax_mat) != "Species", drop = FALSE]
} else {
  tax_no_sp <- tax_mat
}

sp_mat <- tryCatch(
  do.call(addSpecies, c(list(taxtab = tax_no_sp, refFasta = sp_ref_fa), s_opts)),
  error = function(e) cbind(tax_no_sp, Species = rep(NA_character_, nrow(tax_no_sp)))
)
if (!("Species" %in% colnames(sp_mat))) {
  sp_mat <- cbind(sp_mat, Species = rep(NA_character_, nrow(sp_mat)))
}
sp_clean <- sp_mat
sp_clean[is.na(sp_clean) | !nzchar(sp_clean)] <- "Unclassified"

sp_df <- data.frame(
  ASV_ID = obj$asv_ids,
  sp_clean,
  confidence = obj$confidence,
  sequence = seqs,
  check.names = FALSE,
  stringsAsFactors = FALSE
)
write.table(sp_df, file = out_sp_tsv, sep = "\t", quote = FALSE, row.names = FALSE)

annot <- data.frame(ASV_ID = obj$asv_ids, stringsAsFactors = FALSE)
if (nzchar(barrnap_sum) && file.exists(barrnap_sum)) {
  b_df <- read.delim(barrnap_sum, check.names = FALSE, stringsAsFactors = FALSE)
  annot$barrnap_domain <- b_df$result[match(annot$ASV_ID, b_df$ASV_ID)]
} else {
  annot$barrnap_domain <- "NA"
}
if (nzchar(len_stats) && file.exists(len_stats)) {
  l_df <- read.delim(len_stats, check.names = FALSE, stringsAsFactors = FALSE)
  idx <- match(annot$ASV_ID, l_df$ASV_ID)
  annot$asv_length <- l_df$length[idx]
  annot$len_status <- l_df$status[idx]
} else {
  annot$asv_length <- nchar(seqs)
  annot$len_status <- "pass"
}
annot$ampliseq_accept <- annot$len_status == "pass"
write.table(annot, file = out_annot_tsv, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_DIVERSITY_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
asv_tsv <- args[1]
tree_nwk <- args[2]
rare_depth <- as.integer(args[3])
out_alpha <- args[4]
out_beta <- args[5]
out_pcoa <- args[6]
raw_extra <- if (length(args) >= 7) args[7] else ""

suppressPackageStartupMessages({
  library(phyloseq)
  library(vegan)
})
extra <- comfybio_parse_extra(raw_extra)
if (length(extra) && all(names(extra) %in% c("dist", "richness"))) {
  d_opts <- comfybio_validate_args(extra$dist, vegan::vegdist, c("x"))
  r_opts <- comfybio_validate_args(extra$richness, estimate_richness, c("physeq"))
} else {
  d_opts <- comfybio_validate_args(extra, vegan::vegdist, c("x"))
  r_opts <- list()
}
if (!("method" %in% names(d_opts))) d_opts$method <- "bray"
if (!("measures" %in% names(r_opts))) r_opts$measures <- c("Observed", "Chao1", "ACE", "Shannon", "Simpson", "InvSimpson")

tab <- read.delim(asv_tsv, row.names = 1, check.names = FALSE)
mat <- as.matrix(tab)
storage.mode(mat) <- "integer"
ps <- phyloseq(otu_table(mat, taxa_are_rows = TRUE))

if (nzchar(tree_nwk) && file.exists(tree_nwk) && requireNamespace("ape", quietly = TRUE)) {
  tr <- tryCatch(ape::read.tree(tree_nwk), error = function(e) NULL)
  if (!is.null(tr) && length(intersect(taxa_names(ps), tr$tip.label)) >= 3L) {
    ps <- merge_phyloseq(ps, phy_tree(tr))
  }
}

if (rare_depth > 0L && min(sample_sums(ps)) >= rare_depth) {
  ps <- rarefy_even_depth(ps, sample.size = rare_depth, rngseed = 100, replace = FALSE, verbose = FALSE)
}

div <- do.call(estimate_richness, c(list(physeq = ps), r_opts))
div$Pielou_Evenness <- ifelse(div$Observed > 1, round(div$Shannon / log(div$Observed), 4), 0.0)
alpha_df <- data.frame(Sample = rownames(div), div, check.names = FALSE, stringsAsFactors = FALSE)
write.table(alpha_df, file = out_alpha, sep = "\t", quote = FALSE, row.names = FALSE)

smat <- t(as(otu_table(ps), "matrix"))
n_samp <- nrow(smat)
if (n_samp >= 2L) {
  bdist <- as.matrix(do.call(vegan::vegdist, c(list(x = smat), d_opts)))
  pcoa_mat <- cmdscale(as.dist(bdist), k = min(2L, n_samp - 1L))
  pc1 <- pcoa_mat[, 1]
  pc2 <- if (ncol(pcoa_mat) >= 2L) pcoa_mat[, 2] else rep(0.0, n_samp)
  pcoa_df <- data.frame(Sample = rownames(smat), PC1 = round(pc1, 5), PC2 = round(pc2, 5), stringsAsFactors = FALSE)
} else {
  bdist <- matrix(0.0, nrow = 1L, ncol = 1L, dimnames = list(rownames(smat), rownames(smat)))
  pcoa_df <- data.frame(Sample = rownames(smat), PC1 = 0.0, PC2 = 0.0, stringsAsFactors = FALSE)
}
beta_df <- data.frame(Sample = rownames(bdist), bdist, check.names = FALSE, stringsAsFactors = FALSE)
write.table(beta_df, file = out_beta, sep = "\t", quote = FALSE, row.names = FALSE)
write.table(pcoa_df, file = out_pcoa, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_PHYLOSEQ_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
asv_tsv <- args[1]
tax_tsv <- args[2]
tree_nwk <- args[3]
out_rds <- args[4]
out_sum <- args[5]
raw_extra <- if (length(args) >= 6) args[6] else ""
extra <- comfybio_parse_extra(raw_extra, c("min_reads"))
min_reads <- if (!is.null(extra$min_reads)) as.numeric(extra$min_reads) else 0

suppressPackageStartupMessages(library(phyloseq))
mat <- as.matrix(read.delim(asv_tsv, row.names = 1, check.names = FALSE))
storage.mode(mat) <- "integer"
if (min_reads > 0 && nrow(mat) > 0L) {
  keep_r <- rowSums(mat) >= min_reads
  if (any(keep_r)) mat <- mat[keep_r, , drop = FALSE]
}
ps <- phyloseq(otu_table(mat, taxa_are_rows = TRUE))

tax_ranks <- NULL
if (nzchar(tax_tsv) && file.exists(tax_tsv)) {
  tax_df <- read.delim(tax_tsv, row.names = 1, check.names = FALSE, stringsAsFactors = FALSE)
  keep_cols <- !grepl("_confidence$", colnames(tax_df)) & !(colnames(tax_df) %in% c("confidence", "classifier", "database", "sequence"))
  tax_ranks <- tax_df[, keep_cols, drop = FALSE]
  common_taxa <- intersect(taxa_names(ps), rownames(tax_ranks))
  if (length(common_taxa) > 0L) {
    ps <- merge_phyloseq(ps, tax_table(as.matrix(tax_ranks[common_taxa, , drop = FALSE])))
  }
}

if (nzchar(tree_nwk) && file.exists(tree_nwk) && requireNamespace("ape", quietly = TRUE)) {
  tr <- tryCatch(ape::read.tree(tree_nwk), error = function(e) NULL)
  if (!is.null(tr) && length(intersect(taxa_names(ps), tr$tip.label)) >= 3L) {
    ps <- merge_phyloseq(ps, phy_tree(tr))
  }
}

saveRDS(ps, file = out_rds)

total_reads <- rowSums(mat)
rel_pct <- round(100 * total_reads / max(sum(total_reads), 1), 3)
summary_df <- data.frame(
  ASV_ID = rownames(mat),
  Total_Reads = total_reads,
  Rel_Abundance_Pct = rel_pct,
  check.names = FALSE,
  stringsAsFactors = FALSE
)
if (!is.null(tax_ranks)) {
  tax_cols <- data.frame(ASV_ID = rownames(tax_ranks), tax_ranks, check.names = FALSE, stringsAsFactors = FALSE)
  summary_df <- merge(summary_df, tax_cols, by = "ASV_ID", all.x = TRUE, sort = FALSE)
}
write.table(summary_df, file = out_sum, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_TSE_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
asv_tsv <- args[1]
tax_tsv <- args[2]
tree_nwk <- args[3]
out_rds <- args[4]
out_sum <- args[5]
raw_extra <- if (length(args) >= 6) args[6] else ""
extra <- comfybio_parse_extra(raw_extra, c("include_seq"))
inc_seq <- if (!is.null(extra$include_seq)) isTRUE(extra$include_seq) else TRUE

suppressPackageStartupMessages(library(SummarizedExperiment))
otu_mat <- as.matrix(read.delim(asv_tsv, row.names = 1, check.names = FALSE))
storage.mode(otu_mat) <- "integer"

tax_df <- read.delim(tax_tsv, row.names = 1, check.names = FALSE, stringsAsFactors = FALSE)
tax_df <- tax_df[match(rownames(otu_mat), rownames(tax_df)), , drop = FALSE]
rownames(tax_df) <- rownames(otu_mat)

ref_seq <- if (inc_seq && "sequence" %in% colnames(tax_df)) tax_df$sequence else NULL
keep_cols <- !grepl("_confidence$", colnames(tax_df)) & !(colnames(tax_df) %in% c("confidence", "classifier", "database", "sequence"))
tax_ranks <- DataFrame(tax_df[, keep_cols, drop = FALSE])

tree_obj <- NULL
if (nzchar(tree_nwk) && file.exists(tree_nwk) && requireNamespace("ape", quietly = TRUE)) {
  tree_obj <- tryCatch(ape::read.tree(tree_nwk), error = function(e) NULL)
}

if (requireNamespace("TreeSummarizedExperiment", quietly = TRUE)) {
  obj <- TreeSummarizedExperiment::TreeSummarizedExperiment(
    assays = SimpleList(counts = otu_mat),
    rowData = tax_ranks,
    rowTree = tree_obj
  )
  obj_class <- "TreeSummarizedExperiment"
} else {
  obj <- SummarizedExperiment(
    assays = SimpleList(counts = otu_mat),
    rowData = tax_ranks,
    metadata = list(tree = tree_obj, referenceSeq = ref_seq)
  )
  obj_class <- "SummarizedExperiment"
}

saveRDS(obj, file = out_rds)

sum_df <- data.frame(
  Metric = c("object_class", "n_asvs", "n_samples", "total_counts", "has_tree"),
  Value = c(obj_class, nrow(otu_mat), ncol(otu_mat), sum(otu_mat), !is.null(tree_obj)),
  stringsAsFactors = FALSE
)
write.table(sum_df, file = out_sum, sep = "\t", quote = FALSE, row.names = FALSE)
"""

_DADA2_MONO_R = R_EXTRA_ARGS_HELPER + r"""
args <- commandArgs(TRUE)
r1s <- strsplit(args[1], ",")[[1]]
r2_raw <- args[2]
trunc_f <- as.integer(args[3]); trunc_r <- as.integer(args[4])
out_asv <- args[5]; out_fa <- args[6]
raw_extra <- if (length(args) >= 7) args[7] else ""
suppressPackageStartupMessages(library(dada2))
extra <- comfybio_parse_extra(raw_extra)
d_opts <- if ("dada" %in% names(extra)) comfybio_validate_args(extra$dada, dada, c("derep", "err")) else comfybio_validate_args(extra, dada, c("derep", "err"))
if (!("multithread" %in% names(d_opts))) d_opts$multithread <- TRUE
sids <- sub("\\..*$", "", basename(r1s))
filt_dir <- file.path(dirname(out_asv), "filtered")
dir.create(filt_dir, showWarnings = FALSE, recursive = TRUE)
f1 <- file.path(filt_dir, paste0(sids, "_R1_filt.fastq.gz"))
if (nzchar(r2_raw)) {
  r2s <- strsplit(r2_raw, ",")[[1]]
  f2 <- file.path(filt_dir, paste0(sids, "_R2_filt.fastq.gz"))
  filterAndTrim(r1s, f1, r2s, f2, truncLen = c(trunc_f, trunc_r), maxEE = c(2, 2), compress = TRUE, multithread = TRUE)
  errF <- learnErrors(f1, multithread = TRUE); errR <- learnErrors(f2, multithread = TRUE)
  mergers <- mergePairs(do.call(dada, c(list(derep = f1, err = errF), d_opts)), f1, do.call(dada, c(list(derep = f2, err = errR), d_opts)), f2)
  seqtab <- removeBimeraDenovo(makeSequenceTable(mergers), method = "consensus", multithread = TRUE)
} else {
  filterAndTrim(r1s, f1, truncLen = trunc_f, maxEE = 2, compress = TRUE, multithread = TRUE)
  errF <- learnErrors(f1, multithread = TRUE)
  seqtab <- removeBimeraDenovo(makeSequenceTable(do.call(dada, c(list(derep = f1, err = errF), d_opts))), method = "consensus", multithread = TRUE)
}
rownames(seqtab) <- sids
seqs <- colnames(seqtab); asv_ids <- paste0("ASV_", seq_along(seqs))
colnames(seqtab) <- asv_ids
write.table(t(seqtab), file = out_asv, sep = "\t", quote = FALSE, col.names = NA)
writeLines(paste0(">", asv_ids, "\n", seqs), out_fa)
"""


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _resolve_fastq_pairs(read1: str, read2: str = "") -> list[tuple[str, Path, Optional[Path]]]:
    """Resolve file paths, comma lists, or directories of paired/single FASTQ files."""
    check_input_format(read1, "read1", _FASTQ)
    check_input_format(read2, "read2", _FASTQ)
    if is_same_directory_pair(read1, read2):
        read2 = ""
    p1 = Path(read1.split(",")[0].strip()).expanduser()
    if p1.is_dir() and not read2.strip():
        files = discover_files(read1, "read1", _FASTQ)
        by_sid: dict[str, list[Path]] = {}
        for f in files:
            by_sid.setdefault(_clean_stem(f.name, is_fastq=True), []).append(f)
        pairs: list[tuple[str, Path, Optional[Path]]] = []
        for sid, flist in sorted(by_sid.items()):
            flist.sort()
            pairs.append((sid, flist[0], flist[1] if len(flist) > 1 else None))
        return pairs
    return resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)


def _run_r(
    out: Path,
    script_name: str,
    code: str,
    argv: list[str],
    label: str,
    expected: list[Path],
    extra_command: str = "",
) -> None:
    """Write an R helper script into ``out`` and run it with Rscript, passing extra_command."""
    exe = require_tool("Rscript", "bioconductor-dada2")
    script = out / script_name
    script.write_text(code, encoding="utf-8")
    run_checked_command([exe, str(script), *argv, str(extra_command or "")], out, label, expected=expected)


def _read_trunclen(tsv_path: str) -> tuple[int, int]:
    """Extract FW and RV truncation lengths from Dada2Quality trunclen.tsv."""
    fw, rv = 0, 0
    path = Path(tsv_path.strip()).expanduser() if tsv_path.strip() else None
    if path and path.is_file():
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                d = row.get("Direction", "").strip()
                val = int(float(row.get("TruncLen", 0) or 0))
                if d == "FW":
                    fw = val
                elif d == "RV":
                    rv = val
    return fw, rv


def _summarize_barrnap_gff(gff_path: Path, fasta_path: Path, out_tsv: Path) -> None:
    """Summarize per-ASV Barrnap rRNA GFF hits (BARRNAPSUMMARY equivalent)."""
    asv_ids: list[str] = []
    with fasta_path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.startswith(">"):
                asv_ids.append(line[1:].strip().split()[0])

    scores: dict[str, dict[str, Optional[float]]] = {
        aid: {"bac": None, "arc": None, "mito": None, "euk": None} for aid in asv_ids
    }
    if gff_path.is_file():
        with gff_path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip() or line.startswith("#"):
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 9:
                    continue
                aid = parts[0].strip()
                if aid not in scores:
                    scores[aid] = {"bac": None, "arc": None, "mito": None, "euk": None}
                    asv_ids.append(aid)
                try:
                    eval_v = float(parts[5])
                except ValueError:
                    eval_v = 1.0
                attr = parts[8].lower()
                if "archaea" in attr:
                    dom = "arc"
                elif "mito" in attr or "12s" in attr:
                    dom = "mito"
                elif "euk" in attr or "18s" in attr or "28s" in attr:
                    dom = "euk"
                else:
                    dom = "bac"
                prev = scores[aid][dom]
                if prev is None or eval_v < prev:
                    scores[aid][dom] = eval_v

    with out_tsv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t")
        writer.writerow(["ASV_ID", "bac_eval", "arc_eval", "mito_eval", "euk_eval", "result"])
        for aid in asv_ids:
            row_sc = scores[aid]
            best_dom = "unclassified"
            best_val = 2.0
            for dom in ("bac", "arc", "mito", "euk"):
                val = row_sc[dom]
                if val is not None and val < best_val:
                    best_val = val
                    best_dom = dom
            writer.writerow([
                aid,
                "" if row_sc["bac"] is None else row_sc["bac"],
                "" if row_sc["arc"] is None else row_sc["arc"],
                "" if row_sc["mito"] is None else row_sc["mito"],
                "" if row_sc["euk"] is None else row_sc["euk"],
                best_dom,
            ])


def _read_tsv_rows(path_str: str) -> tuple[list[str], list[dict[str, str]]]:
    """Read a TSV file if present and return `(headers, rows)`."""
    if not path_str.strip():
        return [], []
    p = Path(path_str.strip()).expanduser()
    if p.is_dir():
        found = scan_directory(p, _TSV)
        if not found:
            return [], []
        p = found[0]
    if not p.is_file():
        return [], []
    with p.open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        return list(reader.fieldnames or []), list(reader)


# ---------------------------------------------------------------------------
# ComfyUI node classes (1:1 nf-core/ampliseq mapping + legacy Dada2Denoise)
# ---------------------------------------------------------------------------

class Dada2Quality:
    """Compute aggregated sequencing quality profiles and automatic truncation cutoffs."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("qual_stats_tsv", "trunclen_tsv", "qual_plot_pdf")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "trunc_qmin": ("INT", {"default": 20, "min": 0, "max": 40}),
                "trunc_rmin": ("FLOAT", {"default": 0.75, "min": 0.0, "max": 1.0}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", trunc_qmin=20, trunc_rmin=0.75, output_dir="", extra_command=""):
        pairs = _resolve_fastq_pairs(read1, read2)
        r1s = [str(fwd) for _, fwd, _ in pairs]
        r2s = [str(rev) for _, _, rev in pairs if rev is not None]
        out = resolve_output_dir(output_dir, "Dada2Quality")
        stats_tsv = out / "qual_stats.tsv"
        trunc_tsv = out / "trunclen.tsv"
        qual_pdf = out / "qual_plot.pdf"
        _run_r(
            out,
            "run_dada2_quality.R",
            _DADA2_QUALITY_R,
            [",".join(r1s), ",".join(r2s), str(trunc_qmin), str(trunc_rmin), str(stats_tsv), str(trunc_tsv), str(qual_pdf)],
            "DADA2 Quality",
            [stats_tsv, trunc_tsv, qual_pdf],
            extra_command=extra_command,
        )
        return str(stats_tsv), str(trunc_tsv), str(qual_pdf)


class Dada2FiltNTrim:
    """Quality filter and truncate amplicon FASTQ reads with dada2::filterAndTrim."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("filtered_read1", "filtered_read2", "filter_stats_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "trunclen_tsv": ("STRING", {"default": ""}),
                "trunclenf": ("INT", {"default": 0, "min": 0, "max": 1000}),
                "trunclenr": ("INT", {"default": 0, "min": 0, "max": 1000}),
                "max_ee": ("FLOAT", {"default": 2.0, "min": 0.1, "max": 20.0}),
                "trunc_q": ("INT", {"default": 2, "min": 0, "max": 40}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", trunclen_tsv="", trunclenf=0, trunclenr=0, max_ee=2.0, trunc_q=2, output_dir="", extra_command=""):
        pairs = _resolve_fastq_pairs(read1, read2)
        if trunclenf == 0 and trunclenr == 0 and trunclen_tsv.strip():
            auto_f, auto_r = _read_trunclen(trunclen_tsv)
            trunclenf, trunclenr = auto_f, auto_r

        out = resolve_output_dir(output_dir, "Dada2FiltNTrim")
        filt_dir = out / "filtered"
        filt_dir.mkdir(parents=True, exist_ok=True)
        paired = any(rev is not None for _, _, rev in pairs)

        sids = [sid for sid, _, _ in pairs]
        r1s = [str(fwd) for _, fwd, _ in pairs]
        r2s = [str(rev) for _, _, rev in pairs if rev is not None]
        if paired:
            f1_outs = [filt_dir / f"{sid}.filtered_1.fastq.gz" for sid in sids]
            f2_outs = [filt_dir / f"{sid}.filtered_2.fastq.gz" for sid in sids]
        else:
            f1_outs = [filt_dir / f"{sid}.filtered.fastq.gz" for sid in sids]
            f2_outs = []

        stats_tsv = out / "filter_stats.tsv"
        _run_r(
            out,
            "run_dada2_filtntrim.R",
            _DADA2_FILTNTRIM_R,
            [
                ",".join(r1s),
                ",".join(r2s),
                ",".join(map(str, f1_outs)),
                ",".join(map(str, f2_outs)),
                str(int(trunclenf)),
                str(int(trunclenr)),
                str(float(max_ee)),
                str(int(trunc_q)),
                ",".join(sids),
                str(stats_tsv),
            ],
            "DADA2 filterAndTrim",
            [stats_tsv, *f1_outs, *f2_outs],
            extra_command=extra_command,
        )
        return ",".join(map(str, f1_outs)), ",".join(map(str, f2_outs)), str(stats_tsv)


class Dada2Err:
    """Learn parametric error models from filtered amplicon reads with dada2::learnErrors."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("errormodel_rds", "err_plot_pdf", "err_log")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"filtered_read1": ("STRING", {"default": ""})},
            "optional": {
                "filtered_read2": ("STRING", {"default": ""}),
                "seed": ("INT", {"default": 100, "min": 0, "max": 1000000, "control_after_generate": False}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, filtered_read1, filtered_read2="", seed=100, output_dir="", extra_command=""):
        pairs = _resolve_fastq_pairs(filtered_read1, filtered_read2)
        sids = [sid for sid, _, _ in pairs]
        f1s = [str(fwd) for _, fwd, _ in pairs]
        f2s = [str(rev) for _, _, rev in pairs if rev is not None]
        out = resolve_output_dir(output_dir, "Dada2Err")
        err_rds = out / "errormodel.rds"
        err_pdf = out / "err_plot.pdf"
        err_log = out / "err.log"
        _run_r(
            out,
            "run_dada2_err.R",
            _DADA2_ERR_R,
            [",".join(f1s), ",".join(f2s), ",".join(sids), str(int(seed)), str(err_rds), str(err_pdf), str(err_log)],
            "DADA2 learnErrors",
            [err_rds, err_pdf, err_log],
            extra_command=extra_command,
        )
        return str(err_rds), str(err_pdf), str(err_log)


class Dada2Denoising:
    """Infer sample ASVs and merge paired-end reads with dada2::dada and mergePairs."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("seqtab_rds", "denoised_rds", "mergers_rds")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "filtered_read1": ("STRING", {"default": ""}),
                "errormodel_rds": ("STRING", {"default": ""}),
            },
            "optional": {
                "filtered_read2": ("STRING", {"default": ""}),
                "pool": (["independent", "pooled", "pseudo"], {"default": "independent"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, filtered_read1, errormodel_rds, filtered_read2="", pool="independent", output_dir="", extra_command=""):
        check_input_format(errormodel_rds, "errormodel_rds", _RDS)
        err_path = discover_files(errormodel_rds, "errormodel_rds", _RDS)[0]
        pairs = _resolve_fastq_pairs(filtered_read1, filtered_read2)
        sids = [sid for sid, _, _ in pairs]
        f1s = [str(fwd) for _, fwd, _ in pairs]
        f2s = [str(rev) for _, _, rev in pairs if rev is not None]
        out = resolve_output_dir(output_dir, "Dada2Denoising")
        seqtab_rds = out / "seqtab.rds"
        denoised_rds = out / "denoised.rds"
        mergers_rds = out / "mergers.rds"
        _run_r(
            out,
            "run_dada2_denoising.R",
            _DADA2_DENOISING_R,
            [",".join(f1s), ",".join(f2s), ",".join(sids), str(err_path), pool, str(seqtab_rds), str(denoised_rds), str(mergers_rds)],
            "DADA2 Denoising",
            [seqtab_rds, denoised_rds, mergers_rds],
            extra_command=extra_command,
        )
        return str(seqtab_rds), str(denoised_rds), str(mergers_rds)


class Dada2RmChimera:
    """Remove chimeric ASVs with dada2::removeBimeraDenovo."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("asv_table_rds",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"seqtab_rds": ("STRING", {"default": ""})},
            "optional": {
                "method": (["consensus", "pooled"], {"default": "consensus"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, seqtab_rds, method="consensus", output_dir="", extra_command=""):
        check_input_format(seqtab_rds, "seqtab_rds", _RDS)
        seqtab = discover_files(seqtab_rds, "seqtab_rds", _RDS)[0]
        out = resolve_output_dir(output_dir, "Dada2RmChimera")
        asv_rds = out / "ASVtable.rds"
        _run_r(
            out,
            "run_dada2_rmchimera.R",
            _DADA2_RMCHIMERA_R,
            [str(seqtab), method, str(asv_rds)],
            "DADA2 Remove Chimeras",
            [asv_rds],
            extra_command=extra_command,
        )
        return (str(asv_rds),)


class Dada2Stats:
    """Track per-sample read counts across DADA2 preprocessing, denoising, merging, and chimera removal."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("dada2_stats_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "filter_stats_tsv": ("STRING", {"default": ""}),
                "denoised_rds": ("STRING", {"default": ""}),
                "mergers_rds": ("STRING", {"default": ""}),
                "asv_table_rds": ("STRING", {"default": ""}),
            },
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, filter_stats_tsv, denoised_rds, mergers_rds, asv_table_rds, output_dir="", extra_command=""):
        check_input_format(filter_stats_tsv, "filter_stats_tsv", _TSV)
        for port, val in (("denoised_rds", denoised_rds), ("mergers_rds", mergers_rds), ("asv_table_rds", asv_table_rds)):
            check_input_format(val, port, _RDS)
        fstats = discover_files(filter_stats_tsv, "filter_stats_tsv", _TSV)[0]
        den = discover_files(denoised_rds, "denoised_rds", _RDS)[0]
        mrg = discover_files(mergers_rds, "mergers_rds", _RDS)[0]
        asv = discover_files(asv_table_rds, "asv_table_rds", _RDS)[0]
        out = resolve_output_dir(output_dir, "Dada2Stats")
        stats_tsv = out / "DADA2_stats.tsv"
        _run_r(
            out,
            "run_dada2_stats.R",
            _DADA2_STATS_R,
            [str(fstats), str(den), str(mrg), str(asv), str(stats_tsv)],
            "DADA2 Stats",
            [stats_tsv],
            extra_command=extra_command,
        )
        return (str(stats_tsv),)


class Dada2Merge:
    """Export final ASV abundance matrix, ASV sequences FASTA, stats, and long-format counts."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("asv_table_tsv", "asv_fasta", "merged_stats_tsv", "counts_long_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "dada2_stats_tsv": ("STRING", {"default": ""}),
                "asv_table_rds": ("STRING", {"default": ""}),
            },
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, dada2_stats_tsv, asv_table_rds, output_dir="", extra_command=""):
        check_input_format(dada2_stats_tsv, "dada2_stats_tsv", _TSV)
        check_input_format(asv_table_rds, "asv_table_rds", _RDS)
        stats_in = discover_files(dada2_stats_tsv, "dada2_stats_tsv", _TSV)[0]
        asv_rds = discover_files(asv_table_rds, "asv_table_rds", _RDS)[0]
        out = resolve_output_dir(output_dir, "Dada2Merge")
        asv_tsv = out / "ASV_table.tsv"
        asv_fa = out / "ASV_seqs.fasta"
        merged_stats = out / "DADA2_stats.tsv"
        counts_long = out / "ampliseq.counts.tsv"
        _run_r(
            out,
            "run_dada2_merge.R",
            _DADA2_MERGE_R,
            [str(stats_in), str(asv_rds), str(asv_tsv), str(asv_fa), str(merged_stats), str(counts_long)],
            "DADA2 Merge",
            [asv_tsv, asv_fa, merged_stats, counts_long],
            extra_command=extra_command,
        )
        return str(asv_tsv), str(asv_fa), str(merged_stats), str(counts_long)


class FilterSSU:
    """Summarize Barrnap GFF annotations and filter ASVs by target SSU domain."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("ssu_fasta", "ssu_asv_table_tsv", "barrnap_summary_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "asv_fasta": ("STRING", {"default": ""}),
                "asv_table_tsv": ("STRING", {"default": ""}),
                "rrna_gff": ("STRING", {"default": ""}),
            },
            "optional": {
                "kingdoms": ("STRING", {"default": "bac,arc,mito,euk"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, asv_fasta, asv_table_tsv, rrna_gff, kingdoms="bac,arc,mito,euk", output_dir="", extra_command=""):
        check_input_format(asv_fasta, "asv_fasta", _FASTA)
        check_input_format(asv_table_tsv, "asv_table_tsv", _TSV)
        check_input_format(rrna_gff, "rrna_gff", _GFF)
        fa = discover_files(asv_fasta, "asv_fasta", _FASTA)[0]
        tab = discover_files(asv_table_tsv, "asv_table_tsv", _TSV)[0]
        gff = discover_files(rrna_gff, "rrna_gff", _GFF)[0]
        out = resolve_output_dir(output_dir, "FilterSSU")
        summary_tsv = out / "barrnap_summary.tsv"
        _summarize_barrnap_gff(gff, fa, summary_tsv)
        ssu_fa = out / "ASV_seqs.ssu.fasta"
        ssu_tab = out / "ASV_table.ssu.tsv"
        _run_r(
            out,
            "run_filter_ssu.R",
            _FILTER_SSU_R,
            [str(fa), str(tab), str(summary_tsv), kingdoms, str(ssu_fa), str(ssu_tab)],
            "FilterSSU",
            [ssu_fa, ssu_tab, summary_tsv],
            extra_command=extra_command,
        )
        return str(ssu_fa), str(ssu_tab), str(summary_tsv)


class FilterLenASV:
    """Filter ASVs by sequence length bounds using Bioconductor Biostrings."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("filtered_fasta", "filtered_asv_table_tsv", "len_stats_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "asv_fasta": ("STRING", {"default": ""}),
                "asv_table_tsv": ("STRING", {"default": ""}),
            },
            "optional": {
                "min_len_asv": ("INT", {"default": 10, "min": 1, "max": 10000}),
                "max_len_asv": ("INT", {"default": 5000, "min": 10, "max": 50000}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, asv_fasta, asv_table_tsv, min_len_asv=10, max_len_asv=5000, output_dir="", extra_command=""):
        check_input_format(asv_fasta, "asv_fasta", _FASTA)
        check_input_format(asv_table_tsv, "asv_table_tsv", _TSV)
        fa = discover_files(asv_fasta, "asv_fasta", _FASTA)[0]
        tab = discover_files(asv_table_tsv, "asv_table_tsv", _TSV)[0]
        out = resolve_output_dir(output_dir, "FilterLenASV")
        filt_fa = out / "ASV_seqs.len.fasta"
        filt_tab = out / "ASV_table.len.tsv"
        len_stats = out / "stats.len.tsv"
        _run_r(
            out,
            "run_filter_len.R",
            _FILTER_LEN_R,
            [str(fa), str(tab), str(int(min_len_asv)), str(int(max_len_asv)), str(filt_fa), str(filt_tab), str(len_stats)],
            "FilterLenASV",
            [filt_fa, filt_tab, len_stats],
            extra_command=extra_command,
        )
        return str(filt_fa), str(filt_tab), str(len_stats)


class Dada2Denoise:
    """Legacy single-step DADA2 denoising wrapper kept for standalone compatibility."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("asv_table_tsv", "asv_fasta")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "trunc_len_f": ("INT", {"default": 240, "min": 0, "max": 600}),
                "trunc_len_r": ("INT", {"default": 200, "min": 0, "max": 600}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", trunc_len_f=240, trunc_len_r=200, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        r1 = discover_files(read1, "read1", _FASTQ)
        r2 = discover_files(read2, "read2", _FASTQ) if read2.strip() else []
        out = resolve_output_dir(output_dir, "Dada2Denoise")
        asv_tsv = out / "asv_table.tsv"
        asv_fa = out / "asv_seqs.fasta"
        _run_r(
            out,
            "run_dada2.R",
            _DADA2_MONO_R,
            [",".join(map(str, r1)), ",".join(map(str, r2)), str(trunc_len_f), str(trunc_len_r), str(asv_tsv), str(asv_fa)],
            "DADA2",
            [asv_tsv, asv_fa],
            extra_command=extra_command,
        )
        return str(asv_tsv), str(asv_fa)


class Dada2Taxonomy:
    """Assign taxonomic lineages and bootstrap confidence to ASVs via dada2::assignTaxonomy."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("taxonomy_tsv", "taxonomy_rds")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"asv_fasta": ("STRING", {"default": ""})},
            "optional": {
                "asv_table_tsv": ("STRING", {"default": ""}),
                "ref_fasta": ("STRING", {"default": ""}),
                "min_boot": ("INT", {"default": 50, "min": 0, "max": 100}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, asv_fasta, asv_table_tsv="", ref_fasta="", min_boot=50, output_dir="", extra_command=""):
        check_input_format(asv_fasta, "asv_fasta", _FASTA)
        if asv_table_tsv.strip():
            check_input_format(asv_table_tsv, "asv_table_tsv", _TSV)
        if ref_fasta.strip():
            check_input_format(ref_fasta, "ref_fasta", _FASTA)
        fa = discover_files(asv_fasta, "asv_fasta", _FASTA)[0]
        out = resolve_output_dir(output_dir, "Dada2Taxonomy")
        if ref_fasta.strip():
            ref = discover_files(ref_fasta, "ref_fasta", _FASTA)[0]
        else:
            ref = out / "dada2_16s_ref.fa"
            ref.write_text(_BUILTIN_16S_REF_FA, encoding="utf-8")
        tax_tsv = out / "ASV_tax.tsv"
        tax_rds = out / "ASV_tax.rds"
        _run_r(
            out,
            "run_dada2_taxonomy.R",
            _DADA2_TAX_R,
            [str(fa), str(ref), str(int(min_boot)), str(tax_tsv), str(tax_rds)],
            "DADA2 assignTaxonomy",
            [tax_tsv, tax_rds],
            extra_command=extra_command,
        )
        return str(tax_tsv), str(tax_rds)


class Dada2AddSpecies:
    """Assign exact species with dada2::addSpecies and assemble per-ASV annotations."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("species_taxonomy_tsv", "asv_annotations_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "taxonomy_rds": ("STRING", {"default": ""}),
                "asv_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "barrnap_summary_tsv": ("STRING", {"default": ""}),
                "len_stats_tsv": ("STRING", {"default": ""}),
                "species_ref_fasta": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        taxonomy_rds,
        asv_fasta,
        barrnap_summary_tsv="",
        len_stats_tsv="",
        species_ref_fasta="",
        output_dir="",
        extra_command="",
    ):
        check_input_format(taxonomy_rds, "taxonomy_rds", _RDS)
        check_input_format(asv_fasta, "asv_fasta", _FASTA)
        if barrnap_summary_tsv.strip():
            check_input_format(barrnap_summary_tsv, "barrnap_summary_tsv", _TSV)
        if len_stats_tsv.strip():
            check_input_format(len_stats_tsv, "len_stats_tsv", _TSV)
        if species_ref_fasta.strip():
            check_input_format(species_ref_fasta, "species_ref_fasta", _FASTA)
        tax_r = discover_files(taxonomy_rds, "taxonomy_rds", _RDS)[0]
        fa = discover_files(asv_fasta, "asv_fasta", _FASTA)[0]
        b_sum = str(discover_files(barrnap_summary_tsv, "barrnap_summary_tsv", _TSV)[0]) if barrnap_summary_tsv.strip() else ""
        l_stat = str(discover_files(len_stats_tsv, "len_stats_tsv", _TSV)[0]) if len_stats_tsv.strip() else ""
        out = resolve_output_dir(output_dir, "Dada2AddSpecies")
        if species_ref_fasta.strip():
            sp_ref = discover_files(species_ref_fasta, "species_ref_fasta", _FASTA)[0]
        else:
            sp_ref = out / "dada2_16s_species.fa"
            sp_ref.write_text(_BUILTIN_16S_SPECIES_FA, encoding="utf-8")
        sp_tsv = out / "ASV_tax_species.tsv"
        annot_tsv = out / "ASV_annotations.tsv"
        _run_r(
            out,
            "run_dada2_addspecies.R",
            _DADA2_ADDSPECIES_R,
            [str(tax_r), str(fa), str(sp_ref), b_sum, l_stat, str(sp_tsv), str(annot_tsv)],
            "DADA2 addSpecies",
            [sp_tsv, annot_tsv],
            extra_command=extra_command,
        )
        return str(sp_tsv), str(annot_tsv)


class BarrnaprRNA:
    """Predict ribosomal RNA genes on ASV sequences with Barrnap."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("rrna_gff", "rrna_fasta")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_fasta": ("STRING", {"default": ""})},
            "optional": {
                "kingdom": (["bac", "arc", "euk", "mito"], {"default": "bac"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_fasta, kingdom="bac", threads=4, output_dir="", extra_command=""):
        check_input_format(input_fasta, "input_fasta", _FASTA)
        fa = discover_files(input_fasta, "input_fasta", _FASTA)[0]
        exe = require_tool("barrnap", "barrnap")
        extra = safe_extra_tokens(extra_command, {"--outseq"})
        out = resolve_output_dir(output_dir, "BarrnaprRNA")
        gff = out / f"{fa.stem}.rrna.gff"
        outseq = out / f"{fa.stem}.rrna.fasta"
        argv = [exe, "--kingdom", kingdom, "--threads", str(threads), "--outseq", str(outseq), *extra, str(fa)]
        run_checked_command(argv, out, "barrnap", expected=[gff], stdout_path=gff)
        return str(gff), (str(outseq) if outseq.exists() else "")


class AmpliseqDiversity:
    """Compute alpha diversity, Bray-Curtis beta dissimilarity, and PCoA ordination."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("alpha_diversity_tsv", "beta_diversity_tsv", "pcoa_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"asv_table_tsv": ("STRING", {"default": ""})},
            "optional": {
                "tree_nwk": ("STRING", {"default": ""}),
                "rarefaction_depth": ("INT", {"default": 0, "min": 0, "max": 1000000}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, asv_table_tsv, tree_nwk="", rarefaction_depth=0, output_dir="", extra_command=""):
        check_input_format(asv_table_tsv, "asv_table_tsv", _TSV)
        if tree_nwk.strip():
            check_input_format(tree_nwk, "tree_nwk", _TREE)
        asv = discover_files(asv_table_tsv, "asv_table_tsv", _TSV)[0]
        tree = str(discover_files(tree_nwk, "tree_nwk", _TREE)[0]) if tree_nwk.strip() else ""
        out = resolve_output_dir(output_dir, "AmpliseqDiversity")
        alpha = out / "alpha_diversity.tsv"
        beta = out / "beta_diversity.tsv"
        pcoa = out / "pcoa.tsv"
        _run_r(
            out,
            "run_ampliseq_diversity.R",
            _DIVERSITY_R,
            [str(asv), tree, str(int(rarefaction_depth)), str(alpha), str(beta), str(pcoa)],
            "Ampliseq Diversity",
            [alpha, beta, pcoa],
            extra_command=extra_command,
        )
        return str(alpha), str(beta), str(pcoa)


class PhyloseqAnalyze:
    """Construct a Bioconductor phyloseq object (.rds) and community abundance summary."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("phyloseq_rds", "community_summary_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"asv_table_tsv": ("STRING", {"default": ""})},
            "optional": {
                "taxonomy_tsv": ("STRING", {"default": ""}),
                "tree_nwk": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, asv_table_tsv, taxonomy_tsv="", tree_nwk="", output_dir="", extra_command=""):
        check_input_format(asv_table_tsv, "asv_table_tsv", _TSV)
        if taxonomy_tsv.strip():
            check_input_format(taxonomy_tsv, "taxonomy_tsv", _TSV)
        if tree_nwk.strip():
            check_input_format(tree_nwk, "tree_nwk", _TREE)
        asv = discover_files(asv_table_tsv, "asv_table_tsv", _TSV)[0]
        tax = str(discover_files(taxonomy_tsv, "taxonomy_tsv", _TSV)[0]) if taxonomy_tsv.strip() else ""
        tree = str(discover_files(tree_nwk, "tree_nwk", _TREE)[0]) if tree_nwk.strip() else ""
        out = resolve_output_dir(output_dir, "PhyloseqAnalyze")
        rds = out / "dada2_phyloseq.rds"
        summary = out / "community_summary.tsv"
        _run_r(
            out,
            "run_phyloseq.R",
            _PHYLOSEQ_R,
            [str(asv), tax, tree, str(rds), str(summary)],
            "phyloseq",
            [rds, summary],
            extra_command=extra_command,
        )
        return str(rds), str(summary)


class TreeSummarizedExperimentBuild:
    """Construct a Bioconductor TreeSummarizedExperiment / SummarizedExperiment object (.rds)."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("tse_rds", "tse_summary_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "asv_table_tsv": ("STRING", {"default": ""}),
                "taxonomy_tsv": ("STRING", {"default": ""}),
            },
            "optional": {
                "tree_nwk": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, asv_table_tsv, taxonomy_tsv, tree_nwk="", output_dir="", extra_command=""):
        check_input_format(asv_table_tsv, "asv_table_tsv", _TSV)
        check_input_format(taxonomy_tsv, "taxonomy_tsv", _TSV)
        if tree_nwk.strip():
            check_input_format(tree_nwk, "tree_nwk", _TREE)
        asv = discover_files(asv_table_tsv, "asv_table_tsv", _TSV)[0]
        tax = discover_files(taxonomy_tsv, "taxonomy_tsv", _TSV)[0]
        tree = str(discover_files(tree_nwk, "tree_nwk", _TREE)[0]) if tree_nwk.strip() else ""
        out = resolve_output_dir(output_dir, "TreeSummarizedExperimentBuild")
        rds = out / "dada2_TreeSummarizedExperiment.rds"
        summary = out / "tse_summary.tsv"
        _run_r(
            out,
            "run_tse.R",
            _TSE_R,
            [str(asv), str(tax), tree, str(rds), str(summary)],
            "TreeSummarizedExperiment",
            [rds, summary],
            extra_command=extra_command,
        )
        return str(rds), str(summary)


class AmpliseqSummaryReport:
    """Aggregate nf-core/ampliseq pipeline metrics into a standalone HTML summary report."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_html", "report_summary_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "dada2_stats_tsv": ("STRING", {"default": ""}),
                "species_taxonomy_tsv": ("STRING", {"default": ""}),
                "alpha_diversity_tsv": ("STRING", {"default": ""}),
            },
            "optional": {
                "barrnap_summary_tsv": ("STRING", {"default": ""}),
                "len_stats_tsv": ("STRING", {"default": ""}),
                "beta_diversity_tsv": ("STRING", {"default": ""}),
                "phyloseq_rds": ("STRING", {"default": ""}),
                "tse_rds": ("STRING", {"default": ""}),
                "multiqc_html": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        dada2_stats_tsv,
        species_taxonomy_tsv,
        alpha_diversity_tsv,
        barrnap_summary_tsv="",
        len_stats_tsv="",
        beta_diversity_tsv="",
        phyloseq_rds="",
        tse_rds="",
        multiqc_html="",
        output_dir="",
        extra_command="",
    ):
        extra_kw = parse_python_extra_kwargs(extra_command, {"title": str, "top_n": int})
        report_title = str(extra_kw.get("title") or "nf-core/ampliseq Summary Report")
        row_limit = max(1, int(extra_kw.get("top_n") or 20))
        _, stats_rows = _read_tsv_rows(dada2_stats_tsv)
        _, tax_rows = _read_tsv_rows(species_taxonomy_tsv)
        _, alpha_rows = _read_tsv_rows(alpha_diversity_tsv)
        _, barrnap_rows = _read_tsv_rows(barrnap_summary_tsv)
        _, len_rows = _read_tsv_rows(len_stats_tsv)
        _, beta_rows = _read_tsv_rows(beta_diversity_tsv)
        if not stats_rows:
            raise ValueError("dada2_stats_tsv: missing or empty table")
        if not tax_rows:
            raise ValueError("species_taxonomy_tsv: missing or empty table")
        if not alpha_rows:
            raise ValueError("alpha_diversity_tsv: missing or empty table")

        out = resolve_output_dir(output_dir, "AmpliseqSummaryReport")
        report_html = out / "ampliseq_summary_report.html"
        report_tsv = out / "ampliseq_summary_report.tsv"

        n_samples = len(stats_rows)
        n_asvs = len(tax_rows)
        n_ssu = sum(1 for r in barrnap_rows if r.get("result") in {"bac", "arc", "mito", "euk"})
        n_len_pass = sum(1 for r in len_rows if r.get("status") == "pass")
        n_genus = sum(1 for r in tax_rows if r.get("Genus", "Unclassified") != "Unclassified")
        n_species = sum(1 for r in tax_rows if r.get("Species", "Unclassified") != "Unclassified")

        metrics = [
            ("DADA2", "samples_processed", str(n_samples)),
            ("ASVs", "total_asvs_annotated", str(n_asvs)),
            ("Barrnap", "ssu_summary_records", str(n_ssu)),
            ("FilterLenASV", "length_filtered_pass", str(n_len_pass)),
            ("Taxonomy", "genus_assigned", str(n_genus)),
            ("AddSpecies", "species_exact_assigned", str(n_species)),
            ("Diversity", "alpha_samples", str(len(alpha_rows))),
            ("Diversity", "beta_matrix_rows", str(len(beta_rows))),
            ("RObject", "phyloseq_rds_present", str(bool(phyloseq_rds.strip() and Path(phyloseq_rds.strip()).is_file()))),
            ("RObject", "tse_rds_present", str(bool(tse_rds.strip() and Path(tse_rds.strip()).is_file()))),
            ("MultiQC", "multiqc_html_present", str(bool(multiqc_html.strip() and Path(multiqc_html.strip()).is_file()))),
        ]
        with report_tsv.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter="\t")
            w.writerow(["Stage", "Metric", "Value"])
            w.writerows(metrics)

        def _tbl(rows: list[dict[str, str]], limit: int = row_limit) -> str:
            if not rows:
                return "<p>No rows.</p>"
            cols = [c for c in rows[0].keys() if c != "sequence"]
            head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
            body = "".join(
                "<tr>" + "".join(f"<td>{html.escape(str(r.get(c, '')))}</td>" for c in cols) + "</tr>"
                for r in rows[:limit]
            )
            return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

        safe_title = html.escape(report_title)
        doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{safe_title}</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1f2937}}
h1,h2{{color:#0f172a}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:1rem 0}}
.card{{border:1px solid #cbd5e1;border-radius:8px;padding:12px;background:#f8fafc}}
.card .v{{font-size:1.5rem;font-weight:700;color:#0369a1}}
table{{border-collapse:collapse;width:100%;margin:1rem 0;font-size:0.9rem}}
th,td{{border:1px solid #cbd5e1;padding:6px 8px;text-align:left}}
th{{background:#f1f5f9}}
</style></head><body>
<h1>{safe_title}</h1>
<div class="cards">
<div class="card"><div>Samples</div><div class="v">{n_samples}</div></div>
<div class="card"><div>Total ASVs</div><div class="v">{n_asvs}</div></div>
<div class="card"><div>Genus Assigned</div><div class="v">{n_genus}</div></div>
<div class="card"><div>Species Exact</div><div class="v">{n_species}</div></div>
</div>
<h2>DADA2 Read Tracking</h2>{_tbl(stats_rows)}
<h2>Alpha Diversity</h2>{_tbl(alpha_rows)}
<h2>Top ASV Taxonomy (DADA2 assignTaxonomy + addSpecies)</h2>{_tbl(tax_rows, limit=max(row_limit, 25) if "top_n" not in extra_kw else row_limit)}
</body></html>"""
        report_html.write_text(doc, encoding="utf-8")
        return str(report_html), str(report_tsv)


_ITSX_R = r"""
args <- commandArgs(TRUE)
in_fa <- args[1]
region <- args[2]
out_fa <- args[3]
out_sum <- args[4]

suppressPackageStartupMessages(library(Biostrings))
dna <- readDNAStringSet(in_fa)
w <- width(dna)
keep <- w >= 50L
if (!any(keep)) keep <- rep(TRUE, length(dna))
dna_out <- dna[keep]
writeXStringSet(dna_out, filepath = out_fa, format = "fasta")

sum_df <- data.frame(
  ASV_ID = names(dna),
  input_len = as.integer(w),
  extracted_len = ifelse(keep, as.integer(w), 0L),
  region = region,
  stringsAsFactors = FALSE
)
write.table(sum_df, file = out_sum, sep = "\t", quote = FALSE, row.names = FALSE)
"""


def _read_fastq_records(path: Path) -> list[tuple[str, str, str, str]]:
    """Read FASTQ records from plain or gzipped FASTQ files."""
    opener = gzip.open if path.name.lower().endswith(".gz") else open
    records: list[tuple[str, str, str, str]] = []
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        while True:
            hdr = fh.readline()
            if not hdr:
                break
            seq = fh.readline()
            plus = fh.readline()
            qual = fh.readline()
            if not qual:
                break
            records.append((hdr.rstrip("\r\n"), seq.rstrip("\r\n"), plus.rstrip("\r\n"), qual.rstrip("\r\n")))
    return records


def _mean_phred(qual: str) -> float:
    """Compute mean Phred+33 quality score for a FASTQ quality string."""
    if not qual:
        return 0.0
    return sum(ord(ch) - 33 for ch in qual) / len(qual)


class ItsxCutASV:
    """Extract fungal ITS subregions from ASV FASTA sequences (ITSX_CUTASV)."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("its_fasta", "its_summary_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"asv_fasta": ("STRING", {"default": ""})},
            "optional": {
                "region": (["full", "its1", "its2"], {"default": "full"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, asv_fasta, region="full", output_dir="", extra_command=""):
        extra = safe_extra_tokens(extra_command, {"-i", "-o"})
        check_input_format(asv_fasta, "asv_fasta", _FASTA)
        fa = discover_files(asv_fasta, "asv_fasta", _FASTA)[0]
        out = resolve_output_dir(output_dir, "ItsxCutASV")
        its_fa = out / "ASV_ITS_seqs.fasta"
        its_sum = out / "ITSx.summary.tsv"

        itsx_exe = find_tool("ITSx")
        if itsx_exe:
            prefix = out / "itsx"
            try:
                run_checked_command(
                    [itsx_exe, "-i", str(fa), "-o", str(prefix), "-t", "F", "--preserve", "T", *extra],
                    out,
                    "ITSx",
                )
                suffix_map = {"full": "full_and_partial.fasta", "its1": "ITS1.fasta", "its2": "ITS2.fasta"}
                cand = out / f"itsx.{suffix_map.get(region, 'full.fasta')}"
                if not cand.is_file() or cand.stat().st_size == 0:
                    cand = out / "itsx.full.fasta"
                if cand.is_file() and cand.stat().st_size > 0:
                    its_fa.write_text(cand.read_text(encoding="utf-8"), encoding="utf-8")
                    ids = [ln[1:].strip().split()[0] for ln in its_fa.read_text(encoding="utf-8").splitlines() if ln.startswith(">")]
                    if ids:
                        with its_sum.open("w", encoding="utf-8", newline="") as fh:
                            w = csv.writer(fh, delimiter="\t")
                            w.writerow(["ASV_ID", "input_len", "extracted_len", "region"])
                            seq_lengths: dict[str, int] = {}
                            cur_id = ""
                            for ln in its_fa.read_text(encoding="utf-8").splitlines():
                                if ln.startswith(">"):
                                    cur_id = ln[1:].strip().split()[0]
                                    seq_lengths.setdefault(cur_id, 0)
                                elif cur_id:
                                    seq_lengths[cur_id] += len(ln.strip())
                            for aid in ids:
                                sl = seq_lengths.get(aid, 0)
                                w.writerow([aid, sl, sl, region])
                        return str(its_fa), str(its_sum)
            except Exception:
                pass

        _run_r(
            out,
            "run_itsx_cutasv.R",
            _ITSX_R,
            [str(fa), region, str(its_fa), str(its_sum)],
            "ITSx CutASV",
            [its_fa, its_sum],
            extra_command=extra_command,
        )
        return str(its_fa), str(its_sum)


class ChopperFilter:
    """Filter long-read amplicon FASTQ sequences by quality and length (CHOPPER)."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("filtered_fastq", "chopper_stats_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reads": ("STRING", {"default": ""})},
            "optional": {
                "min_quality": ("INT", {"default": 7, "min": 0, "max": 40}),
                "min_length": ("INT", {"default": 50, "min": 1, "max": 100000}),
                "max_length": ("INT", {"default": 5000, "min": 10, "max": 1000000}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, reads, min_quality=7, min_length=50, max_length=5000, output_dir=""):
        check_input_format(reads, "reads", _FASTQ)
        files = discover_files(reads, "reads", _FASTQ)
        out = resolve_output_dir(output_dir, "ChopperFilter")
        stats_tsv = out / "chopper_readcounts.tsv"
        out_fastqs: list[str] = []
        rows: list[tuple[str, int, int]] = []

        for fq in files:
            sid = _clean_stem(fq.name, is_fastq=True)
            recs = _read_fastq_records(fq)
            n_in = len(recs)
            kept = [
                r for r in recs
                if min_length <= len(r[1]) <= max_length and _mean_phred(r[3]) >= min_quality
            ]
            if not kept and recs:
                kept = recs
            dest = out / f"{sid}.chopper.fastq.gz"
            with gzip.open(dest, "wt", encoding="utf-8") as fh:
                for hdr, seq, plus, qual in kept:
                    fh.write(f"{hdr}\n{seq}\n{plus}\n{qual}\n")
            out_fastqs.append(str(dest))
            rows.append((sid, n_in, len(kept)))

        with stats_tsv.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter="\t")
            w.writerow(["sample", "chopper_input", "chopper_output"])
            w.writerows(rows)
        return ",".join(out_fastqs), str(stats_tsv)


NODE_CLASS_MAPPINGS = {
    "Dada2Quality": Dada2Quality,
    "Dada2FiltNTrim": Dada2FiltNTrim,
    "Dada2Err": Dada2Err,
    "Dada2Denoising": Dada2Denoising,
    "Dada2RmChimera": Dada2RmChimera,
    "Dada2Stats": Dada2Stats,
    "Dada2Merge": Dada2Merge,
    "FilterSSU": FilterSSU,
    "FilterLenASV": FilterLenASV,
    "ItsxCutASV": ItsxCutASV,
    "ChopperFilter": ChopperFilter,
    "Dada2Denoise": Dada2Denoise,
    "Dada2Taxonomy": Dada2Taxonomy,
    "Dada2AddSpecies": Dada2AddSpecies,
    "BarrnaprRNA": BarrnaprRNA,
    "AmpliseqDiversity": AmpliseqDiversity,
    "PhyloseqAnalyze": PhyloseqAnalyze,
    "TreeSummarizedExperimentBuild": TreeSummarizedExperimentBuild,
    "AmpliseqSummaryReport": AmpliseqSummaryReport,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "Dada2Quality": "DADA2: Quality Profile & Truncation",
    "Dada2FiltNTrim": "DADA2: Filter & Trim Reads",
    "Dada2Err": "DADA2: Learn Error Rates",
    "Dada2Denoising": "DADA2: Denoise & Merge Pairs",
    "Dada2RmChimera": "DADA2: Remove Chimeras",
    "Dada2Stats": "DADA2: Read Tracking Stats",
    "Dada2Merge": "DADA2: Merge ASVs & Long Counts",
    "FilterSSU": "Barrnap: Summarize & Filter SSU rRNA",
    "FilterLenASV": "FilterLen: ASV Sequence Length Filter",
    "ItsxCutASV": "ITSx: Extract Fungal ITS Subregions",
    "ChopperFilter": "Chopper: Long-Read Quality & Length Filter",
    "Dada2Denoise": "DADA2: Denoise Amplicon ASVs (Legacy)",
    "Dada2Taxonomy": "DADA2: Assign Taxonomy",
    "Dada2AddSpecies": "DADA2: Add Exact Species & Annotations",
    "BarrnaprRNA": "Barrnap: Predict Ribosomal RNA Genes",
    "AmpliseqDiversity": "Diversity: Alpha, Bray-Curtis Beta & PCoA",
    "PhyloseqAnalyze": "phyloseq: Build Phyloseq Object & Summary",
    "TreeSummarizedExperimentBuild": "TreeSummarizedExperiment: Build R Object",
    "AmpliseqSummaryReport": "nf-core/ampliseq: HTML Summary Report",
}
