"""HISAT2 contracts and real ComfyUI/CLI concordance on pinned official examples.

Set COMFYBIO_TEST_API_URL for live tests; retain --basetemp for evidence.
"""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import hisat2
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture(scope='module')
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp('hisat2_data')
    reference = fetch_official_data('hisat2_reference.fa', root)
    reads = []
    # Official examples are FASTA. Preserve every sequence, identifier and record
    # order; add constant Phred+33 quality 40 to exercise existing FASTQ nodes.
    for mate in (1, 2):
        source = fetch_official_data(f'hisat2_reads_{mate}.fa', root)
        records = []
        for line in source.read_text().splitlines():
            if line.startswith('>'):
                records.append([line[1:], ''])
            else:
                records[-1][1] += line.strip()
        target = root / f'hisat2_R{mate}.fastq'
        target.write_text(''.join(f'@{name}\n{seq}\n+\n' + 'I' * len(seq) + '\n' for name, seq in records))
        reads.append(target)
    return reference, *reads


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    assert NODE_CLASS_MAPPINGS['HISAT2Align'] is hisat2.HISAT2Align
    assert NODE_CLASS_MAPPINGS['HISAT2Build'] is hisat2.HISAT2Build
    assert hisat2.HISAT2Align.RETURN_NAMES == ('sam', 'summary', 'unmapped_reads_fwd', 'unmapped_reads_rev')
    assert len(hisat2.HISAT2Align.RETURN_TYPES) == 4 and all(is_bio_or_string_type(t) for t in hisat2.HISAT2Align.RETURN_TYPES)
    options = hisat2.HISAT2Align.INPUT_TYPES()['optional']
    for key, value in [('threads', 1), ('min_intronlen', 20), ('max_intronlen', 500000), ('dta', False)]:
        assert options[key][1]['default'] == value


def test_missing_binary(dataset, tmp_path, monkeypatch):
    monkeypatch.setattr(hisat2, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='hisat2-build executable not found.*package hisat2'):
        hisat2.HISAT2Build().run(str(dataset[0]), str(tmp_path / 'out'))


def test_errors_and_no_retry(dataset, tmp_path, monkeypatch):
    for port, value in [('reads_fwd', ''), ('reads_fwd', 'absent.fq'), ('reads_rev', 'absent.fq')]:
        with pytest.raises(ValueError, match=port):
            hisat2.HISAT2Align().run('absent', **{'reads_fwd': str(dataset[1]), port: value})
    with pytest.raises(ValueError, match='rna_strandness: choose'):
        hisat2.HISAT2Align().run('absent', str(dataset[1]))
    with pytest.raises(ValueError, match='rna_strandness.*invalid'):
        hisat2.HISAT2Align().run('absent', str(dataset[1]), rna_strandness='FR')
    with pytest.raises(ValueError, match='hisat2_index.*absent'):
        hisat2.HISAT2Align().run('absent', str(dataset[1]), rna_strandness='unstranded')
    monkeypatch.setattr(hisat2, 'find_tool', lambda _: '/unused/hisat2-build')
    for code, message in [(1, 'exit 1.*bad option'), (0, 'expected output missing')]:
        calls = []
        def run(argv, **kwargs):
            calls.append(argv)
            return SimpleNamespace(returncode=code, stdout='', stderr='bad option')
        monkeypatch.setattr(hisat2, 'run_tool', run)
        with pytest.raises(RuntimeError, match=message):
            hisat2.HISAT2Build().run(str(dataset[0]), str(tmp_path / f'fail{code}'))
        assert len(calls) == 1


@pytest.mark.parametrize('extra,build', [('-Sother.sam', False), ('--no-head', False),
    ('--un-gz elsewhere', False), ('--rna-strandness RF', False), ('--threads=3', False),
    ('-1elsewhere', False), ('-f', False), ('--justref', True), ('-c', True), ('--help', True)])
def test_extra_conflicts(extra, build):
    with pytest.raises(ValueError, match='extra_command'):
        hisat2._extra(extra, build)
    assert hisat2._extra('--all --score-min L,0,-0.4') == ['--all', '--score-min', 'L,0,-0.4']


def _native(argv, out):
    out.mkdir(parents=True, exist_ok=True)
    (out / 'native_argv.json').write_text(json.dumps(argv, indent=2))
    proc = hisat2.run_tool(argv, cwd=str(out), capture_output=True, text=True)
    (out / 'stdout.txt').write_text(proc.stdout)
    (out / 'stderr.txt').write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr


def _index_contents(index):
    return {p.name: p.read_bytes() for p in index.iterdir() if p.suffix in ('.ht2', '.ht2l')}


@pytest.fixture(scope='module')
def index(dataset, tmp_path_factory):
    base = os.environ.get('COMFYBIO_TEST_API_URL')
    if not base:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live API validation')
    root = tmp_path_factory.mktemp('hisat2_index')
    native = []
    for i in range(3):
        out = root / f'native{i}'
        idx = out / 'hisat2_index'
        idx.mkdir(parents=True)
        _native([hisat2.find_tool('hisat2-build'), '-p', '2', str(dataset[0]), str(idx / 'genome')], out)
        native.append(_index_contents(idx))
    assert len(native[0]) == 8
    assert native[0] == native[1] == native[2]
    out = root / 'api'
    _execute(base, {'1': {'class_type': 'HISAT2Build', 'inputs': {
        'genome_fasta': str(dataset[0]), 'threads': 2, 'output_dir': str(out)}}}, root / 'evidence')
    assert _index_contents(out / 'hisat2_index') == native[0]
    recorded = json.loads((out / 'commands.jsonl').read_text())['argv']
    assert [v.replace(str(out), str(root / 'native0')) for v in recorded] == json.loads((root / 'native0/native_argv.json').read_text())
    (root / 'comparison.json').write_text(json.dumps({'tolerance': 0, 'maximum_repeat_difference': 0,
        'node_difference': 0, 'excluded_index_bytes': [], 'normalized_argv_equal': True}, indent=2))
    return out / 'hisat2_index'


def _contents(out, sid, paired, unmapped):
    sam = (out / f'{sid}.aligned.sam').read_text().splitlines()
    # Only the @PG invocation metadata embeds the output path.
    result = {'sam': '\n'.join(line for line in sam if not line.startswith('@PG\t')),
              'summary': (out / f'{sid}.hisat2.summary.txt').read_text()}
    assert any(not line.startswith('@') and '\t' in line for line in sam)
    if unmapped:
        for mate in range(1, 3 if paired else 2):
            result[f'unmapped{mate}'] = (out / f'{sid}.unmapped.R{mate}.fastq').read_bytes()
    return result


@pytest.mark.parametrize('paired,strand,unmapped,dta', [(False, 'unstranded', False, False),
    (True, 'unstranded', True, False), (False, 'R', True, True), (True, 'RF', True, True)])
def test_live_alignment_three_repeats(dataset, index, tmp_path, paired, strand, unmapped, dta):
    extra = ['--reorder', '--no-temp-splicesite', '--seed', '7', '--score-min', 'L,0,-0.3']
    native = []
    for i in range(3):
        out = tmp_path / f'native{i}'
        argv = [hisat2.find_tool('hisat2'), '-x', str(index)]
        # The CLI needs the index prefix; the node receives a directory port.
        argv[-1] = str(index / 'genome')
        argv += ['-1', str(dataset[1]), '-2', str(dataset[2])] if paired else ['-U', str(dataset[1])]
        argv += ['-S', str(out / 'hisat2.aligned.sam'), '--summary-file', str(out / 'hisat2.hisat2.summary.txt'),
                 '-p', '2', '--min-intronlen', '20', '--max-intronlen', '500000']
        if strand != 'unstranded':
            argv += ['--rna-strandness', strand]
        if dta:
            argv.append('--dta')
        if unmapped:
            argv += ['--un-conc', str(out / 'hisat2.unmapped.R%.fastq')] if paired else ['--un', str(out / 'hisat2.unmapped.R1.fastq')]
        _native(argv + extra, out)
        native.append(_contents(out, 'hisat2', paired, unmapped))
    assert native[0] == native[1] == native[2]
    out = tmp_path / 'api'
    _execute(os.environ['COMFYBIO_TEST_API_URL'], {'1': {'class_type': 'HISAT2Align', 'inputs': {
        'hisat2_index': str(index.parent), 'reads_fwd': str(dataset[1]), 'reads_rev': str(dataset[2]) if paired else '',
        'rna_strandness': strand, 'threads': 2, 'dta': dta, 'out_unmapped_fastq': unmapped,
        'extra_command': ' '.join(extra), 'output_dir': str(out)}}}, tmp_path / 'evidence')
    assert _contents(out, 'hisat2', paired, unmapped) == native[0]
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
        '2': {'class_type': 'HISAT2Align', 'inputs': {'hisat2_index': str(index), 'reads_fwd': ['1', 0],
            'reads_rev': ['1', 1], 'rna_strandness': 'unstranded', 'threads': 2,
            'out_unmapped_fastq': True, 'extra_command': '--nofw', 'max_parallel': 2, 'output_dir': str(tmp_path / 'align')}},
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
    result = hisat2.HISAT2Align().run(str(index / 'genome.1.ht2'),
        ','.join(str(sources / f'{sid}_R1.fastq') for sid in ids),
        reads_rev=','.join(str(dataset[2]) if paired else '' for paired in mates),
        rna_strandness='unstranded', out_unmapped_fastq=True, threads=2, max_parallel=2,
        output_dir=str(tmp_path / 'returns'))
    for i, port in enumerate(result):
        assert [Path(p).name.split('.')[0] if p else '' for p in port.split(',')] == [
            sid if i != 3 or paired else '' for sid, paired in zip(ids, mates)]


def test_workflows_do_not_reference_hisat2():
    # No existing workflow requires unchanged end-to-end execution for HISAT2.
    for p in Path('workflows').glob('*.json'):
        assert 'hisat2' not in p.read_text().lower()
