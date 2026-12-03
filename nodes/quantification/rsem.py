"""Prepare RSEM references and estimate expression from transcriptome alignments.

Python packages: none
External binary: rsem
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

_REFERENCE_SUFFIXES = ('.grp', '.ti', '.seq', '.idx.fa', '.n2g.idx.fa', '.transcripts.fa')


def _executable(name):
    executable = find_tool(name)
    if executable is None:
        raise RuntimeError(f'{name} executable not found; install bioconda package rsem')
    return executable


def _run(argv, cwd):
    record_command(cwd, argv)
    proc = run_tool(argv, cwd=str(cwd), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'RSEM failed (exit {proc.returncode}) for {argv[-1]}: {proc.stderr}\n'
                           'Check transcriptome alignment order, reference compatibility and extra_command.')


def _expected(paths):
    for path in paths:
        if not path.is_file():
            raise RuntimeError(f'RSEM: expected output missing: {path}')


def _rsem_strandedness(value):
    aliases = {'unstranded': 'none', 'U': 'none', 'IU': 'none',
               'SF': 'forward', 'ISF': 'forward', 'SR': 'reverse', 'ISR': 'reverse'}
    value = aliases.get(value, value)
    if value not in ('none', 'forward', 'reverse'):
        raise ValueError('strandedness must be explicit: choose none (unstranded), forward or reverse '
                         'according to the library preparation; auto/empty is not supported')
    return value


def _references(value):
    refs = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'rsem_reference_dir: empty or missing path {raw!r}')
        candidates = sorted(path.rglob('*.grp')) if path.is_dir() else [path] if path.suffix == '.grp' else []
        if not candidates:
            raise ValueError(f'rsem_reference_dir: no RSEM *.grp reference at {path}')
        for grp in candidates:
            prefix = Path(str(grp)[:-4])
            missing = [str(prefix) + ext for ext in _REFERENCE_SUFFIXES if not Path(str(prefix) + ext).is_file()]
            if missing:
                raise ValueError(f'rsem_reference_dir: incomplete reference at {path}: {missing}; run RSEMPrepareReference')
            refs.append(prefix)
    return refs


def _extra(value, prepare=False):
    args = shlex.split(value)
    reserved = {'--help', '--version', '--num-threads', '-p'}
    if prepare:
        reserved |= {'--gtf', '--polyA', '--polyA-length', '--bowtie', '--bowtie2', '--star', '--hisat2-hca', '--star-sjdboverhang'}
    else:
        reserved |= {'--alignments', '--paired-end', '--strandedness', '--forward-prob', '--bowtie2', '--star', '--hisat2-hca',
                     '--estimate-rspd', '--append-names', '--calc-pme', '--calc-ci'}
    for token in args:
        if token.split('=', 1)[0] in reserved or (token.startswith('-p') and not token.startswith('--')):
            raise ValueError(f'extra_command: {token!r} overrides a managed option; use the corresponding widget')
    return args


class RSEMPrepareReference:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('rsem_reference_dir',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'genome_fasta': ('STRING', {'default': ''})}, 'optional': {
            'gtf_file': ('STRING', {'default': ''}),
            'reference_name': ('STRING', {'default': 'rsem_ref'}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'output_dir': ('STRING', {'default': ''}),
            'aligner': (['none', 'bowtie', 'bowtie2', 'star', 'hisat2-hca'], {'default': 'none'}),
            'star_sjdboverhang': ('INT', {'default': 100, 'min': 1, 'max': 10000}),
            'poly_a': ('BOOLEAN', {'default': False}),
            'poly_a_length': ('INT', {'default': 125, 'min': 0, 'max': 100000}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, genome_fasta, output_dir='', gtf_file='', reference_name='rsem_ref', threads=1,
            extra_command='', aligner='none', star_sjdboverhang=100, poly_a=False, poly_a_length=125):
        check_input_format(genome_fasta, 'genome_fasta', ('.fa', '.fasta', '.fna'))
        check_input_format(gtf_file, 'gtf_file', ('.gtf',))
        executable = _executable('rsem-prepare-reference')
        fasta = _files(genome_fasta, 'genome_fasta', ('.fa', '.fasta', '.fna'))
        gtf = _files(gtf_file, 'gtf_file', ('.gtf',)) if gtf_file else []
        if len(gtf) > 1:
            raise ValueError(f'gtf_file: expected one annotation file at {gtf_file!r}')
        if not reference_name or reference_name in ('.', '..') or Path(reference_name).name != reference_name or ',' in reference_name:
            raise ValueError(f'reference_name: use a nonempty basename: {reference_name!r}')
        if aligner not in self.INPUT_TYPES()['optional']['aligner'][0]:
            raise ValueError(f'aligner: unknown value {aligner!r}')
        extra = _extra(extra_command, prepare=True)
        out = _out(output_dir, 'RSEMPrepareReference')
        target = out / reference_name
        target.mkdir(parents=True, exist_ok=True)
        prefix = target / reference_name
        argv = [executable, '-p', str(threads)]
        if gtf:
            argv += ['--gtf', str(gtf[0])]
        if aligner != 'none':
            argv += ['--' + aligner]
        if aligner == 'star':
            argv += ['--star-sjdboverhang', str(star_sjdboverhang)]
        if poly_a:
            argv += ['--polyA', '--polyA-length', str(poly_a_length)]
        paths = [Path(str(prefix) + ext) for ext in _REFERENCE_SUFFIXES]
        for path in paths:
            path.unlink(missing_ok=True)
        _run(argv + extra + [','.join(map(str, fasta)), str(prefix)], out)
        _expected(paths)
        return (str(target),)


class RSEMCalculateExpression:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('genes_results_tsv', 'isoforms_results_tsv')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'transcriptome_bam': ('STRING', {'default': ''}),
                             'rsem_reference_dir': ('STRING', {'default': ''})}, 'optional': {
            'strandedness': (['', 'none', 'unstranded', 'forward', 'reverse', 'U', 'IU', 'SF', 'ISF', 'SR', 'ISR'], {'default': ''}),
            'paired_end': ('BOOLEAN', {'default': False}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'estimate_rspd': ('BOOLEAN', {'default': False}),
            'append_names': ('BOOLEAN', {'default': False}),
            'calc_pme': ('BOOLEAN', {'default': False}),
            'calc_ci': ('BOOLEAN', {'default': False}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, transcriptome_bam, rsem_reference_dir, output_dir='', strandedness='', paired_end=False,
            threads=1, extra_command='', max_parallel=1, estimate_rspd=False, append_names=False,
            calc_pme=False, calc_ci=False):
        check_input_format(transcriptome_bam, 'transcriptome_bam', ('.bam', '.sam', '.cram'))
        executable = _executable('rsem-calculate-expression')
        files = _files(transcriptome_bam, 'transcriptome_bam', ('.bam', '.sam', '.cram'))
        samples = [(sample_name(p), p) for _, p, _ in discover_samples(','.join(map(str, files)))]
        ids = [sid for sid, _ in samples]
        if len(ids) != len(set(ids)):
            raise ValueError(f'transcriptome_bam: duplicate sample ids {ids} at {transcriptome_bam!r}')
        strand = _rsem_strandedness(strandedness)
        refs = _references(rsem_reference_dir)
        if len(refs) not in (1, len(samples)):
            raise ValueError(f'rsem_reference_dir: {rsem_reference_dir!r}: provide one reference or one per sample')
        extra = _extra(extra_command)
        out = _out(output_dir, 'RSEMCalculateExpression')

        def one(item):
            i, (sid, bam) = item
            prefix = out / sid
            argv = [executable, '--alignments', '--strandedness', strand, '-p', str(threads)]
            if paired_end:
                argv.append('--paired-end')
            for flag, enabled in (('--estimate-rspd', estimate_rspd), ('--append-names', append_names),
                                  ('--calc-pme', calc_pme), ('--calc-ci', calc_ci)):
                if enabled:
                    argv.append(flag)
            paths = [Path(str(prefix) + suffix) for suffix in ('.genes.results', '.isoforms.results')]
            for path in paths:
                path.unlink(missing_ok=True)
            _run(argv + extra + [str(bam), str(refs[0] if len(refs) == 1 else refs[i]), str(prefix)], out)
            _expected(paths)
            return tuple(map(str, paths))

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(2))


NODE_CLASS_MAPPINGS = {'RSEMPrepareReference': RSEMPrepareReference, 'RSEMCalculateExpression': RSEMCalculateExpression}
NODE_DISPLAY_NAME_MAPPINGS = {'RSEMPrepareReference': 'RSEM: Prepare Reference',
                              'RSEMCalculateExpression': 'RSEM: Calculate Expression'}
