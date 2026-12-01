"""Sort, filter, convert, and mark duplicate SAM/BAM/CRAM alignments.

Python packages: none
External binary: samtools (bioconda package samtools)
"""

import shlex
import shutil
import subprocess
from pathlib import Path

try:
    from ..common import check_input_format, discover_samples, ensure_bam_index, find_tool, record_command, resolve_output_dir, resolve_tool_environment, run_per_sample, run_tool, sample_name, scan_directory
except (ImportError, ValueError):
    try:
        from .common import check_input_format, discover_samples, ensure_bam_index, find_tool, record_command, resolve_output_dir, resolve_tool_environment, run_per_sample, run_tool, sample_name, scan_directory
    except (ImportError, ValueError):
        from nodes.common import check_input_format, discover_samples, ensure_bam_index, find_tool, record_command, resolve_output_dir, resolve_tool_environment, run_per_sample, run_tool, sample_name, scan_directory

def _samples(value):
    paths = []
    for raw in value.split(','):
        if not raw.strip():
            raise ValueError(f'input_bam: empty path {raw!r}')
        path = Path(raw.strip()).expanduser().resolve()
        if path.is_dir():
            found = scan_directory(path, ('.sam', '.bam', '.cram'))
            if not found:
                raise ValueError(f'input_bam: no SAM/BAM/CRAM files in {path}')
            paths.extend(found)
        elif path.is_file() and path.suffix.lower() in ('.sam', '.bam', '.cram'):
            paths.append(path)
        else:
            raise ValueError(f'input_bam: SAM/BAM/CRAM file or directory not found: {path}')
    samples = [(sample_name(p), p, None) for _, p, _ in discover_samples(','.join(map(str, paths)))]
    ids = [sid for sid, _, _ in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f'input_bam: duplicate sample ids in {value!r}: {ids}')
    return samples


def _extra(value, command):
    extra = shlex.split(value)
    long = {'--output', '--output-fmt', '--help', '--version'}
    short = 'oO?'
    if command == 'view':
        long |= {'--count', '--header-only', '--no-header', '--bam', '--cram', '--uncompressed', '--fast'}
        short += 'cHhCb1u'
    for token in extra:
        if token.split('=', 1)[0] in long or (
                token.startswith('-') and not token.startswith('--') and len(token) > 1 and token[1] in short):
            raise ValueError(f'extra_command: {token!r} replaces managed output or bypasses alignment output; use output_dir/output_format')
    return extra


def _out(value, name, target_names=()):
    return resolve_output_dir(value, name)


def _run(argv, out, sid, target, hint=''):
    if target.exists():
        raise ValueError(f'output_dir: sample output already exists: {target}; choose an empty output_dir')
    record_command(out, argv)
    proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'samtools {argv[1]} failed (exit {proc.returncode}) for {sid}: {proc.stderr}\n{hint}')
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError(f'samtools {argv[1]}: expected output missing or empty for {sid}: {target}')


def _is_modern_samtools(exe):
    if not exe:
        return False
    if not Path(exe).is_file():
        return True
    try:
        return subprocess.run([exe, '--version'], capture_output=True, text=True, timeout=5).returncode == 0
    except OSError:
        return False


def _resolve_samtools():
    exe = find_tool('samtools')
    if not exe or _is_modern_samtools(exe):
        return exe
    for env_name in ('bulk_rna_seq', 'samtools'):
        try:
            cand = resolve_tool_environment('samtools', requested_env=env_name)[1]
        except (EnvironmentError, FileNotFoundError):
            continue
        if _is_modern_samtools(cand):
            return cand
    which_hit = shutil.which('samtools')
    if _is_modern_samtools(which_hit):
        return which_hit
    return exe


def _setup(input_bam, extra_command, command, output_format):
    samples = _samples(input_bam)
    if output_format not in ('BAM', 'SAM', 'CRAM'):
        raise ValueError(f'output_format: unsupported value {output_format!r}; choose BAM, SAM or CRAM')
    extra = _extra(extra_command, command)
    exe = _resolve_samtools()
    if exe is None:
        raise RuntimeError('samtools executable not found; install bioconda package samtools')
    return samples, extra, exe


def _options():
    return {
        'threads': ('INT', {'default': 0, 'min': 0, 'max': 256}),
        'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
        'output_dir': ('STRING', {'default': ''}),
        'output_format': (['BAM', 'SAM', 'CRAM'], {'default': 'BAM'}),
        'extra_command': ('STRING', {'default': '', 'multiline': True}),
    }


class SamtoolsSort:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('sorted_bam',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'sort_by': (['coordinate', 'name', 'name_ascii'], {'default': 'coordinate'}),
            'memory_per_thread': ('STRING', {'default': '768M'}), **_options()}}

    def run(self, input_bam, output_dir='', threads=0, extra_command='', max_parallel=1,
            sort_by='coordinate', memory_per_thread='768M', output_format='BAM'):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        samples, extra, exe = _setup(input_bam, extra_command, 'sort', output_format)
        if sort_by not in ('coordinate', 'name', 'name_ascii'):
            raise ValueError(f'sort_by: unsupported value {sort_by!r}')
        out = _out(output_dir, 'SamtoolsSort', [f'{sid}.sorted.{output_format.lower()}' for sid, _, _ in samples])

        def one(sample):
            sid, source, _ = sample
            target = out / f'{sid}.sorted.{output_format.lower()}'
            argv = [exe, 'sort', '-@', str(threads), '-m', str(memory_per_thread), '-O', output_format]
            if sort_by != 'coordinate':
                argv.append('-n' if sort_by == 'name' else '-N')
            argv += [*extra, '-o', str(target), str(source)]
            _run(argv, out, sid, target)
            if output_format == 'BAM' and sort_by == 'coordinate':
                try:
                    ensure_bam_index(target)
                except RuntimeError:
                    pass
            return str(target)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


class SamtoolsMarkdup:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('marked_bam',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'remove_duplicates': ('BOOLEAN', {'default': False}),
            'mode': (['t', 's'], {'default': 't'}),
            'optical_distance': ('INT', {'default': 0, 'min': 0, 'max': 10000000}),
            'prepare_mates': ('BOOLEAN', {'default': False}), **_options()}}

    def run(self, input_bam, output_dir='', threads=0, extra_command='', max_parallel=1,
            remove_duplicates=False, mode='t', optical_distance=0, prepare_mates=False, output_format='BAM'):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        samples, extra, exe = _setup(input_bam, extra_command, 'markdup', output_format)
        if mode not in ('t', 's'):
            raise ValueError(f'mode: unsupported value {mode!r}; choose t or s')
        out = _out(output_dir, 'SamtoolsMarkdup', [f'{sid}.marked.{output_format.lower()}' for sid, _, _ in samples])

        def one(sample):
            sid, source, _ = sample
            target = out / f'{sid}.marked.{output_format.lower()}'
            if target.exists():
                raise ValueError(f'output_dir: sample output already exists: {target}; choose an empty output_dir')
            if prepare_mates:
                named = out / f'{sid}.namesorted.bam'
                fixed = out / f'{sid}.fixmate.bam'
                coord = out / f'{sid}.fixmate.sorted.bam'
                for argv, path in (
                    ([exe, 'sort', '-n', '-@', str(threads), '-O', 'BAM', '-o', str(named), str(source)], named),
                    ([exe, 'fixmate', '-m', '-@', str(threads), '-O', 'BAM', str(named), str(fixed)], fixed),
                    ([exe, 'sort', '-@', str(threads), '-O', 'BAM', '-o', str(coord), str(fixed)], coord)):
                    _run(argv, out, sid, path)
                source = coord
            argv = [exe, 'markdup', '-@', str(threads), '-O', output_format, '-m', mode, '-d', str(optical_distance)]
            if remove_duplicates:
                argv.append('-r')
            argv += [*extra, str(source), str(target)]
            _run(argv, out, sid, target,
                 'Input must be coordinate sorted with MC/ms mate tags. Set prepare_mates=True to run name sort, fixmate -m and coordinate sort before markdup.')
            if output_format == 'BAM':
                try:
                    ensure_bam_index(target)
                except RuntimeError:
                    pass
            return str(target)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


class SamtoolsView:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('filtered_bam',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'min_mapq': ('INT', {'default': 0, 'min': 0, 'max': 255}),
            'require_flags': ('INT', {'default': 0, 'min': 0, 'max': 65535}),
            'exclude_flags': ('INT', {'default': 0, 'min': 0, 'max': 65535}), **_options()}}

    def run(self, input_bam, output_dir='', min_mapq=0, require_flags=0, exclude_flags=0,
            threads=0, extra_command='', max_parallel=1, output_format='BAM'):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        samples, extra, exe = _setup(input_bam, extra_command, 'view', output_format)
        out = _out(output_dir, 'SamtoolsView', [f'{sid}.filtered.{output_format.lower()}' for sid, _, _ in samples])

        def one(sample):
            sid, source, _ = sample
            target = out / f'{sid}.filtered.{output_format.lower()}'
            argv = [exe, 'view', '-@', str(threads), '-O', output_format, '-q', str(min_mapq),
                    '-f', str(require_flags), '-F', str(exclude_flags)]
            if output_format == 'SAM':
                argv.append('-h')
            argv += ['-o', str(target), str(source), *extra]
            _run(argv, out, sid, target)
            if output_format == 'BAM':
                try:
                    ensure_bam_index(target)
                except RuntimeError:
                    pass
            return str(target)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


class SamtoolsIndex:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('bam_file', 'bai_index')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'threads': ('INT', {'default': 1, 'min': 0, 'max': 256}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, input_bam, output_dir='', threads=1, max_parallel=1, extra_command=''):
        check_input_format(input_bam, 'input_bam', ('.bam', '.cram'))
        samples = _samples(input_bam)
        extra = shlex.split(extra_command)
        exe = _resolve_samtools()
        if exe is None:
            raise RuntimeError('samtools executable not found; install bioconda package samtools')
        out = _out(output_dir, 'SamtoolsIndex', [f'{source.name}.bai' for _, source, _ in samples])

        def one(sample):
            sid, source, _ = sample
            bai = out / f'{source.name}.bai'
            argv = [exe, 'index', '-@', str(threads), *extra, str(source), str(bai)]
            _run(argv, out, sid, bai)
            return str(source), str(bai)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(','.join(row[i] for row in rows) for i in range(2))


class SamtoolsFastq:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('read1', 'read2')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'paired_end': ('BOOLEAN', {'default': True}),
            'threads': ('INT', {'default': 1, 'min': 0, 'max': 256}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, input_bam, output_dir='', paired_end=True, threads=1, max_parallel=1, extra_command=''):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        samples = _samples(input_bam)
        extra = shlex.split(extra_command)
        exe = _resolve_samtools()
        if exe is None:
            raise RuntimeError('samtools executable not found; install bioconda package samtools')
        out = _out(output_dir, 'SamtoolsFastq', [f'{sid}.extracted.R1.fastq.gz' for sid, _, _ in samples])

        def one(sample):
            sid, source, _ = sample
            r1 = out / f'{sid}.extracted.R1.fastq.gz'
            r2 = (out / f'{sid}.extracted.R2.fastq.gz') if paired_end else None
            argv = [exe, 'fastq', '-@', str(threads)]
            if paired_end:
                argv += ['-1', str(r1), '-2', str(r2), '-0', '/dev/null', '-s', '/dev/null', '-n']
            else:
                argv += ['-0', str(r1)]
            argv += [*extra, str(source)]
            _run(argv, out, sid, r1)
            return str(r1), (str(r2) if r2 and r2.exists() else '')

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(','.join(row[i] for row in rows) for i in range(2))


class SamtoolsStats:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('stats_txt', 'flagstat_txt')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'threads': ('INT', {'default': 1, 'min': 0, 'max': 256}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, input_bam, output_dir='', threads=1, max_parallel=1, extra_command=''):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        samples = _samples(input_bam)
        extra = shlex.split(extra_command)
        exe = _resolve_samtools()
        if exe is None:
            raise RuntimeError('samtools executable not found; install bioconda package samtools')
        out = _out(output_dir, 'SamtoolsStats', [f'{sid}.stats.txt' for sid, _, _ in samples])

        def one(sample):
            sid, source, _ = sample
            stats_f = out / f'{sid}.stats.txt'
            flag_f = out / f'{sid}.flagstat.txt'
            for cmd, target in (('stats', stats_f), ('flagstat', flag_f)):
                argv = [exe, cmd, '-@', str(threads), *extra, str(source)]
                record_command(out, argv)
                with open(target, 'w', encoding='utf-8') as fh:
                    proc = run_tool(argv, cwd=str(out), stdout=fh, stderr=-1, text=True)
                if proc.returncode:
                    raise RuntimeError(f'samtools {cmd} failed for {sid}: {proc.stderr}')
            return str(stats_f), str(flag_f)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(','.join(row[i] for row in rows) for i in range(2))


class SamtoolsConsensus:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('consensus_fasta',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'min_depth': ('INT', {'default': 1, 'min': 1, 'max': 10000}),
            'threads': ('INT', {'default': 1, 'min': 0, 'max': 256}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, input_bam, output_dir='', min_depth=1, threads=1, max_parallel=1, extra_command=''):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam', '.cram'))
        samples = _samples(input_bam)
        extra = shlex.split(extra_command)
        exe = _resolve_samtools()
        if exe is None:
            raise RuntimeError('samtools executable not found; install bioconda package samtools')
        out = _out(output_dir, 'SamtoolsConsensus', [f'{sid}.consensus.fasta' for sid, _, _ in samples])

        def one(sample):
            sid, source, _ = sample
            fasta = out / f'{sid}.consensus.fasta'
            argv = [exe, 'consensus', '-@', str(threads), '-d', str(min_depth), '-f', 'fasta',
                    '-o', str(fasta), *extra, str(source)]
            _run(argv, out, sid, fasta)
            return str(fasta)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {
    'SamtoolsSort': SamtoolsSort,
    'SamtoolsMarkdup': SamtoolsMarkdup,
    'SamtoolsView': SamtoolsView,
    'SamtoolsIndex': SamtoolsIndex,
    'SamtoolsFastq': SamtoolsFastq,
    'SamtoolsStats': SamtoolsStats,
    'SamtoolsConsensus': SamtoolsConsensus,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    'SamtoolsSort': 'samtools: Sort Alignments',
    'SamtoolsMarkdup': 'samtools: Mark Duplicates',
    'SamtoolsView': 'samtools: Filter and Convert Alignments',
    'SamtoolsIndex': 'samtools: Index BAM/CRAM',
    'SamtoolsFastq': 'samtools: Extract FASTQ from BAM',
    'SamtoolsStats': 'samtools: Alignment Stats & Flagstat',
    'SamtoolsConsensus': 'samtools: Call Consensus FASTA',
}
