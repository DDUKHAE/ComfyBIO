"""Build HISAT2 indexes and align single-end or paired-end FASTQ reads.

Python packages: none
External binary: hisat2
"""

import shlex
from pathlib import Path

try:
    from ..common import check_input_format, discover_samples, find_tool, is_same_directory_pair, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory
except (ImportError, ValueError):
    try:
        from .common import check_input_format, discover_samples, find_tool, is_same_directory_pair, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory
    except (ImportError, ValueError):
        from nodes.common import check_input_format, discover_samples, find_tool, is_same_directory_pair, record_command, resolve_output_dir, run_per_sample, run_tool, sample_name, scan_directory

_FASTQ = ('.fq', '.fastq', '.fq.gz', '.fastq.gz')


def _files(value, port, extensions):
    paths = []
    for raw in value.split(','):
        p = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not p.exists():
            raise ValueError(f'{port}: file or directory not found: {raw!r}')
        found = scan_directory(p, extensions) if p.is_dir() else [p]
        if not found or any(not x.name.lower().endswith(extensions) for x in found):
            raise ValueError(f'{port}: no supported {extensions} files: {p}')
        paths.extend(found)
    return paths


def _samples(fwd, rev):
    if is_same_directory_pair(fwd, rev):
        rev = ''
    fwds = _files(fwd, 'reads_fwd', _FASTQ)
    if rev.strip(' ,'):
        revs = []
        for raw in rev.split(','):
            revs.extend(_files(raw, 'reads_rev', _FASTQ) if raw.strip() else [None])
        if len(fwds) != len(revs):
            raise ValueError(f'reads_rev: {rev!r}: expected {len(fwds)} mate paths')
        samples = [discover_samples(str(f), str(r) if r else '', extensions=_FASTQ)[0] for f, r in zip(fwds, revs)]
    else:
        samples = []
        for raw in fwd.split(','):
            samples.extend(s for s in discover_samples(raw, extensions=_FASTQ) if s[1].name.lower().endswith(_FASTQ))
        if {p for _, f, r in samples for p in (f, r) if p} != set(fwds):
            raise ValueError(f'reads_fwd: ambiguous sample names: {fwd!r}')
    samples = [(sample_name(Path(sid)), f, r) for sid, f, r in samples]
    if len({s[0] for s in samples}) != len(samples):
        raise ValueError(f'reads_fwd: duplicate sample ids: {fwd!r}')
    return samples


def _out(value, name):
    return resolve_output_dir(value, name)


def _executable(name):
    exe = find_tool(name)
    if exe is None:
        raise RuntimeError(f'{name} executable not found; install bioconda package hisat2')
    return exe


def _extra(value, build=False):
    tokens = shlex.split(value)
    reserved = {'--help', '--usage', '--version', '--threads'}
    if build:
        reserved |= {'--noref', '--justref'}
        shorts = 'cpr3h'
    else:
        reserved |= {'--rna-strandness', '--min-intronlen', '--max-intronlen', '--dta',
                     '--no-spliced-alignment', '--summary-file', '--no-head', '--no-sq',
                     '--sra-acc', '--interleaved', '--qseq', '--12', '--tab5', '--tab6'}
        shorts = 'x12USpqfrch'
    for token in tokens:
        flag = token.split('=', 1)[0]
        if flag in reserved or (not build and flag in {base + suffix for base in ('--un', '--al', '--un-conc', '--al-conc') for suffix in ('', '-gz', '-bz2')}) or (
                token.startswith('-') and not token.startswith('--') and len(token) > 1 and token[1] in shorts):
            raise ValueError(f'extra_command: {token!r} conflicts with managed paths, widgets or file output')
    return tokens


def _run(argv, out, label):
    record_command(out, argv)
    proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'HISAT2 failed (exit {proc.returncode}) for {label}: {proc.stderr}\n{proc.stdout}; check the reported option and extra_command')


def _check(paths):
    for p in paths:
        if p is not None and not p.is_file():
            raise RuntimeError(f'HISAT2: expected output missing: {p}; check extra_command output options')


def _index(raw):
    p = Path(raw.strip()).expanduser().resolve()
    candidates = []
    if raw.strip():
        if p.is_dir():
            candidates = sorted({Path(str(x)[:-6]) for x in p.rglob('*.1.ht2')} |
                                {Path(str(x)[:-7]) for x in p.rglob('*.1.ht2l')})
        else:
            candidate = str(p)
            for ext in ('.ht2', '.ht2l'):
                for i in range(1, 9):
                    if candidate.endswith(f'.{i}{ext}'):
                        candidate = candidate[:-len(f'.{i}{ext}')]
            candidates = [Path(candidate)]
    candidates = [c for c in candidates if any(all(Path(f'{c}.{i}{ext}').is_file() for i in range(1, 9))
                                             for ext in ('.ht2', '.ht2l'))]
    if len(candidates) != 1:
        raise ValueError(f'hisat2_index: expected one complete eight-file index: {raw!r}')
    return candidates[0]


class HISAT2Build:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('hisat2_index',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'genome_fasta': ('STRING', {'default': ''})}, 'optional': {
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, genome_fasta, output_dir='', threads=1, extra_command=''):
        fasta = _files(genome_fasta, 'genome_fasta', ('.fa', '.fasta', '.fna', '.fa.gz', '.fasta.gz', '.fna.gz'))
        extra = _extra(extra_command, build=True)
        exe = _executable('hisat2-build')
        out = _out(output_dir, 'HISAT2Build')
        index = out / 'hisat2_index'
        index.mkdir(exist_ok=True)
        if any(index.iterdir()):
            raise ValueError(f'output_dir: index already exists: {index}; choose an empty output_dir')
        prefix = index / 'genome'
        _run([exe, '-p', str(threads), *extra, ','.join(map(str, fasta)), str(prefix)], out, 'genome_fasta')
        ext = '.ht2l' if Path(f'{prefix}.1.ht2l').is_file() else '.ht2'
        _check([Path(f'{prefix}.{i}{ext}') for i in range(1, 9)])
        return (str(index),)


class HISAT2Align:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',) * 4
    RETURN_NAMES = ('sam', 'summary', 'unmapped_reads_fwd', 'unmapped_reads_rev')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'hisat2_index': ('STRING', {'default': ''}),
                             'reads_fwd': ('STRING', {'default': ''}),
                             'rna_strandness': (['select', 'unstranded', 'F', 'R', 'FR', 'RF'],)},
                'optional': {
            'reads_rev': ('STRING', {'default': ''}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'min_intronlen': ('INT', {'default': 20, 'min': 1, 'max': 10000000}),
            'max_intronlen': ('INT', {'default': 500000, 'min': 1, 'max': 10000000}),
            'dta': ('BOOLEAN', {'default': False}),
            'no_spliced_alignment': ('BOOLEAN', {'default': False}),
            'out_unmapped_fastq': ('BOOLEAN', {'default': False}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, hisat2_index, reads_fwd, output_dir='', rna_strandness='select', reads_rev='',
            threads=1, min_intronlen=20, max_intronlen=500000, dta=False,
            no_spliced_alignment=False, out_unmapped_fastq=False, extra_command='', max_parallel=1):
        check_input_format(reads_fwd, 'reads_fwd', _FASTQ)
        check_input_format(reads_rev, 'reads_rev', _FASTQ)
        samples = _samples(reads_fwd, reads_rev)
        if rna_strandness not in ('unstranded', 'F', 'R', 'FR', 'RF'):
            raise ValueError('rna_strandness: choose unstranded, F/R for single-end, or FR/RF for paired-end according to the library protocol')
        for sid, _, rev in samples:
            allowed = ('unstranded', 'FR', 'RF') if rev else ('unstranded', 'F', 'R')
            if rna_strandness not in allowed:
                raise ValueError(f'rna_strandness: {rna_strandness!r} invalid for {sid}; choose {allowed}')
        if min_intronlen > max_intronlen:
            raise ValueError('min_intronlen must not exceed max_intronlen')
        indexes = [_index(raw) for raw in hisat2_index.split(',')]
        if len(indexes) not in (1, len(samples)):
            raise ValueError(f'hisat2_index: {hisat2_index!r}: expected one index or {len(samples)} indexes')
        extra = _extra(extra_command)
        exe = _executable('hisat2')
        out = _out(output_dir, 'HISAT2Align')

        def one(item):
            i, (sid, fwd, rev) = item
            paths = [out / f'{sid}.aligned.sam', out / f'{sid}.hisat2.summary.txt',
                     out / f'{sid}.unmapped.R1.fastq' if out_unmapped_fastq else None,
                     out / f'{sid}.unmapped.R2.fastq' if out_unmapped_fastq and rev else None]
            if any(p.exists() for p in paths if p is not None):
                raise ValueError(f'output_dir: sample output already exists for {sid}: {out}; choose an empty output_dir')
            argv = [exe, '-x', str(indexes[0 if len(indexes) == 1 else i])]
            argv += ['-1', str(fwd), '-2', str(rev)] if rev else ['-U', str(fwd)]
            argv += ['-S', str(paths[0]), '--summary-file', str(paths[1]), '-p', str(threads),
                     '--min-intronlen', str(min_intronlen), '--max-intronlen', str(max_intronlen)]
            if rna_strandness != 'unstranded':
                argv += ['--rna-strandness', rna_strandness]
            if dta:
                argv.append('--dta')
            if no_spliced_alignment:
                argv.append('--no-spliced-alignment')
            if out_unmapped_fastq:
                argv += ['--un-conc', str(out / f'{sid}.unmapped.R%.fastq')] if rev else ['--un', str(paths[2])]
            _run(argv + extra, out, sid)
            _check(paths)
            return tuple(str(p) if p is not None else '' for p in paths)

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(4))


NODE_CLASS_MAPPINGS = {'HISAT2Build': HISAT2Build, 'HISAT2Align': HISAT2Align}
NODE_DISPLAY_NAME_MAPPINGS = {'HISAT2Build': 'HISAT2: Build Genome Index',
                              'HISAT2Align': 'HISAT2: Align RNA-seq Reads'}
