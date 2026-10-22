"""Input extension checks run before tool lookup and preserve path handling."""

import pytest

from nodes import common, fastp, rsem, samtools, star, tximport, ucsc_tools


@pytest.mark.parametrize('module,cls,port,kwargs', [
    (fastp, fastp.Fastp, 'read1', {}),
    (star, star.STARAlignReads, 'reads_rev', {'star_index_dir': '', 'reads_fwd': ''}),
    (rsem, rsem.RSEMPrepareReference, 'genome_fasta', {}),
    (samtools, samtools.SamtoolsSort, 'input_bam', {}),
    (tximport, tximport.Tximport, 'quant_files', {}),
    (ucsc_tools, ucsc_tools.BedGraphToBigWig, 'bedgraph_file', {'chrom_sizes': ''}),
])
def test_wrong_format_before_tool_lookup(tmp_path, monkeypatch, module, cls, port, kwargs):
    path = tmp_path / 'wrong.pdf'
    path.touch()

    def no_lookup(*args):
        pytest.fail('Tool lookup happened before input format validation')

    monkeypatch.setattr(module, 'find_tool', no_lookup)
    with pytest.raises(ValueError) as exc:
        cls().run(**dict(kwargs, **{port: str(path)}))
    assert str(exc.value).startswith(f'{port}: unsupported file {path}; allowed extensions: .')


@pytest.mark.parametrize('module,cls,port,name', [
    (fastp, fastp.Fastp, 'read1', 'reads.fastq.gz'),
    (rsem, rsem.RSEMPrepareReference, 'genome_fasta', 'genome.fasta'),
    (samtools, samtools.SamtoolsSort, 'input_bam', 'aligned.bam'),
])
def test_valid_format_reaches_tool_lookup(tmp_path, monkeypatch, module, cls, port, name):
    path = tmp_path / name
    path.touch()
    monkeypatch.setattr(module, 'find_tool', lambda name: None)
    with pytest.raises(RuntimeError, match='executable not found'):
        cls().run(**{port: str(path)})


def test_format_helper_skips_empty_missing_and_directories(tmp_path):
    directory = tmp_path / 'directory.bam'
    directory.mkdir()
    valid = tmp_path / 'reads.FASTQ.GZ'
    valid.touch()
    common.check_input_format(f', {valid}, ,{directory},{tmp_path / "missing.bam"},',
                              'read1', ('.fastq', '.fastq.gz'))


@pytest.mark.parametrize('name', ['reads.fastq.gz', 'reads.fastq.bz2', 'reads.FASTQ'])
def test_compressed_inner_extension(tmp_path, name):
    valid = tmp_path / name
    valid.touch()
    extensions = ('.fastq', '.fastq.gz', '.fastq.bz2')
    common.check_input_format(str(valid), 'read1', extensions)
    wrong = tmp_path / 'wrong.bam.gz'
    wrong.touch()
    with pytest.raises(ValueError) as exc:
        common.check_input_format(f'{valid},,{wrong}', 'read1', extensions)
    assert str(exc.value) == (
        f'read1: unsupported file {wrong}; allowed extensions: {", ".join(extensions)}')
