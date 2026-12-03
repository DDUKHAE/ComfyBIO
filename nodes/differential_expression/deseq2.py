"""Fit DESeq2 differential expression models and export results and normalization factors.

Python packages: none
External binary: bioconductor-deseq2 (Rscript)
"""

import csv
import gzip
import json
import math
from pathlib import Path

try:
    from ..common import check_input_format, find_tool, record_command, run_tool, scan_directory
    from ..quantification.salmon import _out
except (ImportError, ValueError):
    try:
        from .common import check_input_format, find_tool, record_command, run_tool, scan_directory
        from .salmon import _out
    except (ImportError, ValueError):
        from nodes.common import check_input_format, find_tool, record_command, run_tool, scan_directory
        from nodes.salmon import _out

_R_SCRIPT = r'''
a <- commandArgs(TRUE)
suppressPackageStartupMessages(library(DESeq2))
read_tab <- function(p) {
    sep <- if (endsWith(tolower(p), ".csv") || endsWith(tolower(p), ".csv.gz")) "," else "\t"
    read.table(p, header=TRUE, sep=sep, check.names=FALSE, stringsAsFactors=FALSE,
               row.names=1, comment.char="", quote="\"")
}
manifest <- read.delim(a[1], stringsAsFactors=FALSE)
cts <- lapply(manifest$counts, read_tab)
if (any(!vapply(cts, function(x) identical(rownames(x), rownames(cts[[1]])), logical(1))))
    stop("count_matrix_csv: gene ids/order must match across matrices")
cts <- lapply(cts, function(x) {
    num_cols <- vapply(x, is.numeric, logical(1))
    if (any(!num_cols)) x[, num_cols, drop=FALSE] else x
})
cts <- as.matrix(do.call(cbind, cts))
metadata <- lapply(unique(manifest$metadata), read_tab)
if (anyDuplicated(unlist(lapply(metadata, rownames)))) stop("sample_metadata_csv: duplicate sample ids across metadata files")
meta <- do.call(rbind, metadata)
if (anyDuplicated(colnames(cts)) || anyDuplicated(rownames(meta))) stop("Duplicate sample ids")
if (any(!nzchar(colnames(cts))) || any(grepl("[.,]", colnames(cts)))) stop("Sample ids must be nonempty and contain neither '.' nor ','")
if (!setequal(colnames(cts), rownames(meta))) stop("sample_metadata_csv: sample ids must match count columns exactly")
meta <- meta[colnames(cts), , drop=FALSE]
condition <- a[3]
covars <- if (nzchar(a[9])) strsplit(a[9], ",", fixed=TRUE)[[1]] else character()
variables <- c(covars, condition)
if (any(!variables %in% colnames(meta))) stop(paste("Metadata missing design columns:", paste(setdiff(variables, colnames(meta)), collapse=", ")))
for (v in variables) {
    if (anyNA(meta[[v]])) stop(paste("Metadata contains NA:", v))
    if (is.character(meta[[v]])) meta[[v]] <- factor(meta[[v]])
}
meta[[condition]] <- factor(meta[[condition]])
if (!all(c(a[4], a[5]) %in% levels(meta[[condition]]))) stop("contrast_reference / contrast_target: select levels present in condition_col")
meta[[condition]] <- relevel(meta[[condition]], ref=a[4])
if (!is.numeric(cts) || anyNA(cts) || any(!is.finite(cts)) || any(cts < 0)) stop("count_matrix_csv: counts must be finite nonnegative numbers")
# Estimated fragment counts from tximport are rounded as in DESeqDataSetFromTximport.
cts <- round(cts)
design <- reformulate(variables)
rds <- file.path(dirname(manifest$counts), "tximport.rds")
from_txi <- basename(manifest$counts) == "gene_counts.tsv" & file.exists(rds)
if (a[13] == "TRUE" && any(from_txi) && !all(from_txi)) stop("count_matrix_csv: do not mix tximport matrices and standalone matrices; select use_tximport=False to use counts only")
if (a[13] == "TRUE" && all(from_txi)) {
    tx <- lapply(rds, readRDS)
    kinds <- vapply(tx, function(x) x$countsFromAbundance, character(1))
    if (length(unique(kinds)) != 1) stop("count_matrix_csv: tximport matrices must use the same countsFromAbundance")
    lens <- do.call(cbind, lapply(tx, function(x) x$length))
    if (!identical(dimnames(lens), dimnames(cts))) stop("count_matrix_csv: tximport.rds gene/sample ids disagree with matrix")
    if (kinds[1] == "no") {
        bad <- !is.finite(lens) | lens <= 0
        if (any(bad)) {
            examples <- which(bad, arr.ind=TRUE)
            examples <- head(examples, 5)
            stop(paste0("tximport length correction requires finite positive lengths: ",
                sum(rowSums(bad) > 0), " genes affected; examples (gene/sample): ",
                paste(paste(rownames(lens)[examples[,1]], colnames(lens)[examples[,2]], sep="/"), collapse=", "),
                ". Select use_tximport=False to analyze rounded counts without length correction, or correct the upstream lengths."))
        }
    }
    dds <- DESeqDataSetFromTximport(list(counts=cts, abundance=cts, length=lens,
        countsFromAbundance=kinds[1]), meta, design)
} else dds <- DESeqDataSetFromMatrix(cts, meta, design)
extra <- eval(parse(text=paste0("list(", a[12], ")")), envir=baseenv())
if (length(extra) && (is.null(names(extra)) || anyDuplicated(names(extra)) || any(!names(extra) %in% c("deseq", "results"))))
    stop("extra_command: use deseq=list(...) and/or results=list(...) native named arguments")
validate <- function(opts, fun, reserved) {
    if (is.null(opts)) return(list())
    if (!is.list(opts) || is.null(names(opts)) || any(!nzchar(names(opts))) || anyDuplicated(names(opts)) ||
        any(!names(opts) %in% names(formals(fun))) || any(names(opts) %in% reserved))
        stop("extra_command: unknown, duplicate or widget-managed argument")
    opts
}
threads <- as.integer(a[11])
bp <- if (threads == 1) BiocParallel::SerialParam() else BiocParallel::SnowParam(threads, type="SOCK", RNGseed=1)
dopts <- list(object=dds, fitType=a[8], sfType=a[10], parallel=threads>1, BPPARAM=bp)
if (!"sfType" %in% names(formals(DESeq))) {
    # DESeq2 1.12.4 estimates ratio size factors internally without sfType.
    if (a[10] != "ratio") stop("sf_type: this DESeq2 version supports only ratio; use a newer DESeq2 for other methods")
    dopts$sfType <- NULL
}
dds <- do.call(DESeq, c(dopts, validate(extra$deseq, DESeq, names(dopts))))
ropts <- list(object=dds, contrast=c(condition,a[5],a[4]), alpha=as.numeric(a[6]),
              lfcThreshold=as.numeric(a[7]), parallel=threads>1, BPPARAM=bp)
res <- as.data.frame(do.call(results, c(ropts, validate(extra$results, results, c(names(ropts), "name", "format", "tidy")))))
write.csv(data.frame(gene_id=rownames(res),res,check.names=FALSE), file.path(a[2],"deseq2_results.csv"), row.names=FALSE)
write.csv(data.frame(gene_id=rownames(dds),counts(dds,normalized=TRUE),check.names=FALSE), file.path(a[2],"normalized_counts.csv"), row.names=FALSE)
sf <- sizeFactors(dds)
if (is.null(sf)) {
    lengths <- assays(dds)[["avgTxLength"]]
    length_factors <- lengths / exp(rowMeans(log(lengths)))
    # Remove gene-length offsets to recover DESeq2's library-size factors.
    sf <- exp(colMeans(log(normalizationFactors(dds) / length_factors)))
}
write.table(data.frame(sample=colnames(dds),scale=1/sf), file.path(a[2],"coverage_scale_factors.tsv"), sep="\t",quote=FALSE,row.names=FALSE,col.names=FALSE)
sig <- !is.na(res$padj) & res$padj < as.numeric(a[6])
write.table(data.frame(total=nrow(res),up=sum(sig & res$log2FoldChange>0,na.rm=TRUE),down=sum(sig & res$log2FoldChange<0,na.rm=TRUE),significant=sum(sig)), file.path(a[2],"statistics.tsv"),sep="\t",quote=FALSE,row.names=FALSE)
writeLines(as.character(packageVersion("DESeq2")), file.path(a[2],"version.txt"))
tryCatch({
    mat <- tryCatch({
        assay(varianceStabilizingTransformation(dds, blind=TRUE))
    }, error=function(e) log2(counts(dds, normalized=TRUE) + 1))
    rv <- apply(mat, 1, stats::var)
    rv[is.na(rv)] <- 0
    keep_idx <- which(rv > 0)
    if (!length(keep_idx)) keep_idx <- seq_len(nrow(mat))
    if (length(keep_idx) > 500) {
        ord <- order(rv[keep_idx], decreasing=TRUE)
        keep_idx <- keep_idx[ord[seq_len(500)]]
    }
    tmat <- t(mat[keep_idx, , drop=FALSE])
    pca <- stats::prcomp(tmat, center=TRUE, scale.=FALSE)
    sdev_sq <- pca$sdev^2
    tot_v <- sum(sdev_sq)
    pct <- if (tot_v > 0) round(100 * sdev_sq / tot_v, 2) else rep(0, length(sdev_sq))
    snames <- rownames(pca$x)
    coords <- data.frame(
        sample=snames,
        PC1=round(as.numeric(pca$x[, 1]), 6),
        PC2=round(if (ncol(pca$x) >= 2) as.numeric(pca$x[, 2]) else rep(0, length(snames)), 6),
        group=as.character(meta[snames, condition]),
        pc1_pct=rep(pct[1], length(snames)),
        pc2_pct=rep(if (length(pct) >= 2) pct[2] else 0, length(snames)),
        stringsAsFactors=FALSE
    )
    write.table(coords, file.path(a[2], "sample_pca.tsv"), sep="\t", quote=FALSE, row.names=FALSE)
    dmat <- as.matrix(stats::dist(tmat))
    write.table(data.frame(sample=rownames(dmat), round(dmat, 4), check.names=FALSE),
                file.path(a[2], "sample_distance.tsv"), sep="\t", quote=FALSE, row.names=FALSE)
}, error=function(e) NULL)
'''


def _files(value, port):
    paths = []
    for raw in str(value).split(','):
        p = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not p.exists():
            raise FileNotFoundError(f'{port}: empty or missing path {raw!r}')
        found = scan_directory(p, ('.csv', '.csv.gz', '.tsv', '.txt', '.tsv.gz')) if p.is_dir() else [p]
        if not found:
            raise ValueError(f'{port}: no CSV/TSV files at {p}')
        paths.extend(found)
    return paths


def _find_rscript():
    return find_tool('Rscript')


def _failure_hint(stderr, fit_type):
    if 'all gene-wise dispersion estimates' in stderr:
        return 'No fit_type avoids this check. Supply biological replicates with sufficient count variability; no dispersion values were substituted.'
    return f'Check counts, biological replicates, condition_col, covariate_cols, contrasts and fit_type={fit_type}; install bioconda bioconductor-deseq2 if the R package is missing.'


class DESeq2:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/RNA-Seq'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',) * 4
    RETURN_NAMES = ('deseq2_results_csv', 'normalized_counts_csv', 'deg_summary_json', 'coverage_scale_factors')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'count_matrix_csv': ('STRING', {'default': ''}),
            'sample_metadata_csv': ('STRING', {'default': ''})}, 'optional': {
            'output_dir': ('STRING', {'default': ''}),
            'condition_col': ('STRING', {'default': 'condition'}),
            'contrast_reference': ('STRING', {'default': ''}),
            'contrast_target': ('STRING', {'default': ''}),
            'alpha': ('FLOAT', {'default': 0.1, 'min': 0.000001, 'max': 1.0}),
            'lfc_threshold': ('FLOAT', {'default': 0.0, 'min': 0.0, 'max': 1000.0}),
            'fit_type': (['parametric', 'local', 'mean', 'glmGamPoi'], {'default': 'parametric'}),
            'covariate_cols': ('STRING', {'default': ''}),
            'sf_type': (['ratio', 'poscounts', 'iterate'], {'default': 'ratio'}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'use_tximport': ('BOOLEAN', {'default': True, 'tooltip': 'Use adjacent tximport.rds and length correction for unscaled counts. Disable to use only the rounded count matrix (DESeqDataSetFromMatrix).'}),
            'extra_command': ('STRING', {'default': '', 'multiline': True, 'tooltip': 'Native R arguments: deseq=list(test="LRT", reduced=~1), results=list(independentFiltering=FALSE)'})}}

    def run(self, count_matrix_csv, sample_metadata_csv, output_dir='', condition_col='condition',
            contrast_reference='', contrast_target='', alpha=0.1, lfc_threshold=0.0,
            fit_type='parametric', covariate_cols='', sf_type='ratio', threads=1, extra_command='', use_tximport=True):
        check_input_format(count_matrix_csv, 'count_matrix_csv', ('.csv', '.csv.gz', '.tsv', '.txt', '.tsv.gz'))
        check_input_format(sample_metadata_csv, 'sample_metadata_csv', ('.csv', '.csv.gz', '.tsv', '.txt', '.tsv.gz'))
        if fit_type not in ('parametric', 'local', 'mean', 'glmGamPoi'):
            raise ValueError('fit_type must be parametric, local, mean or glmGamPoi')
        counts = _files(count_matrix_csv, 'count_matrix_csv')
        metadata = _files(sample_metadata_csv, 'sample_metadata_csv')
        if len(metadata) not in (1, len(counts)):
            raise ValueError('sample_metadata_csv: provide one combined metadata file or one per count matrix')
        for path in metadata:
            opener = gzip.open if path.suffix == '.gz' else open
            with opener(path, 'rt') as f:
                header = next(csv.reader(f, delimiter=',' if path.name.endswith(('.csv', '.csv.gz')) else '\t'), [])
            if condition_col not in header:
                raise ValueError(f"sample_metadata_csv: condition_col '{condition_col}' not in metadata at {path}; choose a metadata column")
        if not contrast_reference or not contrast_target or contrast_reference == contrast_target:
            raise ValueError('contrast_reference and contrast_target: explicitly select distinct control/reference and treatment/target levels from condition_col')
        variables = [x.strip() for x in covariate_cols.split(',') if x.strip()] + [condition_col]
        if any(not v.isidentifier() for v in variables) or len(set(variables)) != len(variables):
            raise ValueError('condition_col / covariate_cols: use unique metadata column names (letters, digits, underscore)')
        if sf_type not in ('ratio', 'poscounts', 'iterate') or not 1 <= threads <= 256:
            raise ValueError('sf_type must be ratio, poscounts or iterate; threads must be 1..256')
        if not math.isfinite(alpha) or not 0 < alpha <= 1 or not math.isfinite(lfc_threshold) or lfc_threshold < 0:
            raise ValueError('alpha must be in (0,1]; lfc_threshold must be finite and nonnegative')
        executable = _find_rscript()
        if executable is None:
            raise RuntimeError('Rscript executable not found; install bioconda package bioconductor-deseq2 and r-base')
        out = _out(output_dir, 'DESeq2')
        manifest = out / 'inputs.tsv'
        with manifest.open('w') as f:
            writer = csv.writer(f, delimiter='\t')
            writer.writerow(['counts', 'metadata'])
            writer.writerows((str(p),str(metadata[0 if len(metadata)==1 else i])) for i,p in enumerate(counts))
        script = out / 'deseq2.R'
        script.write_text(_R_SCRIPT)
        expected = [out / n for n in ('deseq2_results.csv', 'normalized_counts.csv', 'summary.json', 'coverage_scale_factors.tsv')]
        for p in expected + [out / 'statistics.tsv', out / 'version.txt', out / 'sample_pca.tsv', out / 'sample_distance.tsv']:
            p.unlink(missing_ok=True)
        argv = [executable, '--vanilla', str(script), str(manifest), str(out), condition_col,
                contrast_reference, contrast_target, str(alpha), str(lfc_threshold), fit_type,
                ','.join(variables[:-1]), sf_type, str(threads), extra_command, str(use_tximport).upper()]
        record_command(out, argv)
        proc = run_tool(argv, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(f'DESeq2 failed (exit {proc.returncode}): {proc.stderr}\n{_failure_hint(proc.stderr, fit_type)}')
        for p in [expected[0], expected[1], expected[3], out / 'statistics.tsv', out / 'version.txt']:
            if not p.is_file():
                raise RuntimeError(f'DESeq2: expected output missing: {p}')
        with (out / 'statistics.tsv').open() as f:
            stats = next(csv.DictReader(f, delimiter='\t'))
        with expected[3].open() as f:
            samples = [row[0] for row in csv.reader(f, delimiter='\t')]
        expected[2].write_text(json.dumps({'samples': samples, 'design': '~ ' + ' + '.join(variables),
            'version': (out / 'version.txt').read_text().strip(), 'total_genes_tested': int(stats['total']),
            'significant_upregulated': int(stats['up']), 'significant_downregulated': int(stats['down']),
            'total_significant_degs': int(stats['significant']), 'alpha': alpha, 'lfc_threshold': lfc_threshold,
            'contrast_reference': contrast_reference, 'contrast_target': contrast_target,
            'use_tximport': use_tximport}, indent=2))
        return tuple(str(p) for p in expected)


DESeq2Node = DESeq2Analysis = DESeq2AnalysisNode = DESeq2
NODE_CLASS_MAPPINGS = {'DESeq2': DESeq2}
NODE_DISPLAY_NAME_MAPPINGS = {'DESeq2': 'DESeq2: Differential Expression'}
