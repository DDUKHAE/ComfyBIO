"""Preseq contracts and live API/native comparisons on pinned upstream data."""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import preseq
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


DEFAULTS = dict(extrap=10000000000.0, step=1000000.0, boots=100, cval=.95, seg_len=5000)


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    cls = preseq.Preseq
    assert NODE_CLASS_MAPPINGS['Preseq'] is cls
    assert len(cls.RETURN_TYPES) == 1 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert cls.RETURN_NAMES == ('report',)
    assert set(cls.INPUT_TYPES()['required']) == {'input_bam'}
    for key, default in DEFAULTS.items():
        assert cls.INPUT_TYPES()['optional'][key][1]['default'] == default
    assert 'IS_CHANGED' not in Path(preseq.__file__).read_text()


@pytest.mark.parametrize('value', ['', 'missing.bam', ','])
def test_missing_path(value):
    with pytest.raises(ValueError, match='input_bam'):
        preseq.Preseq().run(value)


def test_layout_and_missing_binary(tmp_path, monkeypatch):
    bam = tmp_path/'test.bam'; bam.touch()
    with pytest.raises(ValueError, match='paired_end.*single.*paired'):
        preseq.Preseq().run(str(bam))
    monkeypatch.setattr(preseq, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='preseq executable not found.*preseq'):
        preseq.Preseq().run(str(bam), paired_end='single')


def test_discovery(tmp_path):
    for name in ('z.filtered.bam', 'a.bam', 'ignore.fastq'):
        (tmp_path/name).touch()
    assert [s[0] for s in preseq._samples(str(tmp_path), 'bam')] == ['a', 'z']
    assert [s[0] for s in preseq._samples(f'{tmp_path}/z.filtered.bam,{tmp_path}/a.bam', 'bam')] == ['z', 'a']
    fixed = tmp_path/'star/Aligned.sortedByCoord.out.bam'
    fixed.parent.mkdir(); fixed.touch()
    assert preseq._samples(str(fixed), 'bam')[0][0] == 'star'
    with pytest.raises(ValueError, match='duplicate'):
        preseq._samples(f'{fixed},{fixed}', 'bam')
    with pytest.raises(ValueError, match='input_bam'):
        preseq._samples(str(tmp_path/'ignore.fastq'), 'bam')


@pytest.mark.parametrize('extra', ['-o x', '-output=x', '-ox', '-help', '-?', '-about', '-B', '-hist', '-pe'])
def test_managed_options(tmp_path, extra):
    bam = tmp_path/'test.bam'; bam.touch()
    with pytest.raises(ValueError, match='extra_command'):
        preseq.Preseq().run(str(bam), paired_end='single', extra_command=extra)


@pytest.mark.parametrize('returncode', [1, 0])
def test_failure_does_not_retry_or_return_stale_output(tmp_path, monkeypatch, returncode):
    bam = tmp_path/'test.bam'; bam.touch()
    out = tmp_path/'out'; out.mkdir()
    target = out/'test.lc_extrap.txt'; target.write_text('stale')
    monkeypatch.setattr(preseq, 'find_tool', lambda _: '/fake/preseq')
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=returncode, stderr='bad input')
    monkeypatch.setattr(preseq, 'run_tool', run)
    with pytest.raises(RuntimeError, match='bad input' if returncode else 'expected output missing'):
        preseq.Preseq().run(str(bam), str(out), paired_end='single')
    assert len(calls) == 1 and not target.exists()
    assert json.loads((out/'commands.jsonl').read_text())['argv'] == calls[0]


def test_options_precede_input(tmp_path, monkeypatch):
    bam = tmp_path/'test.bam'; bam.touch()
    monkeypatch.setattr(preseq, 'find_tool', lambda _: '/fake/preseq')
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        Path(argv[argv.index('-o')+1]).write_text('TOTAL_READS\tEXPECTED_DISTINCT\n1\t1\n')
        return SimpleNamespace(returncode=0, stderr='')
    monkeypatch.setattr(preseq, 'run_tool', run)
    preseq.Preseq().run(str(bam), str(tmp_path/'out'), paired_end='paired', seg_len=100000000, extra_command='-seed 1 -terms 50')
    argv = calls[0]
    assert argv[-1] == str(bam) and '-P' in argv
    assert argv[argv.index('-seg_len')+1] == '100000000'
    assert argv[-5:-1] == ['-seed', '1', '-terms', '50']


@pytest.fixture
def base():
    url = os.environ.get('COMFYBIO_TEST_API_URL')
    if not url:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI verification')
    return url


@pytest.fixture
def official(tmp_path):
    cache = Path(os.environ.get('COMFYBIO_TEST_DATA_CACHE', str(tmp_path/'official')))
    return {fmt: fetch_official_data(name, cache) for fmt, name in [
        ('bam', 'preseq_example.bam'), ('histogram', 'preseq_hist.txt'), ('values', 'preseq_vals.txt')]}


def _compare(source, target, fmt, layout, settings, extra, evidence):
    native = []
    commands = []
    for i in range(3):
        output = evidence/f'native_{i}.txt'
        argv = [preseq.find_tool('preseq'), 'lc_extrap', '-o', str(output),
                '-extrap', str(settings['extrap']), '-step', str(settings['step']),
                '-boots', str(settings['boots']), '-cval', str(settings['cval']),
                '-seg_len', str(settings['seg_len']), {'bam': '-B', 'histogram': '-H', 'values': '-V'}[fmt]]
        if layout == 'paired':
            argv += ['-P']
        argv += [*extra.split(), str(source)]
        proc = preseq.run_tool(argv, capture_output=True, text=True)
        (evidence/f'native_{i}.stderr.log').write_text(proc.stderr)
        assert proc.returncode == 0, proc.stderr
        commands.append(argv)
        native.append(output.read_text())
    texts = [*native, target.read_text()]
    header = texts[0].splitlines()[0]
    assert all(text.splitlines()[0] == header for text in texts)
    rows = [[[float(v) for v in line.split()] for line in text.splitlines()[1:]] for text in texts]
    assert len(rows[0]) > 1 and all(len(r) == len(rows[0]) for r in rows)
    assert all(len(row) == len(header.split()) for matrix in rows for row in matrix)
    tolerance = [[max(matrix[i][j] for matrix in rows[:3])-min(matrix[i][j] for matrix in rows[:3])
                  for j in range(len(row))] for i, row in enumerate(rows[0])]
    differences = [[abs(rows[3][i][j]-value) for j, value in enumerate(row)] for i, row in enumerate(rows[0])]
    assert all(d <= t for ds, ts in zip(differences, tolerance) for d, t in zip(ds, ts))
    assert native[0] == native[1] == native[2] == target.read_text()
    (evidence/'comparison.json').write_text(json.dumps({
        'native_argv': commands, 'tolerance_per_item': tolerance,
        'difference_per_item': differences, 'excluded_lines': [], 'passed': True}, indent=2))
    argv = commands[0].copy()
    argv[argv.index('-o')+1] = str(target)
    return argv


@pytest.mark.parametrize('fmt,layout,settings,extra', [
    ('bam', 'single', DEFAULTS, ''),
    ('histogram', 'choose', DEFAULTS, ''),
    ('values', 'choose', dict(extrap=10000000.0, step=200000.0, boots=30, cval=.9, seg_len=9000), '-seed 1 -terms 50'),
    ('bam', 'paired', DEFAULTS, '-quick')])
def test_live_single(base, official, tmp_path, fmt, layout, settings, extra):
    source = official[fmt]; out = tmp_path/'out'
    _execute(base, {'1': {'class_type': 'Preseq', 'inputs': {
        'input_bam': str(source), 'input_format': fmt, 'paired_end': layout,
        **settings, 'extra_command': extra, 'output_dir': str(out)}}}, tmp_path/'api')
    target = out/f'{source.name.split(".")[0]}.lc_extrap.txt'
    assert target.is_file()
    argv = _compare(source, target, fmt, layout, settings, extra, tmp_path)
    assert json.loads((out/'commands.jsonl').read_text())['argv'] == argv


def test_live_connection(base, official, tmp_path):
    inputs = []
    for sid in ('z', 'a'):
        target = tmp_path/f'{sid}.bam'; shutil.copyfile(official['bam'], target); inputs.append(str(target))
    upstream = tmp_path/'sort'; out = tmp_path/'preseq'
    graph = {
        '1': {'class_type': 'SamtoolsSort', 'inputs': {'input_bam': ','.join(inputs), 'output_dir': str(upstream), 'threads': 1}},
        '2': {'class_type': 'Preseq', 'inputs': {'input_bam': ['1', 0], 'paired_end': 'single', 'output_dir': str(out), 'max_parallel': 2}},
        '3': {'class_type': 'PreviewAny', 'inputs': {'source': ['2', 0]}}}
    history = _execute(base, graph, tmp_path/'api')
    expected = ','.join(str(out/f'{sid}.lc_extrap.txt') for sid in ('z', 'a'))
    assert history['outputs']['3']['text'] == [expected]
    recorded = [json.loads(line)['argv'] for line in (out/'commands.jsonl').read_text().splitlines()]
    assert {argv[-1] for argv in recorded} == {str(upstream/f'{sid}.sorted.bam') for sid in ('z', 'a')}
    for sid in ('z', 'a'):
        evidence = tmp_path/sid; evidence.mkdir()
        source = upstream/f'{sid}.sorted.bam'; assert source.is_file()
        assert _compare(source, out/f'{sid}.lc_extrap.txt', 'bam', 'single', DEFAULTS, '', evidence) in recorded
