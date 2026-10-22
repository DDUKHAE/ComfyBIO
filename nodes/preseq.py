"""Predict library complexity and sequencing yield with preseq lc_extrap.

Python packages: none
External binary: preseq
"""

import shlex
from pathlib import Path

try:
    from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
except ImportError:
    from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name


def _samples(value, input_format):
    extensions = {'bam': ('.bam',), 'bed': ('.bed', '.mr'),
                  'histogram': ('.txt', '.hist', '.tsv'), 'values': ('.txt', '.vals', '.tsv')}
    if input_format not in extensions:
        raise ValueError(f'input_format: unsupported format {input_format!r}')
    paths = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'input_bam: empty or missing path {raw!r}')
        found = sorted(p for p in path.rglob('*') if p.is_file() and p.name.lower().endswith(extensions[input_format])) if path.is_dir() else [path]
        if not found or any(not p.is_file() or not p.name.lower().endswith(extensions[input_format]) for p in found):
            raise ValueError(f'input_bam: no {input_format} files at {path}')
        paths.extend(found)
    samples = [(sample_name(p), p, None) for _, p, _ in discover_samples(','.join(map(str, paths)))]
    ids = [s[0] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f'input_bam: duplicate sample ids in {value!r}: {ids}')
    return samples


class Preseq:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/QC'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('report',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'input_bam': ('STRING', {'default': ''})}, 'optional': {
            'input_format': (['bam', 'bed', 'histogram', 'values'], {'default': 'bam'}),
            'paired_end': (['choose', 'single', 'paired'], {'default': 'choose'}),
            'extrap': ('FLOAT', {'default': 10000000000.0, 'min': 1.0, 'max': 1e15}),
            'step': ('FLOAT', {'default': 1000000.0, 'min': 1.0, 'max': 1e15}),
            'boots': ('INT', {'default': 100, 'min': 1, 'max': 1000000}),
            'cval': ('FLOAT', {'default': 0.95, 'min': 0.000001, 'max': 0.999999}),
            'seg_len': ('INT', {'default': 5000, 'min': 1, 'max': 2147483647}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, input_bam, output_dir='', input_format='bam', paired_end='choose',
            extrap=10000000000.0, step=1000000.0, boots=100, cval=0.95,
            seg_len=5000, extra_command='', max_parallel=1):
        if input_format in ('bam', 'bed', 'histogram', 'values'):
            check_input_format(input_bam, 'input_bam', {'bam': ('.bam',), 'bed': ('.bed', '.mr'),
                'histogram': ('.txt', '.hist', '.tsv'), 'values': ('.txt', '.vals', '.tsv')}[input_format])
        samples = _samples(input_bam, input_format)
        if input_format in ('bam', 'bed') and paired_end not in ('single', 'paired'):
            raise ValueError('paired_end: choose single for individual reads or paired for read pairs; BAM/BED input must be coordinate sorted and retain duplicates')
        if extrap <= 0 or step <= 0 or boots < 1 or not 0 < cval < 1 or seg_len < 1:
            raise ValueError('extrap, step, boots and seg_len must be positive; cval must be between 0 and 1')
        extra = shlex.split(extra_command)
        for token in extra:
            flag = token.split('=', 1)[0]
            if flag.startswith('-o') or flag in ('-?', '-help', '--help', '-about', '-B', '-bam', '-H', '-hist', '-V', '-vals', '-P', '-pe'):
                raise ValueError(f'extra_command: {token!r} overrides managed output/input format or bypasses execution; use output_dir, input_format and paired_end')
        executable = find_tool('preseq')
        if executable is None:
            raise RuntimeError('preseq executable not found; install bioconda package preseq')
        if output_dir:
            out = Path(output_dir).expanduser().resolve()
        else:
            try:
                import folder_paths
            except ImportError:
                out = Path('output').resolve() / 'Preseq'
            else:
                out = Path(folder_paths.get_output_directory()).resolve() / 'Preseq'
        out.mkdir(parents=True, exist_ok=True)

        def one(sample):
            sid, source, _ = sample
            target = out / f'{sid}.lc_extrap.txt'
            target.unlink(missing_ok=True)
            argv = [executable, 'lc_extrap', '-o', str(target), '-extrap', str(extrap),
                    '-step', str(step), '-boots', str(boots), '-cval', str(cval), '-seg_len', str(seg_len)]
            if input_format != 'bed':
                argv += [{'bam': '-B', 'histogram': '-H', 'values': '-V'}[input_format]]
            if input_format in ('bam', 'bed') and paired_end == 'paired':
                argv += ['-P']
            argv += [*extra, str(source)]
            record_command(out, argv)
            proc = run_tool(argv, capture_output=True, text=True)
            (out / f'{sid}.lc_extrap.stderr.log').write_text(proc.stderr, encoding='utf-8')
            if proc.returncode:
                target.unlink(missing_ok=True)
                raise RuntimeError(f'preseq lc_extrap failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check input_format, paired_end, seg_len and extra_command; retain duplicates in the input')
            if not target.is_file() or not target.stat().st_size:
                raise RuntimeError(f'preseq lc_extrap: expected output missing for {sid}: {target}')
            return str(target)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {'Preseq': Preseq}
NODE_DISPLAY_NAME_MAPPINGS = {'Preseq': 'preseq: Extrapolate library complexity'}
