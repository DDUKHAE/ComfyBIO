import json
import numpy as np
import importlib.util
from pathlib import Path
import pandas as pd
import pytest
from types import SimpleNamespace

from nodes.common import discover_samples
from nodes.tximport import Tximport
from nodes.salmon import SalmonQuantReads
from nodes.trim_galore import TrimGalore
from nodes.fastp import Fastp
from nodes.salmon import _INDEX_FILES as _SALMON_INDEX_FILES
from nodes.star import _INDEX as _STAR_INDEX_FILES


def _salmon_index(path):
    """Stub directory holding every file the Salmon index completeness check requires."""
    path.mkdir()
    for name in _SALMON_INDEX_FILES:
        (path / name).write_text("")
    return path


def _star_index(path):
    """Stub directory holding every file the STAR index completeness check requires."""
    path.mkdir()
    for name in _STAR_INDEX_FILES:
        (path / name).write_text("")
    return path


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
        tx_out=True,
        extra_command="dropInfReps=TRUE",  # mock quant.sf has no inferential replicates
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

    fake_idx = _salmon_index(tmp_path / "index")

    import nodes.salmon as salmon_mod
    monkeypatch.setattr(salmon_mod, "find_tool", lambda cmd: "/usr/bin/salmon")

    def mock_run(argv, **kwargs):
        target = Path(argv[argv.index("-o") + 1])
        target.mkdir(parents=True, exist_ok=True)
        (target / "quant.sf").write_text("dummy quant.sf")
        return SimpleNamespace(returncode=0, stderr="")
    monkeypatch.setattr(salmon_mod, "run_tool", mock_run)

    node = SalmonQuantReads()
    quant_sfs, base_out = node.run(
        salmon_index_dir=str(fake_idx),
        reads_fwd=str(reads_dir),
        output_dir=str(tmp_path / "salmon_results"),
        strandedness="unstranded",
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

    import nodes.trim_galore as tg_mod
    monkeypatch.setattr(tg_mod, "find_tool", lambda cmd: "/usr/bin/trim_galore")

    def mock_run(argv, **kwargs):
        out_p = Path(argv[argv.index("--output_dir") + 1])
        sid = argv[argv.index("--basename") + 1]
        (out_p / f"{sid}_val_1.fq.gz").write_text("trimmed R1")
        (out_p / f"{sid}_val_2.fq.gz").write_text("trimmed R2")
        for mate in argv[-2:]:
            (out_p / f"{Path(mate).name}_trimming_report.txt").write_text("report")
        return SimpleNamespace(returncode=0, stderr="")
    monkeypatch.setattr(tg_mod, "run_tool", mock_run)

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


def test_fastp_batch_directory(tmp_path, monkeypatch):
    reads_dir = tmp_path / "reads"
    reads_dir.mkdir()
    (reads_dir / "s1_1.fq.gz").touch()
    (reads_dir / "s1_2.fq.gz").touch()
    (reads_dir / "s2_1.fq.gz").touch()
    (reads_dir / "s2_2.fq.gz").touch()

    import nodes.fastp as fastp_mod
    monkeypatch.setattr(fastp_mod, "find_tool", lambda cmd: "/usr/bin/fastp")

    def mock_run(argv, **kwargs):
        for i, a in enumerate(argv):
            if a == "-o":
                Path(argv[i+1]).write_text("r1")
            elif a == "-O":
                Path(argv[i+1]).write_text("r2")
            elif a == "-j":
                Path(argv[i+1]).write_text('{"summary": {}}')
            elif a == "-h":
                Path(argv[i+1]).write_text("<html></html>")
        return SimpleNamespace(returncode=0, stderr="")
    monkeypatch.setattr(fastp_mod, "run_tool", mock_run)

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

    import nodes.kallisto as kal_mod
    monkeypatch.setattr(kal_mod, "find_tool", lambda _: "/usr/bin/kallisto")

    def mock_subp_run(argv, **kwargs):
        out_dir = Path(argv[argv.index("-o") + 1])
        (out_dir / "abundance.tsv").write_text("target_id\tlength\teff_length\test_counts\ttpm\n")
        (out_dir / "abundance.h5").write_text("h5")
        (out_dir / "run_info.json").write_text("{}")
        class Result:
            returncode = 0
            stderr = ""
        return Result()
    monkeypatch.setattr(kal_mod, "run_tool", mock_subp_run)

    node = kal_mod.KallistoQuant()
    tsv_out, h5_out = node.run(
        kallisto_index=str(fake_idx),
        strandedness="unstranded",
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

    fake_idx = _star_index(tmp_path / "star_index")

    import nodes.star as star_mod
    monkeypatch.setattr(star_mod, "find_tool", lambda cmd: "/usr/bin/STAR")

    def mock_run(argv, **kwargs):
        prefix = argv[argv.index("--outFileNamePrefix") + 1]
        for name, text in (("Aligned.sortedByCoord.out.bam", "BAM"), ("Aligned.toTranscriptome.out.bam", "TxBAM"),
                           ("ReadsPerGene.out.tab", "GENE"), ("SJ.out.tab", "SJ"), ("Log.final.out", "LOG")):
            Path(prefix + name).write_text(text)
        return SimpleNamespace(returncode=0, stderr="", stdout="")
    monkeypatch.setattr(star_mod, "run_tool", mock_run)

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
    import nodes.rsem as rsem_mod
    import nodes.samtools as samtools_mod
    monkeypatch.setattr(shutil, "which", lambda cmd: f"/usr/bin/{cmd}")

    ref_dir = tmp_path / "ref"
    ref_dir.mkdir()
    for suffix in rsem_mod._REFERENCE_SUFFIXES:
        (ref_dir / f"rsem_ref{suffix}").write_text("")
    monkeypatch.setattr(rsem_mod, "find_tool", lambda cmd: f"/usr/bin/{cmd}")
    seen = []
    def mock_rsem(argv, cwd):
        seen.append(argv)
        Path(f"{argv[-1]}.genes.results").write_text("gene_id\n")
        Path(f"{argv[-1]}.isoforms.results").write_text("transcript_id\n")
    monkeypatch.setattr(rsem_mod, "_run", mock_rsem)
    genes, _ = rsem_mod.RSEMCalculateExpression().run(
        tx_bams, str(ref_dir), output_dir=str(tmp_path / "rsem"), strandedness="reverse")
    assert [Path(g).name for g in genes.split(",")] == ["s1.genes.results", "s2.genes.results"]
    assert all(a[a.index("--strandedness") + 1] == "reverse" for a in seen)

    def mock_samtools(argv, cwd, sid, target):
        if argv[1] == "sort":
            Path(argv[argv.index("-o") + 1]).write_text("BAM")
    monkeypatch.setattr(samtools_mod, "_run", mock_samtools)
    (sorted_bams,) = samtools_mod.SamtoolsSort().run(genome_bams, str(tmp_path / "sorted"))
    assert len(set(sorted_bams.split(","))) == 2


def test_rsem_rejects_implicit_strandedness():
    from nodes.rsem import _rsem_strandedness
    assert _rsem_strandedness("ISR") == "reverse"
    assert _rsem_strandedness("unstranded") == "none"
    with pytest.raises(ValueError, match="must be explicit"):
        _rsem_strandedness("auto")


def test_bedtools_scale_factors_must_match_bam_count(tmp_path):
    from nodes.bedtools import BedtoolsGenomeCoverage
    _, genome_bams = _star_like_outputs(tmp_path)
    factors = tmp_path / "factors.txt"
    factors.write_text("1.0\n")
    with pytest.raises(ValueError, match="expected 2 values"):
        BedtoolsGenomeCoverage().run(genome_bams, str(tmp_path / "cov"), scale_factors=str(factors))


def test_bedtools_negates_only_the_requested_strand(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import nodes.bedtools as bt
    _, genome_bams = _star_like_outputs(tmp_path)
    monkeypatch.setattr(bt, "find_tool", lambda _: "/unused/bedtools")
    def fake(argv, **kwargs):
        factor = float(argv[argv.index("-scale") + 1])
        kwargs["stdout"].write(f"I\t0\t10\t{2.5 * factor}\nI\t10\t20\t0\n")
        return SimpleNamespace(returncode=0, stderr="")
    monkeypatch.setattr(bt, "run_tool", fake)
    fwd, rev = bt.BedtoolsGenomeCoverage().run(genome_bams, str(tmp_path / "cov"), split_strands=True, negate_strand="+")
    assert Path(fwd.split(",")[0]).read_text() == "I\t0\t10\t-2.5\nI\t10\t20\t0\n"
    assert Path(rev.split(",")[0]).read_text() == "I\t0\t10\t2.5\nI\t10\t20\t0\n"


def test_tximport_reads_rsem_genes_results_as_raw_counts(tmp_path):
    header = "gene_id\ttranscript_id(s)\tlength\teffective_length\texpected_count\tTPM\tFPKM\n"
    for sid, (a, b) in {"s1": ("10.00", "0.00"), "s2": ("3.50", "0.00")}.items():
        (tmp_path / f"{sid}.genes.results").write_text(
            header + f"YAL001C\tT1\t300\t200\t{a}\t5.0\t5.0\nYAL_TINY\tT2\t50\t0.00\t{b}\t0.0\t0.0\n")
    files = ",".join(str(tmp_path / f"{s}.genes.results") for s in ("s1", "s2"))
    counts, _, _ = Tximport().run(files, str(tmp_path / "tx"), counts_from_abundance="no")
    df = pd.read_csv(counts, sep="\t", index_col=0)
    assert list(df.columns) == ["s1", "s2"]
    assert df.loc["YAL001C"].tolist() == [10.0, 3.5]
    assert df.loc["YAL_TINY"].tolist() == [0.0, 0.0]  # effective_length 0 kept as zero row


def test_bedtools_scale_factors_by_sample_name(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import nodes.bedtools as bt
    bams = []
    for sid in ("s2", "s1"):
        p = tmp_path / f"{sid}.filtered.bam"
        p.write_text("BAM")
        bams.append(str(p))
    monkeypatch.setattr(bt, "find_tool", lambda _: "/unused/bedtools")
    seen = []
    def fake(argv, **kwargs):
        seen.append(argv)
        kwargs["stdout"].write("I\t0\t1\t1\n")
        return SimpleNamespace(returncode=0, stderr="")
    monkeypatch.setattr(bt, "run_tool", fake)
    scale_file = tmp_path / "scales.tsv"
    scale_file.write_text("s1\t0.25\ns2\t4.0\n")
    bt.BedtoolsGenomeCoverage().run(",".join(bams), str(tmp_path / "cov"), strand="unstranded", scale_factors=str(scale_file))
    assert [a[a.index("-scale") + 1] for a in seen] == ["4.0", "0.25"]
    scale_file.write_text("s1\t0.5\n")
    with pytest.raises(ValueError, match="no value for samples"):
        bt.BedtoolsGenomeCoverage().run(",".join(bams), str(tmp_path / "cov2"), scale_factors=str(scale_file))


def test_deseq2_failure_suggests_fix_instead_of_switching_method():
    from nodes.deseq2 import DESeq2, _failure_hint
    hint = _failure_hint("Error: all gene-wise dispersion estimates are within 2 orders of magnitude", "parametric")
    assert "No fit_type avoids this check" in hint
    with pytest.raises(ValueError, match="fit_type must be"):
        DESeq2().run("c.csv", "m.csv", fit_type='mean"); system("x')


def test_run_per_sample_overlaps_keeps_order_and_stops_after_failure():
    import threading
    import time
    from nodes.common import run_per_sample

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
    idx = _salmon_index(tmp_path / "idx")
    import nodes.salmon as salmon_mod
    monkeypatch.setattr(salmon_mod, "find_tool", lambda cmd: "/usr/bin/salmon")

    def fake_run(argv, **kw):
        target = Path(argv[argv.index("-o") + 1])
        target.mkdir(parents=True, exist_ok=True)
        (target / "quant.sf").write_text(f"Name\n{target.name}\n")
        return SimpleNamespace(returncode=0, stderr="")
    monkeypatch.setattr(salmon_mod, "run_tool", fake_run)

    seq, _ = salmon_mod.SalmonQuantReads().run(str(idx), str(reads), str(tmp_path / "seq"), strandedness="unstranded")
    par, _ = salmon_mod.SalmonQuantReads().run(str(idx), str(reads), str(tmp_path / "par"),
                                               strandedness="unstranded", max_parallel=4)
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
    idx = _star_index(tmp_path / "idx")
    import nodes.star as star_mod
    monkeypatch.setattr(star_mod, "find_tool", lambda cmd: "/usr/bin/STAR")

    def fake_run(argv, **kw):
        prefix = argv[argv.index("--outFileNamePrefix") + 1]
        sid = Path(prefix).parent.name
        for name in ("Aligned.sortedByCoord.out.bam", "SJ.out.tab", "Log.final.out"):
            Path(prefix + name).write_text(sid)
        return SimpleNamespace(returncode=0, stderr="", stdout="")
    monkeypatch.setattr(star_mod, "run_tool", fake_run)

    seq = star_mod.STARAlignReads().run(str(idx), str(reads), str(tmp_path / "seq"))
    par = star_mod.STARAlignReads().run(str(idx), str(reads), str(tmp_path / "par"), max_parallel=4)
    assert [Path(p).parent.name for p in par[0].split(",")] == ["a", "b", "c", "d"]
    assert [Path(p).read_text() for p in par[4].split(",")] == [Path(p).read_text() for p in seq[4].split(",")]
    assert par[1] == ",,,"  # absent outputs keep their slot


def test_deseq2_covariate_design_and_missing_condition(tmp_path):
    from nodes.deseq2 import DESeq2, _find_rscript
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
    assert json.loads(Path(summary).read_text())["design"] == "~ cell + dex"
    res = pd.read_csv(res_csv, index_col="gene_id")
    assert (res.loc[[f"G{g}" for g in range(10)], "log2FoldChange"] > 1).all()
    assert len(Path(scales).read_text().splitlines()) == 8  # one "sample<TAB>scale" line each

    with pytest.raises(ValueError, match="condition_col 'treatment' not in metadata"):
        DESeq2().run(str(counts), str(meta), str(tmp_path / "out2"), condition_col="treatment")


def test_preseq_passes_seg_len_and_puts_options_before_the_bam(tmp_path, monkeypatch):
    import subprocess
    import nodes.preseq as preseq_mod
    bam = tmp_path / "s.bam"
    bam.write_text("BAM")
    monkeypatch.setattr(preseq_mod, "find_tool", lambda cmd: "/usr/bin/preseq")
    seen = []

    def fake_run(argv, **kw):
        seen.append(argv)
        Path(argv[argv.index("-o") + 1]).write_text("TOTAL_READS\tEXPECTED_DISTINCT\n1\t1\n")
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(preseq_mod, "run_tool", fake_run)
    preseq_mod.Preseq().run(str(bam), str(tmp_path / "out"), paired_end="single", seg_len=100_000_000, extra_command="-seed 1")
    argv = seen[0]
    assert argv[argv.index("-seg_len") + 1] == "100000000"
    assert argv[-1] == str(bam) and argv.index("-seed") < len(argv) - 1


def test_stringtie_star_bams_get_separate_outputs(tmp_path, monkeypatch):
    import subprocess
    import nodes.stringtie as st
    bams = []
    for run in ("r1", "r2"):
        d = tmp_path / "STARAlignReads" / run
        d.mkdir(parents=True)
        (d / "Aligned.sortedByCoord.out.bam").write_text(run)
        bams.append(str(d / "Aligned.sortedByCoord.out.bam"))
    monkeypatch.setattr(st, "find_tool", lambda cmd: "/unused/stringtie")

    def fake_run(argv, **kwargs):
        for flag in ("-o", "-A"):
            Path(argv[argv.index(flag) + 1]).write_text(Path(argv[1]).read_text())
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(st, "run_tool", fake_run)

    gtfs, abundances = st.StringTie().run(",".join(bams), str(tmp_path / "out"),
                                          strandedness="unstranded", max_parallel=2)
    for port in (gtfs, abundances):
        assert [Path(p).read_text() for p in port.split(",")] == ["r1", "r2"]


def test_common_sample_names_preserve_dots_and_illumina_tags(tmp_path):
    from nodes.common import discover_samples, resolve_paired_inputs, resolve_single_inputs, sample_name

    # Dotted sample names and numeric suffixes remain distinct across FASTQ and BAM stages.
    for name in (
        "Patient1.pre_R1.fastq.gz",
        "Patient1.pre_R2.fastq.gz",
        "Patient1.post_R1.fastq.gz",
        "Patient1.post_R2.fastq.gz",
        "Sample_1_R1.fastq.gz",
        "Sample_1_R2.fastq.gz",
        "Sample_2_R1.fastq.gz",
        "Sample_2_R2.fastq.gz",
        "z.filtered.R1.fastq.gz",
    ):
        (tmp_path / name).touch()
    for name in (
        "WT.rep1.sorted.bam",
        "WT.rep2.sorted.bam",
        "Rep_1.sorted.bam",
        "Rep_2.sorted.bam",
        "z.aligned.sam",
    ):
        (tmp_path / name).touch()

    assert sample_name(tmp_path / "Patient1.pre_R1.fastq.gz") == "Patient1.pre"
    assert sample_name(tmp_path / "Patient1.post_R1.fastq.gz") == "Patient1.post"
    assert sample_name(tmp_path / "Sample_1_R1.fastq.gz") == "Sample_1"
    assert sample_name(tmp_path / "Sample_2_R1.fastq.gz") == "Sample_2"
    assert sample_name(tmp_path / "z.filtered.R1.fastq.gz") == "z"
    assert sample_name(tmp_path / "WT.rep1.sorted.bam") == "WT.rep1"
    assert sample_name(tmp_path / "WT.rep2.sorted.bam") == "WT.rep2"
    assert sample_name(tmp_path / "Rep_1.sorted.bam") == "Rep_1"
    assert sample_name(tmp_path / "Rep_2.sorted.bam") == "Rep_2"
    assert sample_name(tmp_path / "z.aligned.sam") == "z"

    paired = resolve_paired_inputs(
        f"{tmp_path / 'Patient1.pre_R1.fastq.gz'},{tmp_path / 'Patient1.post_R1.fastq.gz'}",
        f"{tmp_path / 'Patient1.pre_R2.fastq.gz'},{tmp_path / 'Patient1.post_R2.fastq.gz'}",
    )
    assert [sid for sid, _, _ in paired] == ["Patient1.pre", "Patient1.post"]

    bam_samples = resolve_single_inputs(
        f"{tmp_path / 'WT.rep1.sorted.bam'},{tmp_path / 'WT.rep2.sorted.bam'}",
        "input_bam",
        (".bam",),
    )
    assert [sid for sid, _ in bam_samples] == ["WT.rep1", "WT.rep2"]

    illumina_dir = tmp_path / "illumina"
    illumina_dir.mkdir()
    r1 = illumina_dir / "SampleA_S1_L001_R1_001.fastq.gz"
    r2 = illumina_dir / "SampleA_S1_L001_R2_001.fastq.gz"
    r1.touch()
    r2.touch()

    assert discover_samples(str(r1), str(r2)) == [("SampleA", r1.resolve(), r2.resolve())]
    assert discover_samples(str(illumina_dir)) == [("SampleA", r1.resolve(), r2.resolve())]


def test_common_resolve_output_dir_isolates_repeated_nodes(tmp_path, monkeypatch):
    import sys
    from nodes.common import resolve_output_dir

    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_output_directory=lambda: str(tmp_path)))

    out1 = resolve_output_dir("", "Fastp")
    assert out1 == (tmp_path / "Fastp").resolve()
    (out1 / "commands.jsonl").write_text("{}\n", encoding="utf-8")

    out2 = resolve_output_dir("", "Fastp")
    assert out2 == (tmp_path / "Fastp_2").resolve()
    (out2 / "Fastp.summary.json").write_text("{}\n", encoding="utf-8")

    out3 = resolve_output_dir("", "Fastp")
    assert out3 == (tmp_path / "Fastp_3").resolve()


def test_common_extra_command_ignores_widget_duplicates(tmp_path, monkeypatch):
    import subprocess
    from nodes import common

    extra = common.safe_extra_tokens("-o /tmp/bad -t 16 --shift -75 --keep-dup all --custom-flag", {"-o"})
    assert [str(t) for t in extra] == ["-t", "16", "--shift", "-75", "--keep-dup", "all", "--custom-flag"]

    seen = []

    def fake_run(argv, **kwargs):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(common, "run_tool", fake_run)
    argv = ["/bin/tool", "--reads", "r1.fq", "--reads", "r2.fq", "-t", "4", "--keep-dup", "1", *extra, "pos.bam"]
    common.run_checked_command(argv, tmp_path, "tool")

    assert seen[0] == [
        "/bin/tool",
        "--reads", "r1.fq",
        "--reads", "r2.fq",
        "-t", "4",
        "--keep-dup", "1",
        "--shift", "-75",
        "--custom-flag",
        "pos.bam",
    ]
    recorded = json.loads((tmp_path / "commands.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert recorded["argv"] == seen[0]


def test_scan_directory_priority_fallback_and_hidden_filtering(tmp_path):
    from nodes.common import scan_directory

    exts = (".fastq", ".fastq.gz")
    # Hidden files/dirs are ignored; top-level non-hidden match wins over nested subdir.
    flat = tmp_path / "flat"
    nested = flat / "nested"
    hidden_dir = flat / ".hidden"
    nested.mkdir(parents=True)
    hidden_dir.mkdir(parents=True)
    (flat / "._apple.fastq.gz").write_bytes(b"")
    (hidden_dir / "secret.fastq.gz").write_bytes(b"")
    (flat / "notes.txt").write_text("ignore", encoding="utf-8")
    (flat / "top_b.fastq.gz").write_bytes(b"")
    (flat / "top_a.fastq.gz").write_bytes(b"")
    (nested / "deep.fastq.gz").write_bytes(b"")

    assert [p.name for p in scan_directory(flat, exts)] == ["top_a.fastq.gz", "top_b.fastq.gz"]

    # When no matching files exist at top level, recurse into non-hidden subdirectories.
    sub_only = tmp_path / "sub_only"
    (sub_only / "sub1").mkdir(parents=True)
    (sub_only / ".git").mkdir(parents=True)
    (sub_only / ".git" / "ignored.fastq").write_text("@r\nA\n+\nI\n", encoding="utf-8")
    (sub_only / "readme.md").write_text("hi", encoding="utf-8")
    (sub_only / "sub1" / "child.fastq").write_text("@r\nA\n+\nI\n", encoding="utf-8")
    assert [p.name for p in scan_directory(sub_only, exts)] == ["child.fastq"]


def test_discover_samples_dual_rnaseq_and_same_dir_pairing(tmp_path):
    from nodes.common import discover_samples, resolve_paired_inputs
    from nodes.preprocessing import fastp

    dual_dir = tmp_path / "dual"
    dual_dir.mkdir()
    for i in range(1, 5):
        (dual_dir / f"dual_s{i}_R1.fastq.gz").write_bytes(b"")
        (dual_dir / f"dual_s{i}_R2.fastq.gz").write_bytes(b"")
    (dual_dir / "._dual_s1_R1.fastq.gz").write_bytes(b"")
    (dual_dir / "README.txt").write_text("meta", encoding="utf-8")

    ds = discover_samples(str(dual_dir), extensions=(".fastq.gz",))
    assert [(sid, fwd.name, rev.name if rev else None) for sid, fwd, rev in ds] == [
        (f"dual_s{i}", f"dual_s{i}_R1.fastq.gz", f"dual_s{i}_R2.fastq.gz") for i in range(1, 5)
    ]

    # Passing the same folder as read1 and read2 auto-pairs R1/R2 instead of cartesian/self pairing.
    rp = resolve_paired_inputs(str(dual_dir), str(dual_dir))
    assert [(sid, fwd.name, rev.name if rev else None) for sid, fwd, rev in rp] == [
        (f"dual_s{i}", f"dual_s{i}_R1.fastq.gz", f"dual_s{i}_R2.fastq.gz") for i in range(1, 5)
    ]

    fp = fastp._samples(str(dual_dir), str(dual_dir))
    assert [(sid, fwd.name, rev.name if rev else None) for sid, fwd, rev in fp] == [
        (f"dual_s{i}", f"dual_s{i}_R1.fastq.gz", f"dual_s{i}_R2.fastq.gz") for i in range(1, 5)
    ]

    # Single-end folder with same-dir rev or empty rev still discovers cleanly without fake mates.
    se_dir = tmp_path / "se"
    se_dir.mkdir()
    (se_dir / "sampleA_R1.fastq.gz").write_bytes(b"")
    fp_se = fastp._samples(str(se_dir), "")
    assert [(sid, fwd.name, rev) for sid, fwd, rev in fp_se] == [
        ("sampleA", "sampleA_R1.fastq.gz", None)
    ]


def test_minimap2_resolve_reads_mixed_and_fasta_modes(tmp_path):
    from nodes.alignment import minimap2

    # Mixed dir with FASTQ reads + reference FASTA prefers FASTQ reads only.
    mixed = tmp_path / "mixed"
    mixed.mkdir()
    ref = mixed / "genome.fasta"
    ref.write_text(">chr1\nACGT\n", encoding="utf-8")
    fq = mixed / "isoseq.fastq.gz"
    fq.write_bytes(b"")

    res_mixed = minimap2._resolve_reads(str(mixed), "", ref)
    assert [(sid, fwd.name, rev) for sid, fwd, rev in res_mixed] == [
        ("isoseq", "isoseq.fastq.gz", None)
    ]

    # Explicit FASTA file for self-alignment still resolves as expected.
    res_self = minimap2._resolve_reads(str(ref), "", ref)
    assert [(sid, fwd.name, rev) for sid, fwd, rev in res_self] == [
        ("genome", "genome.fasta", None)
    ]

    # FASTA-only reads directory resolves all FASTA reads when no FASTQ files exist.
    fa_reads = tmp_path / "fa_reads"
    fa_reads.mkdir()
    (fa_reads / "tx1.fasta").write_text(">t1\nACGT\n", encoding="utf-8")
    (fa_reads / "tx2.fasta").write_text(">t2\nTGCA\n", encoding="utf-8")
    res_fa = minimap2._resolve_reads(str(fa_reads), "", ref)
    assert [(sid, fwd.name, rev) for sid, fwd, rev in res_fa] == [
        ("tx1", "tx1.fasta", None),
        ("tx2", "tx2.fasta", None),
    ]

