"""Import quantifier estimates with Bioconductor tximport into count and TPM matrices.

Python packages: none
External binary: bioconductor-tximport (Rscript)
"""

import json
from pathlib import Path

try:
    from ..common import check_input_format, discover_samples, find_tool, record_command, run_tool, sample_name, scan_directory
    from .salmon import _out
except (ImportError, ValueError):
    try:
        from .common import check_input_format, discover_samples, find_tool, record_command, run_tool, sample_name, scan_directory
        from .salmon import _out
    except (ImportError, ValueError):
        from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_tool, sample_name, scan_directory
        from nodes.salmon import _out

_EXTENSIONS = ('.sf', '.sf.gz', '.tsv', '.tsv.gz', '.h5', '.genes.results',
               '.genes.results.gz', '.isoforms.results', '.isoforms.results.gz', '.ctab')
_FIXED = {'quant.sf', 'quant.sf.gz', 'abundance.tsv', 'abundance.tsv.gz', 'abundance.h5', 't_data.ctab'}

_R_SCRIPT = r'''
a <- commandArgs(TRUE)
has_tximport <- requireNamespace("tximport", quietly=TRUE)
if (has_tximport) suppressPackageStartupMessages(library(tximport))
manifest <- read.delim(a[1], check.names=FALSE, stringsAsFactors=FALSE)
files <- setNames(manifest$path, manifest$sample)
opts <- list(files=files, type=a[3], countsFromAbundance=a[4],
             txOut=as.logical(a[6]), txIn=as.logical(a[7]),
             ignoreTxVersion=as.logical(a[8]), ignoreAfterBar=as.logical(a[9]))
if (nzchar(a[5])) {
    mapping <- read.delim(a[5], header=FALSE, stringsAsFactors=FALSE)
    if (ncol(mapping) != 2) stop("tx2gene_tsv: expected two columns: transcript, gene (no header)")
    opts$tx2gene <- mapping
}
# extra_command uses native R named arguments, e.g. dropInfReps=TRUE, readLength=100.
extra <- eval(parse(text=paste0("list(", a[10], ")")), envir=baseenv())
if (length(extra) && (is.null(names(extra)) || any(!nzchar(names(extra))) || anyDuplicated(names(extra))))
    stop("extra_command: use unique named R arguments")
reserved <- c(names(opts), "tx2gene", "sparse", "existenceOptional")
if (any(names(extra) %in% reserved)) stop("extra_command: managed argument; use the corresponding widget")
if (has_tximport) {
    if (any(!names(extra) %in% names(formals(tximport)))) stop("extra_command: unknown tximport argument")
    if (!("dropInfReps" %in% names(extra)) && a[3] %in% c("salmon", "sailfish") && !requireNamespace("jsonlite", quietly=TRUE))
        extra$dropInfReps <- TRUE
    txi <- do.call(tximport, c(opts, extra))
} else {
    # The paper's R 3.3.1 environment has no tximport. Gene-level RSEM
    # expected counts, TPM and effective lengths require no aggregation.
    if (a[3] != "rsem" || a[4] != "no" || nzchar(a[5]) ||
        any(as.logical(a[6:9])) || length(extra))
        stop("tximport package is required except for gene-level RSEM with counts_from_abundance=no and default import options")
    tabs <- lapply(files, function(p) read.delim(p, check.names=FALSE, stringsAsFactors=FALSE))
    if (any(!vapply(tabs, function(x) all(c("gene_id", "expected_count", "TPM", "effective_length") %in% names(x)), logical(1))))
        stop("RSEM gene results: missing required columns")
    ids <- tabs[[1]]$gene_id
    if (anyDuplicated(ids) || any(!nzchar(ids)) ||
        any(!vapply(tabs, function(x) identical(x$gene_id, ids), logical(1))))
        stop("RSEM gene results: gene ids/order must match across samples and be unique")
    matrix_for <- function(column) {
        mat <- do.call(cbind, lapply(tabs, function(x) x[[column]]))
        if (!is.numeric(mat) || anyNA(mat) || any(!is.finite(mat)) || any(mat < 0))
            stop(paste("RSEM gene results: invalid", column))
        dimnames(mat) <- list(ids, names(files))
        mat
    }
    txi <- list(abundance=matrix_for("TPM"), counts=matrix_for("expected_count"),
                length=matrix_for("effective_length"), countsFromAbundance="no")
}
for (key in c("counts", "abundance", "length")) {
    if (is.null(txi[[key]])) stop(paste("tximport did not produce", key))
    tab <- data.frame(gene_id=rownames(txi[[key]]), txi[[key]], check.names=FALSE)
    write.table(tab, file=file.path(a[2], paste0("gene_", key, ".tsv")),
                sep="\t", quote=FALSE, row.names=FALSE)
}
saveRDS(txi, file.path(a[2], "tximport.rds"))
'''


def _quant_files(value):
    files = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'quant_files: empty or missing path {raw!r}')
        found = scan_directory(path, _EXTENSIONS) if path.is_dir() else [path]
        if not found or any(not p.is_file() or not p.name.endswith(_EXTENSIONS) for p in found):
            raise ValueError(f'quant_files: no supported quantification files at {path}')
        files.extend(found)
    ids = [(p.parent.name if p.name in _FIXED else sample_name(p)) for p in files]
    if len(ids) != len(set(ids)):
        raise ValueError(f'quant_files: duplicate sample ids {ids}; provide one quantification file per sample')
    return files, ids


def _input_file(value, port):
    path = Path(value).expanduser().resolve()
    if path.is_dir():
        found = scan_directory(path, ('.tsv', '.txt', '.csv'))
        if len(found) != 1:
            raise ValueError(f'{port}: expected exactly one metadata file at {path}')
        path = found[0]
    if not value.strip() or not path.is_file():
        raise ValueError(f'{port}: empty or missing file {value!r}')
    return path


class Tximport:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/RNA-seq'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING', 'STRING')
    RETURN_NAMES = ('gene_counts_tsv', 'gene_tpm_tsv', 'summary_json')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'quant_files': ('STRING', {'default': ''})}, 'optional': {
            'output_dir': ('STRING', {'default': ''}),
            'tx2gene_tsv': ('STRING', {'default': '', 'tooltip': 'Two-column transcript/gene TSV without header; required for gene-level transcript imports.'}),
            'sample_names': ('STRING', {'default': '', 'tooltip': 'Optional file containing one sample id per line, in input order. Names must match inferred sample ids.'}),
            'counts_from_abundance': (['no', 'scaledTPM', 'lengthScaledTPM', 'dtuScaledTPM'], {'default': 'no'}),
            'quant_type': (['auto', 'salmon', 'sailfish', 'kallisto', 'rsem', 'stringtie', 'none', 'piscem', 'oarfish'], {'default': 'auto'}),
            'tx_out': ('BOOLEAN', {'default': False}),
            'ignore_tx_version': ('BOOLEAN', {'default': False}),
            'ignore_after_bar': ('BOOLEAN', {'default': False}),
            'extra_command': ('STRING', {'default': '', 'multiline': True, 'tooltip': 'Native R named arguments, e.g. dropInfReps=TRUE, readLength=100'})}}

    def run(self, quant_files, output_dir='', tx2gene_tsv='', sample_names='',
            counts_from_abundance='no', quant_type='auto', tx_out=False,
            ignore_tx_version=False, ignore_after_bar=False, extra_command=''):
        check_input_format(quant_files, 'quant_files', _EXTENSIONS)
        check_input_format(tx2gene_tsv, 'tx2gene_tsv', ('.tsv', '.txt', '.csv'))
        check_input_format(sample_names, 'sample_names', ('.tsv', '.txt', '.csv'))
        files, ids = _quant_files(quant_files)
        if sample_names:
            names = _input_file(sample_names, 'sample_names').read_text().splitlines()
            if names != ids:
                raise ValueError(f'sample_names: {sample_names!r}: expected inferred sample ids in order: {ids}')
        mapping = str(_input_file(tx2gene_tsv, 'tx2gene_tsv')) if tx2gene_tsv else ''
        kinds = []
        for path in files:
            name = path.name
            kinds.append('rsem' if '.results' in name else 'kallisto' if name.startswith('abundance.') else 'stringtie' if name.endswith('.ctab') else 'salmon')
        if quant_type == 'auto':
            if len(set(kinds)) != 1:
                raise ValueError(f'quant_files: mixed quantifier types at {quant_files!r}; import separately')
            quant_type = kinds[0]
        tx_in = not (quant_type == 'rsem' and all('.genes.results' in p.name for p in files))
        if tx_in and not tx_out and not mapping:
            raise ValueError(f'tx2gene_tsv: empty path {tx2gene_tsv!r}; provide transcript-to-gene mapping or select tx_out=True for transcript-level output')
        if quant_type == 'rsem' and len({'.genes.results' in p.name for p in files}) != 1:
            raise ValueError(f'quant_files: mixed RSEM gene/transcript files at {quant_files!r}')
        executable = find_tool('Rscript')
        if executable is None:
            raise RuntimeError('Rscript executable not found; install bioconda package bioconductor-tximport and r-base')
        out = _out(output_dir, 'Tximport')
        manifest = out / 'samples.tsv'
        manifest.write_text('sample\tpath\n' + ''.join(f'{sid}\t{path}\n' for sid, path in zip(ids, files)))
        script = out / 'tximport.R'
        script.write_text(_R_SCRIPT)
        argv = [executable, '--vanilla', str(script), str(manifest), str(out), quant_type,
                counts_from_abundance, mapping, str(tx_out).upper(), str(tx_in).upper(),
                str(ignore_tx_version).upper(), str(ignore_after_bar).upper(), extra_command]
        expected = [out / 'gene_counts.tsv', out / 'gene_abundance.tsv', out / 'gene_length.tsv', out / 'tximport.rds']
        for path in expected:
            path.unlink(missing_ok=True)
        record_command(out, argv)
        proc = run_tool(argv, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(f'tximport failed (exit {proc.returncode}) for {ids}: {proc.stderr}\nCheck tx2gene_tsv, quant_type and extra_command; install bioconda bioconductor-tximport if the R package is missing.')
        for path in expected:
            if not path.is_file():
                raise RuntimeError(f'tximport: expected output missing: {path}')
        summary = out / 'summary.json'
        summary.write_text(json.dumps({'samples': ids, 'quant_files': [str(p) for p in files],
            'quant_type': quant_type, 'counts_from_abundance': counts_from_abundance,
            'tx_out': tx_out, 'length_tsv': str(expected[2]), 'tximport_rds': str(expected[3])}, indent=2))
        return str(expected[0]), str(expected[1]), str(summary)


NODE_CLASS_MAPPINGS = {'Tximport': Tximport}
NODE_DISPLAY_NAME_MAPPINGS = {'Tximport': 'tximport: Import Count and TPM Matrices'}
