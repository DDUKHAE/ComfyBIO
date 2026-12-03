"""Salmon contracts and live /prompt concordance with three independent CLI runs.

Set COMFYBIO_TEST_API_URL for live validation. No environment installation is needed.
"""
import gzip
import hashlib
import json
import os
import shutil
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import salmon as sm
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _api, _execute


@pytest.fixture(scope='module')
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp('salmon_data')
    archive = fetch_official_data('salmon_sample_data.tgz', root)
    with tarfile.open(archive) as handle:
        handle.extractall(root, filter='data')
    return root / 'sample_data'


@pytest.fixture
def base():
    value = os.environ.get('COMFYBIO_TEST_API_URL')
    if not value:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI validation')
    return value


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert set(sm.NODE_CLASS_MAPPINGS) == {'SalmonIndex', 'SalmonQuantReads'}
    for name, cls in sm.NODE_CLASS_MAPPINGS.items():
        assert NODE_CLASS_MAPPINGS[name] is cls
        assert all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
        assert cls.INPUT_TYPES()['optional']['threads'][1]['default'] == 0
    assert sm.SalmonIndex.RETURN_NAMES == ('salmon_index_dir',)
    assert sm.SalmonQuantReads.RETURN_NAMES == ('quant_sf', 'salmon_out_dir')
    assert set(sm.SalmonQuantReads.INPUT_TYPES()['required']) == {'salmon_index_dir', 'reads_fwd'}
    assert sm.SalmonQuantReads.INPUT_TYPES()['optional']['strandedness'][1]['default'] == ''
    assert sm.SalmonIndex.INPUT_TYPES()['optional']['kmer_len'][1]['default'] == 31


@pytest.mark.parametrize('value', ['', ',', 'missing.fa'])
def test_invalid_reference(value):
    with pytest.raises(ValueError, match='transcripts_fasta'):
        sm.SalmonIndex().run(value)


def test_missing_binary(data, tmp_path, monkeypatch):
    monkeypatch.setattr(sm, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='install bioconda package salmon'):
        sm.SalmonIndex().run(str(data / 'transcripts.fasta'), str(tmp_path / 'out'))
    assert not (tmp_path / 'out').exists()


def test_discovery(data, tmp_path):
    for name in ('z_R1.fastq', 'z_R2.fastq', 'a.fastq'):
        shutil.copyfile(data / 'reads_1.fastq', tmp_path / name)
    (tmp_path / 'ignore.bam').touch()
    samples = sm._reads(str(tmp_path), '')
    assert [s[0] for s in samples] == ['a', 'z']
    assert samples[0][2] is None and samples[1][2].name == 'z_R2.fastq'
    samples = sm._reads(f'{tmp_path}/z_R1.fastq,{tmp_path}/a.fastq', f'{tmp_path}/z_R2.fastq,')
    assert [s[0] for s in samples] == ['z', 'a'] and samples[1][2] is None
    with pytest.raises(ValueError, match='duplicate sample ids'):
        sm._reads(f'{tmp_path}/a.fastq,{tmp_path}/a.fastq', '')
    with pytest.raises(ValueError, match='reads_rev'):
        sm._reads(str(tmp_path / 'a.fastq'), 'missing.fastq')
    with pytest.raises(ValueError, match='salmon_index_dir'):
        sm._indexes(str(tmp_path))


@pytest.mark.parametrize('extra', ['-oelsewhere', '--index=elsewhere', '--help', '--skipQuant', '--rad x', '-l A'])
def test_extra_conflicts(extra):
    with pytest.raises(ValueError, match='extra_command'):
        sm._extra(extra, quant=True)


@pytest.mark.parametrize('code,pattern', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_no_retry(data, tmp_path, monkeypatch, code, pattern):
    calls = []
    def run(argv, **kw):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(sm, 'find_tool', lambda _: '/unused/salmon')
    monkeypatch.setattr(sm, 'run_tool', run)
    with pytest.raises(RuntimeError, match=pattern):
        sm.SalmonIndex().run(str(data / 'transcripts.fasta'), str(tmp_path / 'out'))
    assert len(calls) == 1
    assert json.loads((tmp_path / 'out/commands.jsonl').read_text())['argv'] == calls[0]


def _native(argv, root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'native_commands.jsonl').open('a') as log:
        log.write(json.dumps(argv) + '\n')
    proc = sm.run_tool(argv, capture_output=True, text=True)
    with (root / 'native.log').open('a') as log:
        log.write(proc.stdout + proc.stderr)
    assert proc.returncode == 0, proc.stderr


# These are run metadata, not biological estimates. All other output is compared.
_VOLATILE = {'start_time', 'end_time', 'total_time_seconds', 'peak_rss_kb'}


def _flatten(value, prefix):
    if isinstance(value, dict):
        return {k: v for key, child in value.items() for k, v in _flatten(child, prefix + '/' + key).items()}
    if isinstance(value, list):
        return {k: v for i, child in enumerate(value) for k, v in _flatten(child, prefix + '/' + str(i)).items()}
    return {prefix: value}


def _items(root):
    items = {}
    for path in sorted(root.rglob('*')):
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        if name == 'logs/salmon_quant.log':
            continue  # log timestamps, paths, elapsed time and memory vary
        if path.suffix == '.json':
            obj = json.loads(path.read_text())
            if name == 'aux_info/meta_info.json':
                for key in _VOLATILE:
                    obj.pop(key, None)
            if name == 'cmd_info.json':
                for key in ('output', 'index'):
                    obj.pop(key, None)
            items.update(_flatten(obj, name))
        elif name == 'quant.sf' or path.suffix in ('.tsv', '.txt'):
            for i, token in enumerate(path.read_text().split()):
                try:
                    value = float(token)
                except ValueError:
                    value = token
                items[f'{name}/{i}'] = value
        else:
            content = gzip.decompress(path.read_bytes()) if path.suffix == '.gz' else path.read_bytes()
            items[name] = hashlib.sha256(content).hexdigest()
    return items


def _compare(native_roots, actual_root, evidence):
    runs = [_items(p) for p in native_roots]
    actual = _items(actual_root)
    assert all(set(r) == set(actual) for r in runs)
    tolerance, differences = {}, {}
    for key, value in actual.items():
        expected = [r[key] for r in runs]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            tolerance[key] = max(expected) - min(expected)
            differences[key] = abs(value - expected[0])
            assert differences[key] <= tolerance[key], (key, value, expected)
        else:
            assert all(x == value for x in expected), (key, value, expected)
    evidence.write_text(json.dumps({'tolerance': tolerance, 'differences': differences,
        'excluded': ['logs/salmon_quant.log', 'cmd_info.json: output,index',
                     'aux_info/meta_info.json: ' + ','.join(sorted(_VOLATILE))],
        'compared_items': len(actual)}, indent=2))


def _same_arguments(actual, expected):
    def normalized(argv):
        argv = list(argv)
        for flag in ('-i', '-o'):
            if flag in argv:
                argv[argv.index(flag) + 1] = '<managed-path>'
        return argv
    assert normalized(actual) == normalized(expected)


def test_live_index_and_quant_concordance(base, data, tmp_path):
    exe = sm.find_tool('salmon')
    assert exe
    fasta = str(data / 'transcripts.fasta')
    indexes = []
    for i in range(3):
        index = tmp_path / f'native_index_{i}'
        argv = [exe, 'index', '-t', fasta, '-i', str(index), '-k', '31', '-p', '1']
        _native(argv, tmp_path)
        indexes.append(index)
    api_index_root = tmp_path / 'api_index'
    _execute(base, {'1': {'class_type': 'SalmonIndex', 'inputs': {
        'transcripts_fasta': fasta, 'output_dir': str(api_index_root), 'threads': 1}}}, tmp_path / 'index_api')
    api_index = api_index_root / 'transcripts'
    _compare(indexes, api_index, tmp_path / 'index_comparison.json')
    _same_arguments(json.loads((api_index_root / 'commands.jsonl').read_text())['argv'], argv)
    with pytest.raises(ValueError, match='strandedness: select'):
        sm.SalmonQuantReads().run(str(api_index), str(data / 'reads_1.fastq'))
    # Paired, single-end, bias-corrected and sketch configurations each get 3 CLI repeats.
    for paired, bias, validate, sketch in ((True, False, False, False), (False, False, True, False), (True, True, True, False), (True, False, False, True)):
        mode = f'paired{paired}_bias{bias}_validate{validate}_sketch{sketch}'
        native = []
        for i in range(3):
            out = tmp_path / f'{mode}_native_{i}'
            argv = [exe, 'quant', '-i', str(api_index), '-l', 'IU' if paired else 'U', '-p', '1', '-o', str(out)]
            argv += ['-1', str(data / 'reads_1.fastq'), '-2', str(data / 'reads_2.fastq')] if paired else ['-r', str(data / 'reads_1.fastq')]
            if validate:
                argv += ['--validateMappings']
            if bias:
                argv += ['--gcBias', '--seqBias']
            argv += ['--dumpEq'] + (['--sketch'] if sketch else [])
            _native(argv, tmp_path)
            native.append(out)
        output = tmp_path / (mode + '_api')
        _execute(base, {'1': {'class_type': 'SalmonQuantReads', 'inputs': {
            'salmon_index_dir': str(api_index), 'reads_fwd': str(data / 'reads_1.fastq'),
            'reads_rev': str(data / 'reads_2.fastq') if paired else '', 'output_dir': str(output),
            'strandedness': 'unstranded', 'threads': 1, 'gc_bias': bias, 'seq_bias': bias,
            'validate_mappings': validate, 'extra_command': '--dumpEq' + (' --sketch' if sketch else '')}}}, tmp_path / (mode + '_evidence'))
        _compare(native, output / 'reads', tmp_path / (mode + '_comparison.json'))
        _same_arguments(json.loads((output / 'commands.jsonl').read_text())['argv'], argv)


def test_live_connections_batch(base, data, tmp_path):
    reads = tmp_path / 'reads'
    reads.mkdir()
    for sid in ('z', 'a'):
        for mate in (1, 2):
            shutil.copyfile(data / f'reads_{mate}.fastq', reads / f'{sid}_R{mate}.fastq')
    index_root = tmp_path / 'index'
    graph = {'1': {'class_type': 'SalmonIndex', 'inputs': {'transcripts_fasta': str(data / 'transcripts.fasta'), 'output_dir': str(index_root), 'threads': 1}},
             '2': {'class_type': 'Fastp', 'inputs': {'read1': f'{reads}/z_R1.fastq,{reads}/a_R1.fastq', 'read2': f'{reads}/z_R2.fastq,{reads}/a_R2.fastq', 'output_dir': str(tmp_path / 'fastp'), 'threads': 2}},
             '3': {'class_type': 'SalmonQuantReads', 'inputs': {'salmon_index_dir': ['1', 0], 'reads_fwd': ['2', 0], 'reads_rev': ['2', 1], 'output_dir': str(tmp_path / 'quant'), 'strandedness': 'unstranded', 'threads': 1, 'max_parallel': 2}}}
    graph['4'] = {'class_type': 'PreviewAny', 'inputs': {'source': ['3', 0]}}
    graph['5'] = {'class_type': 'PreviewAny', 'inputs': {'source': ['3', 1]}}
    history = _execute(base, graph, tmp_path / 'connection_api')
    for node, expected in (('4', ','.join(str(tmp_path / f'quant/{sid}/quant.sf') for sid in ('z', 'a'))),
                           ('5', ','.join(str(tmp_path / f'quant/{sid}') for sid in ('z', 'a')))):
        assert history['outputs'][node]['text'] == [expected]
    assert all((index_root / 'transcripts' / f).is_file() for f in sm._INDEX_FILES)
    cmds = [json.loads(line)['argv'] for line in (tmp_path / 'quant/commands.jsonl').read_text().splitlines()]
    assert len(cmds) == 2
    for sid in ('z', 'a'):
        assert (tmp_path / f'fastp/{sid}.filtered.R1.fastq.gz').is_file()
        assert (tmp_path / f'quant/{sid}/quant.sf').is_file()
        assert any(str(tmp_path / f'fastp/{sid}.filtered.R1.fastq.gz') in cmd for cmd in cmds)
    # Inspect returned ports directly too; the API only serializes UI outputs.
    result = sm.SalmonQuantReads().run(str(index_root),
        f'{tmp_path}/fastp/z.filtered.R1.fastq.gz,{tmp_path}/fastp/a.filtered.R1.fastq.gz',
        str(tmp_path / 'ordered_quant'),
        f'{tmp_path}/fastp/z.filtered.R2.fastq.gz,{tmp_path}/fastp/a.filtered.R2.fastq.gz',
        strandedness='unstranded', threads=1, max_parallel=2)
    assert [Path(p).parent.name for p in result[0].split(',')] == ['z', 'a']
    assert [Path(p).name for p in result[1].split(',')] == ['z', 'a']
