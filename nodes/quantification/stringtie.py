"""Assemble and quantify RNA-seq transcripts, or merge transcript annotations.

Python packages: none
External binary: stringtie
"""

import shlex
from pathlib import Path

try:
    from ..common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
    from .salmon import _files, _out
except (ImportError, ValueError):
    try:
        from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
        from .salmon import _files, _out
    except (ImportError, ValueError):
        from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
        from nodes.salmon import _files, _out

_ANNOTATION = ('.gtf', '.gff', '.gff3')


def _extra(value, merge=False):
    args = shlex.split(value)
    reserved = {'--help', '--version', '--merge', '--rf', '--fr', '--mix', '--ref', '--cram-ref'}
    short = 'oGh' if merge else 'oGAbhLp'
    for token in args:
        if token.split('=', 1)[0] in reserved or (token.startswith('-') and not token.startswith('--') and len(token) > 1 and token[1] in short):
            raise ValueError(f'extra_command: {token!r} replaces managed paths, mode or strandedness; use the widgets')
    return args


def _references(value, port, extensions, count):
    paths = _files(value, port, extensions) if value else []
    if paths and len(paths) not in (1, count):
        raise ValueError(f'{port}: {value!r}: provide one reference or one per sample ({count})')
    return paths


def _run(argv, out, sid, expected):
    for path in expected:
        path.unlink(missing_ok=True)
    record_command(out, argv)
    proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'StringTie failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check sorted alignments, annotation and extra_command')
    for path in expected:
        if not path.is_file():
            raise RuntimeError(f'StringTie: expected output missing for {sid}: {path}')


def _executable():
    executable = find_tool('stringtie')
    if executable is None:
        raise RuntimeError('stringtie executable not found; install bioconda package stringtie')
    return executable


class StringTie:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('gtf', 'gene_abund')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'output_dir': ('STRING', {'default': ''}),
            'gtf_file': ('STRING', {'default': ''}),
            'strandedness': (['', 'unstranded', 'rf', 'fr'], {'default': ''}),
            'read_mode': (['short', 'long', 'mixed'], {'default': 'short'}),
            'long_reads_bam': ('STRING', {'default': ''}),
            'cram_reference': ('STRING', {'default': ''}),
            'estimate_only': ('BOOLEAN', {'default': False}),
            'ballgown': ('BOOLEAN', {'default': False}),
            'min_transcript_length': ('INT', {'default': 200, 'min': 1, 'max': 10000000}),
            'min_coverage': ('FLOAT', {'default': 1.0, 'min': 0.0, 'max': 1000000.0}),
            'min_isoform_fraction': ('FLOAT', {'default': 0.01, 'min': 0.0, 'max': 1.0}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, input_bam, output_dir='', gtf_file='', strandedness='', read_mode='short',
            long_reads_bam='', cram_reference='', estimate_only=False, ballgown=False,
            min_transcript_length=200, min_coverage=1.0, min_isoform_fraction=0.01,
            threads=1, extra_command='', max_parallel=1):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        check_input_format(gtf_file, 'gtf_file', _ANNOTATION)
        check_input_format(long_reads_bam, 'long_reads_bam', ('.bam', '.sam', '.cram'))
        check_input_format(cram_reference, 'cram_reference', ('.fa', '.fasta', '.fna'))
        paths = _files(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        samples = [(sample_name(path), discover_samples(str(path))[0][1]) for path in paths]
        ids = [sid for sid, _ in samples]
        if len(ids) != len(set(ids)) or any('.' in sid for sid in ids):
            raise ValueError(f'input_bam: duplicate or dotted sample ids at {input_bam!r}: {ids}')
        executable = _executable()
        if strandedness not in ('unstranded', 'rf', 'fr'):
            raise ValueError('strandedness: choose unstranded, rf (fr-firststrand/reverse), or fr (fr-secondstrand/forward) for the library preparation')
        if read_mode not in ('short', 'long', 'mixed'):
            raise ValueError(f'read_mode: unknown mode {read_mode!r}')
        guides = _references(gtf_file, 'gtf_file', _ANNOTATION, len(samples))
        refs = _references(cram_reference, 'cram_reference', ('.fa', '.fasta', '.fna'), len(samples))
        longs = _files(long_reads_bam, 'long_reads_bam', ('.bam', '.sam', '.cram')) if long_reads_bam else []
        if (read_mode == 'mixed' and len(longs) != len(samples)) or (read_mode != 'mixed' and longs):
            raise ValueError(f'long_reads_bam: {long_reads_bam!r}: mixed mode requires one long-read alignment per input sample; otherwise leave empty')
        extra = _extra(extra_command)
        if (estimate_only or ballgown or '-e' in extra or '-B' in extra) and not guides:
            raise ValueError(f'gtf_file: empty path {gtf_file!r}; -e and Ballgown require reference annotation (-G)')
        out = _out(output_dir, 'StringTie')

        def one(item):
            i, (sid, bam) = item
            target = out / sid
            target.mkdir(parents=True, exist_ok=True)
            gtf, abundance = target / f'{sid}.transcripts.gtf', target / f'{sid}.gene_abund.tsv'
            if gtf in guides:
                raise ValueError(f'output_dir: output would overwrite gtf_file: {gtf}; choose another output_dir')
            argv = [executable, str(bam)]
            if read_mode == 'mixed':
                argv += [str(longs[i]), '--mix']
            elif read_mode == 'long':
                argv += ['-L']
            argv += ['-o', str(gtf), '-A', str(abundance), '-p', str(threads),
                     '-m', str(min_transcript_length), '-c', str(min_coverage), '-f', str(min_isoform_fraction)]
            if strandedness != 'unstranded':
                argv += ['--' + strandedness]
            for flag, values in (('-G', guides), ('--cram-ref', refs)):
                if values:
                    argv += [flag, str(values[0] if len(values) == 1 else values[i])]
            if estimate_only:
                argv += ['-e']
            if ballgown:
                argv += ['-B']
            expected = [gtf, abundance]
            if ballgown or '-B' in extra:
                expected += [target / name for name in ('t_data.ctab', 'e_data.ctab', 'i_data.ctab', 'e2t.ctab', 'i2t.ctab')]
            _run(argv + extra, out, sid, expected)
            return str(gtf), str(abundance)

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(2))


class StringTieMerge:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('gtf',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'gtf': ('STRING', {'default': ''})}, 'optional': {
            'output_dir': ('STRING', {'default': ''}),
            'gtf_file': ('STRING', {'default': ''}),
            'min_transcript_length': ('INT', {'default': 50, 'min': 1, 'max': 10000000}),
            'min_coverage': ('FLOAT', {'default': 0.0, 'min': 0.0, 'max': 1000000.0}),
            'min_fpkm': ('FLOAT', {'default': 1.0, 'min': 0.0, 'max': 1000000.0}),
            'min_tpm': ('FLOAT', {'default': 1.0, 'min': 0.0, 'max': 1000000.0}),
            'min_isoform_fraction': ('FLOAT', {'default': 0.01, 'min': 0.0, 'max': 1.0}),
            'gap': ('INT', {'default': 250, 'min': 0, 'max': 10000000}),
            'keep_retained_introns': ('BOOLEAN', {'default': False}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, gtf, output_dir='', gtf_file='', min_transcript_length=50, min_coverage=0.0,
            min_fpkm=1.0, min_tpm=1.0, min_isoform_fraction=0.01, gap=250,
            keep_retained_introns=False, extra_command=''):
        paths = _files(gtf, 'gtf', _ANNOTATION)
        guides = _references(gtf_file, 'gtf_file', _ANNOTATION, 1)
        extra = _extra(extra_command, merge=True)
        executable = _executable()
        out = _out(output_dir, 'StringTieMerge')
        target = out / 'merged.transcripts.gtf'
        if target in paths or target in guides:
            raise ValueError(f'output_dir: output would overwrite gtf input: {target}; choose another output_dir')
        argv = [executable, '--merge', '-o', str(target), '-m', str(min_transcript_length),
                '-c', str(min_coverage), '-F', str(min_fpkm), '-T', str(min_tpm),
                '-f', str(min_isoform_fraction), '-g', str(gap)]
        if guides:
            argv += ['-G', str(guides[0])]
        if keep_retained_introns:
            argv += ['-i']
        _run(argv + extra + [str(p) for p in paths], out, 'merged', [target])
        return (str(target),)


NODE_CLASS_MAPPINGS = {'StringTie': StringTie, 'StringTieMerge': StringTieMerge}
NODE_DISPLAY_NAME_MAPPINGS = {'StringTie': 'StringTie: Assemble and Quantify Transcripts',
                              'StringTieMerge': 'StringTie: Merge Transcript Annotations'}
