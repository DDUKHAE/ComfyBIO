"""Trim Galore contracts and live API/CLI concordance on pinned upstream reads.

Enable API tests with COMFYBIO_TEST_API_URL. Use a workspace-local --basetemp
for persistent commands, reports, prompt responses, history, and comparisons.
"""

import gzip
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import trim_galore as tg
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture
def reads(tmp_path):
    return [fetch_official_data(f"trimgalore_R{i}.fastq.gz", tmp_path) for i in (1, 2)]


def test_contract():
    cls = tg.TrimGalore
    inputs = cls.INPUT_TYPES()
    assert set(inputs['required']) == {'reads_fwd'}
    assert len(cls.RETURN_TYPES) == 3 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert cls.RETURN_NAMES == ('read1', 'read2', 'report')
    for key, default in [('quality', 20), ('length', 20), ('error_rate', 0.1),
                         ('stringency', 1), ('threads', 1), ('adapter', '')]:
        assert inputs['optional'][key][1]['default'] == default
    assert 'IS_CHANGED' not in Path(tg.__file__).read_text()
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert NODE_CLASS_MAPPINGS['TrimGalore'] is cls


@pytest.mark.parametrize('port,value', [('reads_fwd', ''), ('reads_fwd', 'absent.fq'), ('reads_rev', 'absent.fq')])
def test_bad_paths(reads, port, value):
    with pytest.raises(ValueError, match=port):
        tg.TrimGalore().run(**{'reads_fwd': str(reads[0]), port: value})


def test_missing_binary(reads, monkeypatch):
    monkeypatch.setattr(tg, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='install bioconda package trim-galore'):
        tg.TrimGalore().run(str(reads[0]))


@pytest.mark.parametrize('extra', ['--output_dir=elsewhere', '-oelsewhere', '--no_report_file',
                                  '--basename different', '--output-format ubam', '--demux barcodes.tsv', '--help'])
def test_managed_paths(reads, extra, monkeypatch):
    monkeypatch.setattr(tg, 'find_tool', lambda _: '/unused/trim_galore')
    with pytest.raises(ValueError, match='extra_command'):
        tg.TrimGalore().run(str(reads[0]), extra_command=extra)


def test_rrbs_requires_library_choice(reads, monkeypatch):
    monkeypatch.setattr(tg, 'find_tool', lambda _: '/unused/trim_galore')
    for opts in ({'rrbs': True}, {'extra_command': '--rrbs'},
                 {'rrbs': True, 'rrbs_library': 'directional', 'extra_command': '--non_directional'}):
        with pytest.raises(ValueError, match='rrbs_library'):
            tg.TrimGalore().run(str(reads[0]), **opts)


@pytest.mark.parametrize('code,message', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_no_retry_or_stale_outputs(reads, tmp_path, monkeypatch, code, message):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(tg, 'find_tool', lambda _: '/unused/trim_galore')
    monkeypatch.setattr(tg, 'run_tool', run)
    out = tmp_path / 'out'
    work = out / 'trimgalore'
    work.mkdir(parents=True)
    (work / 'trimgalore_trimmed.fq.gz').touch()
    (work / (reads[0].name + '_trimming_report.txt')).touch()
    with pytest.raises(RuntimeError, match=message):
        tg.TrimGalore().run(str(reads[0]), str(out))
    assert len(calls) == 1
    assert json.loads((out / 'commands.jsonl').read_text())['argv'] == calls[0]


def _fastq(path):
    return gzip.decompress(path.read_bytes()) if path.suffix == '.gz' else path.read_bytes()


def _outputs(out, paired, sid='trimgalore', compressed=True):
    ext = '.fq.gz' if compressed else '.fq'
    work = out / sid
    return [work / f'{sid}.trimmed.R1{ext}',
            work / f'{sid}.trimmed.R2{ext}' if paired else None,
            work / f'{sid}.trimgalore.txt']


def _native(reads, out, paired, compressed, rrbs):
    out.mkdir()
    argv = [tg.find_tool('trim_galore'), '--cores', '2', '--stringency', '1', '--error_rate', '0.1',
            '--basename', 'trimgalore', '--output_dir', str(out), '--quality', '20', '--length', '20']
    if paired:
        argv.append('--paired')
    if rrbs:
        argv += ['--rrbs', '--non_directional']
    argv += ['--trim-n'] + ([] if compressed else ['--dont_gzip'])
    argv += [str(reads[0])] + ([str(reads[1])] if paired else [])
    (out / 'argv.json').write_text(json.dumps(argv, indent=2))
    proc = tg.run_tool(argv, cwd=str(out), capture_output=True, text=True)
    (out / 'stderr.txt').write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr
    ext = '.fq.gz' if compressed else '.fq'
    paths = [out / ('trimgalore' + ('_val_1' if paired else '_trimmed') + ext)]
    if paired:
        paths.append(out / ('trimgalore_val_2' + ext))
    report = ''.join((out / (p.name + '_trimming_report.txt')).read_text()
                     for p in reads[:2 if paired else 1])
    return [_fastq(p) for p in paths], report, argv


@pytest.mark.parametrize('paired,compressed,rrbs', [(False, True, False), (True, True, False),
                                                   (True, False, False), (True, True, True)])
def test_live_api_three_native_repeats(reads, tmp_path, paired, compressed, rrbs):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL')
    native = [_native(reads, tmp_path / f'native{i}', paired, compressed, rrbs) for i in range(3)]
    assert native[0][:2] == native[1][:2] == native[2][:2]
    out = tmp_path / 'api'
    extra = '--trim-n' + ('' if compressed else ' --dont_gzip')
    _execute(base, {'1': {'class_type': 'TrimGalore', 'inputs': {
        'reads_fwd': str(reads[0]), 'reads_rev': str(reads[1]) if paired else '',
        'threads': 2, 'rrbs': rrbs, 'rrbs_library': 'non_directional' if rrbs else 'unspecified',
        'extra_command': extra, 'output_dir': str(out)}}}, tmp_path / 'evidence')
    actual = _outputs(out, paired, compressed=compressed)
    assert [_fastq(p) for p in actual[:2] if p] == native[0][0]
    assert actual[2].read_text() == native[0][1]
    argv = json.loads((out / 'commands.jsonl').read_text())['argv']
    normalized = list(argv)
    normalized[normalized.index('--output_dir') + 1] = native[0][2][native[0][2].index('--output_dir') + 1]
    assert normalized == native[0][2]
    (tmp_path / 'comparison.json').write_text(json.dumps({
        'maximum_repeat_difference': 0, 'tolerance': 0, 'node_difference': 0,
        'excluded_report_lines': [], 'normalized_argv_equal': True,
        'excluded_binary_metadata': 'gzip container headers; compare every decompressed FASTQ byte'}, indent=2))


@pytest.mark.parametrize('mode', ['mixed_list', 'paired_directory', 'separate_directories'])
def test_live_fastp_trimgalore_cutadapt_chain(reads, tmp_path, mode):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL')
    source = tmp_path / 'reads'
    source.mkdir()
    for sid in ('z', 'a'):
        for i in (1, 2):
            shutil.copyfile(reads[i-1], source / f'{sid}_R{i}.fq.gz')
    if mode == 'mixed_list':
        first = f"{source / 'z_R1.fq.gz'},{source / 'a_R1.fq.gz'}"
        second = f"{source / 'z_R2.fq.gz'},"
        ids, paired = ['z', 'a'], [True, False]
    elif mode == 'paired_directory':
        first, second = str(source), ''
        ids, paired = ['a', 'z'], [True, True]
    else:
        reverse = tmp_path / 'reverse'
        reverse.mkdir()
        for p in source.glob('*_R2.fq.gz'):
            p.rename(reverse / p.name)
        first, second = str(source), str(reverse)
        ids, paired = ['a', 'z'], [True, True]
    graph = {
        '1': {'class_type': 'Fastp', 'inputs': {
            'read1': first, 'read2': second, 'threads': 2, 'max_parallel': 2,
            'output_dir': str(tmp_path / 'stage1')}},
        '2': {'class_type': 'TrimGalore', 'inputs': {
            'reads_fwd': ['1', 0], 'reads_rev': ['1', 1], 'threads': 2,
            'max_parallel': 2, 'output_dir': str(tmp_path / 'stage2')}},
        '3': {'class_type': 'Cutadapt', 'inputs': {
            'read1': ['2', 0], 'read2': ['2', 1], 'cores': 2,
            'max_parallel': 2, 'output_dir': str(tmp_path / 'stage3')}}}
    _execute(base, graph, tmp_path / 'evidence')
    for stage in (1, 2, 3):
        out = tmp_path / f'stage{stage}'
        commands = [json.loads(line)['argv'] for line in (out / 'commands.jsonl').read_text().splitlines()]
        assert len(commands) == len(ids)
        for sid, mate in zip(ids, paired):
            if stage == 1:
                files = [out / f'{sid}.filtered.R1.fastq.gz', out / f'{sid}.fastp.json', out / f'{sid}.fastp.html']
                if mate:
                    files.append(out / f'{sid}.filtered.R2.fastq.gz')
            elif stage == 2:
                files = [p for p in _outputs(out, mate, sid) if p]
            else:
                files = [out / f'{sid}.trimmed.R1.fastq.gz', out / f'{sid}.cutadapt.txt']
                if mate:
                    files.append(out / f'{sid}.trimmed.R2.fastq.gz')
            assert all(p.is_file() for p in files)
        if stage == 2:
            for command in commands:
                sid = command[command.index('--basename') + 1]
                mate = paired[ids.index(sid)]
                fwd = command[-2] if mate else command[-1]
                assert fwd == str(tmp_path / f'stage1/{sid}.filtered.R1.fastq.gz')
                assert ('--paired' in command) == mate
                if mate:
                    assert command[-1] == str(tmp_path / f'stage1/{sid}.filtered.R2.fastq.gz')
        if stage == 3:
            for command in commands:
                mate = '-p' in command
                fwd = command[-2] if mate else command[-1]
                sid = Path(fwd).name.split('.')[0]
                assert mate == paired[ids.index(sid)]
                assert fwd == str(tmp_path / f'stage2/{sid}/{sid}.trimmed.R1.fq.gz')
                if mate:
                    assert command[-1] == str(tmp_path / f'stage2/{sid}/{sid}.trimmed.R2.fq.gz')
    # Directly check positional ports too, since execution logs may interleave parallel samples.
    result = tg.TrimGalore().run(
        ','.join(str(tmp_path / f'stage1/{sid}.filtered.R1.fastq.gz') for sid in ids),
        str(tmp_path / 'ordercheck'),
        ','.join(str(tmp_path / f'stage1/{sid}.filtered.R2.fastq.gz') if mate else '' for sid, mate in zip(ids, paired)),
        threads=2, max_parallel=2)
    for port, expected in enumerate((ids, [sid if mate else '' for sid, mate in zip(ids, paired)], ids)):
        assert [Path(p).name.split('.')[0] if p else '' for p in result[port].split(',')] == expected



def test_existing_workflow_scope():
    matching = []
    for path in Path('workflows').glob('*.api.json'):
        graph = json.loads(path.read_text())
        if any(node['class_type'] == 'TrimGalore' for node in graph.values()):
            matching.append(path)
    assert not matching, 'Add unchanged API execution coverage for workflows using TrimGalore'
