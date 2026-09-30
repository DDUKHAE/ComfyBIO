import json
import numpy as np
import importlib.util
from pathlib import Path
import pandas as pd
import pytest

from nodes.class_2.common import discover_samples
from nodes.class_1.tximport import Tximport
from nodes.class_2.salmon import SalmonQuantReads
from nodes.class_2.trim_galore import TrimGalore
from nodes.class_2.fastqc import FastQC
from nodes.class_2.fastp import Fastp


def test_discover_samples_single_file(tmp_path):
    fwd = tmp_path / "test_R1.fastq.gz"
    rev = tmp_path / "test_R2.fastq.gz"
    fwd.touch()
    rev.touch()

    res = discover_samples(str(fwd), str(rev))
    assert len(res) == 1
    assert res[0][0] == "test"
    assert res[0][1] == fwd.resolve()
    assert res[0][2] == rev.resolve()


def test_discover_samples_directory_paired_and_single(tmp_path):
    (tmp_path / "sampleA_1.fq.gz").touch()
    (tmp_path / "sampleA_2.fq.gz").touch()
    (tmp_path / "sampleB_R1.fastq.gz").touch()
    (tmp_path / "sampleB_R2.fastq.gz").touch()
    (tmp_path / "singleC.fastq.gz").touch()

    samples = discover_samples(str(tmp_path))
    assert len(samples) == 3
    sample_dict = {s[0]: (s[1], s[2]) for s in samples}

    assert "sampleA" in sample_dict
    assert sample_dict["sampleA"][1] is not None
    assert "sampleB" in sample_dict
    assert sample_dict["sampleB"][1] is not None
    assert "singleC" in sample_dict
    assert sample_dict["singleC"][1] is None


def test_discover_samples_comma_separated(tmp_path):
    f1 = tmp_path / "s1_1.fq.gz"
    f2 = tmp_path / "s1_2.fq.gz"
    f3 = tmp_path / "s2_1.fq.gz"
    f4 = tmp_path / "s2_2.fq.gz"
    for f in (f1, f2, f3, f4):
        f.touch()

    samples = discover_samples(f"{f1},{f3}", f"{f2},{f4}")
    assert len(samples) == 2
    assert samples[0][1] == f1.resolve()
    assert samples[0][2] == f2.resolve()
    assert samples[1][1] == f3.resolve()
    assert samples[1][2] == f4.resolve()


def test_tximport_directory_discovery(tmp_path):
    # Simulate Salmon output directory containing multiple sample subdirectories
    salmon_base = tmp_path / "SalmonQuantReads"
    s1_dir = salmon_base / "sample_WT1"
    s2_dir = salmon_base / "sample_KO1"
    s1_dir.mkdir(parents=True)
    s2_dir.mkdir(parents=True)

    header = "Name\tLength\tEffectiveLength\tTPM\tNumReads\n"
    (s1_dir / "quant.sf").write_text(header + "tx1\t1000\t800\t50.0\t100\n" + "tx2\t2000\t1800\t20.0\t50\n")
    (s2_dir / "quant.sf").write_text(header + "tx1\t1000\t800\t80.0\t160\n" + "tx2\t2000\t1800\t10.0\t25\n")

    # Pass the directory path directly to Tximport
    tximport_node = Tximport()
    counts_tsv, tpm_tsv, summary_json = tximport_node.run(
        quant_files=str(salmon_base),
        output_dir=str(tmp_path / "tximport_out"),
    )

    assert Path(counts_tsv).is_file()
    assert Path(tpm_tsv).is_file()

    counts_df = pd.read_csv(counts_tsv, sep="\t")
    # Verify columns were inferred as sample folder names!
    assert "sample_WT1" in counts_df.columns
    assert "sample_KO1" in counts_df.columns
    assert len(counts_df) == 2


def test_salmon_quant_reads_batch_directory(tmp_path, monkeypatch):
    # Create input reads directory with 2 samples
    reads_dir = tmp_path / "reads"
    reads_dir.mkdir()
    (reads_dir / "sample1_1.fq.gz").touch()
    (reads_dir / "sample1_2.fq.gz").touch()
    (reads_dir / "sample2_1.fq.gz").touch()
    (reads_dir / "sample2_2.fq.gz").touch()

    fake_idx = tmp_path / "index"
    fake_idx.mkdir()

    import shutil
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/salmon" if cmd == "salmon" else None)

    import nodes.class_2.salmon as salmon_mod
    def mock_run(argv, cwd):
        out_p = Path(cwd)
        (out_p / "quant.sf").write_text("dummy quant.sf")
    monkeypatch.setattr(salmon_mod, "_run", mock_run)

    node = SalmonQuantReads()
    quant_sfs, base_out = node.run(
        salmon_index_dir=str(fake_idx),
        reads_fwd=str(reads_dir),
        output_dir=str(tmp_path / "salmon_results"),
    )

    sfs = quant_sfs.split(",")
    assert len(sfs) == 2
    assert all(Path(s).is_file() for s in sfs)
    assert "sample1" in sfs[0]
    assert "sample2" in sfs[1]


def test_trim_galore_batch_directory(tmp_path, monkeypatch):
    reads_dir = tmp_path / "reads"
    reads_dir.mkdir()
    (reads_dir / "sample1_1.fq.gz").touch()
    (reads_dir / "sample1_2.fq.gz").touch()
    (reads_dir / "sample2_1.fq.gz").touch()
    (reads_dir / "sample2_2.fq.gz").touch()

    import shutil
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/trim_galore" if cmd == "trim_galore" else None)

    import nodes.class_2.trim_galore as tg_mod
    def mock_run(argv, cwd):
        out_p = Path(cwd)
        (out_p / "sample_val_1.fq.gz").write_text("trimmed R1")
        (out_p / "sample_val_2.fq.gz").write_text("trimmed R2")
        (out_p / "sample_trimming_report.txt").write_text("report")
    monkeypatch.setattr(tg_mod, "_run", mock_run)

    node = TrimGalore()
    fwd_out, rev_out, rep_out = node.run(
        reads_fwd=str(reads_dir),
        output_dir=str(tmp_path / "tg_results"),
    )

    fwds = fwd_out.split(",")
    revs = rev_out.split(",")
    assert len(fwds) == 2
    assert len(revs) == 2
    assert all(Path(f).is_file() for f in fwds)
    assert all(Path(r).is_file() for r in revs)


def test_fastqc_batch_directory(tmp_path, monkeypatch):
    reads_dir = tmp_path / "reads"
    reads_dir.mkdir()
    (reads_dir / "s1.fastq.gz").touch()
    (reads_dir / "s2.fastq.gz").touch()

    import shutil
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/fastqc" if cmd == "fastqc" else None)

    import nodes.class_2.fastqc as fqc_mod
    def mock_run(argv, cwd):
        out_p = Path(cwd)
        for target in argv:
            if "s1" in target:
                (out_p / "s1_fastqc.html").write_text("<html>s1</html>")
                (out_p / "s1_fastqc.zip").write_text("dummy")
            elif "s2" in target:
                (out_p / "s2_fastqc.html").write_text("<html>s2</html>")
                (out_p / "s2_fastqc.zip").write_text("dummy")
    monkeypatch.setattr(fqc_mod, "_run", mock_run)

    node = FastQC()
    htmls, zips = node.run(
        input_file=str(reads_dir),
        output_dir=str(tmp_path / "fastqc_results"),
    )

    html_list = htmls.split(",")
    assert len(html_list) == 2
    assert all(Path(h).is_file() for h in html_list)


def test_fastp_batch_directory(tmp_path, monkeypatch):
    reads_dir = tmp_path / "reads"
    reads_dir.mkdir()
    (reads_dir / "s1_1.fq.gz").touch()
    (reads_dir / "s1_2.fq.gz").touch()
    (reads_dir / "s2_1.fq.gz").touch()
    (reads_dir / "s2_2.fq.gz").touch()

    import shutil
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/fastp" if cmd == "fastp" else None)

    import nodes.class_2.fastp as fastp_mod
    def mock_run(argv, cwd):
        out_p = Path(cwd)
        for i, a in enumerate(argv):
            if a == "-o":
                Path(argv[i+1]).write_text("r1")
            elif a == "-O":
                Path(argv[i+1]).write_text("r2")
            elif a == "-j":
                Path(argv[i+1]).write_text('{"summary": {}}')
            elif a == "-h":
                Path(argv[i+1]).write_text("<html></html>")
    monkeypatch.setattr(fastp_mod, "_run", mock_run)

    node = fastp_mod.Fastp()
    r1, r2, js, ht = node.run(read1=str(reads_dir), output_dir=str(tmp_path / "fastp_out"))

    assert len(r1.split(",")) == 2
    assert len(r2.split(",")) == 2


def test_kallisto_batch_directory(tmp_path, monkeypatch):
    reads_dir = tmp_path / "reads"
    reads_dir.mkdir()
    (reads_dir / "s1_1.fq.gz").touch()
    (reads_dir / "s1_2.fq.gz").touch()
    (reads_dir / "s2_1.fq.gz").touch()
    (reads_dir / "s2_2.fq.gz").touch()

    fake_idx = tmp_path / "index.idx"
    fake_idx.touch()

    import shutil
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/kallisto" if cmd == "kallisto" else None)

    import subprocess
    def mock_subp_run(argv, capture_output=True, text=True):
        out_dir = Path(argv[argv.index("-o") + 1])
        (out_dir / "abundance.tsv").write_text("target_id\tlength\teff_length\test_counts\ttpm\n")
        (out_dir / "abundance.h5").write_text("h5")
        class Result:
            returncode = 0
            stderr = ""
        return Result()
    monkeypatch.setattr(subprocess, "run", mock_subp_run)

    import nodes.class_2.kallisto as kal_mod
    node = kal_mod.KallistoQuant()
    tsv_out, h5_out = node.run(
        kallisto_index=str(fake_idx),
        reads_fwd=str(reads_dir),
        output_dir=str(tmp_path / "kallisto_out"),
    )

    tsvs = tsv_out.split(",")
    assert len(tsvs) == 2
    assert all(Path(t).is_file() for t in tsvs)


def test_star_batch_directory(tmp_path, monkeypatch):
    reads_dir = tmp_path / "reads"
    reads_dir.mkdir()
    (reads_dir / "s1_1.fq.gz").touch()
    (reads_dir / "s1_2.fq.gz").touch()
    (reads_dir / "s2_1.fq.gz").touch()
    (reads_dir / "s2_2.fq.gz").touch()

    fake_idx = tmp_path / "star_index"
    fake_idx.mkdir()

    import shutil
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/STAR" if cmd == "STAR" else None)

    import nodes.class_2.star as star_mod
    def mock_run(argv, cwd):
        out_p = Path(cwd)
        (out_p / "Aligned.sortedByCoord.out.bam").write_text("BAM")
        (out_p / "Aligned.toTranscriptome.out.bam").write_text("TxBAM")
        (out_p / "ReadsPerGene.out.tab").write_text("GENE")
        (out_p / "SJ.out.tab").write_text("SJ")
        (out_p / "Log.final.out").write_text("LOG")
    monkeypatch.setattr(star_mod, "_run", mock_run)

    node = star_mod.STARAlignReads()
    bams, tx_bams, counts, sjs, logs, unmapped = node.run(
        star_index_dir=str(fake_idx),
        reads_fwd=str(reads_dir),
        output_dir=str(tmp_path / "star_out"),
    )

    bam_list = bams.split(",")
    assert len(bam_list) == 2
    assert all(Path(b).is_file() for b in bam_list)


def _star_like_outputs(tmp_path):
    """Two samples laid out like STARAlignReads batch output: identical file names, per-sample dirs."""
    tx, genome = [], []
    for sid in ("s1", "s2"):
        d = tmp_path / "star_out" / sid
        d.mkdir(parents=True)
        (d / "Aligned.toTranscriptome.out.bam").write_text("TxBAM")
        (d / "Aligned.sortedByCoord.out.bam").write_text("BAM")
        tx.append(str(d / "Aligned.toTranscriptome.out.bam"))
        genome.append(str(d / "Aligned.sortedByCoord.out.bam"))
    return ",".join(tx), ",".join(genome)


def test_rsem_and_samtools_sort_keep_star_batch_samples_apart(tmp_path, monkeypatch):
    tx_bams, genome_bams = _star_like_outputs(tmp_path)
    import shutil
    import nodes.class_2.rsem as rsem_mod
    import nodes.class_2.samtools as samtools_mod
    monkeypatch.setattr(shutil, "which", lambda cmd: f"/usr/bin/{cmd}")

    seen = []
    def mock_rsem(argv, cwd):
        seen.append(argv)
        Path(f"{argv[-1]}.genes.results").write_text("gene_id\n")
    monkeypatch.setattr(rsem_mod, "_run", mock_rsem)
    genes, _ = rsem_mod.RSEMCalculateExpression().run(
        tx_bams, "ref", output_dir=str(tmp_path / "rsem"), strandedness="reverse")
    assert [Path(g).name for g in genes.split(",")] == ["s1_rsem.genes.results", "s2_rsem.genes.results"]
    assert all(a[a.index("--strandedness") + 1] == "reverse" for a in seen)

    def mock_samtools(argv, cwd, partial=None):
        if argv[1] == "sort":
            Path(argv[argv.index("-o") + 1]).write_text("BAM")
    monkeypatch.setattr(samtools_mod, "_run", mock_samtools)
    (sorted_bams,) = samtools_mod.SamtoolsSort().run(genome_bams, str(tmp_path / "sorted"))
    assert len(set(sorted_bams.split(","))) == 2


def test_rsem_rejects_implicit_strandedness():
    from nodes.class_2.rsem import _rsem_strandedness
    assert _rsem_strandedness("ISR") == "reverse"
    assert _rsem_strandedness("unstranded") == "none"
    with pytest.raises(ValueError, match="must be explicit"):
        _rsem_strandedness("auto")


def test_bedtools_scale_factors_must_match_bam_count(tmp_path):
    from nodes.class_2.bedtools import BedtoolsGenomeCoverage
    _, genome_bams = _star_like_outputs(tmp_path)
    with pytest.raises(ValueError, match="2 BAM files"):
        BedtoolsGenomeCoverage().run(genome_bams, str(tmp_path / "cov"), scale_factors="1.0")


def test_bedtools_negates_only_the_requested_strand(tmp_path, monkeypatch):
    import shutil
    import nodes.class_2.bedtools as bt
    _, genome_bams = _star_like_outputs(tmp_path)
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/bedtools")
    monkeypatch.setattr(bt, "_run_to_file", lambda argv, out: Path(out).write_text("I\t0\t10\t2.5\nI\t10\t20\t0\n"))
    fwd, rev = bt.BedtoolsGenomeCoverage().run(genome_bams, str(tmp_path / "cov"), negate_strand="+")
    assert Path(fwd.split(",")[0]).read_text() == "I\t0\t10\t-2.5\nI\t10\t20\t0\n"
    assert Path(rev.split(",")[0]).read_text() == "I\t0\t10\t2.5\nI\t10\t20\t0\n"


def test_tximport_reads_rsem_genes_results_as_raw_counts(tmp_path):
    header = "gene_id\ttranscript_id(s)\tlength\teffective_length\texpected_count\tTPM\tFPKM\n"
    for sid, (a, b) in {"s1": ("10.00", "0.00"), "s2": ("3.50", "0.00")}.items():
        (tmp_path / f"{sid}_rsem.genes.results").write_text(
            header + f"YAL001C\tT1\t300\t200\t{a}\t5.0\t5.0\nYAL_TINY\tT2\t50\t0.00\t{b}\t0.0\t0.0\n")
    files = ",".join(str(tmp_path / f"{s}_rsem.genes.results") for s in ("s1", "s2"))
    counts, _, _ = Tximport().run(files, str(tmp_path / "tx"), counts_from_abundance="no")
    df = pd.read_csv(counts, sep="\t", index_col=0)
    assert list(df.columns) == ["s1", "s2"]
    assert df.loc["YAL001C"].tolist() == [10.0, 3.5]
    assert df.loc["YAL_TINY"].tolist() == [0.0, 0.0]  # effective_length 0 kept as zero row


def test_bedtools_scale_factors_by_sample_name(tmp_path, monkeypatch):
    import shutil
    import nodes.class_2.bedtools as bt
    bams = []
    for sid in ("s2", "s1"):  # BAM order differs from the DESeq2 order below
        p = tmp_path / f"{sid}.filtered.bam"
        p.write_text("BAM")
        bams.append(str(p))
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/bedtools")
    seen = []
    monkeypatch.setattr(bt, "_run_to_file", lambda argv, out: (seen.append(argv), Path(out).write_text("I\t0\t1\t1\n")))
    bt.BedtoolsGenomeCoverage().run(",".join(bams), str(tmp_path / "cov"), split_strands=False,
                                    scale_factors="s1=0.5,s2=2.0")
    assert [a[a.index("-scale") + 1] for a in seen] == ["2.0", "0.5"]
    with pytest.raises(ValueError, match="no value for samples"):
        bt.BedtoolsGenomeCoverage().run(",".join(bams), str(tmp_path / "cov"), scale_factors="s1=0.5")


def test_deseq2_failure_suggests_fix_instead_of_switching_method():
    from nodes.class_2.deseq2 import DESeq2, _failure_hint
    hint = _failure_hint("Error: all gene-wise dispersion estimates are within 2 orders of magnitude", "parametric")
    assert "No fit_type avoids this check" in hint
    with pytest.raises(ValueError, match="fit_type must be"):
        DESeq2().run("c.csv", "m.csv", fit_type='mean"); system("x')


def test_run_per_sample_overlaps_keeps_order_and_stops_after_failure():
    import threading
    import time
    from nodes.class_2.common import run_per_sample

    running, peak, lock = [0], [0], threading.Lock()

    def work(s):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05 * (5 - s))  # later samples finish first
        with lock:
            running[0] -= 1
        return s * 10

    assert run_per_sample(work, range(5), max_parallel=3) == [0, 10, 20, 30, 40]
    assert peak[0] == 3
    assert run_per_sample(work, range(3), max_parallel=1) == [0, 10, 20]

    started = []

    def boom(s):
        started.append(s)
        if s == 0:
            raise RuntimeError("sample 0 failed")
        time.sleep(0.2)
        return s

    with pytest.raises(RuntimeError, match="sample 0 failed"):
        run_per_sample(boom, range(10), max_parallel=2)
    assert len(started) < 10  # queued samples were cancelled


def test_salmon_parallel_batch_matches_sequential_outputs(tmp_path, monkeypatch):
    reads = tmp_path / "reads"
    reads.mkdir()
    for s in ("a", "b", "c", "d"):
        (reads / f"{s}_1.fq.gz").touch()
        (reads / f"{s}_2.fq.gz").touch()
    idx = tmp_path / "idx"
    idx.mkdir()
    import shutil
    import nodes.class_2.salmon as salmon_mod
    monkeypatch.setattr(salmon_mod, "resolve_tool_environment", None)
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/salmon")

    def fake_run(argv=None, cwd=None, **kw):
        (Path(cwd) / "quant.sf").write_text(f"Name\n{Path(cwd).name}\n")
    monkeypatch.setattr(salmon_mod, "_run", fake_run)

    seq, _ = salmon_mod.SalmonQuantReads().run(str(idx), str(reads), str(tmp_path / "seq"))
    par, _ = salmon_mod.SalmonQuantReads().run(str(idx), str(reads), str(tmp_path / "par"), max_parallel=4)
    assert [Path(p).parent.name for p in seq.split(",")] == [Path(p).parent.name for p in par.split(",")]
    assert [Path(p).read_text() for p in par.split(",")] == [Path(p).read_text() for p in seq.split(",")]


def test_max_parallel_widget_matches_run_signature():
    import inspect
    from nodes.registry import NODE_CLASS_MAPPINGS
    nodes = {n: c for n, c in NODE_CLASS_MAPPINGS.items()
             if "max_parallel" in c.INPUT_TYPES().get("optional", {})}
    assert {"SalmonQuantReads", "STARAlignReads", "Cutadapt", "RSEMCalculateExpression", "SamtoolsView",
            "BedtoolsGenomeCoverage", "BedGraphToBigWig"} <= set(nodes)
    for name, cls in nodes.items():
        assert cls.INPUT_TYPES()["optional"]["max_parallel"][1]["default"] == 1, name
        assert inspect.signature(getattr(cls, cls.FUNCTION)).parameters["max_parallel"].default == 1, name


def test_star_parallel_batch_matches_sequential_outputs(tmp_path, monkeypatch):
    reads = tmp_path / "reads"
    reads.mkdir()
    for s in ("a", "b", "c", "d"):
        (reads / f"{s}_1.fq.gz").touch()
        (reads / f"{s}_2.fq.gz").touch()
    idx = tmp_path / "idx"
    idx.mkdir()
    import shutil
    import nodes.class_2.star as star_mod
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/STAR")

    def fake_run(argv, cwd, *a, **kw):
        (Path(cwd) / "Aligned.sortedByCoord.out.bam").write_text(Path(cwd).name)
        (Path(cwd) / "Log.final.out").write_text(Path(cwd).name)
    monkeypatch.setattr(star_mod, "_run", fake_run)

    seq = star_mod.STARAlignReads().run(str(idx), str(reads), str(tmp_path / "seq"))
    par = star_mod.STARAlignReads().run(str(idx), str(reads), str(tmp_path / "par"), max_parallel=4)
    assert [Path(p).parent.name for p in par[0].split(",")] == ["a", "b", "c", "d"]
    assert [Path(p).read_text() for p in par[4].split(",")] == [Path(p).read_text() for p in seq[4].split(",")]
    assert par[1] == ",,,"  # absent outputs keep their slot


def test_deseq2_covariate_design_and_missing_condition(tmp_path):
    from nodes.class_2.deseq2 import DESeq2, _find_rscript
    if not _find_rscript():
        pytest.skip("Rscript with DESeq2 not available")
    rng = np.random.default_rng(3)
    cells = ["c1", "c1", "c2", "c2", "c3", "c3", "c4", "c4"]
    dex = ["untrt", "trt"] * 4
    samples = [f"s{i}" for i in range(8)]
    rows = []
    for g in range(200):
        base = rng.uniform(50, 500)
        cell_eff = {c: rng.uniform(0.5, 2) for c in set(cells)}
        fold = 4.0 if g < 10 else 1.0
        mus = [base * cell_eff[c] * (fold if d == "trt" else 1) for c, d in zip(cells, dex)]
        rows.append([f"G{g}"] + [int(rng.negative_binomial(10, 10 / (10 + m))) for m in mus])
    counts = tmp_path / "counts.csv"
    pd.DataFrame(rows, columns=["gene_id"] + samples).to_csv(counts, index=False)
    meta = tmp_path / "meta.csv"
    pd.DataFrame({"sample_id": samples, "cell": cells, "dex": dex}).to_csv(meta, index=False)

    res_csv, _, summary, scales = DESeq2().run(str(counts), str(meta), str(tmp_path / "out"),
                                               condition_col="dex", contrast_reference="untrt",
                                               contrast_target="trt", covariate_cols="cell")
    assert json.loads(summary)["design"] == "~ cell + dex"
    res = pd.read_csv(res_csv, index_col="gene_id")
    assert (res.loc[[f"G{g}" for g in range(10)], "log2FoldChange"] > 1).all()
    assert len(scales.split(",")) == 8

    with pytest.raises(ValueError, match="condition_col 'treatment' not in metadata"):
        DESeq2().run(str(counts), str(meta), str(tmp_path / "out2"), condition_col="treatment")


def test_preseq_passes_seg_len_and_puts_options_before_the_bam(tmp_path, monkeypatch):
    import shutil
    import subprocess
    import nodes.class_2.preseq as preseq_mod
    bam = tmp_path / "s.bam"
    bam.write_text("BAM")
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/preseq")
    seen = []

    def fake_run(argv, **kw):
        seen.append(argv)
        Path(argv[argv.index("-o") + 1]).write_text("TOTAL_READS\tEXPECTED_DISTINCT\n1\t1\n")
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(preseq_mod.subprocess, "run", fake_run)
    preseq_mod.Preseq().run(str(bam), str(tmp_path / "out"), seg_len=100_000_000, extra_command="-seed 1")
    argv = seen[0]
    assert argv[argv.index("-seg_len") + 1] == "100000000"
    assert argv[-1] == str(bam) and argv.index("-seed") < len(argv) - 1


def test_stringtie_star_bams_get_separate_outputs(tmp_path, monkeypatch):
    import shutil
    import nodes.class_2.stringtie as st
    bams = []
    for run in ("r1", "r2"):
        d = tmp_path / "STARAlignReads" / run
        d.mkdir(parents=True)
        (d / "Aligned.sortedByCoord.out.bam").write_text(run)
        bams.append(str(d / "Aligned.sortedByCoord.out.bam"))
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/stringtie")

    def fake_run(argv, cwd, *a, **kw):
        Path(argv[argv.index("-o") + 1]).write_text(Path(argv[1]).read_text())
    monkeypatch.setattr(st, "_run", fake_run)

    gtfs, _ = st.StringTie().run(",".join(bams), str(tmp_path / "out"), max_parallel=2)
    assert [Path(p).read_text() for p in gtfs.split(",")] == ["r1", "r2"]
