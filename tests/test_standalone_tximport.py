"""Real Bioconductor tximport validation; set COMFYBIO_TEST_API_URL for /prompt tests."""
import csv
import json
import os
import shutil
import tarfile
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from nodes import tximport as tx
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _api, _execute


@pytest.fixture(scope='module')
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp('tximport_data')
    mapping_csv = fetch_official_data('tximport_tx2gene.csv', root)
    mapping = root / 'tx2gene.tsv'
    with mapping_csv.open() as src, mapping.open('w') as dst:
        rows = csv.reader(src)
        next(rows)
        csv.writer(dst, delimiter='\t', lineterminator='\n').writerows(rows)
    paths = {}
    for kind in ('sf', 'genes.results'):
        paths[kind] = []
        for sid in ('ERR188088', 'ERR188021'):
            src = fetch_official_data(f'tximport_{sid}.{kind}.gz', root)
            target = root / f'{sid}.{kind}.gz'
            shutil.copyfile(src, target)
            paths[kind].append(target)
    return root, mapping, paths


@pytest.fixture
def base():
    value = os.environ.get('COMFYBIO_TEST_API_URL')
    if not value:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI validation')
    return value


def test_contract_and_discovery(tmp_path):
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert NODE_CLASS_MAPPINGS['Tximport'] is tx.Tximport
    assert tx.Tximport.RETURN_NAMES == ('gene_counts_tsv', 'gene_tpm_tsv', 'summary_json')
    assert tx.Tximport.RETURN_TYPES == ('STRING',) * 3
    assert tx.Tximport.INPUT_TYPES()['optional']['counts_from_abundance'][1]['default'] == 'no'
    for sid in ('z', 'a'):
        (tmp_path / sid).mkdir()
        (tmp_path / sid / 'quant.sf').touch()
    assert tx._quant_files(str(tmp_path))[1] == ['a', 'z']
    assert tx._quant_files(f'{tmp_path}/z,{tmp_path}/a')[1] == ['z', 'a']
    with pytest.raises(ValueError, match='duplicate sample'):
        tx._quant_files(f'{tmp_path}/a,{tmp_path}/a')


@pytest.mark.parametrize('value', ['', ',', '/missing/quant.sf'])
def test_invalid_input(value):
    with pytest.raises(ValueError, match='quant_files'):
        tx.Tximport().run(value)


def test_mapping_and_sample_names_errors(data, tmp_path):
    _, _, files = data
    value = ','.join(map(str, files['sf']))
    with pytest.raises(ValueError, match='tx2gene_tsv'):
        tx.Tximport().run(value)
    with pytest.raises(ValueError, match='sample_names'):
        tx.Tximport().run(value, sample_names='not_a_file')



def test_missing_binary(data, tmp_path, monkeypatch):
    _, mapping, files = data
    monkeypatch.setattr(tx, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='bioconductor-tximport'):
        tx.Tximport().run(str(files['sf'][0]), str(tmp_path / 'out'), str(mapping))
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('code,pattern', [(1, 'exit 1'), (0, 'expected output missing')])
def test_failure_no_retry(data, tmp_path, monkeypatch, code, pattern):
    _, mapping, files = data
    calls = []
    monkeypatch.setattr(tx, 'find_tool', lambda _: '/unused/Rscript')
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad argument')
    monkeypatch.setattr(tx, 'run_tool', run)
    with pytest.raises(RuntimeError, match=pattern):
        tx.Tximport().run(str(files['sf'][0]), str(tmp_path / 'out'), str(mapping))
    assert len(calls) == 1
    assert json.loads((tmp_path / 'out/commands.jsonl').read_text())['argv'] == calls[0]

def _matrix(path):
    with path.open() as handle:
        rows = list(csv.reader(handle, delimiter='\t'))
    return rows[0], [r[0] for r in rows[1:]], [[float(x) for x in r[1:]] for r in rows[1:]]


@pytest.mark.parametrize('kind,mode,transcripts,extra', [
    ('sf', 'no', False, ''), ('sf', 'scaledTPM', False, ''),
    ('sf', 'lengthScaledTPM', False, ''), ('sf', 'no', True, 'dropInfReps=TRUE'),
    ('genes.results', 'no', False, '')])
def test_live_concordance(base, data, tmp_path, kind, mode, transcripts, extra):
    _, mapping, paths = data
    files = paths[kind]
    ids = [p.name.split('.')[0] for p in files]
    native_script = tmp_path / 'native.R'
    native_script.write_text('''
library(tximport)
a <- commandArgs(TRUE)
f <- setNames(a[1:2], c("ERR188088", "ERR188021"))
m <- read.delim(a[3], header=FALSE)
t <- tximport(f, type=a[4], countsFromAbundance=a[5], txIn=as.logical(a[6]),
              txOut=as.logical(a[7]), tx2gene=if (a[4]=="salmon") m else NULL,
              dropInfReps=as.logical(a[9]))
for (k in c("counts", "abundance", "length"))
 write.table(data.frame(gene_id=rownames(t[[k]]), t[[k]], check.names=FALSE),
 file=file.path(a[8], paste0("gene_",k,".tsv")), sep="\\t", quote=FALSE, row.names=FALSE)
''')
    roots = []
    for i in range(3):
        root = tmp_path / f'native{i}'
        root.mkdir()
        roots.append(root)
        argv = [tx.find_tool('Rscript'), '--vanilla', str(native_script), *map(str, files), str(mapping),
                'salmon' if kind == 'sf' else 'rsem', mode, str(kind == 'sf').upper(),
                str(transcripts).upper(), str(root), str(bool(extra)).upper()]
        tx.record_command(root, argv)
        result = tx.run_tool(argv, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    out = tmp_path / 'api_output'
    inputs = {'quant_files': ','.join(map(str, files)), 'output_dir': str(out),
              'counts_from_abundance': mode, 'tx_out': transcripts, 'extra_command': extra}
    if kind == 'sf':
        inputs['tx2gene_tsv'] = str(mapping)
    _execute(base, {'1': {'class_type': 'Tximport', 'inputs': inputs}}, tmp_path / 'api')
    evidence = {'excluded_matrix_lines': [], 'samples': ids, 'compared_values': 0,
                'max_tolerance': 0, 'max_difference': 0}
    for name in ('counts', 'abundance', 'length'):
        filename = f'gene_{name}.tsv'
        actual = _matrix(out / filename)
        expected = [_matrix(root / filename) for root in roots]
        assert all(r[:2] == actual[:2] for r in expected)
        assert actual[0][1:] == ids
        for row_idx, row in enumerate(actual[2]):
            for col_idx, value in enumerate(row):
                vals = [r[2][row_idx][col_idx] for r in expected]
                tolerance = max(vals) - min(vals)
                difference = abs(value - vals[0])
                assert difference <= tolerance, (name, row_idx, col_idx, value, vals)
                evidence['compared_values'] += 1
                evidence['max_tolerance'] = max(evidence['max_tolerance'], tolerance)
                evidence['max_difference'] = max(evidence['max_difference'], difference)
    assert (out / 'tximport.rds').is_file()
    assert json.loads((out / 'summary.json').read_text())['samples'] == ids
    command = json.loads((out / 'commands.jsonl').read_text())['argv']
    assert command[5:] == ['salmon' if kind == 'sf' else 'rsem', mode,
        str(mapping) if kind == 'sf' else '', str(transcripts).upper(), str(kind == 'sf').upper(),
        'FALSE', 'FALSE', extra]
    (tmp_path / 'comparison.json').write_text(json.dumps(evidence, indent=2))


@pytest.mark.parametrize('path', sorted(Path('workflows').glob('*.api.json')), ids=lambda p: p.name)
def test_live_repository_workflows(base, tmp_path, path):
    graph = json.loads(path.read_text())
    if not any(n['class_type'] == 'Tximport' for n in graph.values()):
        pytest.skip('No Tximport in workflow')
    try:
        response = _api(base, '/prompt', {'prompt': graph})
    except urllib.error.HTTPError as exc:
        response = {'http_status': exc.code, 'body': json.load(exc)}
    (tmp_path / path.name).write_text(json.dumps(response, indent=2))
    assert 'prompt_id' in response and response.get('node_errors') == {}, response


def test_live_salmon_connection(base, tmp_path):
    archive = fetch_official_data('salmon_sample_data.tgz', tmp_path)
    with tarfile.open(archive) as handle:
        handle.extractall(tmp_path, filter='data')
    data = tmp_path / 'sample_data'
    reads = []
    for sid in ('z', 'a'):
        target = tmp_path / f'{sid}.fastq'
        shutil.copyfile(data / 'reads_1.fastq', target)
        reads.append(str(target))
    graph = {
        '1': {'class_type': 'SalmonIndex', 'inputs': {
            'transcripts_fasta': str(data / 'transcripts.fasta'),
            'output_dir': str(tmp_path / 'index'), 'threads': 1}},
        '2': {'class_type': 'SalmonQuantReads', 'inputs': {
            'salmon_index_dir': ['1', 0], 'reads_fwd': ','.join(reads),
            'output_dir': str(tmp_path / 'quant'), 'strandedness': 'unstranded', 'threads': 1}},
        '3': {'class_type': 'Tximport', 'inputs': {
            'quant_files': ['2', 0], 'tx_out': True, 'output_dir': str(tmp_path / 'import')}},
        '4': {'class_type': 'PreviewAny', 'inputs': {'source': ['3', 0]}}}
    result = _execute(base, graph, tmp_path / 'connection_api')
    assert result['outputs']['4']['text'] == [str(tmp_path / 'import/gene_counts.tsv')]
    assert _matrix(tmp_path / 'import/gene_counts.tsv')[0][1:] == ['z', 'a']
    assert json.loads((tmp_path / 'import/summary.json').read_text())['samples'] == ['z', 'a']
    for sid in ('z', 'a'):
        assert (tmp_path / f'quant/{sid}/quant.sf').is_file()
    assert (tmp_path / 'index/transcripts/info.json').is_file()
