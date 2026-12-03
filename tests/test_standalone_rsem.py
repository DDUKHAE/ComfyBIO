"""RSEM contracts and native/API comparisons on pinned upstream test data.

COMFYBIO_TEST_API_URL enables live validation; use --basetemp to retain evidence.
"""
import json
import os
import shutil
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import rsem, star
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _api, _execute


@pytest.fixture(scope='module')
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp('rsem_data')
    return [fetch_official_data(n, root) for n in ('rsem_sarscov2.fasta', 'rsem_sarscov2.gtf',
                                                'rsem_reads_1.fastq.gz', 'rsem_reads_2.fastq.gz')]


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    for name, cls in rsem.NODE_CLASS_MAPPINGS.items():
        assert NODE_CLASS_MAPPINGS[name] is cls
        assert cls.OUTPUT_NODE and cls.FUNCTION == 'run'
        assert len(cls.RETURN_TYPES) == len(cls.RETURN_NAMES) and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert rsem.RSEMPrepareReference.RETURN_NAMES == ('rsem_reference_dir',)
    assert rsem.RSEMCalculateExpression.RETURN_NAMES == ('genes_results_tsv', 'isoforms_results_tsv')
    assert rsem.RSEMCalculateExpression.INPUT_TYPES()['optional']['paired_end'][1]['default'] is False
    for value in ('', 'auto', 'bad'):
        with pytest.raises(ValueError, match='must be explicit'):
            rsem._rsem_strandedness(value)
    assert rsem._rsem_strandedness('ISR') == 'reverse'
    assert rsem._rsem_strandedness('unstranded') == 'none'


def test_missing_tool(monkeypatch):
    monkeypatch.setattr(rsem, 'find_tool', lambda _: None)
    for cls, args, name in [(rsem.RSEMPrepareReference, ('missing.fa',), 'rsem-prepare-reference'),
                            (rsem.RSEMCalculateExpression, ('missing.bam', 'missing'), 'rsem-calculate-expression')]:
        with pytest.raises(RuntimeError, match=name + ' executable not found.*package rsem'):
            cls().run(*args)


@pytest.mark.parametrize('value', ['', 'absent.bam', 'absent.bam,'])
def test_invalid_paths(value):
    with pytest.raises(ValueError, match='transcriptome_bam'):
        rsem.RSEMCalculateExpression().run(value, 'missing', strandedness='none')


@pytest.mark.parametrize('extra', ['--strandedness reverse', '--forward-prob=0', '-p4', '--alignments', '--calc-pme'])
def test_managed_extra(extra):
    with pytest.raises(ValueError, match='extra_command'):
        rsem._extra(extra)
    assert rsem._extra('--fragment-length-mean 150 --seed 5') == ['--fragment-length-mean', '150', '--seed', '5']


def test_failure_and_stale_output(data, monkeypatch, tmp_path):
    calls = []
    def fail(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=1, stderr='invalid parameter')
    monkeypatch.setattr(rsem, 'run_tool', fail)
    with pytest.raises(RuntimeError, match='exit 1.*invalid parameter'):
        rsem.RSEMPrepareReference().run(str(data[0]), output_dir=str(tmp_path), gtf_file=str(data[1]))
    assert len(calls) == 1
    prefix = tmp_path / 'rsem_ref/rsem_ref'
    for ext in rsem._REFERENCE_SUFFIXES:
        Path(str(prefix) + ext).write_text('stale')
    monkeypatch.setattr(rsem, 'run_tool', lambda *a, **kw: SimpleNamespace(returncode=0, stderr=''))
    with pytest.raises(RuntimeError, match='expected output missing'):
        rsem.RSEMPrepareReference().run(str(data[0]), output_dir=str(tmp_path), gtf_file=str(data[1]))


def _native(argv, out):
    out.mkdir(parents=True, exist_ok=True)
    (out / 'native_argv.json').write_text(json.dumps(argv, indent=2))
    proc = rsem.run_tool(argv, cwd=str(out), capture_output=True, text=True)
    (out / 'stdout.txt').write_text(proc.stdout)
    (out / 'stderr.txt').write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def _reference(prefix):
    return {ext: Path(str(prefix) + ext).read_bytes() for ext in rsem._REFERENCE_SUFFIXES}


def _expression(prefix):
    result = {ext: Path(str(prefix) + ext).read_bytes() for ext in ('.genes.results', '.isoforms.results')}
    for p in sorted(Path(str(prefix) + '.stat').iterdir()):
        result['stat/' + p.suffix] = p.read_bytes()
    proc = rsem.run_tool([rsem.find_tool('samtools'), 'view', '-h', str(prefix) + '.transcript.bam'],
                         capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    result['transcript.bam'] = '\n'.join(line for line in proc.stdout.splitlines() if not line.startswith('@PG\t'))
    return result


def _compare(root, native, actual, cli, logged, replacements, excluded):
    assert native[0] == native[1] == native[2]
    assert actual == native[0]
    for old, new in replacements:
        logged = [arg.replace(str(old), str(new)) for arg in logged]
    assert logged == cli
    (root / 'comparison.json').write_text(json.dumps({'repeat_max_difference': 0, 'tolerance': 0,
        'node_max_difference': 0, 'normalized_argv_equal': True, 'excluded': excluded}, indent=2))


@pytest.fixture(scope='module')
def reference(data, tmp_path_factory):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live API validation')
    root = tmp_path_factory.mktemp('rsem_reference')
    native = []
    for i in range(3):
        out = root / f'native{i}'
        (out / 'rsem_ref').mkdir(parents=True)
        argv = [rsem.find_tool('rsem-prepare-reference'), '-p', '2', '--gtf', str(data[1]),
                str(data[0]), str(out / 'rsem_ref/rsem_ref')]
        _native(argv, out)
        native.append(_reference(out / 'rsem_ref/rsem_ref'))
    out = root / 'api'
    _execute(base, {'1': {'class_type': 'RSEMPrepareReference', 'inputs': {'genome_fasta': str(data[0]),
        'gtf_file': str(data[1]), 'threads': 2, 'output_dir': str(out)}}}, root / 'evidence')
    _compare(root, native, _reference(out / 'rsem_ref/rsem_ref'),
        json.loads((root / 'native0/native_argv.json').read_text()),
        json.loads((out / 'commands.jsonl').read_text())['argv'], [(out, root / 'native0')], [])
    for ext in rsem._REFERENCE_SUFFIXES:
        gold = fetch_official_data('rsem_gold' + ext, root / 'official_gold')
        assert Path(str(out / 'rsem_ref/rsem_ref') + ext).read_bytes() == gold.read_bytes()
    return out / 'rsem_ref'


@pytest.fixture(scope='module')
def star_index(data, reference, tmp_path_factory):
    out = tmp_path_factory.mktemp('rsem_star_index')
    index, = star.STARGenomeGenerate().run(str(data[0]), str(out), gtf_file=str(data[1]),
                                          genome_sa_index_nbases=6, threads=2)
    return index


@pytest.mark.parametrize('paired,extra', [(False, ''), (True, '--fragment-length-max 1000')])
def test_live_expression(data, reference, star_index, tmp_path, paired, extra):
    aligned = star.STARAlignReads().run(star_index, str(data[2]), str(tmp_path / 'alignment'),
        reads_rev=str(data[3]) if paired else '', quant_mode='TranscriptomeSAM', threads=2)
    bam = aligned[1]
    sid = Path(bam).name.split('.')[0]
    native = []
    for i in range(3):
        out = tmp_path / f'native{i}'
        argv = [rsem.find_tool('rsem-calculate-expression'), '--alignments', '--strandedness', 'none', '-p', '2']
        if paired:
            argv += ['--paired-end']
        if extra:
            argv += ['--fragment-length-max', '1000']
        argv += [bam, str(reference / 'rsem_ref'), str(out / sid)]
        _native(argv, out)
        native.append(_expression(out / sid))
    out = tmp_path / 'api'
    _execute(os.environ['COMFYBIO_TEST_API_URL'], {'1': {'class_type': 'RSEMCalculateExpression', 'inputs': {
        'transcriptome_bam': bam, 'rsem_reference_dir': str(reference.parent), 'strandedness': 'none',
        'paired_end': paired, 'threads': 2, 'extra_command': extra, 'output_dir': str(out)}}}, tmp_path / 'evidence')
    _compare(tmp_path, native, _expression(out / sid),
        json.loads((tmp_path / 'native0/native_argv.json').read_text()),
        json.loads((out / 'commands.jsonl').read_text())['argv'], [(out, tmp_path / 'native0')],
        ['transcript.bam: @PG program records containing output paths; BAM decoded to SAM'])


def test_live_three_node_connection(data, reference, star_index, tmp_path):
    # Deliberately reverse alphabetical order; directory and comma-list input contracts.
    reads = []
    for sid in ('zeta', 'alpha'):
        path = tmp_path / f'{sid}.fastq.gz'
        shutil.copyfile(data[2], path)
        reads.append(str(path))
    graph = {
        '1': {'class_type': 'STARAlignReads', 'inputs': {'star_index_dir': star_index,
            'reads_fwd': ','.join(reads), 'threads': 2, 'quant_mode': 'TranscriptomeSAM', 'output_dir': str(tmp_path / 'star')}},
        '2': {'class_type': 'RSEMCalculateExpression', 'inputs': {'transcriptome_bam': ['1', 1],
            'rsem_reference_dir': str(reference), 'strandedness': 'none', 'threads': 2,
            'max_parallel': 2, 'output_dir': str(tmp_path / 'rsem')}},
        '3': {'class_type': 'Tximport', 'inputs': {'quant_files': ['2', 0], 'output_dir': str(tmp_path / 'tximport')}}}
    _execute(os.environ['COMFYBIO_TEST_API_URL'], graph, tmp_path / 'evidence')
    for sid in ('zeta', 'alpha'):
        assert (tmp_path / f'star/{sid}/{sid}.Aligned.toTranscriptome.out.bam').is_file()
        assert (tmp_path / f'rsem/{sid}.genes.results').is_file()
        assert (tmp_path / f'rsem/{sid}.isoforms.results').is_file()
    summary = json.loads((tmp_path / 'tximport/summary.json').read_text())
    assert summary['samples'] == ['zeta', 'alpha']
    assert (tmp_path / 'tximport/gene_counts.tsv').read_text().splitlines()[0].split('\t') == ['gene_id', 'zeta', 'alpha']
    commands = [json.loads(line)['argv'] for line in (tmp_path / 'rsem/commands.jsonl').read_text().splitlines()]
    assert {Path(argv[-1]).name for argv in commands} == {'zeta', 'alpha'}


def test_existing_workflow_submission(reference, tmp_path):
    wf = Path('workflows/paper_gse110004_methods.api.json')
    if not wf.is_file():
        pytest.skip('Archival paper workflow removed in 62-workflow release')
    graph = json.loads(wf.read_text())
    try:
        response = _api(os.environ['COMFYBIO_TEST_API_URL'], '/prompt', {'prompt': graph})
    except urllib.error.HTTPError as exc:
        response = json.load(exc)
    (tmp_path / 'unchanged_workflow_response.json').write_text(json.dumps(response, indent=2))
    assert not response.get('error'), response
    assert response.get('node_errors') == {}, response
