"""Build Salmon transcriptome indexes and quantify FASTQ reads.

Python packages: none
External binary: salmon
"""

import shlex
from pathlib import Path

try:
    from ..common import check_input_format, discover_samples, find_tool, get_default_output_root, is_same_directory_pair, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory
except (ImportError, ValueError):
    try:
        from .common import check_input_format, discover_samples, find_tool, get_default_output_root, is_same_directory_pair, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory
    except (ImportError, ValueError):
        from nodes.common import check_input_format, discover_samples, find_tool, get_default_output_root, is_same_directory_pair, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory

_FASTA = ('.fa', '.fasta', '.fna', '.fa.gz', '.fasta.gz', '.fna.gz')
_FASTQ = ('.fq', '.fastq', '.fq.gz', '.fastq.gz')
_INDEX_FILES = ('info.json', 'index.ssi', 'index.ctab', 'index.refinfo',
                'index.ssi.mphf', 'index.ectab', 'index.tct', 'index.tdct',
                'refseq.bin', 'refseq_offsets.json')


def _files(value, port, extensions):
    result = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'{port}: empty or missing path {raw!r}')
        found = scan_directory(path, extensions) if path.is_dir() else [path]
        if not found or any(not p.is_file() or not p.name.lower().endswith(extensions) for p in found):
            raise ValueError(f'{port}: no supported {extensions} files at {path}')
        result.extend(found)
    return result


def _unique(samples, port):
    ids = [s[0] for s in samples]
    if len(ids) != len(set(ids)):
        raise ValueError(f'{port}: duplicate sample ids in paths: {ids}; use distinct names before the first dot')
    return samples


def _reads(reads_fwd, reads_rev, lane_mode='error', merge_dir=None):
    if is_same_directory_pair(reads_fwd, reads_rev):
        reads_rev = ''
    fwds = _files(reads_fwd, 'reads_fwd', _FASTQ)
    if reads_rev.strip(' ,'):
        revs = []
        for raw in reads_rev.split(','):
            revs.extend(_files(raw, 'reads_rev', _FASTQ) if raw.strip() else [None])
        if len(fwds) != len(revs):
            raise ValueError(f'reads_rev: {reads_rev!r}: expected {len(fwds)} mate paths, got {len(revs)}')
        samples = [
            discover_samples(str(f), str(r) if r else '', extensions=_FASTQ, lane_mode=lane_mode, merge_dir=merge_dir)[0]
            for f, r in zip(fwds, revs)
        ]
    else:
        samples = []
        for raw in reads_fwd.split(','):
            samples.extend(
                s for s in discover_samples(raw, extensions=_FASTQ, lane_mode=lane_mode, merge_dir=merge_dir)
                if s[1].name.lower().endswith(_FASTQ)
            )
        if lane_mode != 'merge' and {p for _, f, r in samples for p in (f, r) if p} != set(fwds):
            raise ValueError(f'reads_fwd: ambiguous sample names at {reads_fwd!r}')
    return _unique([(sample_name(Path(sid)), f, r) for sid, f, r in samples], 'reads_fwd')


def _indexes(value):
    result = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.is_dir():
            raise ValueError(f'salmon_index_dir: empty or missing directory {raw!r}')
        candidates = [path] if (path / 'info.json').is_file() else sorted(p.parent for p in path.rglob('info.json'))
        if not candidates or any(not all((p / name).is_file() for name in _INDEX_FILES) for p in candidates):
            raise ValueError(f'salmon_index_dir: incomplete Salmon 2 index at {path}; rebuild with SalmonIndex')
        result.extend(candidates)
    return result


def _extra(value, quant=False):
    args = shlex.split(value)
    reserved = {'--index', '--transcripts', '--decoys', '--output', '--mates1', '--mates2',
                '--unmatedReads', '--alignments', '--targets', '--rad', '--eqclasses',
                '--help', '--version', '--skipQuant', '--libType'}
    short = 'itdo12ratlhV' if quant else 'itdhV'
    for token in args:
        if token.split('=', 1)[0] in reserved or (token.startswith('-') and not token.startswith('--') and len(token) > 1 and token[1] in short):
            raise ValueError(f'extra_command: {token!r} replaces managed paths, library type or required output; use the input widgets')
    return args


def _out(value, name):
    return resolve_output_dir(value, name)


def _executable():
    executable = find_tool('salmon')
    if executable is None:
        raise RuntimeError('Salmon executable not found; install bioconda package salmon')
    return executable


def _run(argv, out, sid, expected):
    record_command(out, argv)
    proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'Salmon failed (exit {proc.returncode}) for {sid}: {proc.stderr}')
    for path in expected:
        if not path.is_file():
            raise RuntimeError(f'Salmon: expected output missing for {sid}: {path}')


class SalmonIndex:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('salmon_index_dir',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'transcripts_fasta': ('STRING', {'default': ''})},
                'optional': {
                    'output_dir': ('STRING', {'default': ''}),
                    'decoys_file': ('STRING', {'default': ''}),
                    'kmer_len': ('INT', {'default': 31, 'min': 1, 'max': 31}),
                    'threads': ('INT', {'default': 0, 'min': 0, 'max': 256}),
                    'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
                    'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, transcripts_fasta, output_dir='', decoys_file='', kmer_len=31,
            threads=0, extra_command='', max_parallel=1):
        check_input_format(transcripts_fasta, 'transcripts_fasta', _FASTA)
        check_input_format(decoys_file, 'decoys_file', ('.txt', '.tsv', '.list'))
        refs = _files(transcripts_fasta, 'transcripts_fasta', _FASTA)
        samples = _unique([(sample_name(p), p) for p in refs], 'transcripts_fasta')
        decoys = _files(decoys_file, 'decoys_file', ('.txt', '.tsv', '.list')) if decoys_file else []
        if decoys and len(decoys) not in (1, len(samples)):
            raise ValueError(f'decoys_file: {decoys_file!r}: provide one file or one per reference')
        extra = _extra(extra_command)
        executable = _executable()
        out = _out(output_dir, 'SalmonIndex')

        def one(item):
            i, (sid, fasta) = item
            target = out / sid
            argv = [executable, 'index', '-t', str(fasta), '-i', str(target), '-k', str(kmer_len), '-p', str(threads)]
            if decoys:
                argv += ['-d', str(decoys[0] if len(decoys) == 1 else decoys[i])]
            _run(argv + extra, out, sid, [target / name for name in _INDEX_FILES])
            return str(target)

        return (','.join(run_per_sample(one, enumerate(samples), max_parallel)),)


class SalmonQuantReads:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('quant_sf', 'salmon_out_dir')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'salmon_index_dir': ('STRING', {'default': ''}),
                             'reads_fwd': ('STRING', {'default': ''})},
                'optional': {
                    'output_dir': ('STRING', {'default': ''}),
                    'reads_rev': ('STRING', {'default': ''}),
                    'lane_mode': (['error', 'merge', 'separate'], {'default': 'merge'}),
                    'strandedness': (['', 'auto', 'unstranded', 'forward', 'reverse', 'A', 'U', 'SF', 'SR', 'IU', 'ISF', 'ISR', 'OU', 'OSF', 'OSR', 'MU', 'MSF', 'MSR'], {'default': ''}),
                    'validate_mappings': ('BOOLEAN', {'default': False, 'tooltip': 'Compatibility flag --validateMappings; Salmon 2.8 uses selective alignment by default. Use --sketch in extra_command for sketch mapping.'}),
                    'gc_bias': ('BOOLEAN', {'default': False}),
                    'seq_bias': ('BOOLEAN', {'default': False}),
                    'threads': ('INT', {'default': 0, 'min': 0, 'max': 256}),
                    'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
                    'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, salmon_index_dir, reads_fwd, output_dir='', reads_rev='', strandedness='',
            validate_mappings=False, gc_bias=False, seq_bias=False, threads=0,
            extra_command='', max_parallel=1, lane_mode='merge'):
        check_input_format(reads_fwd, 'reads_fwd', _FASTQ)
        check_input_format(reads_rev, 'reads_rev', _FASTQ)
        merge_dir = (
            Path(output_dir).expanduser().resolve() / '_merged_lanes'
            if str(output_dir).strip()
            else get_default_output_root() / 'SalmonQuantReads_merged_lanes'
        )
        samples = _reads(reads_fwd, reads_rev, lane_mode=lane_mode, merge_dir=merge_dir)
        indexes = _indexes(salmon_index_dir)
        if len(indexes) not in (1, len(samples)):
            raise ValueError(f'salmon_index_dir: {salmon_index_dir!r}: provide one index or one per sample')
        if not strandedness:
            raise ValueError('strandedness: select unstranded, forward, reverse, auto (explicit inference), or a Salmon library code for your library preparation')
        allowed = self.INPUT_TYPES()['optional']['strandedness'][0]
        if strandedness not in allowed:
            raise ValueError(f'strandedness: unknown library type {strandedness!r}; choose a listed library code')
        extra = _extra(extra_command, quant=True)
        executable = _executable()
        out = _out(output_dir, 'SalmonQuantReads')

        def one(item):
            i, (sid, fwd, rev) = item
            lib = {'auto': 'A', 'unstranded': 'IU' if rev else 'U',
                   'forward': 'ISF' if rev else 'SF', 'reverse': 'ISR' if rev else 'SR'}.get(strandedness, strandedness)
            target = out / sid
            argv = [executable, 'quant', '-i', str(indexes[0] if len(indexes) == 1 else indexes[i]),
                    '-l', lib, '-p', str(threads), '-o', str(target)]
            argv += ['-1', str(fwd), '-2', str(rev)] if rev else ['-r', str(fwd)]
            if validate_mappings:
                argv += ['--validateMappings']
            for flag, enabled in (('--gcBias', gc_bias), ('--seqBias', seq_bias)):
                if enabled:
                    argv.append(flag)
            _run(argv + extra, out, sid, [target / 'quant.sf'])
            return str(target / 'quant.sf'), str(target)

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(2))


NODE_CLASS_MAPPINGS = {'SalmonIndex': SalmonIndex, 'SalmonQuantReads': SalmonQuantReads}
NODE_DISPLAY_NAME_MAPPINGS = {'SalmonIndex': 'Salmon: Build Transcriptome Index',
                              'SalmonQuantReads': 'Salmon: Quantify Reads'}
