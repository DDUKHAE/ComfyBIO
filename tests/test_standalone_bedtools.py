"""BEDTools genomecov contracts and live API/native comparisons on pinned official data.

Set COMFYBIO_TEST_API_URL to enable live tests. No comparison lines are excluded.
"""
import json
import os
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import bedtools as bt
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture
def base():
    url = os.environ.get('COMFYBIO_TEST_API_URL')
    if not url:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI validation')
    return url


@pytest.fixture
def inputs(tmp_path):
    result = {}
    for name in ('three_blocks.sam', 'two_blocks.sam', 'pair-chip.sam', 'genome.txt', 'y.bed'):
        result[name] = fetch_official_data('bedtools_' + name, tmp_path / 'official')
    for name in ('three_blocks', 'two_blocks', 'pair-chip'):
        bam = tmp_path / (name + '.bam')
        argv = [bt.find_tool('samtools'), 'view', '-b', '-o', str(bam), str(result[name + '.sam'])]
        proc = bt.run_tool(argv, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        result[name] = bam
    return result


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    cls = bt.BedtoolsGenomeCoverage
    assert NODE_CLASS_MAPPINGS['BedtoolsGenomeCoverage'] is cls
    assert cls.RETURN_NAMES == ('fwd_bedgraph', 'rev_bedgraph')
    assert len(cls.RETURN_TYPES) == 2 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    optional = cls.INPUT_TYPES()['optional']
    assert optional['strand'][1]['default'] == ''
    for name in ('split_strands', 'split_blocks', 'paired_fragments', 'include_zero'):
        assert optional[name][1]['default'] is False
    assert optional['negate_strand'][1]['default'] == 'none'
    assert optional['scale'][1]['default'] == 1.0


@pytest.mark.parametrize('value', ['', ',', 'missing.bam'])
def test_missing_path(value):
    with pytest.raises(ValueError, match='bam_file'):
        bt.BedtoolsGenomeCoverage().run(value)


def test_missing_binary(tmp_path, monkeypatch):
    bam = tmp_path / 'test.bam'
    bam.touch()
    monkeypatch.setattr(bt, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='bedtools executable not found.*bioconda package bedtools'):
        bt.BedtoolsGenomeCoverage().run(str(bam))


def test_discovery_and_scale_paths(tmp_path):
    for sid in ('z', 'a'):
        folder = tmp_path / sid
        folder.mkdir()
        (folder / 'Aligned.sortedByCoord.out.bam').touch()
    samples = bt._samples(f'{tmp_path}/z,{tmp_path}/a')
    assert [s[0] for s in samples] == ['z', 'a']
    assert [s[0] for s in bt._samples(str(tmp_path))] == ['a', 'z']
    with pytest.raises(ValueError, match='duplicate'):
        bt._samples(f'{tmp_path}/a,{tmp_path}/a')
    factors = tmp_path / 'factors.tsv'
    factors.write_text('a\t0.25\nz\t4.0\n')
    assert bt._scales(str(factors), samples, 1.0) == [4.0, 0.25]
    factors.write_text('4.0\n0.25\n')
    assert bt._scales(str(factors), samples, 1.0) == [4.0, 0.25]
    for contents, error in [('a\t1\n', 'no value for samples'), ('nan\n1\n', 'finite'),
                            ('a\t1\na\t2\n', 'duplicate'), ('1\n', 'expected 2')]:
        factors.write_text(contents)
        with pytest.raises(ValueError, match=error):
            bt._scales(str(factors), samples, 1.0)
    with pytest.raises(ValueError, match='scale_factors'):
        bt._scales('1.0', samples, 1.0)


@pytest.mark.parametrize('extra', ['-i other.bed', '-ibam other.bam', '-g genome.txt', '-d', '-dz',
                                   '-strand +', '-scale 5', '-trackline', '--help'])
def test_managed_options(extra):
    with pytest.raises(ValueError, match='extra_command'):
        bt._extra(extra)
    assert bt._extra('-du -ignoreD -5') == ['-du', '-ignoreD', '-5']


def test_explicit_strand_and_failure(tmp_path, monkeypatch):
    source = tmp_path / 's.bam'
    source.touch()
    monkeypatch.setattr(bt, 'find_tool', lambda _: '/unused/bedtools')
    with pytest.raises(ValueError, match='strand'):
        bt.BedtoolsGenomeCoverage().run(str(source))
    calls = []
    def fake(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=1, stderr='invalid BAM')
    monkeypatch.setattr(bt, 'run_tool', fake)
    with pytest.raises(RuntimeError, match='exit 1.*invalid BAM'):
        bt.BedtoolsGenomeCoverage().run(str(source), str(tmp_path/'out'), strand='unstranded')
    assert len(calls) == 1
    assert not (tmp_path/'out/s.unstranded.bedgraph').exists()
    assert json.loads((tmp_path/'out/commands.jsonl').read_text())['argv'] == calls[0]


def test_single_strand_ports_and_empty_coverage(tmp_path, monkeypatch):
    paths = []
    for sid in ('z', 'a'):
        source = tmp_path/f'{sid}.bam'
        source.touch()
        paths.append(str(source))
    monkeypatch.setattr(bt, 'find_tool', lambda _: '/unused/bedtools')
    monkeypatch.setattr(bt, 'run_tool', lambda *args, **kwargs: SimpleNamespace(returncode=0, stderr=''))
    fwd, rev = bt.BedtoolsGenomeCoverage().run(','.join(paths), str(tmp_path/'out'), strand='-', max_parallel=2)
    assert fwd == ','
    assert [Path(p).name for p in rev.split(',')] == ['z.rev.bedgraph', 'a.rev.bedgraph']
    assert all(Path(p).is_file() and Path(p).stat().st_size == 0 for p in rev.split(','))


def _native(argv, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('w') as output:
        proc = bt.run_tool(argv, stdout=output, stderr=-1, text=True)
    assert proc.returncode == 0, proc.stderr
    target.with_suffix('.argv.json').write_text(json.dumps(argv, indent=2))
    return target


def _compare(references, actual, evidence):
    rows = [p.read_text().splitlines() for p in references]
    observed = actual.read_text().splitlines()
    assert all(len(r) == len(rows[0]) for r in rows + [observed])
    tolerances, differences = [], []
    for i, line in enumerate(observed):
        actual_fields = line.split('\t')
        expected_fields = [r[i].split('\t') for r in rows]
        assert len(actual_fields) == 4 and all(len(r) == 4 for r in expected_fields)
        assert all(r[:3] == actual_fields[:3] for r in expected_fields)
        values = [float(r[3]) for r in expected_fields]
        tolerance = max(values) - min(values)
        difference = abs(float(actual_fields[3]) - values[0])
        assert difference <= tolerance
        tolerances.append(tolerance)
        differences.append(difference)
    evidence.write_text(json.dumps({'rows': len(observed), 'tolerance': tolerances,
                                    'difference': differences, 'excluded_lines': []}, indent=2))


@pytest.mark.parametrize('mode', ['blocks', 'zeros', 'paired', 'strands', 'bed'])
def test_live_three_native_repeats(base, inputs, tmp_path, mode):
    source = inputs['y.bed' if mode == 'bed' else 'pair-chip' if mode in ('paired', 'strands') else 'three_blocks']
    sid = source.name.split('.')[0]
    output = tmp_path/'node'
    options = {'bam_file': str(source), 'output_dir': str(output), 'strand': 'unstranded'}
    argv = [bt.find_tool('bedtools'), 'genomecov']
    if mode == 'bed':
        options['genome_file'] = str(inputs['genome.txt'])
        argv += ['-i', str(source), '-g', str(inputs['genome.txt'])]
    else:
        argv += ['-ibam', str(source)]
    argv += ['-bga' if mode == 'zeros' else '-bg']
    if mode in ('blocks', 'zeros'):
        options.update(split_blocks=True, include_zero=mode == 'zeros')
    elif mode == 'paired':
        options['paired_fragments'] = True
    elif mode == 'strands':
        options.update(split_strands=True, strand='', negate_strand='+', extra_command='-du')
    refs = {}
    for selected in ('+', '-') if mode == 'strands' else ('unstranded',):
        args = list(argv)
        if selected != 'unstranded':
            args += ['-strand', selected]
        args += ['-scale', '-1.0' if selected == '+' else '1.0']
        if mode in ('blocks', 'zeros'):
            args += ['-split']
        if mode == 'paired':
            args += ['-pc']
        if mode == 'strands':
            args += ['-du']
        refs[selected] = [_native(args, tmp_path/f'native_{i}/{selected}.bedgraph') for i in range(3)]
    _execute(base, {'1': {'class_type': 'BedtoolsGenomeCoverage', 'inputs': options}}, tmp_path/'api')
    commands = [json.loads(line)['argv'] for line in (output/'commands.jsonl').read_text().splitlines()]
    assert len(commands) == len(refs)
    for command, (selected, references) in zip(commands, refs.items()):
        assert command == json.loads(references[0].with_suffix('.argv.json').read_text())
        label = {'+': 'fwd', '-': 'rev', 'unstranded': 'unstranded'}[selected]
        actual = output/f'{sid}.{label}.bedgraph'
        assert actual.is_file()
        _compare(references, actual, tmp_path/f'{label}.comparison.json')
    # Published upstream expectations from test/genomecov/test-genomecov.sh, t2/t3/t12/t14.
    expected = {'blocks': 'chr1\t0\t10\t1\nchr1\t20\t30\t1\nchr1\t40\t50\t1\n',
                'zeros': 'chr1\t0\t10\t1\nchr1\t10\t20\t0\nchr1\t20\t30\t1\nchr1\t30\t40\t0\nchr1\t40\t50\t1\nchr1\t50\t1000\t0\n',
                'paired': 'chr1\t0\t203\t1\n',
                'bed': '1\t15\t17\t1\n1\t17\t20\t2\n1\t20\t22\t1\n'}
    if mode in expected:
        assert (output/f'{sid}.unstranded.bedgraph').read_text() == expected[mode]


def test_live_batch_connection(base, inputs, tmp_path):
    sources = []
    for sid, name in [('z', 'three_blocks'), ('a', 'two_blocks')]:
        path = tmp_path/f'{sid}.bam'
        shutil.copyfile(inputs[name], path)
        sources.append(str(path))
    scales = tmp_path/'scales.tsv'
    scales.write_text('a\t0.25\nz\t4.0\n')
    graph = {'1': {'class_type': 'SamtoolsSort', 'inputs': {
        'input_bam': ','.join(sources), 'output_dir': str(tmp_path/'sort'), 'max_parallel': 2}},
        '2': {'class_type': 'BedtoolsGenomeCoverage', 'inputs': {
            'bam_file': ['1', 0], 'output_dir': str(tmp_path/'coverage'), 'split_strands': True,
            'negate_strand': '+', 'scale_factors': str(scales), 'max_parallel': 2}},
        '3': {'class_type': 'PreviewAny', 'inputs': {'source': ['2', 0]}},
        '4': {'class_type': 'PreviewAny', 'inputs': {'source': ['2', 1]}}}
    history = _execute(base, graph, tmp_path/'api')
    for suffix, folder in [('sorted.bam', 'sort'), ('fwd.bedgraph', 'coverage'), ('rev.bedgraph', 'coverage')]:
        assert all((tmp_path/folder/f'{sid}.{suffix}').is_file() for sid in ('z', 'a'))
    previews = []
    for node, suffix in [('3', 'fwd'), ('4', 'rev')]:
        expected = ','.join(str(tmp_path/'coverage'/f'{sid}.{suffix}.bedgraph') for sid in ('z', 'a'))
        assert history['outputs'][node]['text'] == [expected]
        previews.append(expected)
    commands = [json.loads(line)['argv'] for line in (tmp_path/'coverage/commands.jsonl').read_text().splitlines()]
    assert len(commands) == 4
    for command in commands:
        sid = Path(command[command.index('-ibam')+1]).name.split('.')[0]
        selected = command[command.index('-strand')+1]
        assert float(command[command.index('-scale')+1]) == {'z': 4.0, 'a': 0.25}[sid] * (-1 if selected == '+' else 1)
        refs = [_native(command, tmp_path/f'connection_native_{i}/{sid}.{selected}.bedgraph') for i in range(3)]
        label = 'fwd' if selected == '+' else 'rev'
        _compare(refs, tmp_path/'coverage'/f'{sid}.{label}.bedgraph', tmp_path/f'{sid}.{label}.comparison.json')
    (tmp_path/'connection.json').write_text(json.dumps({'sample_order': ['z', 'a'], 'previews': previews,
        'limitation': 'PreviewAny is a core path preview; repository BedGraphToBigWig is missing.'}, indent=2))


def test_live_unmodified_paper_workflow(base, tmp_path):
    wf = Path('workflows/paper_gse110004_methods.api.json')
    if not wf.is_file():
        pytest.skip('Archival paper workflow removed in 62-workflow release')
    graph = json.loads(wf.read_text())
    try:
        _execute(base, graph, tmp_path/'paper_api')
    except urllib.error.HTTPError as error:
        result = json.load(error)
        (tmp_path/'paper_submission.json').write_text(json.dumps(result, indent=2))
        pytest.fail(f'Unmodified paper workflow rejected: {result}')
