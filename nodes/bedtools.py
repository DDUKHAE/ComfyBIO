"""Compute per-sample genome coverage as strand-specific or unstranded BedGraph files.

Python packages: none
External binary: bedtools
"""

import math
import shlex
from pathlib import Path

try:
    from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name
except ImportError:
    from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool, sample_name


_EXTENSIONS = ('.bam', '.cram', '.bed', '.bed12', '.gff', '.gff3', '.gtf', '.vcf')


def _files(value, port, extensions):
    result = []
    for raw in value.split(','):
        path = Path(raw.strip()).expanduser().resolve()
        if not raw.strip() or not path.exists():
            raise ValueError(f'{port}: empty or missing path {raw!r}')
        found = sorted(p for p in path.rglob('*') if p.is_file() and p.name.endswith(extensions)) if path.is_dir() else [path]
        if not found or any(not p.is_file() or not p.name.endswith(extensions) for p in found):
            raise ValueError(f'{port}: no supported {extensions} files at {path}')
        result.extend(found)
    return result


def _samples(value):
    paths = _files(value, 'bam_file', _EXTENSIONS)
    samples = [(sample_name(p), p, None) for _, p, _ in discover_samples(','.join(map(str, paths)))]
    ids = [s[0] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f'bam_file: duplicate sample ids in {value!r}: {ids}')
    return samples


def _scales(value, samples, scale):
    if not math.isfinite(scale) or scale < 0:
        raise ValueError('scale: choose a finite nonnegative value; use negate_strand for sign changes')
    if not value:
        return [scale] * len(samples)
    paths = _files(value, 'scale_factors', ('.tsv', '.txt', '.csv'))
    values, positional = {}, []
    for path in paths:
        for number, line in enumerate(path.read_text().splitlines(), 1):
            fields = line.replace(',', ' ').split()
            if not fields:
                continue
            try:
                if len(fields) == 1:
                    positional.append(float(fields[0]))
                elif len(fields) == 2:
                    sid, raw = fields
                    if sid in values:
                        raise ValueError(f'duplicate sample {sid}')
                    values[sid] = float(raw)
                else:
                    raise ValueError('expected a factor or sample_id followed by factor')
            except ValueError as error:
                raise ValueError(f'scale_factors: {path}:{number}: {error}') from error
    ids = [s[0] for s in samples]
    if values and positional:
        raise ValueError(f'scale_factors: {value!r}: do not mix named and positional rows')
    if values:
        missing = set(ids) - values.keys()
        if missing:
            raise ValueError(f'scale_factors: {value!r}: no value for samples {sorted(missing)}')
        factors = [values[sid] for sid in ids]
    else:
        if len(positional) != len(ids):
            raise ValueError(f'scale_factors: {value!r}: expected {len(ids)} values in input order')
        factors = positional
    if any(not math.isfinite(v) or v < 0 for v in factors):
        raise ValueError(f'scale_factors: {value!r}: all factors must be finite and nonnegative')
    scaled = [v * scale for v in factors]
    if any(not math.isfinite(v) for v in scaled):
        raise ValueError(f'scale_factors: {value!r}: scaled factors overflow; reduce scale or the factors')
    return scaled


def _extra(value):
    args = shlex.split(value)
    reserved = {'-i', '-ibam', '-g', '-bg', '-bga', '-d', '-dz', '-strand', '-scale',
                '-trackline', '-trackopts', '-h', '--help', '--version'}
    for token in args:
        if token.split('=', 1)[0] in reserved:
            raise ValueError(f'extra_command: {token!r} changes managed paths, strand or BedGraph output; use the widgets')
    return args


class BedtoolsGenomeCoverage:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Alignment Processing'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING', 'STRING')
    RETURN_NAMES = ('fwd_bedgraph', 'rev_bedgraph')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'bam_file': ('STRING', {'default': ''})}, 'optional': {
            'split_strands': ('BOOLEAN', {'default': False}),
            'scale_factors': ('STRING', {'default': '', 'tooltip': 'Path to sample_id<TAB>factor rows, or one factor per line in input order.'}),
            'negate_strand': (['none', '+', '-'], {'default': 'none'}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'strand': (['', 'unstranded', '+', '-'], {'default': '', 'tooltip': 'Select explicitly, or enable split_strands to produce both strands.'}),
            'split_blocks': ('BOOLEAN', {'default': False}),
            'include_zero': ('BOOLEAN', {'default': False}),
            'paired_fragments': ('BOOLEAN', {'default': False}),
            'scale': ('FLOAT', {'default': 1.0, 'min': 0.0, 'max': 1e12}),
            'genome_file': ('STRING', {'default': '', 'tooltip': 'Chromosome lengths (.genome/.sizes/.fai/.txt), required for BED/GFF/VCF input.'}),
            'extra_command': ('STRING', {'default': '', 'multiline': True}),
        }}

    def run(self, bam_file, output_dir='', split_strands=False, scale_factors='',
            negate_strand='none', extra_command='', max_parallel=1, strand='',
            split_blocks=False, include_zero=False, paired_fragments=False, scale=1.0,
            genome_file=''):
        check_input_format(bam_file, 'bam_file', _EXTENSIONS)
        check_input_format(scale_factors, 'scale_factors', ('.tsv', '.txt', '.csv'))
        check_input_format(genome_file, 'genome_file', ('.genome', '.sizes', '.fai', '.txt', '.tsv'))
        samples = _samples(bam_file)
        factors = _scales(scale_factors, samples, scale)
        executable = find_tool('bedtools')
        if executable is None:
            raise RuntimeError('bedtools executable not found; install bioconda package bedtools')
        if strand not in ('', 'unstranded', '+', '-') or (not split_strands and not strand):
            raise ValueError('strand: select unstranded, + or - for your data, or enable split_strands for both strands')
        if split_strands and strand:
            raise ValueError('strand: leave empty when split_strands is enabled')
        if negate_strand not in ('none', '+', '-'):
            raise ValueError('negate_strand: select none, + or -')
        strands = ['+', '-'] if split_strands else [strand]
        if negate_strand != 'none' and negate_strand not in strands:
            raise ValueError('negate_strand: the requested strand must be selected; unstranded coverage cannot be strand-negated')
        genomes = _files(genome_file, 'genome_file', ('.genome', '.sizes', '.fai', '.txt', '.tsv')) if genome_file else []
        if genomes and len(genomes) not in (1, len(samples)):
            raise ValueError(f'genome_file: {genome_file!r}: provide one file or one per sample')
        if not genomes and any(p.suffix not in ('.bam', '.cram') for _, p, _ in samples):
            raise ValueError(f'genome_file: empty path {genome_file!r}; chromosome lengths are required for BED/GFF/VCF input')
        extra = _extra(extra_command)
        if output_dir:
            out = Path(output_dir).expanduser().resolve()
        else:
            try:
                import folder_paths
            except ImportError:
                out = Path('output/BedtoolsGenomeCoverage').resolve()
            else:
                out = Path(folder_paths.get_output_directory()).resolve() / 'BedtoolsGenomeCoverage'
        out.mkdir(parents=True, exist_ok=True)

        def one(item):
            i, (sid, source, _) = item
            result = ['', '']
            for selected in strands:
                label = {'+': 'fwd', '-': 'rev', 'unstranded': 'unstranded'}[selected]
                target = out / f'{sid}.{label}.bedgraph'
                argv = [executable, 'genomecov']
                if source.suffix in ('.bam', '.cram'):
                    argv += ['-ibam', str(source)]
                else:
                    argv += ['-i', str(source), '-g', str(genomes[0] if len(genomes) == 1 else genomes[i])]
                argv += ['-bga' if include_zero else '-bg']
                if selected != 'unstranded':
                    argv += ['-strand', selected]
                factor = -factors[i] if selected == negate_strand else factors[i]
                argv += ['-scale', str(factor)]
                if split_blocks:
                    argv.append('-split')
                if paired_fragments:
                    argv.append('-pc')
                argv += extra
                record_command(out, argv)
                with target.open('w') as output:
                    proc = run_tool(argv, cwd=str(out), stdout=output, stderr=-1, text=True)
                if proc.returncode:
                    target.unlink(missing_ok=True)
                    raise RuntimeError(f'bedtools genomecov failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check extra_command and coordinate-sort BAM input with SamtoolsSort')
                if not target.is_file():
                    raise RuntimeError(f'bedtools genomecov: expected output missing for {sid}: {target}')
                # Empty coverage is valid when no alignment matches the selected strand.
                result[1 if selected == '-' else 0] = str(target)
            return result

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(2))


NODE_CLASS_MAPPINGS = {'BedtoolsGenomeCoverage': BedtoolsGenomeCoverage}
NODE_DISPLAY_NAME_MAPPINGS = {'BedtoolsGenomeCoverage': 'bedtools genomecov: Genome Coverage'}
