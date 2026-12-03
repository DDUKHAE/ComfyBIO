"""Import quantifier estimates with Bioconductor tximport into count and TPM matrices.

Python packages: none
External binary: bioconductor-tximport (Rscript)
"""

import json
import gzip
import re
from pathlib import Path

try:
    from ..common import check_input_format, discover_files, discover_samples, find_tool, record_command, resolve_output_dir, run_tool, sample_name, scan_directory
    from .salmon import _out
except (ImportError, ValueError):
    try:
        from .common import check_input_format, discover_files, discover_samples, find_tool, record_command, resolve_output_dir, run_tool, sample_name, scan_directory
        from .salmon import _out
    except (ImportError, ValueError):
        from nodes.common import check_input_format, discover_files, discover_samples, find_tool, record_command, resolve_output_dir, run_tool, sample_name, scan_directory
        from nodes.salmon import _out

_ATTR_RE = re.compile(r'([A-Za-z0-9_]+)\s+"([^"]*)"|([A-Za-z0-9_]+)=([^;\s]+)')


def parse_gtf_to_tx2gene(
    gtf_path: Path,
    tx2gene_out: Path,
    gene_annot_out: Path | None = None,
    strip_version: bool = True,
    include_gene_name: bool = True,
) -> tuple[int, int]:
    """Parse GTF/GFF3 attributes into transcript->gene TSV and optional gene annotation TSV."""
    opener = gzip.open if str(gtf_path).lower().endswith(".gz") else open
    tx_to_gene: dict[str, str] = {}
    gene_meta: dict[str, tuple[str, str]] = {}

    def _clean(val: str) -> str:
        return val.split(".", 1)[0] if (strip_version and val.startswith(("ENS", "NM_", "NR_", "XM_", "XR_")) and "." in val) else val

    with opener(gtf_path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line or line.startswith("#"):
                continue
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) < 9:
                continue
            attrs: dict[str, str] = {}
            for m in _ATTR_RE.finditer(parts[8]):
                k = m.group(1) or m.group(3)
                v = m.group(2) if m.group(1) else m.group(4)
                if k:
                    attrs[k] = v.strip('"')
            gid = attrs.get("gene_id") or attrs.get("gene") or ""
            tid = attrs.get("transcript_id") or attrs.get("Parent") or ""
            gname = attrs.get("gene_name") or attrs.get("Name") or gid
            gtype = attrs.get("gene_biotype") or attrs.get("gene_type") or ""
            if gid and gid not in gene_meta:
                gene_meta[_clean(gid)] = (gname or _clean(gid), gtype)
            if tid and gid:
                clean_tid = _clean(tid)
                clean_gid = _clean(gid)
                if clean_tid not in tx_to_gene:
                    tx_to_gene[clean_tid] = clean_gid

    if not tx_to_gene:
        raise ValueError(f"GTF/GFF contains no transcript_id/gene_id pairs: {gtf_path}")

    tx2gene_out.parent.mkdir(parents=True, exist_ok=True)
    with tx2gene_out.open("w", encoding="utf-8") as fh:
        for tid, gid in tx_to_gene.items():
            fh.write(f"{tid}\t{gid}\n")

    if gene_annot_out is not None and include_gene_name:
        gene_annot_out.parent.mkdir(parents=True, exist_ok=True)
        with gene_annot_out.open("w", encoding="utf-8") as fh:
            fh.write("gene_id\tgene_name\tgene_biotype\n")
            for gid, (gname, gtype) in gene_meta.items():
                fh.write(f"{gid}\t{gname}\t{gtype}\n")

    return len(tx_to_gene), len(gene_meta)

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
    CATEGORY = 'ComfyBIO/Quantification'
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


class GtfToTx2Gene:
    """Build two-column tx2gene.tsv (for tximport) and gene annotation table from a GTF/GFF3 file."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("tx2gene_tsv", "gene_annotation_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"gtf_file": ("STRING", {"default": ""})},
            "optional": {
                "strip_version": ("BOOLEAN", {"default": True}),
                "include_gene_name": ("BOOLEAN", {"default": True}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, gtf_file, strip_version=True, include_gene_name=True, output_dir=""):
        exts = (".gtf", ".gtf.gz", ".gff", ".gff3", ".gff3.gz")
        check_input_format(gtf_file, "gtf_file", exts)
        gtf = discover_files(gtf_file, "gtf_file", exts)[0]
        out = resolve_output_dir(output_dir, "GtfToTx2Gene")
        tx2gene_tsv = out / "tx2gene.tsv"
        annot_tsv = out / "gene_annotation.tsv"
        parse_gtf_to_tx2gene(
            gtf,
            tx2gene_tsv,
            gene_annot_out=annot_tsv if include_gene_name else None,
            strip_version=bool(strip_version),
            include_gene_name=bool(include_gene_name),
        )
        return str(tx2gene_tsv), (str(annot_tsv) if include_gene_name else "")


NODE_CLASS_MAPPINGS = {"Tximport": Tximport, "GtfToTx2Gene": GtfToTx2Gene}
NODE_DISPLAY_NAME_MAPPINGS = {
    "Tximport": "tximport: Import Count and TPM Matrices",
    "GtfToTx2Gene": "GTF to tx2gene & Gene Annotation Table",
}
