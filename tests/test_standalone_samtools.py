"""SAMtools contracts and live API comparison with three independent CLI runs.

Set COMFYBIO_TEST_API_URL to enable live validation; retain --basetemp as evidence.
BAM/CRAM are decoded to SAM. Only command provenance (@PG) is excluded.
"""
import json
import os
import shutil
import shlex
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import samtools as st
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _api, _execute


@pytest.fixture(scope='module')
def data(tmp_path_factory):
    root = tmp_path_factory.mktemp('samtools_data')
    return {name: fetch_official_data(name, root) for name in (
        'samtools_markdup.sam', 'samtools_markdup_expected.sam', 'samtools_missing_ms.sam')}


@pytest.fixture
def base():
    url = os.environ.get('COMFYBIO_TEST_API_URL')
    if not url:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live API validation')
    return url


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert set(st.NODE_CLASS_MAPPINGS) == {
        'SamtoolsSort', 'SamtoolsMarkdup', 'SamtoolsView',
        'SamtoolsIndex', 'SamtoolsFastq', 'SamtoolsStats', 'SamtoolsConsensus',
    }
    for name, cls in st.NODE_CLASS_MAPPINGS.items():
        assert NODE_CLASS_MAPPINGS[name] is cls
    for name in ('SamtoolsSort', 'SamtoolsMarkdup', 'SamtoolsView'):
        cls = st.NODE_CLASS_MAPPINGS[name]
        assert len(cls.RETURN_TYPES) == 1 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
        assert set(cls.INPUT_TYPES()['required']) == {'input_bam'}
        opts = cls.INPUT_TYPES()['optional']
        assert opts['threads'][1]['default'] == 0  # SAMtools uses additional worker threads.
        assert opts['output_format'][1]['default'] == 'BAM'
        assert 'extra_command' in opts
    assert st.SamtoolsView.RETURN_NAMES == ('filtered_bam',)
    assert st.SamtoolsView.INPUT_TYPES()['optional']['exclude_flags'][1]['default'] == 0
    assert st.SamtoolsMarkdup.INPUT_TYPES()['optional']['prepare_mates'][1]['default'] is False


@pytest.mark.parametrize('value', ['', 'absent.bam', ','])
def test_invalid_input(value):
    with pytest.raises(ValueError, match='input_bam'):
        st.SamtoolsSort().run(value)


def test_discovery_and_missing_binary(data, tmp_path, monkeypatch):
    for name in ('z.aligned.sam', 'a.aligned.sam'):
        shutil.copyfile(data['samtools_markdup.sam'], tmp_path / name)
    (tmp_path / 'ignored.fastq').touch()
    assert [s[0] for s in st._samples(str(tmp_path))] == ['a', 'z']
    ordered = f'{tmp_path}/z.aligned.sam,{tmp_path}/a.aligned.sam'
    assert [s[0] for s in st._samples(ordered)] == ['z', 'a']
    with pytest.raises(ValueError, match='duplicate sample ids'):
        st._samples(f'{tmp_path}/a.aligned.sam,{tmp_path}/a.aligned.sam')
    monkeypatch.setattr(st, 'find_tool', lambda _: None)
    out = tmp_path / 'out'
    with pytest.raises(RuntimeError, match='install bioconda package samtools'):
        st.SamtoolsSort().run(ordered, str(out))
    assert not out.exists()


@pytest.mark.parametrize('extra', ['-oelsewhere.bam', '--output-fmt=SAM', '--help', '-c', '--count', '--no-header'])
def test_output_conflict(data, extra):
    with pytest.raises(ValueError, match='extra_command'):
        st.SamtoolsView().run(str(data['samtools_markdup.sam']), extra_command=extra)


@pytest.mark.parametrize('code,pattern', [(1, 'exit 1.*bad option'), (0, 'expected output missing')])
def test_failure_no_retry(data, tmp_path, monkeypatch, code, pattern):
    calls = []
    def run(argv, **kw):
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr='bad option')
    monkeypatch.setattr(st, 'run_tool', run)
    with pytest.raises(RuntimeError, match=pattern):
        st.SamtoolsSort().run(str(data['samtools_markdup.sam']), str(tmp_path / 'out'))
    assert len(calls) == 1


def _native(argv, root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'native_commands.jsonl').open('a') as log:
        log.write(json.dumps(argv) + '\n')
    proc = st.run_tool(argv, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def _contents(path):
    proc = st.run_tool([st.find_tool('samtools'), 'view', '--no-PG', '-h', str(path)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return [line for line in proc.stdout.splitlines() if not line.startswith('@PG\t')]


# Native commands are assembled independently of node command construction.
@pytest.mark.parametrize('kind,opts,fmt', [
    ('sort', {}, 'BAM'), ('sort', {'sort_by': 'name', 'memory_per_thread': '1M'}, 'SAM'),
    ('view', {}, 'BAM'), ('view', {'extra_command': '-e \'mapq >= 60 && flag.paired\''}, 'BAM'), ('view', {'min_mapq': 60, 'require_flags': 3, 'exclude_flags': 1024}, 'SAM'),
    ('view', {'extra_command': '--output-fmt-option no_ref=1'}, 'CRAM'),
    ('markdup', {}, 'BAM'), ('markdup', {'remove_duplicates': True}, 'SAM'),
    ('markdup', {'mode': 's', 'optical_distance': 100}, 'BAM'),
    ('markdup', {'prepare_mates': True}, 'BAM')])
def test_live_three_cli_repeats(base, data, tmp_path, kind, opts, fmt):
    source = data['samtools_markdup.sam']
    exe = st.find_tool('samtools')
    suffix = {'sort': 'sorted', 'view': 'filtered', 'markdup': 'marked'}[kind]
    filename = f'samtools_markdup.{suffix}.{fmt.lower()}'
    native = []
    commands = []
    for repeat in range(3):
        root = tmp_path / f'cli{repeat}'
        root.mkdir()
        inp = source
        argv_list = []
        if opts.get('prepare_mates'):
            named, fixed, coord = [root / f'samtools_markdup.{s}.bam' for s in ('namesorted', 'fixmate', 'fixmate.sorted')]
            argv_list += [[exe, 'sort', '-n', '-@', '2', '-O', 'BAM', '-o', str(named), str(inp)],
                          [exe, 'fixmate', '-m', '-@', '2', '-O', 'BAM', str(named), str(fixed)],
                          [exe, 'sort', '-@', '2', '-O', 'BAM', '-o', str(coord), str(fixed)]]
            inp = coord
        target = root / filename
        argv = [exe, kind, '-@', '2']
        if kind == 'sort':
            argv += ['-m', opts.get('memory_per_thread', '768M'), '-O', fmt]
            if opts.get('sort_by') == 'name':
                argv += ['-n']
            argv += ['-o', str(target), str(inp)]
        elif kind == 'view':
            argv += ['-O', fmt, '-q', str(opts.get('min_mapq', 0)), '-f', str(opts.get('require_flags', 0)),
                     '-F', str(opts.get('exclude_flags', 0))]
            if fmt == 'SAM':
                argv += ['-h']
            argv += ['-o', str(target), str(inp)]
            argv += shlex.split(opts.get('extra_command', ''))
        else:
            argv += ['-O', fmt, '-m', opts.get('mode', 't'), '-d', str(opts.get('optical_distance', 0))]
            if opts.get('remove_duplicates'):
                argv += ['-r']
            argv += [str(inp), str(target)]
        argv_list.append(argv)
        for command in argv_list:
            _native(command, root)
        commands.append(argv_list)
        native.append(_contents(target))
    assert native[0] == native[1] == native[2]
    cls = {'sort': 'SamtoolsSort', 'markdup': 'SamtoolsMarkdup', 'view': 'SamtoolsView'}[kind]
    out = tmp_path / 'api'
    _execute(base, {'1': {'class_type': cls, 'inputs': {'input_bam': str(source), 'output_dir': str(out),
             'threads': 2, 'output_format': fmt, **opts}}}, tmp_path / 'evidence')
    observed = _contents(out / filename)
    assert observed == native[0]
    if kind == 'markdup' and not opts:
        assert observed == _contents(data['samtools_markdup_expected.sam'])
        assert any(int(line.split('\t')[1]) & 1024 for line in observed if not line.startswith('@'))
    api_cmds = [json.loads(line)['argv'] for line in (out / 'commands.jsonl').read_text().splitlines()]
    assert [[s.replace(str(out), str(tmp_path / 'cli0')) for s in c] for c in api_cmds] == commands[0]
    (tmp_path / 'comparison.json').write_text(json.dumps({
        'tolerance': 0, 'maximum_repeat_difference': 0, 'node_difference': 0,
        'excluded_lines': ['SAM @PG command provenance (invocation paths)'],
        'comparison': 'Every other header and every alignment field, in order, after SAM decoding',
        'normalized_argv_equal': True, 'official_expected_compared': kind == 'markdup' and not opts}, indent=2))


@pytest.mark.parametrize('classes', [
    ('SamtoolsView', 'SamtoolsSort', 'SamtoolsMarkdup'),
    ('SamtoolsSort', 'SamtoolsMarkdup', 'SamtoolsView'),
    ('SamtoolsMarkdup', 'SamtoolsView', 'SamtoolsSort')])
def test_live_connections_batch(base, data, tmp_path, classes):
    sources = tmp_path / 'sources'
    sources.mkdir()
    for sid in ('z', 'a'):
        shutil.copyfile(data['samtools_markdup.sam'], sources / f'{sid}.aligned.sam')
    graph = {}
    suffix = {'SamtoolsSort': 'sorted', 'SamtoolsMarkdup': 'marked', 'SamtoolsView': 'filtered'}
    previous = [sources / 'z.aligned.sam', sources / 'a.aligned.sam']
    for i, cls in enumerate(classes, 1):
        graph[str(i)] = {'class_type': cls, 'inputs': {
            'input_bam': ','.join(map(str, previous)) if i == 1 else [str(i - 1), 0],
            'output_dir': str(tmp_path / str(i)), 'threads': 2}}
    _execute(base, graph, tmp_path / 'evidence')
    for i, cls in enumerate(classes, 1):
        out = tmp_path / str(i)
        paths = [out / f'{sid}.{suffix[cls]}.bam' for sid in ('z', 'a')]
        assert all(p.is_file() and p.stat().st_size for p in paths)
        argv = [json.loads(line)['argv'] for line in (out / 'commands.jsonl').read_text().splitlines()]
        assert [next(s for s in c if s in set(map(str, previous))) for c in argv] == list(map(str, previous))
        previous = paths
    (tmp_path / 'connection.json').write_text(json.dumps({'classes': classes, 'sample_ids': ['z', 'a'],
        'all_outputs_exist': True, 'order_preserved': True}, indent=2))


def test_parallel_return_order(data, tmp_path):
    for sid in ('z', 'a'):
        shutil.copyfile(data['samtools_markdup.sam'], tmp_path / f'{sid}.sam')
    for cls in (st.SamtoolsSort, st.SamtoolsMarkdup, st.SamtoolsView):
        result = cls().run(f'{tmp_path}/z.sam,{tmp_path}/a.sam', str(tmp_path / cls.__name__), max_parallel=2)
        assert [Path(p).name.split('.')[0] for p in result[0].split(',')] == ['z', 'a']
        assert all(Path(p).is_file() for p in result[0].split(','))


def test_missing_mate_tags_is_actionable(data, tmp_path):
    with pytest.raises(RuntimeError, match='prepare_mates=True'):
        st.SamtoolsMarkdup().run(str(data['samtools_missing_ms.sam']), str(tmp_path / 'error'))
    commands = (tmp_path / 'error/commands.jsonl').read_text().splitlines()
    assert len(commands) == 1
    (result,) = st.SamtoolsMarkdup().run(str(data['samtools_missing_ms.sam']), str(tmp_path / 'prepared'), prepare_mates=True)
    assert Path(result).is_file()


def test_existing_workflow(base, tmp_path):
    wf = Path('workflows/paper_gse110004_methods.api.json')
    if not wf.is_file():
        pytest.skip('Archival paper workflow removed in 62-workflow release')
    graph = json.loads(wf.read_text())
    try:
        response = _api(base, '/prompt', {'prompt': graph})
    except urllib.error.HTTPError as error:
        response = json.load(error)
    (tmp_path / 'unchanged_workflow_response.json').write_text(json.dumps(response, indent=2))
    if response.get('error', {}).get('type') == 'missing_node_type':
        assert response['error']['extra_info']['class_type'] == 'RSEMPrepareReference', response
        pytest.xfail('Existing workflow requires unimplemented RSEMPrepareReference and other unrelated nodes')
    assert response.get('node_errors') == {}, response
    _execute(base, graph, tmp_path / 'evidence')


def test_live_bwa_to_sort_to_view(base, tmp_path):
    reference, reads = [fetch_official_data(name, tmp_path / 'official') for name in ('bowtie2_reference.fa', 'bowtie2_R1.fq')]
    _execute(base, {'1': {'class_type': 'BwaMem2Index', 'inputs': {
        'reference_fasta': str(reference), 'output_dir': str(tmp_path / 'index')}}}, tmp_path / 'index_evidence')
    inputs = []
    for sid in ('z', 'a'):
        path = tmp_path / f'{sid}.fq'
        shutil.copyfile(reads, path)
        inputs.append(str(path))
    graph = {
        '1': {'class_type': 'BwaMem2Align', 'inputs': {'indexed_reference': str(tmp_path / 'index'),
            'read1': ','.join(inputs), 'threads': 2, 'output_dir': str(tmp_path / 'align')}},
        '2': {'class_type': 'SamtoolsSort', 'inputs': {'input_bam': ['1', 0], 'threads': 2,
            'output_dir': str(tmp_path / 'sort')}},
        '3': {'class_type': 'SamtoolsView', 'inputs': {'input_bam': ['2', 0], 'threads': 2,
            'output_dir': str(tmp_path / 'view')}}}
    _execute(base, graph, tmp_path / 'evidence')
    for folder, suffix in [('align', 'aligned.sam'), ('sort', 'sorted.bam'), ('view', 'filtered.bam')]:
        for sid in ('z', 'a'):
            assert (tmp_path / folder / f'{sid}.{suffix}').stat().st_size > 0
    for sid in ('z', 'a'):
        assert _contents(tmp_path / 'sort' / f'{sid}.sorted.bam') == _contents(tmp_path / 'view' / f'{sid}.filtered.bam')
    for folder in ('align', 'sort', 'view'):
        commands = [json.loads(line)['argv'] for line in (tmp_path / folder / 'commands.jsonl').read_text().splitlines()]
        expected = inputs if folder == 'align' else [str(tmp_path / ('align' if folder == 'sort' else 'sort') /
            f'{sid}.{"aligned.sam" if folder == "sort" else "sorted.bam"}') for sid in ('z', 'a')]
        assert [next(arg for arg in cmd if arg in expected) for cmd in commands] == expected
