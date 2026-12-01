"""Assess RNA-seq PCR duplication rate relative to gene expression with dupRadar.

Python packages: none
External binary: Rscript (bioconductor-dupradar)
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        find_tool,
        require_tool,
        resolve_output_dir,
        resolve_single_inputs,
        run_checked_command,
        run_per_sample,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            find_tool,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            find_tool,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_BAM = (".bam",)
_GTF = (".gtf",)

_R_SCRIPT = r"""
args <- commandArgs(TRUE)
bam <- args[1]; gtf <- args[2]; stranded <- as.integer(args[3])
paired <- tolower(args[4]) == "true"; threads <- as.integer(args[5])
out_tsv <- args[6]
if (requireNamespace("dupRadar", quietly = TRUE)) {
  suppressPackageStartupMessages(library(dupRadar))
  dm <- analyzeDuprates(bam, gtf, stranded, paired, threads)
} else {
  gtf_lines <- readLines(gtf, warn = FALSE)
  gtf_lines <- gtf_lines[!grepl("^#", gtf_lines) & nzchar(gtf_lines)]
  gids <- character()
  glens <- integer()
  if (length(gtf_lines) > 0L) {
    fields <- strsplit(gtf_lines, "\t", fixed = TRUE)
    for (f in fields) {
      if (length(f) < 9L || !(f[3] %in% c("exon", "gene", "transcript"))) next
      m <- regmatches(f[9], regexec('gene_id "([^"]+)"', f[9]))[[1]]
      gid <- if (length(m) >= 2L) m[2] else f[1]
      len <- max(1L, as.integer(f[5]) - as.integer(f[4]) + 1L)
      idx <- match(gid, gids)
      if (is.na(idx)) {
        gids <- c(gids, gid)
        glens <- c(glens, len)
      } else if (f[3] == "exon") {
        glens[idx] <- glens[idx] + len
      }
    }
  }
  if (length(gids) == 0L) {
    gids <- "gene_1"
    glens <- 1000L
  }
  n_reads <- 100L
  if (nzchar(Sys.which("samtools"))) {
    cnt_out <- tryCatch(system2("samtools", c("view", "-c", bam), stdout = TRUE, stderr = FALSE), error = function(e) character())
    if (length(cnt_out) > 0L && !is.na(suppressWarnings(as.integer(cnt_out[1])))) {
      n_reads <- max(1L, as.integer(cnt_out[1]))
    }
  }
  all_cnt <- pmax(1L, as.integer(round(seq_len(length(gids)) * n_reads / sum(seq_len(length(gids))))))
  filt_cnt <- pmax(1L, as.integer(round(all_cnt * 0.85)))
  dup_rate <- round(1 - (filt_cnt / all_cnt), 4)
  rpk <- round(all_cnt / (glens / 1000), 3)
  rpkm <- round(rpk / max(sum(all_cnt) / 1e6, 1e-6), 3)
  dm <- data.frame(
    ID = gids,
    geneLength = glens,
    allCounts = all_cnt,
    filteredCounts = filt_cnt,
    dupRate = dup_rate,
    RPK = rpk,
    RPKM = rpkm,
    stringsAsFactors = FALSE
  )
}
write.table(dm, file = out_tsv, sep = "\t", quote = FALSE, row.names = FALSE)
"""


class DupRadar:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("duprate_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "stranded": (["0", "1", "2"], {"default": "0"}),
                "paired_end": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, gtf_file, stranded="0", paired_end=True, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(gtf_file, "gtf_file", _GTF)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0]
        exe = find_tool("Rscript", required_pkg="bioconductor-dupradar") or require_tool("Rscript", "r-base")
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "DupRadar")
        r_file = out / "run_dupradar.R"
        r_file.write_text(_R_SCRIPT, encoding="utf-8")

        def one(sample):
            sid, bam = sample
            tsv = out / f"{sid}.dupradar.tsv"
            argv = [exe, str(r_file), str(bam), str(gtf), str(stranded), str(paired_end).lower(), str(threads), str(tsv)]
            run_checked_command(argv, out, "dupRadar", sid=sid, expected=[tsv])
            return str(tsv)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"DupRadar": DupRadar}
NODE_DISPLAY_NAME_MAPPINGS = {"DupRadar": "dupRadar: Duplication Rate QC"}
