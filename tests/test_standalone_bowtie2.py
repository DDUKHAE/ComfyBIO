"""Pinned official Bowtie2 examples: native triplicates and live ComfyUI API.

Set COMFYBIO_TEST_API_URL to run the live tests; retain basetemp for evidence.
"""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import bowtie2
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture(scope='module')
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp('bowtie2_data')
    return tuple(fetch_official_data(name, root) for name in
                 ('bowtie2_reference.fa', 'bowtie2_R1.fq', 'bowtie2_R2.fq'))


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert NODE_CLASS_MAPPINGS['Bowtie2Align'] is bowtie2.Bowtie2Align
    assert NODE_CLASS_MAPPINGS['Bowtie2Build'] is bowtie2.Bowtie2Build
    assert bowtie2.Bowtie2Align.RETURN_NAMES == ('sam', 'summary', 'unmapped_reads_fwd', 'unmapped_reads_rev')
    assert len(bowtie2.Bowtie2Align.RETURN_TYPES) == 4 and all(is_bio_or_string_type(t) for t in bowtie2.Bowtie2Align.RETURN_TYPES)
    opts = bowtie2.Bowtie2Align.INPUT_TYPES()['optional']
    for name, value in [('threads', 1), ('minins', 0), ('maxins', 500), ('out_unmapped_fastq', False)]:
        assert opts[name][1]['default'] == value


@pytest.mark.parametrize('port,value', [('reads_fwd', ''), ('reads_fwd', 'missing.fq'), ('reads_rev', 'missing.fq')])
def test_bad_paths(dataset, port, value):
    with pytest.raises(ValueError, match=port):
        bowtie2.Bowtie2Align().run(**{'bowtie2_index': '', 'reads_fwd': str(dataset[1]), port: value})


def test_pair_orientation_is_explicit(dataset):
    with pytest.raises(ValueError, match='pair_orientation.*choose fr'):
        bowtie2.Bowtie2Align().run('', str(dataset[1]), reads_rev=str(dataset[2]))


def test_missing_binary(dataset, tmp_path, monkeypatch):
    monkeypatch.setattr(bowtie2, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='package bowtie2'):
        bowtie2.Bowtie2Build().run(str(dataset[0]), str(tmp_path / 'out'))


@pytest.mark.parametrize('extra,build', [('-Sother.sam', False), ('--no-head', False),
    ('--un-gz elsewhere', False), ('--threads=3', False), ('-1elsewhere', False),
    ('-f', False), ('--justref', True), ('-c', True), ('--help', True)])
def test_extra_conflicts(extra, build):
    with pytest.raises(ValueError, match='extra_command'):
        bowtie2._extra(extra, build)
    assert bowtie2._extra('--seed 7 --score-min L,0,-0.4') == ['--seed', '7', '--score-min', 'L,0,-0.4']


@pytest.mark.parametrize('code,pattern', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_no_retry(dataset, tmp_path, monkeypatch, code, pattern):
    calls = []
    monkeypatch.setattr(bowtie2, 'find_tool', lambda _: '/unused/bowtie2-build')
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(bowtie2, 'run_tool', run)
    with pytest.raises(RuntimeError, match=pattern):
        bowtie2.Bowtie2Build().run(str(dataset[0]), str(tmp_path / 'out'))
    assert len(calls) == 1


def _native(argv, out, summary=None):
    out.mkdir(parents=True, exist_ok=True)
    (out / 'native_argv.json').write_text(json.dumps(argv, indent=2))
    if summary:
        with summary.open('w') as stream:
            proc = bowtie2.run_tool(argv, cwd=str(out), stdout=stream, stderr=stream, text=True)
        assert proc.returncode == 0, summary.read_text()
    else:
        proc = bowtie2.run_tool(argv, cwd=str(out), capture_output=True, text=True)
        (out / 'stdout.txt').write_text(proc.stdout)
        (out / 'stderr.txt').write_text(proc.stderr)
        assert proc.returncode == 0, proc.stderr


def _index_contents(index):
    return {p.name: p.read_bytes() for p in index.iterdir() if p.suffix in ('.bt2', '.bt2l')}


@pytest.fixture(scope='module')
def index(dataset, tmp_path_factory):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live API validation')
    root = tmp_path_factory.mktemp('bowtie2_index')
    native = []
    for i in range(3):
        out = root / f'native{i}'
        idx = out / 'bowtie2_index'
        idx.mkdir(parents=True)
        _native([bowtie2.find_tool('bowtie2-build'), '--threads', '2', str(dataset[0]), str(idx / 'genome')], out)
        native.append(_index_contents(idx))
    assert len(native[0]) == 6
    assert native[0] == native[1] == native[2]
    out = root / 'api'
    _execute(base, {'1': {'class_type': 'Bowtie2Build', 'inputs': {
        'genome_fasta': str(dataset[0]), 'threads': 2, 'output_dir': str(out)}}}, root / 'evidence')
    assert _index_contents(out / 'bowtie2_index') == native[0]
    recorded = json.loads((out / 'commands.jsonl').read_text())['argv']
    assert [v.replace(str(out), str(root / 'native0')) for v in recorded] == json.loads((root / 'native0/native_argv.json').read_text())
    (root / 'comparison.json').write_text(json.dumps({'tolerance': 0, 'maximum_repeat_difference': 0,
        'node_difference': 0, 'excluded_index_bytes': [], 'normalized_argv_equal': True}, indent=2))
    return out / 'bowtie2_index'


def _contents(out, sid, paired, unmapped):
    sam = (out / f'{sid}.aligned.sam').read_text().splitlines()
    result = {'sam': '\n'.join(line for line in sam if not line.startswith('@PG\t')),
              'summary': (out / f'{sid}.bowtie2.summary.txt').read_text()}
    assert any(not line.startswith('@') and '\t' in line for line in sam)
    if unmapped:
        for mate in range(1, 3 if paired else 2):
            result[f'unmapped{mate}'] = (out / f'{sid}.unmapped.R{mate}.fastq').read_bytes()
    return result


@pytest.mark.parametrize('paired,mode,unmapped', [(False, 'end-to-end', False),
    (True, 'end-to-end', True), (False, 'local', True), (True, 'local', True)])
def test_live_alignment_three_repeats(dataset, index, tmp_path, paired, mode, unmapped):
    extra = ['--reorder', '--seed', '7']
    native = []
    for i in range(3):
        out = tmp_path / f'native{i}'
        argv = [bowtie2.find_tool('bowtie2'), '-x', str(index / 'genome')]
        argv += ['-1', str(dataset[1]), '-2', str(dataset[2])] if paired else ['-U', str(dataset[1])]
        argv += ['-S', str(out / 'bowtie2.aligned.sam'), '-p', '2', '--' + mode,
                 '--sensitive' + ('-local' if mode == 'local' else '')]
        if paired:
            argv += ['--fr', '-I', '0', '-X', '500']
        if unmapped:
            argv += ['--un-conc', str(out / 'bowtie2.unmapped.R%.fastq')] if paired else ['--un', str(out / 'bowtie2.unmapped.R1.fastq')]
        _native(argv + extra, out, out / 'bowtie2.bowtie2.summary.txt')
        native.append(_contents(out, 'bowtie2', paired, unmapped))
    assert native[0] == native[1] == native[2]
    out = tmp_path / 'api'
    _execute(os.environ['COMFYBIO_TEST_API_URL'], {'1': {'class_type': 'Bowtie2Align', 'inputs': {
        'bowtie2_index': str(index.parent), 'reads_fwd': str(dataset[1]), 'reads_rev': str(dataset[2]) if paired else '',
        'pair_orientation': 'fr', 'threads': 2, 'mode': mode, 'out_unmapped_fastq': unmapped,
        'extra_command': ' '.join(extra), 'output_dir': str(out)}}}, tmp_path / 'evidence')
    assert _contents(out, 'bowtie2', paired, unmapped) == native[0]
    recorded = json.loads((out / 'commands.jsonl').read_text())['argv']
    assert [s.replace(str(out), str(tmp_path / 'native0')) for s in recorded] == json.loads((tmp_path / 'native0/native_argv.json').read_text())
    (tmp_path / 'comparison.json').write_text(json.dumps({'maximum_repeat_difference': 0, 'tolerance': 0,
        'node_difference': 0, 'excluded_lines': ['SAM @PG (invocation paths)'],
        'normalized_argv_equal': True}, indent=2))


@pytest.mark.parametrize('mode', ['mixed_list', 'paired_directory', 'separate_directories'])
def test_live_three_node_chain(dataset, index, tmp_path, mode):
    sources = tmp_path / 'sources'
    sources.mkdir()
    for sid in ('z', 'a'):
        for mate in (1, 2):
            shutil.copyfile(dataset[mate], sources / f'{sid}_R{mate}.fastq')
    if mode == 'mixed_list':
        fwd, rev = f'{sources}/z_R1.fastq,{sources}/a_R1.fastq', f'{sources}/z_R2.fastq,'
        ids, mates = ['z', 'a'], [True, False]
    elif mode == 'paired_directory':
        fwd, rev, ids, mates = str(sources), '', ['a', 'z'], [True, True]
    else:
        reverse = tmp_path / 'reverse'
        reverse.mkdir()
        for p in sources.glob('*R2.fastq'):
            p.rename(reverse / p.name)
        fwd, rev, ids, mates = str(sources), str(reverse), ['a', 'z'], [True, True]
    graph = {
        '1': {'class_type': 'Cutadapt', 'inputs': {'read1': fwd, 'read2': rev, 'cores': 2,
            'output_dir': str(tmp_path / 'before')}},
        '2': {'class_type': 'Bowtie2Align', 'inputs': {'bowtie2_index': str(index), 'reads_fwd': ['1', 0],
            'reads_rev': ['1', 1], 'pair_orientation': 'fr', 'threads': 2,
            'out_unmapped_fastq': True, 'extra_command': '--no-mixed --no-discordant --score-min L,0,0', 'max_parallel': 2, 'output_dir': str(tmp_path / 'align')}},
        '3': {'class_type': 'Cutadapt', 'inputs': {'read1': ['2', 2], 'read2': ['2', 3], 'cores': 2,
            'output_dir': str(tmp_path / 'after')}}}
    _execute(os.environ['COMFYBIO_TEST_API_URL'], graph, tmp_path / 'evidence')
    for sid, paired in zip(ids, mates):
        for stage in ('before', 'after'):
            for mate in range(1, 3 if paired else 2):
                assert (tmp_path / f'{stage}/{sid}.trimmed.R{mate}.fastq.gz').is_file()
        content = _contents(tmp_path / 'align', sid, paired, True)
        assert content['unmapped1'], 'Connection must pass actual reads to the final node'
    commands = [json.loads(s)['argv'] for s in (tmp_path / 'after/commands.jsonl').read_text().splitlines()]
    assert [Path(c[-1]).name.split('.')[0] for c in commands] == ids
    for command, sid, paired in zip(commands, ids, mates):
        assert str(tmp_path / f'align/{sid}.unmapped.R1.fastq') in command
        assert (str(tmp_path / f'align/{sid}.unmapped.R2.fastq') in command) == paired
    # Directly inspect every returned port's order and placeholders too.
    result = bowtie2.Bowtie2Align().run(str(index / 'genome.1.bt2'),
        ','.join(str(sources / f'{sid}_R1.fastq') for sid in ids),
        reads_rev=','.join(str(dataset[2]) if paired else '' for paired in mates),
        pair_orientation='fr', out_unmapped_fastq=True, threads=2, max_parallel=2,
        output_dir=str(tmp_path / 'returns'))
    for i, port in enumerate(result):
        assert [Path(p).name.split('.')[0] if p else '' for p in port.split(',')] == [
            sid if i != 3 or paired else '' for sid, paired in zip(ids, mates)]


def test_workflows_do_not_reference_bowtie2():
    # No existing workflow requires unchanged end-to-end execution for Bowtie2.
    for p in Path('workflows').glob('*.json'):
        assert 'bowtie2' not in p.read_text().lower()


@pytest.mark.parametrize('ext', ['.bt2', '.bt2l'])
def test_complete_index_resolution(tmp_path, ext):
    prefix = tmp_path / 'reference'
    for part in bowtie2._PARTS:
        Path(f'{prefix}.{part}{ext}').touch()
    for raw in (tmp_path, prefix, Path(f'{prefix}.rev.1{ext}')):
        assert bowtie2._index(str(raw)) == prefix
    Path(f'{prefix}.3{ext}').unlink()
    with pytest.raises(ValueError, match='bowtie2_index.*six-file'):
        bowtie2._index(str(tmp_path))


def test_discovery(dataset, tmp_path):
    for name, source in [('z_R1.fq', dataset[1]), ('z_R2.fq', dataset[2]), ('a.fq', dataset[1])]:
        shutil.copyfile(source, tmp_path / name)
    (tmp_path / 'ignored.sam').touch()
    samples = bowtie2._samples(str(tmp_path), '')
    assert [s[0] for s in samples] == ['a', 'z']
    assert samples[0][2] is None
    samples = bowtie2._samples(f'{tmp_path}/z_R1.fq,{tmp_path}/a.fq', f'{tmp_path}/z_R2.fq,')
    assert [s[0] for s in samples] == ['z', 'a']
    assert samples[1][2] is None
    with pytest.raises(ValueError, match='duplicate sample ids'):
        bowtie2._samples(f'{tmp_path}/a.fq,{tmp_path}/a.fq', '')
