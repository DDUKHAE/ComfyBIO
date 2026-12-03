"""Build Bowtie2 indexes and align single-end or paired-end FASTQ reads.

Python packages: none
External binary: bowtie2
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
        raise RuntimeError(f'{name} executable not found; install bioconda package bowtie2')
    return exe


_PARTS = ('1', '2', '3', '4', 'rev.1', 'rev.2')


def _index(raw):
    p = Path(raw.strip()).expanduser().resolve()
    candidates = []
    if raw.strip():
        if p.is_dir():
            candidates = sorted({Path(str(x)[:-len('.1' + ext)])
                                 for ext in ('.bt2', '.bt2l') for x in p.rglob('*' + '.1' + ext)
                                 if not x.name.endswith('.rev.1' + ext)})
        else:
            candidate = str(p)
            for ext in ('.bt2', '.bt2l'):
                for part in sorted(_PARTS, key=len, reverse=True):
                    suffix = f'.{part}{ext}'
                    if candidate.endswith(suffix):
                        candidate = candidate[:-len(suffix)]
                        break
            candidates = [Path(candidate)]
    candidates = [c for c in candidates if any(all(Path(f'{c}.{i}{ext}').is_file() for i in _PARTS)
                                             for ext in ('.bt2', '.bt2l'))]
    if len(candidates) != 1:
        raise ValueError(f'bowtie2_index: expected one complete six-file index: {raw!r}')
    return candidates[0]


def _extra(value, build=False):
    tokens = shlex.split(value)
    reserved = {'--help', '--h', '--version', '--threads'}
    if build:
        reserved |= {'--noref', '--justref'}
        shorts = 'cr3h'
    else:
        reserved |= {'--no-head', '--no-sq', '--interleaved', '--tab5', '--tab6', '--qseq',
                     '--local', '--end-to-end', '--fr', '--rf', '--ff', '--minins', '--maxins'}
        shorts = 'x12USpbqfrFchIX'
    for token in tokens:
        flag = token.split('=', 1)[0]
        if flag in reserved or (not build and flag in {base + suffix for base in ('--un', '--al', '--un-conc', '--al-conc') for suffix in ('', '-gz', '-bz2', '-lz4')}) or (
                token.startswith('-') and not token.startswith('--') and len(token) > 1 and token[1] in shorts):
            raise ValueError(f'extra_command: {token!r} conflicts with managed paths, widgets or file output')
    return tokens


def _run(argv, out, label, summary=None):
    record_command(out, argv)
    if summary:
        with summary.open('w') as stream:
            proc = run_tool(argv, cwd=str(out), stdout=stream, stderr=stream, text=True)
        error = summary.read_text() if proc.returncode else ''
    else:
        proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
        error = proc.stderr
    if proc.returncode:
        raise RuntimeError(f'Bowtie2 failed (exit {proc.returncode}) for {label}: {error}; check the reported option and extra_command')


def _check(paths):
    for p in paths:
        if p is not None and not p.is_file():
            raise RuntimeError(f'Bowtie2: expected output missing: {p}; check extra_command output options')


class Bowtie2Build:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('bowtie2_index',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'genome_fasta': ('STRING', {'default': ''})}, 'optional': {
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, genome_fasta, output_dir='', threads=1, extra_command=''):
        fasta = _files(genome_fasta, 'genome_fasta', ('.fa', '.fasta', '.fna', '.fa.gz', '.fasta.gz', '.fna.gz'))
        extra = _extra(extra_command, build=True)
        exe = _executable('bowtie2-build')
        out = _out(output_dir, 'Bowtie2Build')
        index = out / 'bowtie2_index'
        index.mkdir(exist_ok=True)
        if any(index.iterdir()):
            raise ValueError(f'output_dir: index already exists: {index}; choose an empty output_dir')
        prefix = index / 'genome'
        _run([exe, '--threads', str(threads), *extra, ','.join(map(str, fasta)), str(prefix)], out, 'genome_fasta')
        ext = '.bt2l' if Path(f'{prefix}.1.bt2l').is_file() else '.bt2'
        _check([Path(f'{prefix}.{i}{ext}') for i in _PARTS])
        return (str(index),)


class Bowtie2Align:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',) * 4
    RETURN_NAMES = ('sam', 'summary', 'unmapped_reads_fwd', 'unmapped_reads_rev')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'bowtie2_index': ('STRING', {'default': ''}),
                             'reads_fwd': ('STRING', {'default': ''})}, 'optional': {
            'reads_rev': ('STRING', {'default': ''}),
            'mode': (['end-to-end', 'local'],),
            'preset': (['sensitive', 'very-sensitive', 'fast', 'very-fast'],),
            'pair_orientation': (['select', 'fr', 'rf', 'ff'],),
            'minins': ('INT', {'default': 0, 'min': 0, 'max': 10000000}),
            'maxins': ('INT', {'default': 500, 'min': 0, 'max': 10000000}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'out_unmapped_fastq': ('BOOLEAN', {'default': False}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, bowtie2_index, reads_fwd, output_dir='', reads_rev='', mode='end-to-end',
            preset='sensitive', pair_orientation='select', minins=0, maxins=500, threads=1,
            out_unmapped_fastq=False, extra_command='', max_parallel=1):
        check_input_format(reads_fwd, 'reads_fwd', _FASTQ)
        check_input_format(reads_rev, 'reads_rev', _FASTQ)
        samples = _samples(reads_fwd, reads_rev)
        if any(r for _, _, r in samples) and pair_orientation not in ('fr', 'rf', 'ff'):
            raise ValueError('pair_orientation: choose fr, rf or ff according to the paired-end library protocol')
        if mode not in ('end-to-end', 'local') or preset not in ('sensitive', 'very-sensitive', 'fast', 'very-fast'):
            raise ValueError('mode/preset: choose a supported Bowtie2 alignment mode and preset')
        if minins > maxins:
            raise ValueError('minins must not exceed maxins')
        indexes = [_index(raw) for raw in bowtie2_index.split(',')]
        if len(indexes) not in (1, len(samples)):
            raise ValueError(f'bowtie2_index: {bowtie2_index!r}: expected one index or {len(samples)} indexes')
        extra = _extra(extra_command)
        exe = _executable('bowtie2')
        out = _out(output_dir, 'Bowtie2Align')

        def one(item):
            i, (sid, fwd, rev) = item
            paths = [out / f'{sid}.aligned.sam', out / f'{sid}.bowtie2.summary.txt',
                     out / f'{sid}.unmapped.R1.fastq' if out_unmapped_fastq else None,
                     out / f'{sid}.unmapped.R2.fastq' if out_unmapped_fastq and rev else None]
            if any(p.exists() for p in paths if p is not None):
                raise ValueError(f'output_dir: sample output already exists for {sid}: {out}; choose an empty output_dir')
            argv = [exe, '-x', str(indexes[0 if len(indexes) == 1 else i])]
            argv += ['-1', str(fwd), '-2', str(rev)] if rev else ['-U', str(fwd)]
            argv += ['-S', str(paths[0]), '-p', str(threads), '--' + mode,
                     '--' + preset + ('-local' if mode == 'local' else '')]
            if rev:
                argv += ['--' + pair_orientation, '-I', str(minins), '-X', str(maxins)]
            if out_unmapped_fastq:
                argv += ['--un-conc', str(out / f'{sid}.unmapped.R%.fastq')] if rev else ['--un', str(paths[2])]
            _run(argv + extra, out, sid, paths[1])
            _check(paths)
            return tuple(str(p) if p is not None else '' for p in paths)

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(4))


NODE_CLASS_MAPPINGS = {'Bowtie2Build': Bowtie2Build, 'Bowtie2Align': Bowtie2Align}
NODE_DISPLAY_NAME_MAPPINGS = {'Bowtie2Build': 'Bowtie2: Build Reference Index',
                              'Bowtie2Align': 'Bowtie2: Align Reads'}
