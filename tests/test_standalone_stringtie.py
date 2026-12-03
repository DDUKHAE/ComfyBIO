"""StringTie contracts and live ComfyUI comparisons against three native runs.

Set COMFYBIO_TEST_API_URL to run API validation; evidence stays in pytest basetemp.
"""
import json
import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import stringtie as st
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture(scope='module')
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp('stringtie_data')
    names = ['short_reads.bam', 'short_reads.out_expected.gtf', 'long_reads.bam',
             'long_reads.out_expected.gtf', 'mix_guides.gff', 'mix_short.bam',
             'mix_long.bam', 'mix_reads_guided.out_expected.gtf']
    return {name: fetch_official_data('stringtie_' + name, root) for name in names}


@pytest.fixture
def base():
    value = os.environ.get('COMFYBIO_TEST_API_URL')
    if not value:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI validation')
    return value


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert NODE_CLASS_MAPPINGS['StringTie'] is st.StringTie
    assert NODE_CLASS_MAPPINGS['StringTieMerge'] is st.StringTieMerge
    assert st.StringTie.RETURN_NAMES == ('gtf', 'gene_abund')
    assert len(st.StringTie.RETURN_TYPES) == 2 and all(is_bio_or_string_type(t) for t in st.StringTie.RETURN_TYPES)
    assert st.StringTie.INPUT_TYPES()['optional']['strandedness'][1]['default'] == ''
    assert st.StringTie.INPUT_TYPES()['optional']['threads'][1]['default'] == 1
    assert st.StringTieMerge.INPUT_TYPES()['optional']['min_transcript_length'][1]['default'] == 50


@pytest.mark.parametrize('value', ['', ',', 'missing.bam'])
def test_missing_paths(value):
    with pytest.raises(ValueError, match='input_bam'):
        st.StringTie().run(value)


def test_missing_binary(tmp_path, monkeypatch):
    bam = tmp_path / 'test.bam'
    bam.touch()
    monkeypatch.setattr(st, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='stringtie executable not found.*bioconda package stringtie'):
        st.StringTie().run(str(bam), str(tmp_path / 'out'))
    assert not (tmp_path / 'out').exists()


def test_options_and_discovery(tmp_path, monkeypatch):
    monkeypatch.setattr(st, 'find_tool', lambda _: '/unused/stringtie')
    for sid in ('z', 'a'):
        folder = tmp_path / sid
        folder.mkdir()
        (folder / 'Aligned.sortedByCoord.out.bam').touch()
    (tmp_path / 'ignore.fastq').touch()
    with pytest.raises(ValueError, match='strandedness'):
        st.StringTie().run(str(tmp_path))
    with pytest.raises(ValueError, match='duplicate'):
        st.StringTie().run(f'{tmp_path}/a,{tmp_path}/a')
    with pytest.raises(ValueError, match='gtf_file'):
        st.StringTie().run(str(tmp_path), strandedness='unstranded', estimate_only=True)
    with pytest.raises(ValueError, match='long_reads_bam'):
        st.StringTie().run(str(tmp_path), strandedness='unstranded', read_mode='mixed')
    def fake(argv, **kwargs):
        for flag in ('-o', '-A'):
            Path(argv[argv.index(flag)+1]).write_text(Path(argv[1]).parent.name)
        return SimpleNamespace(returncode=0, stderr='')
    monkeypatch.setattr(st, 'run_tool', fake)
    gtfs, abundances = st.StringTie().run(f'{tmp_path}/z,{tmp_path}/a', str(tmp_path/'out'),
                                        strandedness='unstranded', max_parallel=2)
    for port in (gtfs, abundances):
        assert [Path(p).read_text() for p in port.split(',')] == ['z', 'a']
        assert [Path(p).name.split('.')[0] for p in port.split(',')] == ['z', 'a']


@pytest.mark.parametrize('extra', ['-osome.gtf', '-Aother.tsv', '-b elsewhere', '--rf', '--merge', '--help', '--version', '--mix', '-L', '-Gsome.gtf'])
def test_conflicts(extra):
    with pytest.raises(ValueError, match='extra_command'):
        st._extra(extra)


@pytest.mark.parametrize('code,pattern', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_no_retry(tmp_path, monkeypatch, code, pattern):
    source = tmp_path / 'sample.bam'
    source.touch()
    calls = []
    monkeypatch.setattr(st, 'find_tool', lambda _: '/unused/stringtie')
    def fake(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(st, 'run_tool', fake)
    with pytest.raises(RuntimeError, match=pattern):
        st.StringTie().run(str(source), str(tmp_path/'out'), strandedness='unstranded')
    assert len(calls) == 1
    assert json.loads((tmp_path/'out/commands.jsonl').read_text())['argv'] == calls[0]


def _native(argv, root):
    root.mkdir(parents=True, exist_ok=True)
    (root/'argv.json').write_text(json.dumps(argv, indent=2))
    proc = st.run_tool(argv, capture_output=True, text=True)
    (root/'stderr.txt').write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr


def _items(path):
    items = {}
    for i, line in enumerate(path.read_text().splitlines()):
        # Only GTF command-line and version comments are excluded.
        if path.suffix == '.gtf' and line.startswith('#'):
            continue
        for j, field in enumerate(line.split('\t')):
            parts = re.findall(r'(\S+) "([^"]*)";', field) if j == 8 and path.suffix == '.gtf' else []
            values = parts or [('', field)]
            for attr, value in values:
                try:
                    value = float(value)
                except ValueError:
                    pass
                items[f'{i}/{j}/{attr}'] = value
    return items


def _compare(references, actual, evidence):
    datasets = [_items(p) for p in references]
    observed = _items(actual)
    assert all(d.keys() == datasets[0].keys() for d in datasets + [observed])
    tolerance, differences = {}, {}
    for key, value in datasets[0].items():
        values = [d[key] for d in datasets]
        if isinstance(value, float):
            tolerance[key] = max(values) - min(values)
            differences[key] = abs(observed[key] - value)
            assert differences[key] <= tolerance[key], (key, values, observed[key])
        else:
            assert all(v == value for v in values) and observed[key] == value, (key, values, observed[key])
    evidence.write_text(json.dumps({'items': len(observed), 'tolerance': tolerance, 'differences': differences,
                                    'excluded': [line for line in actual.read_text().splitlines() if line.startswith('#')]}, indent=2))


def _same_args(native, wrapped):
    def cleaned(argv):
        result = list(argv)
        for flag in ('-o', '-A'):
            if flag in result:
                result[result.index(flag)+1] = '<output>'
        return result
    assert cleaned(native) == cleaned(wrapped)


@pytest.mark.parametrize('mode', ['short', 'long', 'mixed'])
def test_live_native_three_repeats(base, data, tmp_path, mode):
    source = data['mix_short.bam' if mode == 'mixed' else mode + '_reads.bam']
    sid = source.name.split('.')[0]
    outputs = []
    for i in range(3):
        root = tmp_path/f'native_{i}'
        root.mkdir()
        gtf, abundance = root/'result.gtf', root/'abundance.tsv'
        argv = [st.find_tool('stringtie'), str(source)]
        if mode == 'mixed':
            argv += [str(data['mix_long.bam']), '--mix']
        elif mode == 'long':
            argv += ['-L']
        argv += ['-o', str(gtf), '-A', str(abundance), '-p', '1', '-m', '200', '-c', '1.0', '-f', '0.01']
        if mode == 'mixed':
            argv += ['-G', str(data['mix_guides.gff'])]
        _native(argv, root)
        outputs.append((gtf, abundance))
    out = tmp_path/'api_output'
    inputs = {'input_bam': str(source), 'output_dir': str(out), 'strandedness': 'unstranded',
              'threads': 1, 'read_mode': mode}
    if mode == 'mixed':
        inputs.update(gtf_file=str(data['mix_guides.gff']), long_reads_bam=str(data['mix_long.bam']))
    _execute(base, {'1': {'class_type': 'StringTie', 'inputs': inputs}}, tmp_path/'api')
    actual = [out/sid/f'{sid}.transcripts.gtf', out/sid/f'{sid}.gene_abund.tsv']
    for j, path in enumerate(actual):
        assert path.is_file()
        _compare([paths[j] for paths in outputs], path, tmp_path/f'comparison_{j}.json')
    wrapped = json.loads((out/'commands.jsonl').read_text())['argv']
    _same_args(argv, wrapped)
    expected = data['mix_reads_guided.out_expected.gtf' if mode == 'mixed' else mode+'_reads.out_expected.gtf']
    _compare([expected]*3, actual[0], tmp_path/'official_comparison.json')


def test_live_merge_three_repeats(base, data, tmp_path):
    files = [data['short_reads.out_expected.gtf'], data['long_reads.out_expected.gtf']]
    references = []
    for i in range(3):
        root = tmp_path/f'native_{i}'
        root.mkdir()
        target = root/'result.gtf'
        argv = [st.find_tool('stringtie'), '--merge', '-o', str(target), '-m', '50', '-c', '0.0',
                '-F', '1.0', '-T', '1.0', '-f', '0.01', '-g', '250', *map(str, files)]
        _native(argv, root)
        references.append(target)
    out = tmp_path/'api_output'
    _execute(base, {'1': {'class_type': 'StringTieMerge', 'inputs': {
        'gtf': ','.join(map(str, files)), 'output_dir': str(out)}}}, tmp_path/'api')
    _compare(references, out/'merged.transcripts.gtf', tmp_path/'comparison.json')
    _same_args(argv, json.loads((out/'commands.jsonl').read_text())['argv'])


def test_live_connections(base, data, tmp_path):
    # Two deliberately unsorted sample IDs verify list order across all three nodes.
    sources = []
    for sid in ('z', 'a'):
        path = tmp_path/f'{sid}.bam'
        shutil.copyfile(data['mix_short.bam'], path)
        sources.append(str(path))
    sort, assembly, quant = [tmp_path/name for name in ('sort', 'assembly', 'quant')]
    graph = {
        '1': {'class_type': 'SamtoolsSort', 'inputs': {'input_bam': ','.join(sources), 'output_dir': str(sort), 'threads': 2}},
        '2': {'class_type': 'StringTie', 'inputs': {'input_bam': ['1', 0], 'output_dir': str(assembly),
              'gtf_file': str(data['mix_guides.gff']), 'strandedness': 'unstranded', 'threads': 2, 'max_parallel': 2}},
        '3': {'class_type': 'StringTie', 'inputs': {'input_bam': ['1', 0], 'gtf_file': ['2', 0],
              'output_dir': str(quant), 'strandedness': 'unstranded', 'estimate_only': True, 'ballgown': True, 'threads': 2, 'max_parallel': 2}}}
    graph['4'] = {'class_type': 'StringTieMerge', 'inputs': {'gtf': ['2', 0], 'output_dir': str(tmp_path/'merged')}}
    _execute(base, graph, tmp_path/'connection_api')
    sort_commands = [json.loads(line)['argv'] for line in (sort/'commands.jsonl').read_text().splitlines()]
    assert [Path(a[a.index('-o')+1]).name.split('.')[0] for a in sort_commands] == ['z', 'a']
    for root in (assembly, quant):
        commands = [json.loads(line)['argv'] for line in (root/'commands.jsonl').read_text().splitlines()]
        assert {Path(a[1]).name.split('.')[0] for a in commands} == {'z', 'a'}
        for a in commands:
            sid = Path(a[1]).name.split('.')[0]
            assert Path(a[a.index('-o')+1]).parent.name == sid
            if root == quant:
                assert Path(a[a.index('-G')+1]).parent.name == sid
            for flag in ('-o', '-A'):
                assert Path(a[a.index(flag)+1]).is_file()
    for sid in ('z', 'a'):
        assert (sort/f'{sid}.sorted.bam').is_file()
        assert (quant/sid/'t_data.ctab').is_file()
    # The merge pools samples, while the re-quantification branch preserves both samples.
    assert (tmp_path/'merged/merged.transcripts.gtf').is_file()
