"""Build transcriptome indexes, quantify reads and convert kallisto HDF5 results.

Python packages: none
External binary: kallisto
"""

import shlex
from pathlib import Path

try:
    from ..common import check_input_format, discover_samples, find_tool, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory
    from ..preprocessing.fastp import _samples
except (ImportError, ValueError):
    try:
        from .common import check_input_format, discover_samples, find_tool, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory
        from .fastp import _samples
    except (ImportError, ValueError):
        from nodes.common import check_input_format, discover_samples, find_tool, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory
        from nodes.fastp import _samples

def _files(value, port, extensions):
    paths = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'{port}: empty or missing path {raw!r}')
        found = scan_directory(path, extensions) if path.is_dir() else [path]
        if not found or any(not p.is_file() or not p.name.lower().endswith(extensions) for p in found):
            raise ValueError(f'{port}: no supported {extensions} files at {path}')
        paths.extend(found)
    return paths


def _unique(samples, port):
    ids = [s[0] for s in samples]
    if len(ids) != len(set(ids)):
        raise ValueError(f'{port}: duplicate sample ids: {ids}; use distinct names before the first dot')
    return samples


def _extra(value, command):
    args = shlex.split(value)
    reserved = {'--index', '--output-dir', '--help', '--version'}
    short = 'ioh' if command != 'h5dump' else 'oh'
    if command == 'quant':
        reserved |= {'--single', '--fr-stranded', '--rf-stranded', '--plaintext',
                     '--threads', '--bootstrap-samples', '--seed', '--fragment-length', '--sd'}
        short += 'tbls'
    if command == 'index':
        reserved |= {'--threads', '--kmer-size', '--tmp'}
        short += 'tkT'
    for token in args:
        if token.split('=', 1)[0] in reserved or (token.startswith('-') and not token.startswith('--') and len(token) > 1 and token[1] in short):
            raise ValueError(f'extra_command: {token!r} replaces managed paths, library settings or required output; use widgets')
    return args


def _out(value, name):
    return resolve_output_dir(value, name)


def _executable():
    exe = find_tool('kallisto')
    if exe is None:
        raise RuntimeError('kallisto executable not found; install bioconda package kallisto')
    return exe


def _run(argv, out, sid, expected):
    record_command(out, argv)
    proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'kallisto failed (exit {proc.returncode}) for {sid}: {proc.stderr}')
    for path in expected:
        if not path.is_file():
            raise RuntimeError(f'kallisto: expected output missing for {sid}: {path}')


class KallistoIndex:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('kallisto_index',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'transcripts_fasta': ('STRING', {'default': ''})},
                'optional': {
                    'output_dir': ('STRING', {'default': ''}),
                    'kmer_len': ('INT', {'default': 31, 'min': 1, 'max': 63}),
                    'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
                    'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
                    'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, transcripts_fasta, output_dir='', kmer_len=31, threads=1,
            extra_command='', max_parallel=1):
        files = _files(transcripts_fasta, 'transcripts_fasta', ('.fa', '.fasta', '.fna', '.fa.gz', '.fasta.gz', '.fna.gz'))
        samples = _unique([(sample_name(p), p) for p in files], 'transcripts_fasta')
        if not 1 <= kmer_len <= 63 or kmer_len % 2 == 0:
            raise ValueError('kmer_len: select an odd integer between 1 and 63')
        extra = _extra(extra_command, 'index')
        exe = _executable()
        out = _out(output_dir, 'KallistoIndex')

        def one(sample):
            sid, fasta = sample
            target = out / f'{sid}.kallisto.idx'
            temp = out / f'{sid}.tmp'
            argv = [exe, 'index', '-i', str(target), '-k', str(kmer_len), '-t', str(threads), '-T', str(temp)] + extra + [str(fasta)]
            _run(argv, out, sid, [target])
            return str(target)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


class KallistoQuant:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('abundance_tsv', 'abundance_h5')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'kallisto_index': ('STRING', {'default': ''}),
                             'reads_fwd': ('STRING', {'default': ''})},
                'optional': {
                    'reads_rev': ('STRING', {'default': ''}),
                    'output_dir': ('STRING', {'default': ''}),
                    'strandedness': (['', 'unstranded', 'forward', 'reverse'], {'default': ''}),
                    'fragment_length': ('FLOAT', {'default': 0.0, 'min': 0.0, 'max': 1000000.0, 'tooltip': '0: estimate from paired reads; required positive value for single-end'}),
                    'fragment_sd': ('FLOAT', {'default': 0.0, 'min': 0.0, 'max': 1000000.0, 'tooltip': '0: estimate from paired reads; required positive value for single-end'}),
                    'bootstrap_samples': ('INT', {'default': 0, 'min': 0, 'max': 1000000}),
                    'seed': ('INT', {'default': 42, 'min': 0, 'max': 2147483647, 'control_after_generate': False}),
                    'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
                    'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
                    'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, kallisto_index, reads_fwd, reads_rev='', output_dir='', strandedness='',
            fragment_length=0.0, fragment_sd=0.0, bootstrap_samples=0, seed=42,
            threads=1, extra_command='', max_parallel=1):
        # fastp's discovery preserves empty mate slots and the upstream sample ids.
        check_input_format(reads_fwd, 'reads_fwd', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        check_input_format(reads_rev, 'reads_rev', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        try:
            samples = _samples(reads_fwd, reads_rev)
        except ValueError as exc:
            raise ValueError(str(exc).replace('read1', 'reads_fwd').replace('read2', 'reads_rev')) from exc
        indexes = _files(kallisto_index, 'kallisto_index', ('.idx', '.kidx', '.index'))
        if len(indexes) not in (1, len(samples)):
            raise ValueError(f'kallisto_index: {kallisto_index!r}: provide one index or one per sample')
        if strandedness not in ('unstranded', 'forward', 'reverse'):
            raise ValueError('strandedness: select unstranded, forward (first read forward), or reverse (first read reverse) for your library preparation')
        if any(r is None for _, _, r in samples) and (fragment_length <= 0 or fragment_sd <= 0):
            raise ValueError('fragment_length and fragment_sd: single-end reads require positive estimates for your library')
        if (fragment_length > 0) != (fragment_sd > 0):
            raise ValueError('fragment_length and fragment_sd: specify both positive values, or leave both 0 for paired-end estimation')
        extra = _extra(extra_command, 'quant')
        exe = _executable()
        out = _out(output_dir, 'KallistoQuant')

        def one(item):
            i, (sid, fwd, rev) = item
            target = out / sid
            target.mkdir(parents=True, exist_ok=True)
            expected = [target / 'abundance.tsv', target / 'abundance.h5', target / 'run_info.json']
            argv = [exe, 'quant', '-i', str(indexes[0] if len(indexes) == 1 else indexes[i]),
                    '-o', str(target), '-t', str(threads), '-b', str(bootstrap_samples), '--seed', str(seed)]
            if strandedness != 'unstranded':
                argv.append('--fr-stranded' if strandedness == 'forward' else '--rf-stranded')
            if rev is None:
                argv.append('--single')
            if fragment_length > 0:
                argv += ['-l', str(fragment_length), '-s', str(fragment_sd)]
            argv += extra + [str(fwd)] + ([str(rev)] if rev else [])
            _run(argv, out, sid, expected)
            return str(expected[0]), str(expected[1])

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(2))


class KallistoH5Dump:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Quantification'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('abundance_tsv',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'abundance_h5': ('STRING', {'default': ''})},
                'optional': {'output_dir': ('STRING', {'default': ''}),
                             'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
                             'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, abundance_h5, output_dir='', extra_command='', max_parallel=1):
        files = _files(abundance_h5, 'abundance_h5', ('.h5',))
        samples = _unique([(p.parent.name if p.name == 'abundance.h5' else sample_name(p), p) for p in files], 'abundance_h5')
        extra = _extra(extra_command, 'h5dump')
        exe = _executable()
        out = _out(output_dir, 'KallistoH5Dump')

        def one(sample):
            sid, source = sample
            target = out / sid
            target.mkdir(parents=True, exist_ok=True)
            result = target / 'abundance.tsv'
            _run([exe, 'h5dump', '-o', str(target)] + extra + [str(source)], out, sid, [result])
            return str(result)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {'KallistoIndex': KallistoIndex, 'KallistoQuant': KallistoQuant, 'KallistoH5Dump': KallistoH5Dump}
NODE_DISPLAY_NAME_MAPPINGS = {'KallistoIndex': 'kallisto: Build Transcriptome Index',
                              'KallistoQuant': 'kallisto: Quantify Reads',
                              'KallistoH5Dump': 'kallisto: Convert HDF5 to TSV'}
