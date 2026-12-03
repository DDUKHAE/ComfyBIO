"""Pinned upstream data, three CLI repeats, live ComfyUI and batch connections.

COMFYBIO_TEST_API_URL enables live tests. Use --basetemp to retain evidence.
HDF5 biological contents are compared through kallisto h5dump, including bootstraps.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import kallisto as km
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture(scope='module')
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp('kallisto_data')
    return tuple(fetch_official_data('kallisto_' + name, root) for name in
                 ('transcripts.fasta.gz', 'reads_1.fastq.gz', 'reads_2.fastq.gz'))


@pytest.fixture
def base():
    value = os.environ.get('COMFYBIO_TEST_API_URL')
    if not value:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI validation')
    return value


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    for name, cls in km.NODE_CLASS_MAPPINGS.items():
        assert NODE_CLASS_MAPPINGS[name] is cls
        assert all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert km.KallistoQuant.RETURN_NAMES == ('abundance_tsv', 'abundance_h5')
    assert set(km.KallistoQuant.INPUT_TYPES()['required']) == {'kallisto_index', 'reads_fwd'}
    options = km.KallistoQuant.INPUT_TYPES()['optional']
    for key, value in (('strandedness', ''), ('threads', 1), ('bootstrap_samples', 0), ('seed', 42)):
        assert options[key][1]['default'] == value


@pytest.mark.parametrize('port', ['transcripts_fasta', 'kallisto_index', 'abundance_h5'])
@pytest.mark.parametrize('value', ['', ',', 'absent'])
def test_invalid_paths(port, value):
    with pytest.raises(ValueError, match=port):
        km._files(value, port, ('.idx',))


def test_library_validation(data, tmp_path):
    index = tmp_path / 'reference.idx'
    index.touch()
    with pytest.raises(ValueError, match='strandedness: select'):
        km.KallistoQuant().run(str(index), str(data[1]))
    with pytest.raises(ValueError, match='single-end reads require'):
        km.KallistoQuant().run(str(index), str(data[1]), strandedness='unstranded')
    with pytest.raises(ValueError, match='reads_rev'):
        km.KallistoQuant().run(str(index), str(data[1]), reads_rev='missing.fastq')
    with pytest.raises(ValueError, match='reads_fwd'):
        km.KallistoQuant().run(str(index), '')
    with pytest.raises(ValueError, match='odd integer'):
        km.KallistoIndex().run(str(data[0]), kmer_len=30)


@pytest.mark.parametrize('extra', ['--output-dir=x', '-oelsewhere', '--plaintext', '--single', '--rf-stranded', '--seed=5'])
def test_extra_conflicts(extra):
    with pytest.raises(ValueError, match='extra_command'):
        km._extra(extra, 'quant')


def test_discovery(data, tmp_path):
    for name, source in [('z_R1.fastq.gz', data[1]), ('z_R2.fastq.gz', data[2]), ('a.fastq.gz', data[1])]:
        shutil.copyfile(source, tmp_path / name)
    samples = km._samples(str(tmp_path), '')
    assert [s[0] for s in samples] == ['a', 'z']
    assert samples[0][2] is None and samples[1][2].name == 'z_R2.fastq.gz'
    samples = km._samples(f'{tmp_path}/z_R1.fastq.gz,{tmp_path}/a.fastq.gz', f'{tmp_path}/z_R2.fastq.gz,')
    assert [s[0] for s in samples] == ['z', 'a'] and samples[1][2] is None


def test_missing_binary(data, monkeypatch):
    monkeypatch.setattr(km, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='install bioconda package kallisto'):
        km.KallistoIndex().run(str(data[0]))


@pytest.mark.parametrize('code,pattern', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_no_retry(data, tmp_path, monkeypatch, code, pattern):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(km, 'find_tool', lambda _: '/unused/kallisto')
    monkeypatch.setattr(km, 'run_tool', run)
    with pytest.raises(RuntimeError, match=pattern):
        km.KallistoIndex().run(str(data[0]), str(tmp_path))
    assert len(calls) == 1
    assert json.loads((tmp_path / 'commands.jsonl').read_text())['argv'] == calls[0]


def _native(argv, root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'native_commands.jsonl').open('a') as log:
        log.write(json.dumps(argv) + '\n')
    proc = km.run_tool(argv, capture_output=True, text=True)
    with (root / 'native.log').open('a') as log:
        log.write(proc.stdout + proc.stderr)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout + proc.stderr


def _same_arguments(actual, expected):
    def normalized(argv):
        argv = list(argv)
        for flag in ('-i', '-o', '-T'):
            if flag in argv:
                argv[argv.index(flag) + 1] = '<managed-path>'
        return argv
    assert normalized(actual) == normalized(expected)


def _items(root):
    result = {}
    for path in sorted(root.iterdir()):
        if path.name == 'run_info.json':
            # Upstream h5dump emits an unquoted dummy k-mer value; compare lines
            # without parsing JSON and retain that constant in the comparison.
            lines = [line for line in path.read_text().splitlines() if not any('"' + k + '"' in line for k in ('start_time', 'call'))]
            result[path.name] = '\n'.join(lines)
        elif path.suffix == '.tsv':
            for i, token in enumerate(path.read_text().split()):
                try:
                    value = float(token)
                except ValueError:
                    value = token
                result[f'{path.name}/{i}'] = value
    assert result
    return result


def _compare(native, actual, evidence):
    expected = [_items(p) for p in native]
    result = _items(actual)
    assert all(set(r) == set(result) for r in expected)
    tolerances, differences = {}, {}
    for key, value in result.items():
        values = [r[key] for r in expected]
        if isinstance(value, float):
            tolerances[key] = max(values) - min(values)
            differences[key] = abs(value - values[0])
            assert differences[key] <= tolerances[key], (key, value, values)
        else:
            assert all(v == value for v in values), (key, value, values)
    evidence.write_text(json.dumps({'compared_items': len(result), 'tolerance': tolerances,
        'differences': differences, 'excluded': ['run_info.json: start_time, call'],
        'hdf5_comparison': 'all h5dump TSV files including bootstrap samples and stable run_info lines'}, indent=2))


def test_live_concordance(base, data, tmp_path):
    exe = km.find_tool('kallisto')
    assert exe
    indexes = []
    for i in range(3):
        target = tmp_path / f'native_{i}.idx'
        argv = [exe, 'index', '-i', str(target), '-k', '31', '-t', '1', '-T', str(tmp_path / f'tmp_{i}'), str(data[0])]
        _native(argv, tmp_path)
        indexes.append(target)
    root = tmp_path / 'api_index'
    _execute(base, {'1': {'class_type': 'KallistoIndex', 'inputs': {
        'transcripts_fasta': str(data[0]), 'output_dir': str(root), 'threads': 1}}}, tmp_path / 'index_evidence')
    index = root / 'kallisto_transcripts.kallisto.idx'
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in indexes + [index]]
    inspected = [_native([exe, 'inspect', str(p)], tmp_path) for p in indexes + [index]]
    assert len(set(inspected)) == 1
    (tmp_path / 'index_comparison.json').write_text(json.dumps({
        'sha256': hashes, 'inspect': inspected, 'inspect_tolerance': 0,
        'comparison': 'serialized index layout varies; compare inspect and quantification using each independently built index',
        'excluded': []}, indent=2))
    _same_arguments(json.loads((root / 'commands.jsonl').read_text())['argv'], argv)
    for paired, strand, boot in [(True, 'unstranded', 0), (True, 'forward', 2), (True, 'reverse', 0), (False, 'unstranded', 2)]:
        mode = f'paired{paired}_{strand}_boot{boot}'
        native, dumps = [], []
        for i in range(3):
            target = tmp_path / f'{mode}_native_{i}'
            argv = [exe, 'quant', '-i', str(indexes[i]), '-o', str(target), '-t', '1', '-b', str(boot), '--seed', '42']
            if strand != 'unstranded':
                argv += ['--fr-stranded' if strand == 'forward' else '--rf-stranded']
            if not paired:
                argv += ['--single', '-l', '200.0', '-s', '20.0']
            argv += ['--single-overhang', str(data[1])] + ([str(data[2])] if paired else [])
            _native(argv, tmp_path)
            native.append(target)
            dump = tmp_path / f'{mode}_dump_{i}'
            _native([exe, 'h5dump', '-o', str(dump), str(target / 'abundance.h5')], tmp_path)
            dumps.append(dump)
        root = tmp_path / f'{mode}_api'
        _execute(base, {'1': {'class_type': 'KallistoQuant', 'inputs': {
            'kallisto_index': str(index.parent), 'reads_fwd': str(data[1]),
            'reads_rev': str(data[2]) if paired else '', 'output_dir': str(root),
            'strandedness': strand, 'bootstrap_samples': boot, 'threads': 1,
            'fragment_length': 0.0 if paired else 200.0, 'fragment_sd': 0.0 if paired else 20.0,
            'extra_command': '--single-overhang'}}}, tmp_path / f'{mode}_evidence')
        actual = root / 'kallisto_reads'
        assert (actual / 'abundance.h5').is_file()
        _compare(native, actual, tmp_path / f'{mode}_comparison.json')
        _same_arguments(json.loads((root / 'commands.jsonl').read_text())['argv'], argv)
        dump_root = tmp_path / f'{mode}_api_dump'
        _execute(base, {'1': {'class_type': 'KallistoH5Dump', 'inputs': {
            'abundance_h5': str(actual), 'output_dir': str(dump_root)}}}, tmp_path / f'{mode}_dump_evidence')
        _compare(dumps, dump_root / 'kallisto_reads', tmp_path / f'{mode}_hdf5_comparison.json')


def test_live_connections_batch(base, data, tmp_path):
    reads = tmp_path / 'reads'
    reads.mkdir()
    for sid in ('z', 'a'):
        for mate in (1, 2):
            shutil.copyfile(data[mate], reads / f'{sid}_R{mate}.fastq.gz')
    graph = {
        '1': {'class_type': 'KallistoIndex', 'inputs': {'transcripts_fasta': str(data[0]), 'output_dir': str(tmp_path / 'index')}},
        '2': {'class_type': 'Fastp', 'inputs': {'read1': f'{reads}/z_R1.fastq.gz,{reads}/a_R1.fastq.gz',
            'read2': f'{reads}/z_R2.fastq.gz,{reads}/a_R2.fastq.gz', 'output_dir': str(tmp_path / 'fastp'), 'threads': 2}},
        '3': {'class_type': 'KallistoQuant', 'inputs': {'kallisto_index': ['1', 0], 'reads_fwd': ['2', 0], 'reads_rev': ['2', 1],
            'output_dir': str(tmp_path / 'quant'), 'strandedness': 'unstranded', 'max_parallel': 2}},
        '4': {'class_type': 'KallistoH5Dump', 'inputs': {'abundance_h5': ['3', 1], 'output_dir': str(tmp_path / 'dump'), 'max_parallel': 2}}}
    for key, source in [('5', ['2', 0]), ('6', ['3', 0]), ('7', ['3', 1]), ('8', ['4', 0])]:
        graph[key] = {'class_type': 'PreviewAny', 'inputs': {'source': source}}
    history = _execute(base, graph, tmp_path / 'connection_evidence')
    expected = {'5': [str(tmp_path / f'fastp/{sid}.filtered.R1.fastq.gz') for sid in ('z', 'a')],
                '6': [str(tmp_path / f'quant/{sid}/abundance.tsv') for sid in ('z', 'a')],
                '7': [str(tmp_path / f'quant/{sid}/abundance.h5') for sid in ('z', 'a')],
                '8': [str(tmp_path / f'dump/{sid}/abundance.tsv') for sid in ('z', 'a')]}
    assert (tmp_path / 'index/kallisto_transcripts.kallisto.idx').is_file()
    for key, paths in expected.items():
        assert history['outputs'][key]['text'] == [','.join(paths)]
        assert all(Path(p).is_file() for p in paths)
    commands = [json.loads(line)['argv'] for line in (tmp_path / 'quant/commands.jsonl').read_text().splitlines()]
    assert len(commands) == 2
    for sid in ('z', 'a'):
        assert any(str(tmp_path / f'fastp/{sid}.filtered.R1.fastq.gz') in argv for argv in commands)
        assert (tmp_path / f'quant/{sid}/run_info.json').is_file()
        assert (tmp_path / f'dump/{sid}/abundance.tsv').read_bytes() == (tmp_path / f'quant/{sid}/abundance.tsv').read_bytes()
