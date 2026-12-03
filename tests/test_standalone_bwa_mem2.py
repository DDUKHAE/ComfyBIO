"""BWA-MEM2 contracts, native triplicates and optional live ComfyUI validation.

Set COMFYBIO_TEST_API_URL to enable live API tests; preserve basetemp for evidence.
"""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import bwa_mem2 as bwa
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture(scope='module')
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp('bwa_data')
    return tuple(fetch_official_data(name, root) for name in
                 ('sarek_ref.fasta', 'sarek_R1.fastq.gz', 'sarek_R2.fastq.gz'))


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert set(bwa.NODE_CLASS_MAPPINGS) == {'BwaMem2Index', 'BwaMem2Align'}
    assert NODE_CLASS_MAPPINGS['BwaMem2Align'] is bwa.BwaMem2Align
    assert bwa.BwaMem2Align.RETURN_NAMES == ('sam',)
    assert len(bwa.BwaMem2Align.RETURN_TYPES) == 1 and all(is_bio_or_string_type(t) for t in bwa.BwaMem2Align.RETURN_TYPES)
    assert bwa.BwaMem2Index.RETURN_NAMES == ('indexed_reference',)
    options = bwa.BwaMem2Align.INPUT_TYPES()['optional']
    for key, default in [('minimum_seed_length', 19), ('band_width', 100), ('minimum_score', 30), ('threads', 1)]:
        assert options[key][1]['default'] == default
    assert 'extra_command' in options


def test_missing_binary(dataset, tmp_path, monkeypatch):
    monkeypatch.setattr(bwa, 'find_tool', lambda _: None)
    out = tmp_path / 'absent'
    with pytest.raises(RuntimeError, match='install bioconda package bwa-mem2'):
        bwa.BwaMem2Index().run(str(dataset[0]), str(out))
    assert not out.exists()


@pytest.mark.parametrize('port,value', [('read1', ''), ('read1', 'missing.fq'), ('read2', 'missing.fq')])
def test_bad_reads(dataset, port, value):
    with pytest.raises(ValueError, match=port):
        bwa.BwaMem2Align().run(**{'indexed_reference': '', 'read1': str(dataset[1]), port: value})


@pytest.mark.parametrize('value', ['', 'missing.fa'])
def test_bad_reference(value):
    with pytest.raises(ValueError, match='reference_fasta'):
        bwa.BwaMem2Index().run(value)


@pytest.mark.parametrize('extra,index', [('-o elsewhere.sam', False), ('-oelsewhere.sam', False),
    ('-p', False), ('-Yoelsewhere.sam', False), ('-Yp', False),
    ('-pelsewhere', True), ('--help', False)])
def test_path_overrides(extra, index):
    with pytest.raises(ValueError, match='extra_command'):
        bwa._extra(extra, index)
    assert bwa._extra('-Y -M -t 2 -R "@RG\\tID:a\\tSM:a"')[:5] == ['-Y', '-M', '-t', '2', '-R']


def test_index_resolution(tmp_path):
    prefix = tmp_path / 'reference'
    for suffix in bwa._PARTS:
        Path(str(prefix) + suffix).touch()
    for value in (tmp_path, prefix, Path(str(prefix) + '.ann')):
        assert bwa._index(str(value)) == prefix
    Path(str(prefix) + '.pac').unlink()
    with pytest.raises(ValueError, match='indexed_reference'):
        bwa._index(str(tmp_path))


def test_discovery_and_index_count(dataset, tmp_path):
    for sid in ('z', 'a'):
        for mate in (1, 2):
            shutil.copyfile(dataset[mate], tmp_path / f'{sid}_R{mate}.fastq.gz')
    samples = bwa._samples(str(tmp_path), '')
    assert [s[0] for s in samples] == ['a', 'z']
    samples = bwa._samples(f'{tmp_path}/z_R1.fastq.gz,{tmp_path}/a_R1.fastq.gz', f'{tmp_path}/z_R2.fastq.gz,')
    assert [s[0] for s in samples] == ['z', 'a']
    assert samples[1][2] is None
    for suffix in bwa._PARTS:
        (tmp_path / ('genome' + suffix)).touch()
    with pytest.raises(ValueError, match='expected one index or 2 indexes'):
        bwa.BwaMem2Align().run(','.join([str(tmp_path)] * 3), str(tmp_path))


@pytest.mark.parametrize('code,pattern', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_no_retry(dataset, tmp_path, monkeypatch, code, pattern):
    calls = []
    monkeypatch.setattr(bwa, 'find_tool', lambda _: '/unused/bwa-mem2')
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(bwa, 'run_tool', run)
    with pytest.raises(RuntimeError, match=pattern):
        bwa.BwaMem2Index().run(str(dataset[0]), str(tmp_path / 'out'))
    assert len(calls) == 1


def _native(argv, out, sam=None):
    out.mkdir(parents=True, exist_ok=True)
    (out / 'native_argv.json').write_text(json.dumps(argv, indent=2))
    if sam:
        with sam.open('w') as stream:
            proc = bwa.run_tool(argv, cwd=str(out), stdout=stream, stderr=-1, text=True)
    else:
        proc = bwa.run_tool(argv, cwd=str(out), capture_output=True, text=True)
    (out / 'stderr.txt').write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr


def _index_contents(prefix):
    return {suffix: Path(str(prefix) + suffix).read_bytes() for suffix in bwa._PARTS}


@pytest.fixture(scope='module')
def index(dataset, tmp_path_factory):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live validation')
    root = tmp_path_factory.mktemp('bwa_index')
    native = []
    for i in range(3):
        out = root / f'native{i}'
        prefix = out / 'sarek_ref/genome'
        prefix.parent.mkdir(parents=True)
        _native([bwa.find_tool('bwa-mem2'), 'index', '-p', str(prefix), str(dataset[0])], out)
        native.append(_index_contents(prefix))
    assert native[0] == native[1] == native[2]
    out = root / 'api'
    _execute(base, {'1': {'class_type': 'BwaMem2Index', 'inputs': {
        'reference_fasta': str(dataset[0]), 'output_dir': str(out)}}}, root / 'evidence')
    assert _index_contents(out / 'sarek_ref/genome') == native[0]
    recorded = json.loads((out / 'commands.jsonl').read_text())['argv']
    assert [v.replace(str(out), str(root / 'native0')) for v in recorded] == json.loads((root / 'native0/native_argv.json').read_text())
    (root / 'comparison.json').write_text(json.dumps({'tolerance': 0, 'maximum_repeat_difference': 0,
        'node_difference': 0, 'excluded_index_bytes': [], 'normalized_argv_equal': True}, indent=2))
    return out / 'sarek_ref'


def _sam(path):
    lines = path.read_text().splitlines()
    assert any(not line.startswith('@') for line in lines)
    assert any(line.startswith('@SQ\t') for line in lines)
    return [line for line in lines if not line.startswith('@PG\t')]


@pytest.mark.parametrize('paired,custom', [(False, False), (True, False), (True, True)])
def test_live_alignment_three_repeats(dataset, index, tmp_path, paired, custom):
    native = []
    for i in range(3):
        out = tmp_path / f'native{i}'
        argv = [bwa.find_tool('bwa-mem2'), 'mem', '-t', '2']
        if custom:
            argv += ['-k', '17', '-w', '80', '-T', '20', '-Y', '-M', '-K', '1000000']
        argv += [str(index / 'genome'), str(dataset[1])]
        if paired:
            argv.append(str(dataset[2]))
        _native(argv, out, out / 'sarek.aligned.sam')
        native.append(_sam(out / 'sarek.aligned.sam'))
    assert native[0] == native[1] == native[2]
    out = tmp_path / 'api'
    inputs = {'indexed_reference': str(index), 'read1': str(dataset[1]),
              'read2': str(dataset[2]) if paired else '', 'threads': 2, 'output_dir': str(out)}
    if custom:
        inputs.update(minimum_seed_length=17, band_width=80, minimum_score=20,
                      extra_command='-Y -M -K 1000000')
    _execute(os.environ['COMFYBIO_TEST_API_URL'], {'1': {'class_type': 'BwaMem2Align', 'inputs': inputs}}, tmp_path / 'evidence')
    assert _sam(out / 'sarek.aligned.sam') == native[0]
    recorded = json.loads((out / 'commands.jsonl').read_text())['argv']
    assert recorded == json.loads((tmp_path / 'native0/native_argv.json').read_text())
    (tmp_path / 'comparison.json').write_text(json.dumps({'tolerance': 0, 'maximum_repeat_difference': 0,
        'node_difference': 0, 'excluded_lines': ['SAM @PG (invocation metadata)'], 'argv_equal': True,
        'sam_records': sum(not line.startswith('@') for line in native[0])}, indent=2))


@pytest.mark.parametrize('mode', ['mixed_list', 'paired_directory', 'separate_directories'])
def test_live_upstream_batch(dataset, index, tmp_path, mode):
    root = tmp_path / 'sources'
    root.mkdir()
    for sid in ('z', 'a'):
        for mate in (1, 2):
            shutil.copyfile(dataset[mate], root / f'{sid}_R{mate}.fastq.gz')
    if mode == 'mixed_list':
        fwd, rev = f'{root}/z_R1.fastq.gz,{root}/a_R1.fastq.gz', f'{root}/z_R2.fastq.gz,'
        ids, mates = ['z', 'a'], [True, False]
    elif mode == 'paired_directory':
        fwd, rev = str(root), ''
        ids, mates = ['a', 'z'], [True, True]
    else:
        f = root / 'fwd'
        r = root / 'rev'
        f.mkdir()
        r.mkdir()
        for p in root.glob('*.gz'):
            p.rename((f if '_R1' in p.name else r) / p.name)
        fwd, rev = str(f), str(r)
        ids, mates = ['a', 'z'], [True, True]
    upstream = tmp_path / 'cutadapt'
    out = tmp_path / 'align'
    graph = {
        '1': {'class_type': 'Cutadapt', 'inputs': {'read1': fwd, 'read2': rev, 'output_dir': str(upstream), 'max_parallel': 2}},
        '2': {'class_type': 'BwaMem2Align', 'inputs': {'indexed_reference': str(index), 'read1': ['1', 0],
              'read2': ['1', 1], 'threads': 2, 'max_parallel': 2, 'output_dir': str(out)}}}
    _execute(os.environ['COMFYBIO_TEST_API_URL'], graph, tmp_path / 'evidence')
    commands = [json.loads(line)['argv'] for line in (out / 'commands.jsonl').read_text().splitlines()]
    # The scheduler may finish samples in any order, but return ports retain input order.
    for sid, paired in zip(ids, mates):
        sam = out / f'{sid}.aligned.sam'
        _sam(sam)
        command = next(c for c in commands if any(Path(v).name.startswith(sid + '.') for v in c))
        assert str(upstream / f'{sid}.trimmed.R1.fastq.gz') in command
        assert (str(upstream / f'{sid}.trimmed.R2.fastq.gz') in command) == paired
        assert (upstream / f'{sid}.trimmed.R1.fastq.gz').is_file()
        assert (upstream / f'{sid}.trimmed.R2.fastq.gz').is_file() == paired
        assert (upstream / f'{sid}.cutadapt.txt').is_file()
    direct = bwa.BwaMem2Align().run(str(index),
        ','.join(str(upstream / f'{sid}.trimmed.R1.fastq.gz') for sid in ids), str(tmp_path / 'direct'),
        read2=','.join(str(upstream / f'{sid}.trimmed.R2.fastq.gz') if paired else '' for sid, paired in zip(ids, mates)),
        threads=2, max_parallel=2)
    assert [Path(p).name.split('.')[0] for p in direct[0].split(',')] == ids
    for p in direct[0].split(','):
        assert _sam(Path(p)) == _sam(out / Path(p).name)
    (tmp_path / 'connection.json').write_text(json.dumps({'ids': ids, 'paired': mates,
        'upstream': 'Cutadapt', 'downstream': None,
        'limitation': 'No repository node currently accepts SAM; full three-node chain unavailable.'}, indent=2))
