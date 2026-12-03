"""Offline tests verifying Phase 1 correctness, safety, and execution contracts."""

from __future__ import annotations

import gzip
import json
import os
import struct
import sys
import threading
import time
from pathlib import Path

import pytest

from nodes import NODE_CLASS_MAPPINGS
import nodes.common as common
from bioflow.runtime import command_runner
from bioflow.runtime.artifacts import is_probable_path, get_run_output_dir


# ---------------------------------------------------------------------------
# 1. Multi-lane FASTQ handling
# ---------------------------------------------------------------------------


def _write_gz(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wb") as fh:
        fh.write(payload)


def test_discover_samples_multilane_modes(tmp_path: Path):
    fq_dir = tmp_path / "fastqs"
    _write_gz(fq_dir / "SampleA_S1_L001_R1_001.fastq.gz", b"@r1_l1\nACGT\n+\nIIII\n")
    _write_gz(fq_dir / "SampleA_S1_L001_R2_001.fastq.gz", b"@r2_l1\nTGCA\n+\nIIII\n")
    _write_gz(fq_dir / "SampleA_S1_L002_R1_001.fastq.gz", b"@r1_l2\nGGGG\n+\nIIII\n")
    _write_gz(fq_dir / "SampleA_S1_L002_R2_001.fastq.gz", b"@r2_l2\nCCCC\n+\nIIII\n")

    # error mode refuses collapsing multiple lanes
    with pytest.raises(ValueError, match="Multiple Illumina lanes detected"):
        common.discover_samples(str(fq_dir), lane_mode="error")

    # separate mode preserves distinct lane sample IDs
    sep = common.discover_samples(str(fq_dir), lane_mode="separate")
    assert len(sep) == 2
    assert {s[0] for s in sep} == {"SampleA_L001", "SampleA_L002"}

    # merge mode concatenates into merge_dir
    out_dir = tmp_path / "merged_fastqs"
    merged = common.discover_samples(str(fq_dir), lane_mode="merge", merge_dir=out_dir)
    assert len(merged) == 1
    sid, r1_merged, r2_merged = merged[0]
    assert sid == "SampleA"
    assert r1_merged.parent == out_dir
    with gzip.open(r1_merged, "rb") as f1:
        data1 = f1.read()
    with gzip.open(r2_merged, "rb") as f2:
        data2 = f2.read()
    assert b"@r1_l1" in data1 and b"@r1_l2" in data1
    assert b"@r2_l1" in data2 and b"@r2_l2" in data2


def test_discover_samples_multilane_mismatch_raises(tmp_path: Path):
    fq_dir = tmp_path / "fastqs_mismatch"
    _write_gz(fq_dir / "SampleB_L001_R1.fastq.gz", b"@a\nACGT\n+\nIIII\n")
    _write_gz(fq_dir / "SampleB_L002_R1.fastq.gz", b"@b\nACGT\n+\nIIII\n")
    _write_gz(fq_dir / "SampleB_L001_R2.fastq.gz", b"@c\nTGCA\n+\nIIII\n")

    with pytest.raises(ValueError, match="Mismatched"):
        common.discover_samples(str(fq_dir), lane_mode="merge", merge_dir=tmp_path / "out")


# ---------------------------------------------------------------------------
# 2. Synthetic fallback removals & honest pre-flight failures
# ---------------------------------------------------------------------------


def test_gseapy_rejects_ensembl_majority_without_synthetic_gmt(tmp_path: Path, monkeypatch):
    import nodes.differential_expression.gseapy as gsea_mod

    monkeypatch.setattr(gsea_mod, "require_tool", lambda *a, **kw: "python3")
    rnk = tmp_path / "ensembl.rnk"
    rnk.write_text("\n".join(f"ENSG{10000000000 + i}\t{3.0 - i * 0.1}" for i in range(25)) + "\n")

    node = NODE_CLASS_MAPPINGS["GSEAPathway"]()
    with pytest.raises(ValueError, match="Ensembl"):
        node.run(str(rnk), gene_sets="KEGG_2021_Human", output_dir=str(tmp_path / "out"))

    assert not (tmp_path / "out" / "fallback_pathways.gmt").exists()


def test_mafft_and_fasttree_skip_insufficient_sequences_without_fakes(tmp_path: Path, monkeypatch):
    import nodes.alignment.msa as msa_mod
    import nodes.metagenomics.phylogenetics as phylo_mod

    monkeypatch.setattr(msa_mod, "require_tool", lambda *a, **kw: pytest.fail("mafft must not be called for <2 seqs"))
    monkeypatch.setattr(phylo_mod, "require_tool", lambda *a, **kw: pytest.fail("FastTree must not be called for <3 seqs"))

    one_seq = tmp_path / "one.fasta"
    one_seq.write_text(">seq1\nACGTACGT\n")
    mafft_out = tmp_path / "mafft_out"
    res_mafft = NODE_CLASS_MAPPINGS["MafftAlign"]().run(str(one_seq), output_dir=str(mafft_out))
    assert Path(res_mafft[0]).read_text() == ">seq1\nACGTACGT\n"
    mafft_status = json.loads((mafft_out / "status.json").read_text())
    assert mafft_status["status"] == "WARN" and mafft_status["skipped"] is True

    two_seqs = tmp_path / "two.aln.fasta"
    two_seqs.write_text(">seq1\nACGT\n>seq2\nACGA\n")
    ft_out = tmp_path / "ft_out"
    res_ft = NODE_CLASS_MAPPINGS["FastTreePhylogeny"]().run(str(two_seqs), output_dir=str(ft_out))
    assert Path(res_ft[0]).read_text().startswith("# WARN:")
    ft_status = json.loads((ft_out / "status.json").read_text())
    assert ft_status["status"] == "WARN" and ft_status["skipped"] is True


def test_humann_and_qualimap_no_silent_fallbacks():
    h_spec = NODE_CLASS_MAPPINGS["HumannPathway"].INPUT_TYPES()
    assert h_spec["optional"]["bypass_prescreen"][1]["default"] is False

    q_spec = NODE_CLASS_MAPPINGS["QualimapRNASeq"].INPUT_TYPES()
    assert q_spec["optional"]["paired_end"][0] == ["auto", "paired", "single"]
    assert q_spec["optional"]["paired_end"][1]["default"] == "auto"

    import nodes.qc.qualimap as q_mod

    before_opt = os.environ.get("JAVA_TOOL_OPTIONS")
    env_copy = q_mod._qualimap_headless_env()
    assert "-Djava.awt.headless=true" in env_copy["JAVA_TOOL_OPTIONS"]
    assert os.environ.get("JAVA_TOOL_OPTIONS") == before_opt


def test_ampliseq_no_synthetic_asv_insertion():
    import nodes.metagenomics.ampliseq_tools as amp_mod

    src = Path(amp_mod.__file__).read_text(encoding="utf-8")
    assert "synthetic" not in src.lower()


# ---------------------------------------------------------------------------
# 3. Somatic calling normalization & BAM SM parsing
# ---------------------------------------------------------------------------


def test_somatic_nodes_and_workflow_wiring():
    m2_spec = NODE_CLASS_MAPPINGS["GatkMutect2"].INPUT_TYPES()
    opt = m2_spec["optional"]
    for req_opt in (
        "normal_sample_name",
        "germline_resource_vcf",
        "panel_of_normals_vcf",
        "intervals_bed",
        "pair_map_json",
        "allow_shared_normal",
    ):
        assert req_opt in opt
    assert "mutect_stats" in NODE_CLASS_MAPPINGS["GatkMutect2"].RETURN_NAMES
    assert "f1r2_tar_gz" in NODE_CLASS_MAPPINGS["GatkMutect2"].RETURN_NAMES

    assert "GatkFilterMutectCalls" in NODE_CLASS_MAPPINGS
    st_opt = NODE_CLASS_MAPPINGS["StrelkaSomatic"].INPUT_TYPES()["optional"]
    assert "pair_map_json" in st_opt and "allow_shared_normal" in st_opt

    wf = json.loads(Path("workflows/nfcore_sarek_somatic.json").read_text(encoding="utf-8"))
    types = {n["type"] for n in wf["nodes"]}
    assert "GatkFilterMutectCalls" in types
    assert "GatkVariantFiltration" not in types


def test_extract_bam_sample_names_header_guard(tmp_path: Path):
    from nodes.result_inspector import extract_bam_sample_names

    header_txt = b"@HD\tVN:1.6\n@SQ\tSN:chr1\tLN:100\n@RG\tID:rg1\tSM:TUMOR_01\n@RG\tID:rg2\tSM:NORMAL_01\n"
    raw_bam = b"BAM\x01" + struct.pack("<i", len(header_txt)) + header_txt + struct.pack("<i", 0)
    bam_path = tmp_path / "test.bam"
    with gzip.open(bam_path, "wb") as fh:
        fh.write(raw_bam)

    assert extract_bam_sample_names(bam_path) == ["TUMOR_01", "NORMAL_01"]

    corrupt_bam = tmp_path / "corrupt.bam"
    with gzip.open(corrupt_bam, "wb") as fh:
        fh.write(b"BAM\x01" + struct.pack("<i", 128 * 1024 * 1024))
    assert extract_bam_sample_names(corrupt_bam) == []


# ---------------------------------------------------------------------------
# 4. CATEGORY normalization
# ---------------------------------------------------------------------------


def test_categories_are_normalized():
    cats = {getattr(c, "CATEGORY", "") for c in NODE_CLASS_MAPPINGS.values()}
    assert all(c.startswith("ComfyBIO/") for c in cats)
    assert len(cats) in (13, 14)
    for bad in ("ComfyBIO/DE", "ComfyBIO/QC", "ComfyBIO/Align", "ComfyBIO/Alignment", "ComfyBIO/Quant"):
        assert bad not in cats


# ---------------------------------------------------------------------------
# 5. PGID interrupt, enhanced SHA-256 disk cache, and batch checkpointing
# ---------------------------------------------------------------------------


def test_run_tool_pgid_cancellation_terminates_child_group(tmp_path: Path):
    pid_file = tmp_path / "child.pid"
    script = (
        "import os, pathlib, time; "
        f"pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid())); "
        "time.sleep(30)"
    )

    ev = threading.Event()
    tok = common._CANCEL_EVENT.set(ev)

    def cancel_soon():
        deadline = time.monotonic() + 5.0
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        ev.set()

    t = threading.Thread(target=cancel_soon, daemon=True)
    t.start()
    try:
        with pytest.raises(common.ComfyBioInterruptedError):
            common.run_tool([sys.executable, "-c", script], cwd=tmp_path)
    finally:
        common._CANCEL_EVENT.reset(tok)
        t.join(timeout=2)


def test_explicit_output_dir_cache_hit_and_env_invalidation(tmp_path: Path):
    class DummyNode:
        CATEGORY = "ComfyBIO/Quality Control"

        def run(self, reads="", output_dir=""):
            return (output_dir,)

    out_dir = tmp_path / "explicit_out"
    out_dir.mkdir()
    artifact = out_dir / "result.txt"
    artifact.write_text("ok")

    node_obj = DummyNode()
    kwargs = {"reads": "a.fastq", "output_dir": str(out_dir)}
    with command_runner.scoped_workflow_env("env_A"):
        key_a, explicit_dir, enabled = common._compute_disk_cache_key(DummyNode, DummyNode.run, node_obj, (), kwargs)
        assert enabled and key_a and explicit_dir == out_dir.resolve()
        common._write_disk_cache(out_dir, "DummyNode", key_a, (str(artifact),))
        hit = common._find_disk_cache_hit(tmp_path, "DummyNode", key_a, explicit_dir=explicit_dir)
        assert hit is not None
        assert hit[1] == (str(artifact),)

    # Switching workflow env invalidates cache key!
    with command_runner.scoped_workflow_env("env_B"):
        key_b, _, _ = common._compute_disk_cache_key(DummyNode, DummyNode.run, node_obj, (), kwargs)
        assert key_b != key_a
        hit_b = common._find_disk_cache_hit(tmp_path, "DummyNode", key_b, explicit_dir=explicit_dir)
        assert hit_b is None

    assert not is_probable_path("0.05")
    with pytest.raises(ValueError, match="invalid path segment"):
        get_run_output_dir(tmp_path, "../../etc")


def test_run_per_sample_batch_checkpoint_resumes_only_remaining(tmp_path: Path):
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    out_dir = tmp_path / "batch_out"
    out_dir.mkdir()
    seen: list[str] = []
    fail_once = {"s2": True}

    samples = []
    for sid in ("s1", "s2", "s3"):
        fp = in_dir / f"{sid}.fastq"
        fp.write_text(f"@{sid}\nACGT\n+\nIIII\n")
        samples.append((sid, fp, None))

    def worker(sample):
        sample_id = sample[0]
        seen.append(sample_id)
        if sample_id == "s2" and fail_once["s2"]:
            fail_once["s2"] = False
            raise RuntimeError("transient error")
        p = out_dir / f"{sample_id}.txt"
        p.write_text(sample_id)
        return str(p)

    with pytest.raises(RuntimeError, match="transient error"):
        common.run_per_sample(worker, samples, max_parallel=1, checkpoint_dir=out_dir)

    ckpt_file = out_dir / ".comfybio_batch_state.json"
    assert ckpt_file.is_file()
    ckpt = json.loads(ckpt_file.read_text())
    assert ckpt["samples"]["s1"]["status"] == "DONE"
    assert ckpt["samples"]["s2"]["status"] == "FAILED"

    seen.clear()
    results = common.run_per_sample(worker, samples, max_parallel=1, checkpoint_dir=out_dir)
    assert "s1" not in seen  # resumed from checkpoint!
    assert "s2" in seen and "s3" in seen
    assert [Path(r).stem for r in results] == ["s1", "s2", "s3"]
