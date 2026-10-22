"""Sort, filter, convert, and mark duplicate SAM/BAM/CRAM alignments.

Python packages: none
External binary: samtools (bioconda package samtools)
"""

import shlex
from pathlib import Path

try:
    from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
except ImportError:
    from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name


def _samples(value):
    paths = []
    for raw in value.split(','):
        if not raw.strip():
            raise ValueError(f'input_bam: empty path {raw!r}')
        path = Path(raw.strip()).expanduser().resolve()
        if path.is_dir():
            found = sorted(p for p in path.rglob('*') if p.is_file() and p.suffix.lower() in ('.sam', '.bam', '.cram'))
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


def _out(value, name):
    if value:
        out = Path(value).expanduser().resolve()
    else:
        try:
            import folder_paths
        except ImportError:
            out = Path('output').resolve() / name
        else:
            out = Path(folder_paths.get_output_directory()).resolve() / name
    out.mkdir(parents=True, exist_ok=True)
    return out


def _run(argv, out, sid, target, hint=''):
    if target.exists():
        raise ValueError(f'output_dir: sample output already exists: {target}; choose an empty output_dir')
    record_command(out, argv)
    proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'samtools {argv[1]} failed (exit {proc.returncode}) for {sid}: {proc.stderr}\n{hint}')
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError(f'samtools {argv[1]}: expected output missing or empty for {sid}: {target}')


def _setup(input_bam, extra_command, command, output_format):
    samples = _samples(input_bam)
    if output_format not in ('BAM', 'SAM', 'CRAM'):
        raise ValueError(f'output_format: unsupported value {output_format!r}; choose BAM, SAM or CRAM')
    extra = _extra(extra_command, command)
    exe = find_tool('samtools')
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
        out = _out(output_dir, 'SamtoolsSort')

        def one(sample):
            sid, source, _ = sample
            target = out / f'{sid}.sorted.{output_format.lower()}'
            argv = [exe, 'sort', '-@', str(threads), '-m', str(memory_per_thread), '-O', output_format]
            if sort_by != 'coordinate':
                argv.append('-n' if sort_by == 'name' else '-N')
            argv += [*extra, '-o', str(target), str(source)]
            _run(argv, out, sid, target)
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
        out = _out(output_dir, 'SamtoolsMarkdup')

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
        out = _out(output_dir, 'SamtoolsView')

        def one(sample):
            sid, source, _ = sample
            target = out / f'{sid}.filtered.{output_format.lower()}'
            argv = [exe, 'view', '-@', str(threads), '-O', output_format, '-q', str(min_mapq),
                    '-f', str(require_flags), '-F', str(exclude_flags)]
            if output_format == 'SAM':
                argv.append('-h')
            argv += ['-o', str(target), str(source), *extra]
            _run(argv, out, sid, target)
            return str(target)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {'SamtoolsSort': SamtoolsSort, 'SamtoolsMarkdup': SamtoolsMarkdup, 'SamtoolsView': SamtoolsView}
NODE_DISPLAY_NAME_MAPPINGS = {'SamtoolsSort': 'samtools: Sort Alignments',
                              'SamtoolsMarkdup': 'samtools: Mark Duplicates',
                              'SamtoolsView': 'samtools: Filter and Convert Alignments'}
