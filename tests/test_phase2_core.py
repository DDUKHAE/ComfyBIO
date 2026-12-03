"""Offline tests for Phase 2 Inputs stage, 5 bridge nodes, domain upgrades, and error diagnostics."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from nodes import NODE_CLASS_MAPPINGS
import nodes.common as common
from bioflow.runtime.diagnostics import diagnose_error


def test_project_workspace_isolation_and_resource_guards(tmp_path: Path):
    ws_node = NODE_CLASS_MAPPINGS["ProjectWorkspace"]()
    cfg_json, run_dir = ws_node.run(
        project_name="cohort_x",
        run_id="run_01",
        base_output_dir=str(tmp_path),
        total_cpu_budget=8,
        max_memory_gb=32,
        java_xmx_gb=12,
        gpu_device="0",
        backend="conda",
    )
    run_path = Path(run_dir)
    assert run_path.is_dir()
    assert run_path == (tmp_path / "cohort_x" / "run_01").resolve()
    assert (run_path / ".comfybio_workspace.json").is_file()
    cfg = json.loads(cfg_json)
    assert cfg["total_cpu_budget"] == 8 and cfg["java_xmx_gb"] == 12

    # Resource guards: thread clamp & JVM/GPU env injection
    def dummy_fn(self, threads=16, max_parallel=4):
        return (threads,)

    args, kwargs = common._apply_workspace_thread_guard(dummy_fn, None, (), {"threads": 16, "max_parallel": 4}, cfg)
    assert kwargs["threads"] == 2  # floor(8 / 4)

    env: dict[str, str] = {}
    with common.scoped_workspace(cfg):
        common._inject_workspace_env(["gatk", "Mutect2"], env)
        assert "-Xmx12g" in env["JAVA_TOOL_OPTIONS"]
        common._inject_workspace_env(["colabfold_batch", "a.fa", "out"], env)
        assert env["CUDA_VISIBLE_DEVICES"] == "0"


def test_reference_bundle_and_gtf_to_tx2gene_and_gene_mapper(tmp_path: Path):
    gtf = tmp_path / "test.gtf"
    gtf.write_text(
        'chr1\tENSEMBL\texon\t1\t100\t.\t+\t.\tgene_id "ENSG00000141510.12"; transcript_id "ENST00000269305.8"; gene_name "TP53"; gene_biotype "protein_coding";\n'
        'chr1\tENSEMBL\texon\t200\t300\t.\t+\t.\tgene_id "ENSG00000136997.4"; transcript_id "ENST00000377970.2"; gene_name "MYC"; gene_biotype "protein_coding";\n'
        'chr1\tENSEMBL\texon\t400\t500\t.\t+\t.\tgene_id "ENSG00000999999.1"; transcript_id "ENST00000999999.1"; gene_name "TP53"; gene_biotype "protein_coding";\n',
        encoding="utf-8",
    )
    tx_res = NODE_CLASS_MAPPINGS["GtfToTx2Gene"]().run(str(gtf), strip_version=True, include_gene_name=True, output_dir=str(tmp_path / "txg"))
    tx2gene_txt = Path(tx_res[0]).read_text()
    assert "ENST00000269305\tENSG00000141510" in tx2gene_txt

    ref_res = NODE_CLASS_MAPPINGS["ReferenceBundle"]().run(
        preset="custom",
        gtf_file=str(gtf),
        auto_tx2gene=True,
        output_dir=str(tmp_path / "ref"),
    )
    assert Path(ref_res[6]).is_file()

    deg_csv = tmp_path / "deg.csv"
    deg_csv.write_text(
        "gene_id,log2FoldChange,stat,padj\n"
        "ENSG00000141510.12,2.5,8.2,1e-6\n"
        "ENSG00000999999.1,0.1,0.5,0.8\n"
        "ENSG00000136997.4,-1.8,-4.1,1e-3\n",
        encoding="utf-8",
    )
    mapped_res = NODE_CLASS_MAPPINGS["GeneIdMapper"]().run(
        str(deg_csv),
        tx_res[1],
        duplicate_policy="keep_highest_stat",
        output_dir=str(tmp_path / "mapped"),
    )
    mapped_text = Path(mapped_res[0]).read_text()
    assert "TP53,2.5,8.2,1e-06" in mapped_text or "TP53,2.5,8.2,1e-6" in mapped_text
    assert "8.2" in mapped_text and "0.5" not in mapped_text  # kept highest stat TP53
    assert "MYC" in mapped_text


def test_samplesheet_somatic_and_chip_pair_maps_and_lane_merge(tmp_path: Path):
    fq_dir = tmp_path / "fq"
    fq_dir.mkdir()
    for fname in ("T1_L001_R1.fastq.gz", "T1_L002_R1.fastq.gz", "N1_L001_R1.fastq.gz"):
        with gzip.open(fq_dir / fname, "wb") as fh:
            fh.write(f"@{fname}\nACGT\n+\nIIII\n".encode())

    # Somatic sheet with multi-lane tumor + normal
    sheet_txt = (
        "patient,sample,status,lane,fastq_1\n"
        "P1,T1,1,L001,T1_L001_R1.fastq.gz\n"
        "P1,T1,1,L002,T1_L002_R1.fastq.gz\n"
        "P1,N1,0,L001,N1_L001_R1.fastq.gz\n"
    )
    res = NODE_CLASS_MAPPINGS["SampleSheet"]().run(
        samplesheet_csv=sheet_txt,
        reads_dir=str(fq_dir),
        lane_mode="merge",
        output_dir=str(tmp_path / "ss_out"),
    )
    r1s = res[0].split(",")
    assert len(r1s) == 2
    pair_map = json.loads(Path(res[3]).read_text())
    assert pair_map == {"T1": "N1"}
    assert "merged_fastqs" in r1s[0]

    # MACS3Callpeak uses pair_map_json and rejects missing mapped control
    bam_dir = tmp_path / "bams"
    bam_dir.mkdir()
    (bam_dir / "ChIP1.bam").write_text("bam")
    (bam_dir / "InputA.bam").write_text("bam")
    with pytest.raises(ValueError, match="not among control_bam IDs"):
        NODE_CLASS_MAPPINGS["MACS3Callpeak"]().run(
            str(bam_dir / "ChIP1.bam"),
            control_bam=str(bam_dir / "InputA.bam"),
            pair_map_json='{"ChIP1": "MissingInput"}',
            output_dir=str(tmp_path / "macs_out"),
        )


def test_bridge_nodes_and_deseq2_design_validation(tmp_path: Path):
    # ConcatenateMultiFasta
    fa1 = tmp_path / "s1.consensus.fasta"
    fa2 = tmp_path / "s2.consensus.fasta"
    fa1.write_text(">contig1\nACGT\n>contig2\nGGGG\n")
    fa2.write_text(">contig1\nTTTTAAAA\n")
    cat_res = NODE_CLASS_MAPPINGS["ConcatenateMultiFasta"]().run(
        f"{fa1},{fa2}", output_dir=str(tmp_path / "cat")
    )
    cat_txt = Path(cat_res[0]).read_text()
    assert ">s1\nACGTGGGG\n>s2\nTTTTAAAA\n" == cat_txt

    # IqTreePhylogeny <3 seqs honest WARN skip
    iq_out = tmp_path / "iq"
    iq_res = NODE_CLASS_MAPPINGS["IqTreePhylogeny"]().run(cat_res[0], output_dir=str(iq_out))
    assert json.loads((iq_out / "status.json").read_text())["skipped"] is True
    assert "# WARN:" in Path(iq_res[0]).read_text()

    # BedgraphToCtss
    fwd = tmp_path / "cage.fwd.bedgraph"
    rev = tmp_path / "cage.rev.bedgraph"
    fwd.write_text("chr1\t10\t20\t5\nchr1\t10\t15\t3\n")
    rev.write_text("chr1\t30\t40\t4\n")
    ctss_res = NODE_CLASS_MAPPINGS["BedgraphToCtss"]().run(str(fwd), rev_bedgraph=str(rev), output_dir=str(tmp_path / "ctss"))
    ctss_lines = Path(ctss_res[0]).read_text().splitlines()
    assert "chr1\t+\t11\t8" in ctss_lines
    assert "chr1\t-\t40\t4" in ctss_lines

    # AnnData zero-copy & MageckCount / Scanpy upgrades presence
    for req_node in (
        "AlevinFryToH5ad",
        "CountsMatrixToH5ad",
        "MageckCount",
        "ScanpyDoubletDetect",
        "ScanpyIntegrate",
        "ScanpyRankGenes",
    ):
        assert req_node in NODE_CLASS_MAPPINGS

    assert "output_format" in NODE_CLASS_MAPPINGS["BwaMem2Align"].INPUT_TYPES()["optional"]
    assert NODE_CLASS_MAPPINGS["BwaMem2Align"].INPUT_TYPES()["optional"]["output_format"][1]["default"] == "sorted_bam"

    from nodes.differential_expression.deseq2 import _validate_design_formula

    assert _validate_design_formula("~ batch + genotype * treatment") == "~ batch + genotype * treatment"
    with pytest.raises(ValueError, match="unsafe"):
        _validate_design_formula('~ system("whoami")')


def test_diagnostics_covers_common_bioinformatics_failures():
    cases = [
        (RuntimeError("Subprocess failed (exit 137) Killed"), "ERR_OOM_KILLED"),
        (RuntimeError("Fatal error: genomeSAindexNbases 14 too large"), "ERR_STAR_SMALL_GENOME"),
        (RuntimeError("WARNING: 0 assigned reads for GTF"), "ERR_CHR_NAMING_MISMATCH"),
        (RuntimeError("sample ids must match count columns exactly"), "ERR_SAMPLE_ID_MISMATCH"),
        (RuntimeError("all gene-wise dispersion estimates are within 2 orders of magnitude"), "ERR_LOW_REPLICATES_DISPERSION"),
        (RuntimeError("No such file or directory: hash.k2d"), "ERR_MISSING_EXTERNAL_DB"),
        (RuntimeError("Ensembl gene IDs detected; Convert to Gene Symbols"), "ERR_ENSEMBL_GENE_SYMBOL_MISMATCH"),
        (RuntimeError("Multiple Illumina lanes detected for S1"), "ERR_MULTILANE_FASTQ"),
    ]
    for exc, expected_code in cases:
        diag = diagnose_error(exc, node_class="TestNode")
        assert diag["code"] == expected_code
        assert diag["suggested_fix"]
