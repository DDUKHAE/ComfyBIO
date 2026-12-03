"""Build STAR genome indexes and align single-end or paired-end RNA-seq reads.

Python packages: none
External binary: star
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

_FASTQ = ('.fq', '.fastq', '.fq.gz', '.fastq.gz')
_INDEX = ('Genome', 'SA', 'SAindex', 'chrNameLength.txt', 'genomeParameters.txt')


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


def _samples(fwd, rev, lane_mode='error', merge_dir=None):
    if is_same_directory_pair(fwd, rev):
        rev = ''
    fwds = _files(fwd, 'reads_fwd', _FASTQ)
    if rev.strip(' ,'):
        revs = []
        for raw in rev.split(','):
            revs.extend(_files(raw, 'reads_rev', _FASTQ) if raw.strip() else [None])
        if len(fwds) != len(revs):
            raise ValueError(f'reads_rev: {rev!r}: expected {len(fwds)} mate paths')
        samples = [
            discover_samples(str(f), str(r) if r else '', extensions=_FASTQ, lane_mode=lane_mode, merge_dir=merge_dir)[0]
            for f, r in zip(fwds, revs)
        ]
    else:
        samples = []
        for raw in fwd.split(','):
            samples.extend(
                s for s in discover_samples(raw, extensions=_FASTQ, lane_mode=lane_mode, merge_dir=merge_dir)
                if s[1].name.lower().endswith(_FASTQ)
            )
        if lane_mode != 'merge' and {p for _, f, r in samples for p in (f, r) if p} != set(fwds):
            raise ValueError(f'reads_fwd: ambiguous sample names: {fwd!r}')
    samples = [(sample_name(Path(sid)), f, r) for sid, f, r in samples]
    if len({s[0] for s in samples}) != len(samples):
        raise ValueError(f'reads_fwd: duplicate sample ids: {fwd!r}')
    return samples


def _out(value, name):
    return resolve_output_dir(value, name)


def _executable():
    exe = find_tool('STAR')
    if exe is None:
        raise RuntimeError('STAR executable not found; install bioconda package star')
    return exe


def _extra(value, flags):
    tokens = shlex.split(value)
    reserved = {'--runMode', '--genomeDir', '--genomeFastaFiles', '--sjdbGTFfile',
                '--readFilesIn', '--outFileNamePrefix', '--outTmpDir', '--parametersFiles',
                '--outSAMtype', '--outStd', '--help', '--version', '--readFilesType'} | set(flags)
    for t in tokens:
        if t.split('=')[0] in reserved:
            raise ValueError(f'extra_command: {t!r} conflicts with managed paths, widgets or file output')
    return tokens


def _run(argv, out, label):
    record_command(out, argv)
    proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'STAR failed (exit {proc.returncode}) for {label}: {proc.stderr}\n{proc.stdout}; check STAR parameters (small genomes require a smaller genome_sa_index_nbases)')


def _check(paths):
    for p in paths:
        if p is not None and not p.is_file():
            raise RuntimeError(f'STAR: expected output missing: {p}; check extra_command output options')


class STARGenomeGenerate:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('star_index_dir',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'genome_fasta': ('STRING', {'default': ''})}, 'optional': {
            'gtf_file': ('STRING', {'default': ''}),
            'sjdb_overhang': ('INT', {'default': 100, 'min': 1, 'max': 100000}),
            'genome_sa_index_nbases': ('INT', {'default': 14, 'min': 1, 'max': 14}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, genome_fasta, output_dir='', gtf_file='', sjdb_overhang=100,
            genome_sa_index_nbases=14, threads=1, extra_command=''):
        check_input_format(genome_fasta, 'genome_fasta', ('.fa', '.fasta', '.fna'))
        check_input_format(gtf_file, 'gtf_file', ('.gtf',))
        fasta = _files(genome_fasta, 'genome_fasta', ('.fa', '.fasta', '.fna'))
        gtf = _files(gtf_file, 'gtf_file', ('.gtf',)) if gtf_file else []
        extra = _extra(extra_command, {'--sjdbOverhang', '--genomeSAindexNbases', '--runThreadN'})
        exe = _executable()
        out = _out(output_dir, 'STARGenomeGenerate')
        index = out / 'star_index'
        index.mkdir(exist_ok=True)
        if any(index.iterdir()):
            raise ValueError(f'output_dir: STAR index already exists: {index}; choose an empty output_dir')
        argv = [exe, '--runMode', 'genomeGenerate', '--genomeDir', str(index),
                '--genomeFastaFiles', *map(str, fasta), '--sjdbOverhang', str(sjdb_overhang),
                '--genomeSAindexNbases', str(genome_sa_index_nbases), '--runThreadN', str(threads),
                '--outFileNamePrefix', str(out / 'index.')]
        if gtf:
            fasta_chroms = set()
            for fa in fasta:
                with fa.open('r', encoding='utf-8', errors='replace') as fh:
                    for line in fh:
                        if line.startswith('>'):
                            chrom = line[1:].strip().split()[0] if line[1:].strip() else ''
                            if chrom:
                                fasta_chroms.add(chrom)
            matched_gtfs = []
            for g in gtf:
                gtf_chroms = set()
                with g.open('r', encoding='utf-8', errors='replace') as fh:
                    for line in fh:
                        if line.strip() and not line.startswith('#'):
                            gtf_chroms.add(line.split('\t', 1)[0])
                if fasta_chroms and gtf_chroms and not (fasta_chroms & gtf_chroms):
                    add_chr = any(f'chr{c}' in fasta_chroms for c in gtf_chroms)
                    strip_chr = any(c.startswith('chr') and c[3:] in fasta_chroms for c in gtf_chroms)
                    if add_chr or strip_chr:
                        remapped = out / f'{g.stem}.matched_chroms.gtf'
                        with g.open('r', encoding='utf-8', errors='replace') as src_fh, remapped.open('w', encoding='utf-8') as dst_fh:
                            for line in src_fh:
                                if not line.strip() or line.startswith('#'):
                                    dst_fh.write(line)
                                else:
                                    parts = line.split('\t', 1)
                                    c = parts[0]
                                    if add_chr and f'chr{c}' in fasta_chroms:
                                        c = f'chr{c}'
                                    elif strip_chr and c.startswith('chr') and c[3:] in fasta_chroms:
                                        c = c[3:]
                                    dst_fh.write(c + ('\t' + parts[1] if len(parts) > 1 else ''))
                        matched_gtfs.append(remapped)
                        continue
                matched_gtfs.append(g)
            argv += ['--sjdbGTFfile', *map(str, matched_gtfs)]
        _run(argv + extra, out, 'genome_fasta')
        _check([index / n for n in _INDEX])
        return (str(index),)


class STARAlignReads:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',) * 6
    RETURN_NAMES = ('aligned_bam', 'transcriptome_bam', 'gene_counts_tab', 'splice_junctions',
                    'log_final', 'unmapped_reads_fwd')

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'star_index_dir': ('STRING', {'default': ''}),
                             'reads_fwd': ('STRING', {'default': ''})}, 'optional': {
            'reads_rev': ('STRING', {'default': ''}),
            'lane_mode': (['error', 'merge', 'separate'], {'default': 'merge'}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'quant_mode': (['-', 'TranscriptomeSAM', 'GeneCounts', 'TranscriptomeSAM GeneCounts'],),
            'twopass_mode': (['None', 'Basic'],),
            'out_unmapped_fastx': ('BOOLEAN', {'default': False}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, star_index_dir, reads_fwd, output_dir='', reads_rev='', threads=1,
            quant_mode='-', twopass_mode='None', out_unmapped_fastx=False,
            extra_command='', max_parallel=1, lane_mode='merge'):
        check_input_format(reads_fwd, 'reads_fwd', _FASTQ)
        check_input_format(reads_rev, 'reads_rev', _FASTQ)
        merge_dir = (
            Path(output_dir).expanduser().resolve() / '_merged_lanes'
            if str(output_dir).strip()
            else get_default_output_root() / 'STARAlignReads_merged_lanes'
        )
        samples = _samples(reads_fwd, reads_rev, lane_mode=lane_mode, merge_dir=merge_dir)
        indexes = []
        for raw in star_index_dir.split(','):
            p = Path(raw.strip()).expanduser().resolve()
            if p.is_file():
                p = p.parent
            candidates = [p] if all((p / n).is_file() for n in _INDEX) else sorted({x.parent for x in p.rglob('genomeParameters.txt')}) if raw.strip() and p.is_dir() else []
            candidates = [x for x in candidates if all((x / n).is_file() for n in _INDEX)]
            if len(candidates) != 1:
                raise ValueError(f'star_index_dir: expected one complete STAR index: {raw!r}')
            indexes.extend(candidates)
        if len(indexes) not in (1, len(samples)):
            raise ValueError(f'star_index_dir: {star_index_dir!r}: expected one index or {len(samples)} indexes')
        if quant_mode not in ('-', 'TranscriptomeSAM', 'GeneCounts', 'TranscriptomeSAM GeneCounts') or twopass_mode not in ('None', 'Basic'):
            raise ValueError('quant_mode/twopass_mode: unsupported value')
        extra = _extra(extra_command, {'--runThreadN', '--quantMode', '--twopassMode', '--outReadsUnmapped'})
        exe = _executable()
        out = _out(output_dir, 'STARAlignReads')

        def one(item):
            i, (sid, fwd, rev) = item
            work = out / sid
            work.mkdir(exist_ok=True)
            if any(work.iterdir()):
                raise ValueError(f'output_dir: sample output already exists: {work}; choose an empty output_dir')
            prefix = str(work / f'{sid}.')
            argv = [exe, '--runMode', 'alignReads', '--genomeDir', str(indexes[0 if len(indexes) == 1 else i]),
                    '--readFilesIn', str(fwd)] + ([str(rev)] if rev else [])
            if fwd.name.endswith('.gz') or (rev and rev.name.endswith('.gz')):
                if '--readFilesCommand' not in extra:
                    argv += ['--readFilesCommand', 'gzip', '-cd']
            argv += ['--outFileNamePrefix', prefix, '--runThreadN', str(threads),
                     '--outSAMtype', 'BAM', 'SortedByCoordinate', '--quantMode', *quant_mode.split(),
                     '--twopassMode', twopass_mode, '--outReadsUnmapped', 'Fastx' if out_unmapped_fastx else 'None']
            _run(argv + extra, out, sid)
            paths = [Path(prefix + 'Aligned.sortedByCoord.out.bam'),
                     Path(prefix + 'Aligned.toTranscriptome.out.bam') if 'TranscriptomeSAM' in quant_mode else None,
                     Path(prefix + 'ReadsPerGene.out.tab') if 'GeneCounts' in quant_mode else None,
                     Path(prefix + 'SJ.out.tab'), Path(prefix + 'Log.final.out'),
                     Path(prefix + 'Unmapped.out.mate1') if out_unmapped_fastx else None]
            _check(paths + ([Path(prefix + 'Unmapped.out.mate2')] if out_unmapped_fastx and rev else []))
            if out_unmapped_fastx:
                paths[5] = paths[5].rename(work / f'{sid}.unmapped.R1.fastq')
                if rev:
                    Path(prefix + 'Unmapped.out.mate2').rename(work / f'{sid}.unmapped.R2.fastq')
            return tuple(str(p) if p is not None else '' for p in paths)

        results = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(','.join(row[i] for row in results) for i in range(6))


NODE_CLASS_MAPPINGS = {'STARGenomeGenerate': STARGenomeGenerate, 'STARAlignReads': STARAlignReads}
NODE_DISPLAY_NAME_MAPPINGS = {'STARGenomeGenerate': 'STAR: Generate Genome Index',
                              'STARAlignReads': 'STAR: Align RNA-seq Reads'}
