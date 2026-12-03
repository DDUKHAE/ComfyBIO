"""STAR contract and live API concordance against three independent CLI runs.

Set COMFYBIO_TEST_API_URL for live tests; retain --basetemp for comparison evidence.
"""
import gzip
import json
import os
import re
import shlex
import shutil
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import star
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _api, _execute


@pytest.fixture(scope='module')
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp('star_data')
    files = [fetch_official_data(name, root) for name in
             ('star_genome.fasta', 'star_genes.gtf', 'star_R1.fastq.gz', 'star_R2.fastq.gz')]
    # Use the first 2,000 complete pairs, preserving source order and read names.
    for mate in (1, 2):
        target = root / f'star.validation.R{mate}.fastq.gz'
        with gzip.open(files[mate + 1], 'rb') as source, gzip.open(target, 'wb') as output:
            for _ in range(2000 * 4):
                line = source.readline()
                assert line, 'Official FASTQ is shorter than the documented validation subset'
                output.write(line)
        files[mate + 1] = target
    return files


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert NODE_CLASS_MAPPINGS['STARGenomeGenerate'] is star.STARGenomeGenerate
    assert NODE_CLASS_MAPPINGS['STARAlignReads'] is star.STARAlignReads
    assert set(star.STARGenomeGenerate.INPUT_TYPES()['required']) == {'genome_fasta'}
    assert set(star.STARAlignReads.INPUT_TYPES()['required']) == {'star_index_dir', 'reads_fwd'}
    assert star.STARAlignReads.RETURN_NAMES == ('aligned_bam', 'transcriptome_bam', 'gene_counts_tab',
                                              'splice_junctions', 'log_final', 'unmapped_reads_fwd')
    assert len(star.STARAlignReads.RETURN_TYPES) == 6 and all(is_bio_or_string_type(t) for t in star.STARAlignReads.RETURN_TYPES)
    assert star.STARGenomeGenerate.INPUT_TYPES()['optional']['genome_sa_index_nbases'][1]['default'] == 14
    assert set(star.NODE_CLASS_MAPPINGS) == {'STARGenomeGenerate', 'STARAlignReads'}


def test_missing_binary(dataset, monkeypatch, tmp_path):
    monkeypatch.setattr(star, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='STAR executable not found.*package star'):
        star.STARGenomeGenerate().run(str(dataset[0]), str(tmp_path / 'out'))


@pytest.mark.parametrize('port,value', [('reads_fwd', ''), ('reads_fwd', 'absent.fq'), ('reads_rev', 'absent.fq')])
def test_bad_reads(dataset, port, value):
    with pytest.raises(ValueError, match=port):
        star.STARAlignReads().run('absent_index', **{'reads_fwd': str(dataset[2]), port: value})


def test_no_retry_and_missing_output(dataset, monkeypatch, tmp_path):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=1, stderr='bad parameter', stdout='')
    monkeypatch.setattr(star, 'run_tool', run)
    with pytest.raises(RuntimeError, match='exit 1.*bad parameter'):
        star.STARGenomeGenerate().run(str(dataset[0]), str(tmp_path / 'fail'))
    assert len(calls) == 1
    monkeypatch.setattr(star, 'run_tool', lambda *a, **kw: SimpleNamespace(returncode=0, stderr='', stdout=''))
    with pytest.raises(RuntimeError, match='expected output missing'):
        star.STARGenomeGenerate().run(str(dataset[0]), str(tmp_path / 'missing'))


@pytest.mark.parametrize('extra', ['--runMode liftOver', '--parametersFiles x', '--outFileNamePrefix x', '--genomeSAindexNbases 5'])
def test_extra_conflict(dataset, extra):
    with pytest.raises(ValueError, match='extra_command'):
        star.STARGenomeGenerate().run(str(dataset[0]), extra_command=extra)


def _native(argv, out):
    out.mkdir(parents=True, exist_ok=True)
    (out / 'native_argv.json').write_text(json.dumps(argv, indent=2))
    proc = star.run_tool(argv, cwd=str(out), capture_output=True, text=True)
    (out / 'stderr.txt').write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def _index_contents(index):
    result = {}
    for p in index.iterdir():
        if p.name == 'genomeParameters.txt':
            result[p.name] = '\n'.join(line for line in p.read_text().splitlines()
                if not line.startswith(('### /', 'genomeDir\t', 'genomeFastaFiles\t', 'sjdbGTFfile\t')))
        elif p.name == 'Log.out':
            value = p.read_text().replace(str(index.parent), '<RUN>')
            value = re.sub(r'(?m)^[A-Z][a-z]{2} +[0-9]+ [0-9:]+ ', '<TIME> ', value)
            result[p.name] = re.sub(r'empty space on disk = [0-9]+', 'empty space on disk = <BYTES>', value)
        elif p.is_file():
            result[p.name] = p.read_bytes()
    return result


@pytest.fixture(scope='module')
def index(dataset, tmp_path_factory):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live validation')
    root = tmp_path_factory.mktemp('star_index')
    exe = star.find_tool('STAR')
    assert exe
    native = []
    for i in range(3):
        out = root / f'native{i}'
        idx = out / 'star_index'
        idx.mkdir(parents=True)
        argv = [exe, '--runMode', 'genomeGenerate', '--genomeDir', str(idx), '--genomeFastaFiles', str(dataset[0]),
                '--sjdbOverhang', '100', '--genomeSAindexNbases', '6', '--runThreadN', '2',
                '--outFileNamePrefix', str(out / 'index.'), '--sjdbGTFfile', str(dataset[1])]
        _native(argv, out)
        native.append(_index_contents(idx))
    assert native[0] == native[1] == native[2]
    out = root / 'api'
    _execute(base, {'1': {'class_type': 'STARGenomeGenerate', 'inputs': {
        'genome_fasta': str(dataset[0]), 'gtf_file': str(dataset[1]), 'genome_sa_index_nbases': 6,
        'threads': 2, 'output_dir': str(out)}}}, root / 'evidence')
    assert _index_contents(out / 'star_index') == native[0]
    cli = json.loads((root / 'native0/native_argv.json').read_text())
    api = json.loads((out / 'commands.jsonl').read_text())['argv']
    assert [s.replace(str(out), str(root / 'native0')) for s in api] == cli
    (root / 'comparison.json').write_text(json.dumps({'tolerance': 0, 'maximum_repeat_difference': 0,
        'node_difference': 0, 'excluded_lines': ['genomeParameters.txt: ### command header, genomeDir, genomeFastaFiles, sjdbGTFfile (paths)', 'Log.out: normalize run directory, timestamps, free disk bytes'],
        'normalized_argv_equal': True}, indent=2))
    return out / 'star_index'


def _alignment_contents(out, sid, quant, unmapped):
    prefix = out / sid / f'{sid}.'
    result = {}
    for suffix in ('Aligned.sortedByCoord.out.bam', 'Aligned.toTranscriptome.out.bam'):
        p = Path(str(prefix) + suffix)
        if p.exists():
            proc = star.run_tool([star.find_tool('samtools'), 'view', '-h', str(p)], capture_output=True, text=True)
            assert proc.returncode == 0, proc.stderr
            result[suffix] = '\n'.join(line for line in proc.stdout.splitlines() if not line.startswith(('@PG\t', '@CO\tuser command line:')))
    for suffix in ('SJ.out.tab', 'ReadsPerGene.out.tab', 'Log.final.out'):
        p = Path(str(prefix) + suffix)
        if p.exists():
            result[suffix] = '\n'.join(line for line in p.read_text().splitlines()
                if not any(x in line for x in ('Started job on', 'Started mapping on', 'Finished on', 'Mapping speed,')))
    if unmapped:
        for mate in (1, 2):
            p = Path(str(prefix) + f'Unmapped.out.mate{mate}')
            renamed = out / sid / f'{sid}.unmapped.R{mate}.fastq'
            if p.exists() or renamed.exists():
                result[f'unmapped{mate}'] = (p if p.exists() else renamed).read_bytes()
    assert 'Aligned.sortedByCoord.out.bam' in result
    assert ('Aligned.toTranscriptome.out.bam' in result) == ('TranscriptomeSAM' in quant)
    assert ('ReadsPerGene.out.tab' in result) == ('GeneCounts' in quant)
    return result


@pytest.mark.parametrize('paired,quant,two,unmapped', [
    (False, '-', 'None', False), (True, 'TranscriptomeSAM GeneCounts', 'Basic', True)])
def test_live_alignment_three_repeats(dataset, index, tmp_path, paired, quant, two, unmapped):
    base = os.environ['COMFYBIO_TEST_API_URL']
    extra = ['--outFilterMultimapNmax', '10', '--outSAMattributes', 'NH', 'HI', 'AS', 'NM', 'MD']
    exe = star.find_tool('STAR')
    native = []
    for i in range(3):
        out = tmp_path / f'native{i}'
        (out / 'star').mkdir(parents=True)
        argv = [exe, '--runMode', 'alignReads', '--genomeDir', str(index), '--readFilesIn', str(dataset[2])]
        if paired:
            argv.append(str(dataset[3]))
        argv += ['--readFilesCommand', 'gzip', '-cd', '--outFileNamePrefix', str(out / 'star/star.'),
                 '--runThreadN', '2', '--outSAMtype', 'BAM', 'SortedByCoordinate', '--quantMode', *quant.split(),
                 '--twopassMode', two, '--outReadsUnmapped', 'Fastx' if unmapped else 'None', *extra]
        _native(argv, out)
        native.append(_alignment_contents(out, 'star', quant, unmapped))
    assert native[0] == native[1] == native[2]
    out = tmp_path / 'api'
    _execute(base, {'1': {'class_type': 'STARAlignReads', 'inputs': {
        'star_index_dir': str(index.parent), 'reads_fwd': str(dataset[2]),
        'reads_rev': str(dataset[3]) if paired else '', 'threads': 2, 'quant_mode': quant,
        'twopass_mode': two, 'out_unmapped_fastx': unmapped, 'extra_command': shlex.join(extra),
        'output_dir': str(out)}}}, tmp_path / 'evidence')
    assert _alignment_contents(out, 'star', quant, unmapped) == native[0]
    api = json.loads((out / 'commands.jsonl').read_text())['argv']
    cli = json.loads((tmp_path / 'native0/native_argv.json').read_text())
    normalized = [s.replace(str(out), str(tmp_path / 'native0')).replace(str(index.parent), str(index))
                  if s == str(index.parent) else s.replace(str(out), str(tmp_path / 'native0')) for s in api]
    assert normalized == cli
    (tmp_path / 'comparison.json').write_text(json.dumps({'tolerance': 0, 'maximum_repeat_difference': 0,
        'node_difference': 0, 'excluded_lines': ['SAM @PG and @CO user command line (command paths)',
        'Log.final.out: Started job on, Started mapping on, Finished on, Mapping speed'],
        'binary_normalization': 'BAM decoded using samtools view -h; all alignment fields compared',
        'normalized_argv_equal': True}, indent=2))


def test_live_three_node_chain_and_batch(dataset, index, tmp_path):
    base = os.environ['COMFYBIO_TEST_API_URL']
    sources = tmp_path / 'sources'
    sources.mkdir()
    for sid in ('z', 'a'):
        shutil.copyfile(dataset[2], sources / f'{sid}.fastq.gz')
    graph = {
        '1': {'class_type': 'Cutadapt', 'inputs': {'read1': f'{sources}/z.fastq.gz,{sources}/a.fastq.gz',
            'output_dir': str(tmp_path / 'before')}},
        '2': {'class_type': 'STARAlignReads', 'inputs': {'star_index_dir': str(index), 'reads_fwd': ['1', 0],
            'threads': 2, 'max_parallel': 2, 'out_unmapped_fastx': True,
            'output_dir': str(tmp_path / 'star')}},
        '3': {'class_type': 'Cutadapt', 'inputs': {'read1': ['2', 5], 'output_dir': str(tmp_path / 'after')}}}
    _execute(base, graph, tmp_path / 'evidence')
    for sid in ('z', 'a'):
        for p in (tmp_path / f'before/{sid}.trimmed.R1.fastq.gz',
                  tmp_path / f'star/{sid}/{sid}.Aligned.sortedByCoord.out.bam',
                  tmp_path / f'star/{sid}/{sid}.unmapped.R1.fastq',
                  tmp_path / f'after/{sid}.trimmed.R1.fastq.gz'):
            assert p.is_file(), p
    commands = [json.loads(s)['argv'] for s in (tmp_path / 'after/commands.jsonl').read_text().splitlines()]
    assert [Path(c[-1]).name.split('.')[0] for c in commands] == ['z', 'a']
    # Verify every return port keeps placeholders and order, with mixed SE/PE.
    result = star.STARAlignReads().run(str(index), f'{sources}/z.fastq.gz,{sources}/a.fastq.gz',
        reads_rev=f'{dataset[3]},', threads=2, max_parallel=2, quant_mode='GeneCounts', output_dir=str(tmp_path / 'mixed'))
    for i, port in enumerate(result):
        assert [Path(p).name.split('.')[0] if p else '' for p in port.split(',')] == (
            ['', ''] if i in (1, 5) else ['z', 'a'])


def test_existing_workflow_submission(tmp_path):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL')
    wf = Path('workflows/paper_gse110004_methods.api.json')
    if not wf.is_file():
        pytest.skip('Archival paper workflow removed in 62-workflow release')
    graph = json.loads(wf.read_text())
    try:
        result = _api(base, '/prompt', {'prompt': graph})
    except urllib.error.HTTPError as error:
        result = json.load(error)
    (tmp_path / 'unchanged_workflow_response.json').write_text(json.dumps(result, indent=2))
    assert result.get('error', {}).get('type') == 'missing_node_type', result
    assert result['error']['extra_info']['class_type'] == 'RSEMPrepareReference', result
    pytest.xfail('Unchanged paper workflow blocked by absent RSEMPrepareReference and other unrelated nodes')


def test_directory_and_mixed_mate_discovery(dataset, tmp_path):
    for sid in ('z', 'a'):
        for mate in (1, 2):
            shutil.copyfile(dataset[mate + 1], tmp_path / f'{sid}_R{mate}.fastq.gz')
    found = star._samples(str(tmp_path), '')
    assert [sid for sid, _, _ in found] == ['a', 'z']
    assert all(rev is not None for _, _, rev in found)
    found = star._samples(f'{tmp_path}/z_R1.fastq.gz,{tmp_path}/a_R1.fastq.gz', f'{tmp_path}/z_R2.fastq.gz,')
    assert [sid for sid, _, _ in found] == ['z', 'a']
    assert found[0][2] is not None and found[1][2] is None
    with pytest.raises(ValueError, match='duplicate sample ids'):
        star._samples(f'{tmp_path}/z_R1.fastq.gz,{tmp_path}/z_R2.fastq.gz', '')
