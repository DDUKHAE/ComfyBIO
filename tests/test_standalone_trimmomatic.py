"""Trimmomatic contracts and ComfyUI/three-repeat CLI concordance.

Live tests use COMFYBIO_TEST_API_URL and retain evidence under --basetemp.
The manifest's pinned nf-core sarek FASTQs are reused unchanged.
"""

import gzip
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import trimmomatic as tm
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture
def reads(tmp_path):
    return [fetch_official_data(f'sarek_R{i}.fastq.gz', tmp_path) for i in (1, 2)]


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert NODE_CLASS_MAPPINGS['Trimmomatic'] is tm.Trimmomatic
    assert tm.Trimmomatic.RETURN_NAMES == ('read1', 'read2', 'unpaired_read1', 'unpaired_read2', 'report')
    assert len(tm.Trimmomatic.RETURN_TYPES) == 5 and all(is_bio_or_string_type(t) for t in tm.Trimmomatic.RETURN_TYPES)
    assert tm.Trimmomatic.INPUT_TYPES()['optional']['threads'][1]['default'] == 0
    assert 'IS_CHANGED' not in Path(tm.__file__).read_text()


@pytest.mark.parametrize('port,value', [('read1', ''), ('read1', 'absent.fq'), ('read2', 'absent.fq')])
def test_bad_paths(reads, port, value):
    with pytest.raises(ValueError, match=port):
        tm.Trimmomatic().run(**{'read1': str(reads[0]), port: value})


def test_missing_binary(reads, monkeypatch):
    monkeypatch.setattr(tm, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='install bioconda package trimmomatic'):
        tm.Trimmomatic().run(str(reads[0]))


@pytest.mark.parametrize('opts,match', [
    ({}, 'trimming_steps'), ({'phred': 'invalid'}, 'phred'),
    ({'validate_pairs': True}, 'validate_pairs'),
    ({'extra_command': '-baseout elsewhere'}, 'extra_command'),
    ({'extra_command': '-summary elsewhere'}, 'extra_command'),
    ({'extra_command': '--help'}, 'extra_command'),
    ({'extra_command': '-version'}, 'extra_command'),
    ({'trimming_steps': '-quiet'}, 'trimming_steps')])
def test_invalid_options(reads, opts, match):
    with pytest.raises(ValueError, match=match):
        tm.Trimmomatic().run(str(reads[0]), **opts)


@pytest.mark.parametrize('code,message', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_no_retry_or_stale_output(reads, tmp_path, monkeypatch, code, message):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(tm, 'run_tool', run)
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'sarek.trimmed.R1.fastq.gz').touch()
    (out / 'sarek.trimmomatic.txt').touch()
    with pytest.raises(RuntimeError, match=message):
        tm.Trimmomatic().run(str(reads[0]), trimming_steps='MINLEN:1', output_dir=str(out))
    assert len(calls) == 1
    assert json.loads((out / 'commands.jsonl').read_text())['argv'] == calls[0]


def _paths(out, sid, paired):
    return [out / f'{sid}.trimmed.R1.fastq.gz',
            out / f'{sid}.trimmed.R2.fastq.gz' if paired else None,
            out / f'{sid}.unpaired.R1.fastq.gz' if paired else None,
            out / f'{sid}.unpaired.R2.fastq.gz' if paired else None,
            out / f'{sid}.trimmomatic.txt']


def _contents(paths):
    return [gzip.decompress(p.read_bytes()) if p.suffix == '.gz' else p.read_bytes()
            for p in paths if p is not None]


def _native(reads, out, paired, steps, extra):
    out.mkdir()
    paths = _paths(out, 'sarek', paired)
    argv = [tm.find_tool('trimmomatic'), 'PE' if paired else 'SE', '-threads', '2',
            '-summary', str(paths[4]), '-phred33']
    if paired:
        argv.append('-validatePairs')
    argv += [str(reads[0])] + ([str(reads[1])] if paired else [])
    argv += [str(paths[i]) for i in ((0, 2, 1, 3) if paired else (0,))]
    argv += steps + extra
    (out / 'argv.json').write_text(json.dumps(argv, indent=2))
    proc = tm.run_tool(argv, cwd=str(out), capture_output=True, text=True)
    (out / 'stderr.txt').write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr
    return _contents(paths), argv


@pytest.mark.parametrize('paired,custom', [(False, False), (True, False), (True, True)])
def test_live_api_three_native_repeats(reads, tmp_path, paired, custom):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL')
    steps = ['ILLUMINACLIP:TruSeq3-' + ('PE-2' if paired else 'SE') + '-GGGGG.fa:2:30:10',
             'SLIDINGWINDOW:4:20', 'MINLEN:36']
    if custom:
        steps = ['HEADCROP:2', 'LEADING:3', 'TRAILING:3', 'SLIDINGWINDOW:4:15', 'MINLEN:20']
    extra = ['-compressStream', '-compressLevel', '1', 'CROP:45']
    native = [_native(reads, tmp_path / f'native{i}', paired, steps, extra) for i in range(3)]
    assert native[0][0] == native[1][0] == native[2][0]
    out = tmp_path / 'api'
    _execute(base, {'1': {'class_type': 'Trimmomatic', 'inputs': {
        'read1': str(reads[0]), 'read2': str(reads[1]) if paired else '',
        'trimming_steps': ' '.join(steps), 'phred': '33', 'validate_pairs': paired,
        'threads': 2, 'extra_command': ' '.join(extra), 'output_dir': str(out)}}}, tmp_path / 'evidence')
    actual = _contents(_paths(out, 'sarek', paired))
    assert actual == native[0][0]
    argv = json.loads((out / 'commands.jsonl').read_text())['argv']
    normalized = [str(tmp_path / 'native0' / Path(arg).name) if arg.startswith(str(out) + '/') else arg
                  for arg in argv]
    assert normalized == native[0][1]
    (tmp_path / 'comparison.json').write_text(json.dumps({
        'maximum_repeat_difference': 0, 'tolerance': 0, 'node_difference': 0,
        'excluded_lines': [], 'normalized_argv_equal': True,
        'excluded_binary_metadata': 'gzip headers; compare all decompressed FASTQ bytes'}, indent=2))


@pytest.mark.parametrize('mode', ['mixed_list', 'paired_directory', 'separate_directories'])
def test_live_fastp_trimmomatic_cutadapt_chain(reads, tmp_path, mode):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL')
    source = tmp_path / 'reads'
    source.mkdir()
    for sid in ('z', 'a'):
        for i in (1, 2):
            shutil.copyfile(reads[i-1], source / f'{sid}_R{i}.fastq.gz')
    ids, paired = ['a', 'z'], [True, True]
    if mode == 'mixed_list':
        first = f"{source / 'z_R1.fastq.gz'},{source / 'a_R1.fastq.gz'}"
        second = f"{source / 'z_R2.fastq.gz'},"
        ids, paired = ['z', 'a'], [True, False]
    elif mode == 'paired_directory':
        first, second = str(source), ''
    else:
        reverse = tmp_path / 'reverse'
        reverse.mkdir()
        for p in source.glob('*_R2.fastq.gz'):
            p.rename(reverse / p.name)
        first, second = str(source), str(reverse)
    graph = {
        '1': {'class_type': 'Fastp', 'inputs': {
            'read1': first, 'read2': second, 'threads': 2, 'max_parallel': 2,
            'output_dir': str(tmp_path / 'stage1')}},
        '2': {'class_type': 'Trimmomatic', 'inputs': {
            'read1': ['1', 0], 'read2': ['1', 1], 'threads': 2, 'phred': '33',
            'trimming_steps': 'SLIDINGWINDOW:4:20 MINLEN:20', 'max_parallel': 2,
            'output_dir': str(tmp_path / 'stage2')}},
        '3': {'class_type': 'Cutadapt', 'inputs': {
            'read1': ['2', 0], 'read2': ['2', 1], 'cores': 2, 'max_parallel': 2,
            'output_dir': str(tmp_path / 'stage3')}}}
    _execute(base, graph, tmp_path / 'evidence')
    for stage in (1, 2, 3):
        out = tmp_path / f'stage{stage}'
        commands = [json.loads(line)['argv'] for line in (out / 'commands.jsonl').read_text().splitlines()]
        assert len(commands) == len(ids)
        for sid, mate in zip(ids, paired):
            if stage == 1:
                paths = [out / f'{sid}.filtered.R1.fastq.gz', out / f'{sid}.fastp.json', out / f'{sid}.fastp.html']
                if mate:
                    paths.append(out / f'{sid}.filtered.R2.fastq.gz')
            elif stage == 2:
                paths = [p for p in _paths(out, sid, mate) if p is not None]
            else:
                paths = [out / f'{sid}.trimmed.R1.fastq.gz', out / f'{sid}.cutadapt.txt']
                if mate:
                    paths.append(out / f'{sid}.trimmed.R2.fastq.gz')
            assert all(p.is_file() for p in paths)
        if stage in (2, 3):
            for command in commands:
                for sid, mate in zip(ids, paired):
                    input1 = str(tmp_path / ('stage1' if stage == 2 else 'stage2') /
                                 f"{sid}.{'filtered' if stage == 2 else 'trimmed'}.R1.fastq.gz")
                    if input1 in command:
                        assert (command[1] == 'PE' if stage == 2 else '-p' in command) == mate
                        if mate:
                            assert input1.replace('.R1.', '.R2.') in command
    result = tm.Trimmomatic().run(
        ','.join(str(tmp_path / f'stage1/{sid}.filtered.R1.fastq.gz') for sid in ids),
        ','.join(str(tmp_path / f'stage1/{sid}.filtered.R2.fastq.gz') if mate else '' for sid, mate in zip(ids, paired)),
        trimming_steps='MINLEN:20', phred='33', threads=2, max_parallel=2,
        output_dir=str(tmp_path / 'ordercheck'))
    for i, port in enumerate(result):
        assert [Path(p).name.split('.')[0] if p else '' for p in port.split(',')] == [
            sid if i in (0, 4) or mate else '' for sid, mate in zip(ids, paired)]


def test_existing_workflow_scope():
    matching = [p for p in Path('workflows').glob('*.api.json')
                if any(n['class_type'] == 'Trimmomatic' for n in json.loads(p.read_text()).values())]
    assert not matching, 'Add unchanged API execution coverage for workflows using Trimmomatic'


def test_extra_steps_and_trimlog(reads, tmp_path):
    log = tmp_path / 'reads.trimlog.txt'
    result = tm.Trimmomatic().run(str(reads[0]), phred='33', threads=2,
        extra_command=f'-trimlog {log} HEADCROP:2 MINLEN:20', output_dir=str(tmp_path / 'out'))
    assert log.is_file() and log.stat().st_size > 0
    assert all(Path(p).is_file() for p in result if p)


def test_input_cannot_be_overwritten(reads, tmp_path):
    source = tmp_path / 'sarek.trimmed.R1.fastq.gz'
    shutil.copyfile(reads[0], source)
    original = source.read_bytes()
    with pytest.raises(ValueError, match='overwrite input'):
        tm.Trimmomatic().run(str(source), trimming_steps='MINLEN:20', output_dir=str(tmp_path))
    assert source.read_bytes() == original
