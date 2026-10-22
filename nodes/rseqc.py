"""Infer RNA-seq library layout and strandedness from SAM/BAM alignments.

Python packages: none
External binary: rseqc
"""

import shlex
from pathlib import Path

try:
    from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
except ImportError:
    from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name


def _files(value, port, extensions):
    paths = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'{port}: empty or missing path {raw!r}')
        found = sorted(p for p in path.rglob('*') if p.is_file() and p.name.lower().endswith(extensions)) if path.is_dir() else [path]
        if not found or any(not p.is_file() or not p.name.lower().endswith(extensions) for p in found):
            raise ValueError(f'{port}: no supported {extensions} files at {path}')
        paths.extend(found)
    return paths


def _samples(value):
    paths = _files(value, 'input_bam', ('.bam', '.sam'))
    samples = [(sample_name(p), p, None) for _, p, _ in discover_samples(','.join(map(str, paths)))]
    ids = [s[0] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f'input_bam: duplicate sample ids in {value!r}: {ids}')
    return samples


class RSeQCInferExperiment:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/RNA-seq'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('report',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'input_bam': ('STRING', {'default': ''}),
            'refgene_bed': ('STRING', {'default': ''})}, 'optional': {
            'sample_size': ('INT', {'default': 200000, 'min': 1, 'max': 2147483647}),
            'mapq': ('INT', {'default': 30, 'min': 0, 'max': 255}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, input_bam, refgene_bed, output_dir='', sample_size=200000,
            mapq=30, extra_command='', max_parallel=1):
        check_input_format(input_bam, 'input_bam', ('.bam', '.sam'))
        check_input_format(refgene_bed, 'refgene_bed', ('.bed', '.bed12'))
        samples = _samples(input_bam)
        beds = _files(refgene_bed, 'refgene_bed', ('.bed', '.bed12'))
        if len(beds) not in (1, len(samples)):
            raise ValueError(f'refgene_bed: {refgene_bed!r}: provide one BED or one per sample ({len(samples)})')
        extra = shlex.split(extra_command)
        for token in extra:
            flag = token.split('=', 1)[0]
            if (flag.startswith('--') and any(name.startswith(flag) for name in ('--input-file', '--refgene', '--help', '--version'))
                    or token.startswith('-') and not token.startswith('--') and len(token) > 1 and token[1] in 'irh'):
                raise ValueError(f'extra_command: {token!r} replaces managed input paths or bypasses execution; use the input widgets')
        executable = find_tool('infer_experiment.py')
        if executable is None:
            raise RuntimeError('infer_experiment.py executable not found; install bioconda package rseqc')
        if output_dir:
            out = Path(output_dir).expanduser().resolve()
        else:
            try:
                import folder_paths
            except ImportError:
                out = Path('output').resolve() / 'RSeQCInferExperiment'
            else:
                out = Path(folder_paths.get_output_directory()).resolve() / 'RSeQCInferExperiment'
        out.mkdir(parents=True, exist_ok=True)

        def one(item):
            i, (sid, source, _) = item
            bed = beds[0] if len(beds) == 1 else beds[i]
            target = out / f'{sid}.infer_experiment.txt'
            target.unlink(missing_ok=True)
            pending = target.with_suffix('.tmp')
            argv = [executable, '-i', str(source), '-r', str(bed),
                    '-s', str(sample_size), '-q', str(mapq), *extra]
            record_command(out, argv)
            with pending.open('w', encoding='utf-8') as stream:
                proc = run_tool(argv, stdout=stream, stderr=-1, text=True)
            (out / f'{sid}.infer_experiment.stderr.log').write_text(proc.stderr, encoding='utf-8')
            if proc.returncode:
                pending.unlink(missing_ok=True)
                raise RuntimeError(f'infer_experiment.py failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check refgene_bed, sample_size, mapq and extra_command')
            if not pending.is_file() or not pending.stat().st_size:
                pending.unlink(missing_ok=True)
                raise RuntimeError(f'infer_experiment.py: expected output missing for {sid}: {target}; check input_bam and refgene_bed')
            pending.replace(target)
            return str(target)

        return (','.join(run_per_sample(one, enumerate(samples), max_parallel)),)


NODE_CLASS_MAPPINGS = {'RSeQCInferExperiment': RSeQCInferExperiment}
NODE_DISPLAY_NAME_MAPPINGS = {'RSeQCInferExperiment': 'RSeQC: Infer experiment'}
