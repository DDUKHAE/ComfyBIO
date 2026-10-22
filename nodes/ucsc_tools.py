"""Convert sorted BedGraph coverage into indexed BigWig tracks.

Python packages: none
External binary: ucsc-bedgraphtobigwig
"""

import shlex
from pathlib import Path

try:
    from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
except ImportError:
    from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name


def _files(value, port):
    paths = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'{port}: empty or missing path {raw!r}')
        if path.is_dir():
            if port == 'bedgraph_file':
                found = sorted(p for p in path.rglob('*') if p.is_file() and p.name.lower().endswith(('.bedgraph', '.bg', '.bed', '.bedgraph.gz', '.bg.gz', '.bed.gz')))
            else:
                found = sorted(path.rglob('chrNameLength.txt'))
                if not found:
                    found = sorted(p for p in path.rglob('*') if p.is_file() and p.name.lower().endswith(('.sizes', '.chrom.sizes', '.txt', '.tsv')))
                if len(found) != 1:
                    raise ValueError(f'{port}: expected one chromosome sizes file in {path}; found {len(found)}; supply a specific file')
        else:
            found = [path] if path.is_file() else []
        if not found:
            raise ValueError(f'{port}: no supported files at {path}')
        paths.extend(found)
    return paths


def _samples(value):
    paths = _files(value, 'bedgraph_file')
    samples = [(sample_name(p), p, None) for _, p, _ in discover_samples(','.join(map(str, paths)))]
    ids = [s[0] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f'bedgraph_file: duplicate sample ids in {value!r}: {ids}')
    return samples


class BedGraphToBigWig:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('bigwig_file',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {
            'bedgraph_file': ('STRING', {'default': ''}),
            'chrom_sizes': ('STRING', {'default': ''}),
        }, 'optional': {
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True}),
        }}

    def run(self, bedgraph_file, chrom_sizes, output_dir='', extra_command='', max_parallel=1):
        check_input_format(bedgraph_file, 'bedgraph_file', ('.bedgraph', '.bg', '.bed', '.bedgraph.gz', '.bg.gz', '.bed.gz'))
        check_input_format(chrom_sizes, 'chrom_sizes', ('.sizes', '.txt', '.tsv'))
        samples = _samples(bedgraph_file)
        sizes = _files(chrom_sizes, 'chrom_sizes')
        if len(sizes) not in (1, len(samples)):
            raise ValueError(f'chrom_sizes: {chrom_sizes!r}: provide one file or one per sample in input order')
        executable = find_tool('bedGraphToBigWig')
        if executable is None:
            raise RuntimeError('bedGraphToBigWig executable not found; install bioconda package ucsc-bedgraphtobigwig')
        extra = shlex.split(extra_command)
        # Kent integer options require -name=value, as in the CLI help.
        if any(not token.startswith('-') or token in ('-h', '--help', '-help', '--version', '-blockSize', '-itemsPerSlot') for token in extra):
            raise ValueError('extra_command: use Kent options such as -blockSize=256 -itemsPerSlot=1024 -unc; provide paths through the input ports')
        if output_dir:
            out = Path(output_dir).expanduser().resolve()
        else:
            try:
                import folder_paths
            except ImportError:
                out = Path('output/BedGraphToBigWig').resolve()
            else:
                out = Path(folder_paths.get_output_directory()).resolve() / 'BedGraphToBigWig'
        out.mkdir(parents=True, exist_ok=True)

        def one(item):
            i, (sid, source, _) = item
            # Retain fwd/rev labels so the two paper-workflow branches cannot overwrite each other.
            label = source.stem.split('.', 1)[1] if '.' in source.stem else 'coverage'
            target = out / f'{sid}.{label}.bw'
            if target in (source, sizes[0] if len(sizes) == 1 else sizes[i]):
                raise ValueError(f'output_dir: output would overwrite an input: {target}')
            target.unlink(missing_ok=True)
            argv = [executable, *extra, str(source), str(sizes[0] if len(sizes) == 1 else sizes[i]), str(target)]
            record_command(out, argv)
            proc = run_tool(argv, capture_output=True, text=True)
            if proc.returncode:
                target.unlink(missing_ok=True)
                raise RuntimeError(f'bedGraphToBigWig failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check sorted, non-overlapping BedGraph coordinates and matching chrom_sizes')
            if not target.is_file() or target.stat().st_size == 0:
                raise RuntimeError(f'bedGraphToBigWig: expected output missing or empty for {sid}: {target}')
            return str(target)

        return (','.join(run_per_sample(one, enumerate(samples), max_parallel)),)


NODE_CLASS_MAPPINGS = {'BedGraphToBigWig': BedGraphToBigWig}
NODE_DISPLAY_NAME_MAPPINGS = {'BedGraphToBigWig': 'bedGraphToBigWig: Indexed Coverage Tracks'}
