"""RSeQC contracts and live ComfyUI comparisons using pinned nf-core RNA-seq data."""
import json
import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import rseqc
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _execute


def test_contract():
    from nodes.registry import NODE_CLASS_MAPPINGS
    cls = rseqc.RSeQCInferExperiment
    assert NODE_CLASS_MAPPINGS['RSeQCInferExperiment'] is cls
    assert len(cls.RETURN_TYPES) == 1 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert cls.RETURN_NAMES == ('report',)
    assert set(cls.INPUT_TYPES()['required']) == {'input_bam', 'refgene_bed'}
    assert cls.INPUT_TYPES()['optional']['sample_size'][1]['default'] == 200000
    assert cls.INPUT_TYPES()['optional']['mapq'][1]['default'] == 30
    assert 'IS_CHANGED' not in Path(rseqc.__file__).read_text()


@pytest.mark.parametrize('port,value', [('input_bam', ''), ('input_bam', 'missing.bam'),
                                        ('refgene_bed', ''), ('refgene_bed', 'missing.bed')])
def test_missing_path(tmp_path, port, value):
    bam = tmp_path/'test.bam'; bam.touch()
    bed = tmp_path/'test.bed'; bed.touch()
    args = dict(input_bam=str(bam), refgene_bed=str(bed))
    args[port] = value
    with pytest.raises(ValueError, match=port):
        rseqc.RSeQCInferExperiment().run(**args)


def test_missing_binary(tmp_path, monkeypatch):
    bam = tmp_path/'test.bam'; bam.touch()
    bed = tmp_path/'test.bed'; bed.touch()
    monkeypatch.setattr(rseqc, 'find_tool', lambda _: None)
    with pytest.raises(RuntimeError, match='infer_experiment.py executable not found.*rseqc'):
        rseqc.RSeQCInferExperiment().run(str(bam), str(bed))


def test_discovery_and_reference_count(tmp_path):
    for name in ('z.filtered.bam', 'a.sam', 'ignore.fastq', 'genes.bed'):
        (tmp_path/name).touch()
    assert [s[0] for s in rseqc._samples(str(tmp_path))] == ['a', 'z']
    assert [s[0] for s in rseqc._samples(f'{tmp_path}/z.filtered.bam,{tmp_path}/a.sam')] == ['z', 'a']
    fixed = tmp_path/'sample/Aligned.sortedByCoord.out.bam'
    fixed.parent.mkdir(); fixed.touch()
    assert rseqc._samples(str(fixed))[0][0] == 'sample'
    with pytest.raises(ValueError, match='duplicate'):
        rseqc._samples(f'{fixed},{fixed}')
    with pytest.raises(ValueError, match='refgene_bed'):
        rseqc.RSeQCInferExperiment().run(str(fixed), ','.join([str(tmp_path/'genes.bed')]*2))


@pytest.mark.parametrize('extra', ['-iother.bam', '--input=other.bam', '-r other.bed', '--ref=x', '--help', '--version'])
def test_managed_options(tmp_path, extra):
    bam = tmp_path/'test.bam'; bam.touch()
    bed = tmp_path/'test.bed'; bed.touch()
    with pytest.raises(ValueError, match='extra_command'):
        rseqc.RSeQCInferExperiment().run(str(bam), str(bed), extra_command=extra)


@pytest.mark.parametrize('returncode', [1, 0])
def test_failure_without_retry_or_stale_report(tmp_path, monkeypatch, returncode):
    bam = tmp_path/'test.bam'; bam.touch()
    bed = tmp_path/'test.bed'; bed.touch()
    out = tmp_path/'out'; out.mkdir()
    target = out/'test.infer_experiment.txt'; target.write_text('stale')
    monkeypatch.setattr(rseqc, 'find_tool', lambda _: '/fake/infer_experiment.py')
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=returncode, stderr='bad reference')
    monkeypatch.setattr(rseqc, 'run_tool', run)
    with pytest.raises(RuntimeError, match='bad reference' if returncode else 'expected output missing'):
        rseqc.RSeQCInferExperiment().run(str(bam), str(bed), str(out))
    assert len(calls) == 1 and not target.exists()
    assert json.loads((out/'commands.jsonl').read_text())['argv'] == calls[0]


@pytest.fixture
def base():
    url = os.environ.get('COMFYBIO_TEST_API_URL')
    if not url:
        pytest.skip('Set COMFYBIO_TEST_API_URL for live ComfyUI verification')
    return url


@pytest.fixture
def official(tmp_path):
    cache = Path(os.environ.get('COMFYBIO_TEST_DATA_CACHE', str(tmp_path/'official')))
    bam = fetch_official_data('rseqc_WT_REP1.bam', cache)
    gtf = fetch_official_data('star_genes.gtf', cache)
    # BED12 from transcript exon blocks; GTF 1-based closed -> BED 0-based half-open.
    transcripts = {}
    for line in gtf.read_text().splitlines():
        fields = line.split('\t')
        if len(fields) != 9 or fields[2] != 'exon':
            continue
        tid = re.search(r'transcript_id "([^"]+)"', fields[8])[1]
        key = (fields[0], tid, fields[6])
        transcripts.setdefault(key, []).append((int(fields[3])-1, int(fields[4])))
    bed = tmp_path/'genes.bed'
    with bed.open('w') as stream:
        for (chrom, tid, strand), blocks in sorted(transcripts.items()):
            blocks = sorted(set(blocks)); start = blocks[0][0]; end = max(b[1] for b in blocks)
            stream.write('\t'.join(map(str, [chrom, start, end, tid, 0, strand, start, end, 0,
                len(blocks), ','.join(str(b-a) for a,b in blocks)+',',
                ','.join(str(a-start) for a,b in blocks)+',']))+'\n')
    return bam, bed


def _compare(source, bed, target, sample_size, mapq, extra, evidence):
    native = []
    commands = []
    for i in range(3):
        argv = [rseqc.find_tool('infer_experiment.py'), '-i', str(source), '-r', str(bed),
                '-s', str(sample_size), '-q', str(mapq), *extra]
        proc = rseqc.run_tool(argv, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        (evidence/f'native_{i}.txt').write_text(proc.stdout)
        (evidence/f'native_{i}.stderr.log').write_text(proc.stderr)
        commands.append(argv); native.append(proc.stdout)
    assert 'This is PairEnd Data' in native[0]
    assert 'Total 0 usable reads' not in proc.stderr
    # Compare every stdout byte; all three fraction differences are zero.
    assert native[0] == native[1] == native[2] == target.read_text()
    fractions = [{line.rsplit(': ', 1)[0]: float(line.rsplit(': ', 1)[1])
                  for line in text.splitlines() if line.startswith('Fraction')} for text in native]
    tolerance = {key: max(row[key] for row in fractions)-min(row[key] for row in fractions)
                 for key in fractions[0]}
    evidence.joinpath('comparison.json').write_text(json.dumps({
        'native_argv': commands, 'tolerance': tolerance, 'excluded_lines': [],
        'comparison': 'entire stdout including library layout and all fractions', 'passed': True}, indent=2))
    return commands[0]


@pytest.mark.parametrize('sample_size,mapq,extra', [(200000, 30, ''), (5000, 10, '--sample-size 3000 --mapq 20')])
def test_live_single(base, official, tmp_path, sample_size, mapq, extra):
    bam, bed = official
    out = tmp_path/'out'
    _execute(base, {'1': {'class_type': 'RSeQCInferExperiment', 'inputs': {
        'input_bam': str(bam), 'refgene_bed': str(bed), 'output_dir': str(out),
        'sample_size': sample_size, 'mapq': mapq, 'extra_command': extra}}}, tmp_path/'api')
    native = _compare(bam, bed, out/'rseqc_WT_REP1.infer_experiment.txt', sample_size, mapq, extra.split(), tmp_path)
    assert json.loads(out.joinpath('commands.jsonl').read_text())['argv'] == native


def test_live_connection(base, official, tmp_path):
    bam, bed = official
    paths = []
    for sid in ('z', 'a'):
        path = tmp_path/f'{sid}.bam'; shutil.copyfile(bam, path); paths.append(str(path))
    upstream = tmp_path/'sort'; out = tmp_path/'infer'
    graph = {
        '1': {'class_type': 'SamtoolsSort', 'inputs': {'input_bam': ','.join(paths), 'output_dir': str(upstream), 'threads': 1}},
        '2': {'class_type': 'RSeQCInferExperiment', 'inputs': {'input_bam': ['1', 0], 'refgene_bed': str(bed),
              'output_dir': str(out), 'max_parallel': 2}},
        '3': {'class_type': 'PreviewAny', 'inputs': {'source': ['2', 0]}}}
    history = _execute(base, graph, tmp_path/'api')
    expected = ','.join(str(out/f'{sid}.infer_experiment.txt') for sid in ('z', 'a'))
    assert history['outputs']['3']['text'] == [expected]
    recorded = [json.loads(line)['argv'] for line in out.joinpath('commands.jsonl').read_text().splitlines()]
    assert {c[2] for c in recorded} == {str(upstream/f'{sid}.sorted.bam') for sid in ('z', 'a')}
    for sid in ('z', 'a'):
        source = upstream/f'{sid}.sorted.bam'; assert source.is_file()
        evidence = tmp_path/sid; evidence.mkdir()
        native = _compare(source, bed, out/f'{sid}.infer_experiment.txt', 200000, 30, [], evidence)
        assert native in recorded
