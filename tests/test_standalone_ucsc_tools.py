"""UCSC contracts and live API/three-repeat native comparisons on pinned upstream data."""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import ucsc_tools as ucsc
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


@pytest.fixture
def base():
    url = os.environ.get('COMFYBIO_TEST_API_URL')
    if not url:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI validation')
    return url


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    cls = ucsc.BedGraphToBigWig
    assert NODE_CLASS_MAPPINGS['BedGraphToBigWig'] is cls
    assert cls.RETURN_NAMES == ('bigwig_file',)
    assert len(cls.RETURN_TYPES) == 1 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert set(cls.INPUT_TYPES()['required']) == {'bedgraph_file', 'chrom_sizes'}


@pytest.mark.parametrize('port,value', [('bedgraph_file', ''), ('bedgraph_file', 'missing.bg'),
                                        ('chrom_sizes', ''), ('chrom_sizes', 'missing.sizes')])
def test_missing_path(tmp_path, port, value):
    source = tmp_path/'test.bedgraph'; source.touch()
    sizes = tmp_path/'test.sizes'; sizes.touch()
    args = dict(bedgraph_file=str(source), chrom_sizes=str(sizes))
    args[port] = value
    with pytest.raises(ValueError, match=port):
        ucsc.BedGraphToBigWig().run(**args)


def test_missing_binary(tmp_path, monkeypatch):
    source = tmp_path/'test.bedgraph'; source.touch()
    monkeypatch.setattr(ucsc, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='bedGraphToBigWig executable not found.*ucsc-bedgraphtobigwig'):
        ucsc.BedGraphToBigWig().run(str(source), str(source))


def test_discovery(tmp_path):
    for name in ('z.fwd.bedgraph', 'a.rev.bg', 'ignore.bam'):
        (tmp_path/name).touch()
    assert [s[0] for s in ucsc._samples(str(tmp_path))] == ['a', 'z']
    assert [s[0] for s in ucsc._samples(f'{tmp_path}/z.fwd.bedgraph,{tmp_path}/a.rev.bg')] == ['z', 'a']
    with pytest.raises(ValueError, match='duplicate'):
        ucsc._samples(f'{tmp_path}/z.fwd.bedgraph,{tmp_path}/z.fwd.bedgraph')
    (tmp_path/'chrNameLength.txt').touch()
    assert ucsc._files(str(tmp_path), 'chrom_sizes') == [tmp_path/'chrNameLength.txt']


def test_failed_and_missing_output(tmp_path, monkeypatch):
    source = tmp_path/'test.bg'; source.touch()
    monkeypatch.setattr(ucsc, 'find_tool', lambda _: '/fake/bedGraphToBigWig')
    calls = []
    def failed(argv, **kwargs):
        calls.append(argv)
        Path(argv[-1]).write_bytes(b'partial')
        return SimpleNamespace(returncode=1, stderr='overlapping regions')
    monkeypatch.setattr(ucsc, 'run_tool', failed)
    with pytest.raises(RuntimeError, match='overlapping regions'):
        ucsc.BedGraphToBigWig().run(str(source), str(source), str(tmp_path/'out'))
    assert len(calls) == 1 and not (tmp_path/'out/test.coverage.bw').exists()
    monkeypatch.setattr(ucsc, 'run_tool', lambda *a, **kw: SimpleNamespace(returncode=0))
    with pytest.raises(RuntimeError, match='expected output missing'):
        ucsc.BedGraphToBigWig().run(str(source), str(source), str(tmp_path/'out'))



def test_strand_names_and_extra_paths(tmp_path, monkeypatch):
    sizes = tmp_path/'chrom.sizes'; sizes.touch()
    monkeypatch.setattr(ucsc, 'find_tool', lambda _: '/fake/bedGraphToBigWig')
    def success(argv, **kwargs):
        Path(argv[-1]).write_bytes(b'bigwig')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(ucsc, 'run_tool', success)
    outputs = []
    for strand in ('fwd', 'rev'):
        source = tmp_path/f'sample.{strand}.bedgraph'; source.touch()
        outputs.append(ucsc.BedGraphToBigWig().run(str(source), str(sizes), str(tmp_path/'out'))[0])
    assert outputs == [str(tmp_path/'out'/f'sample.{s}.bw') for s in ('fwd', 'rev')]
    assert all(Path(p).is_file() for p in outputs)
    for extra in ('--help', 'other.bg', '-blockSize', '-blockSize other.bg'):
        with pytest.raises(ValueError, match='extra_command'):
            ucsc.BedGraphToBigWig().run(str(source), str(sizes), extra_command=extra)

def _compare(source, sizes, target, extra, evidence):
    references = []
    argv_list = []
    for i in range(3):
        reference = evidence/f'native_{i}.bw'
        argv = [ucsc.find_tool('bedGraphToBigWig'), *extra, str(source), str(sizes), str(reference)]
        proc = ucsc.run_tool(argv, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        references.append(reference.read_bytes())
        argv_list.append(argv)
    assert references[0] == references[1] == references[2]
    assert target.read_bytes() == references[0]
    (evidence/'comparison.json').write_text(json.dumps({
        'native_argv': argv_list, 'tolerance': 0, 'comparison': 'all BigWig bytes',
        'excluded_lines': [], 'passed': True}, indent=2))


@pytest.mark.parametrize('extra', ['', '-unc -blockSize=128 -itemsPerSlot=64'])
def test_live_single(base, tmp_path, extra):
    source = fetch_official_data('ucsc_test.bedGraph', tmp_path/'official')
    sizes = fetch_official_data('ucsc_test.sizes', tmp_path/'official')
    out = tmp_path/'out'
    _execute(base, {'1': {'class_type': 'BedGraphToBigWig', 'inputs': {
        'bedgraph_file': str(source), 'chrom_sizes': str(sizes),
        'extra_command': extra, 'output_dir': str(out)}}}, tmp_path/'api')
    target = out/'ucsc_test.coverage.bw'
    _compare(source, sizes, target, extra.split(), tmp_path)
    commands = [json.loads(line)['argv'] for line in (out/'commands.jsonl').read_text().splitlines()]
    ref = json.loads((tmp_path/'comparison.json').read_text())['native_argv'][0]
    assert commands == [[*ref[:-1], str(target)]]


def test_live_connection(base, tmp_path):
    paths = []
    for sid, name in [('z', 'three_blocks.sam'), ('a', 'two_blocks.sam')]:
        source = fetch_official_data('bedtools_'+name, tmp_path/'official')
        target = tmp_path/f'{sid}.sam'
        shutil.copyfile(source, target)
        bam = tmp_path/f'{sid}.bam'
        proc = ucsc.run_tool([ucsc.find_tool('samtools'), 'view', '-b', '-o', str(bam), str(target)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        paths.append(str(bam))
    index = tmp_path/'star_index'; index.mkdir()
    # Derive chromosome lengths from the official SAM header, without renaming chromosomes.
    sizes_rows = []
    for line in source.read_text().splitlines():
        if line.startswith('@SQ\t'):
            fields = dict(field.split(':', 1) for field in line.split('\t')[1:])
            sizes_rows.append(fields['SN'] + '\t' + fields['LN'])
    (index/'chrNameLength.txt').write_text('\n'.join(sizes_rows) + '\n')
    graph = {
        '1': {'class_type': 'BedtoolsGenomeCoverage', 'inputs': {
            'bam_file': ','.join(paths), 'strand': 'unstranded', 'output_dir': str(tmp_path/'coverage'), 'max_parallel': 2}},
        '2': {'class_type': 'BedGraphToBigWig', 'inputs': {
            'bedgraph_file': ['1', 0], 'chrom_sizes': str(index), 'output_dir': str(tmp_path/'bigwig'), 'max_parallel': 2}},
        '3': {'class_type': 'PreviewAny', 'inputs': {'source': ['2', 0]}}}
    history = _execute(base, graph, tmp_path/'api')
    expected = ','.join(str(tmp_path/'bigwig'/f'{sid}.unstranded.bw') for sid in ('z', 'a'))
    assert history['outputs']['3']['text'] == [expected]
    for sid in ('z', 'a'):
        source = tmp_path/'coverage'/f'{sid}.unstranded.bedgraph'
        target = tmp_path/'bigwig'/f'{sid}.unstranded.bw'
        assert source.is_file() and target.is_file()
        evidence = tmp_path/sid; evidence.mkdir()
        _compare(source, index/'chrNameLength.txt', target, [], evidence)
    (tmp_path/'connection.json').write_text(json.dumps({'sample_order': ['z', 'a'],
        'ports': expected, 'downstream': 'ComfyUI core PreviewAny; no repository BigWig consumer exists'}, indent=2))


def test_live_unmodified_paper_workflow(base, tmp_path):
    wf = Path('workflows/paper_gse110004_methods.api.json')
    if not wf.is_file():
        pytest.skip('Archival paper workflow removed in 62-workflow release')
    graph = json.loads(wf.read_text())
    root = Path.cwd().resolve()
    for node in graph.values():
        for value in node['inputs'].values():
            if isinstance(value, str):
                for raw in value.split(','):
                    if raw.startswith('data/') and not Path(raw).resolve().is_relative_to(root):
                        pytest.fail(f'Unmodified paper workflow cannot run within allowed workspace: {raw} resolves outside repository')
    history = _execute(base, graph, tmp_path/'paper_api')
    for node, port in [('16', '11'), ('17', '10')]:
        output = history['outputs'][node]['text'][0]
        paths = output.split(',')
        assert len(paths) == 4 and all(Path(p).is_file() for p in paths)
