"""Unit and fingerprint-invariance tests for all-11-domain preview plot generators."""

from pathlib import Path

from bioflow.runtime.artifacts import CACHE_IGNORE_SUFFIXES, compute_input_fingerprint, hybrid_dir_hash
from nodes.preview_plots import collect_node_previews, render_pca_svg
from nodes.registry import NODE_CLASS_MAPPINGS


def _assert_valid_svg(item: dict) -> str:
    p = Path(item["path"])
    assert p.is_file(), f"Missing preview SVG at {p}"
    svg = p.read_text(encoding="utf-8")
    assert svg.startswith("<?xml") and "<svg" in svg and "</svg>" in svg
    return svg


def test_standby_visualization_nodes_and_grouped_pca(tmp_path):
    assert NODE_CLASS_MAPPINGS["SamplePCA"].CATEGORY == "ComfyBIO/Visualization"
    assert NODE_CLASS_MAPPINGS["DeepToolsPlotProfile"].CATEGORY == "ComfyBIO/Visualization"
    assert NODE_CLASS_MAPPINGS["DeepToolsPlotHeatmap"].CATEGORY == "ComfyBIO/Visualization"
    assert "DESeq2SampleQC" not in NODE_CLASS_MAPPINGS

    de_dir = tmp_path / "deseq2_with_qc"
    de_dir.mkdir()
    pca_tsv = de_dir / "sample_pca.tsv"
    pca_tsv.write_text(
        "sample\tPC1\tPC2\tgroup\tpc1_pct\tpc2_pct\n"
        "WT_1\t-4.1\t0.8\tWT\t68.4\t19.2\n"
        "WT_2\t-3.9\t-0.7\tWT\t68.4\t19.2\n"
        "TRT_1\t4.2\t0.5\tTreated\t68.4\t19.2\n"
        "TRT_2\t3.8\t-0.6\tTreated\t68.4\t19.2\n",
        encoding="utf-8",
    )
    dist_tsv = de_dir / "sample_distance.tsv"
    dist_tsv.write_text(
        "sample\tWT_1\tWT_2\tTRT_1\tTRT_2\n"
        "WT_1\t0.0\t1.5\t8.3\t8.0\n"
        "WT_2\t1.5\t0.0\t8.2\t7.9\n"
        "TRT_1\t8.3\t8.2\t0.0\t1.2\n"
        "TRT_2\t8.0\t7.9\t1.2\t0.0\n",
        encoding="utf-8",
    )
    svg_pca = render_pca_svg(pca_tsv)
    assert "PC1 (68.4%)" in svg_pca and "PC2 (19.2%)" in svg_pca
    assert "Treated" in svg_pca and "2 groups" in svg_pca

    fp_before = compute_input_fingerprint("DESeq2", {"dir": str(de_dir)})
    _, h_before, _ = hybrid_dir_hash(de_dir, ignore_suffixes=CACHE_IGNORE_SUFFIXES)
    prevs, _ = collect_node_previews("DESeq2", (), de_dir)
    titles = {p["title"] for p in prevs}
    assert {"Sample PCA", "Sample Distance Matrix"} <= titles
    for item in prevs:
        _assert_valid_svg(item)
    assert compute_input_fingerprint("DESeq2", {"dir": str(de_dir)}) == fp_before
    _, h_after, _ = hybrid_dir_hash(de_dir, ignore_suffixes=CACHE_IGNORE_SUFFIXES)
    assert h_after == h_before


def test_all_11_domain_generators_render_valid_svgs(tmp_path):
    # 1. Transcriptomics: GSEA, SUPPA2, Ribo-TISH, Arriba
    gsea_dir = tmp_path / "gsea"
    gsea_dir.mkdir()
    (gsea_dir / "gseapy.gene_set.prerank.report.csv").write_text(
        "Name,Term,ES,NES,NOM p-val,FDR q-val\n"
        "prerank,CUSTOM_UP,0.74,1.85,0.0,0.002\n"
        "prerank,CUSTOM_DOWN,-0.61,-1.52,0.01,0.04\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("GSEAPathway", (), gsea_dir)[0][0])

    suppa_dir = tmp_path / "suppa"
    suppa_dir.mkdir()
    (suppa_dir / "suppa_psi.psi").write_text(
        "s1\n"
        "G1;A5:X:1-2:1-3:+\t0.85\n"
        "G2;SE:X:10-20:30-40:+\t0.25\n"
        "G3;RI:X:50-60:-\tnan\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("Suppa2Events", (), suppa_dir)[0][0])

    ribo_dir = tmp_path / "ribo"
    ribo_dir.mkdir()
    (ribo_dir / "ribotish_orfs.tsv").write_text(
        "Gid\tStartCodon\tTisType\nG1\tATG\tAnnotated\nG2\tCTG\tTruncated\nG3\tATG\tAnnotated\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("RiboTishPredict", (), ribo_dir)[0][0])

    arr_dir = tmp_path / "arriba"
    arr_dir.mkdir()
    (arr_dir / "fusion.arriba.tsv").write_text(
        "#gene1\tgene2\tsplit_reads1\tsplit_reads2\tdiscordant_mates\tconfidence\n"
        "BCR\tABL1\t14\t11\t8\thigh\n"
        "EML4\tALK\t5\t4\t2\tmedium\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("ArribaFusion", (), arr_dir)[0][0])

    # 2. Variant Calling & Ancient DNA: BCFtools, iVar, mapDamage, Sniffles SV
    vcf_dir = tmp_path / "bcf"
    vcf_dir.mkdir()
    (vcf_dir / "s1.bcftools_stats.txt").write_text(
        "# This file was produced by bcftools stats\n"
        "SN\t0\tnumber of records:\t20\n"
        "SN\t0\tnumber of SNPs:\t16\n"
        "SN\t0\tnumber of indels:\t4\n"
        "TSTV\t0\t10\t6\t1.67\n"
        "ST\t0\tC>T\t6\nST\t0\tG>A\t4\nST\t0\tC>A\t3\n",
        encoding="utf-8",
    )
    svg_bcf = _assert_valid_svg(collect_node_previews("BcftoolsStats", (), vcf_dir)[0][0])
    assert "Ti/Tv = 1.67" in svg_bcf

    ivar_dir = tmp_path / "ivar"
    ivar_dir.mkdir()
    (ivar_dir / "viral.ivar.tsv").write_text(
        "REGION\tPOS\tREF\tALT\tALT_FREQ\tPASS\nMN908\t241\tC\tT\t0.98\tTRUE\nMN908\t642\tA\tC\t0.04\tFALSE\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("IvarVariants", (), ivar_dir)[0][0])

    adna_dir = tmp_path / "mapdamage"
    adna_dir.mkdir()
    (adna_dir / "5pCtoT_freq.txt").write_text("pos\t5pC>T\n1\t0.21\n2\t0.10\n3\t0.04\n", encoding="utf-8")
    (adna_dir / "3pGtoA_freq.txt").write_text("pos\t3pG>A\n1\t0.18\n2\t0.08\n3\t0.03\n", encoding="utf-8")
    svg_adna = _assert_valid_svg(collect_node_previews("MapDamage2", (), adna_dir)[0][0])
    assert "mapDamage" in svg_adna

    sv_dir = tmp_path / "sniffles"
    sv_dir.mkdir()
    (sv_dir / "ont.sniffles.vcf").write_text(
        "##fileformat=VCFv4.2\n"
        "chr1\t100\t.\tA\t<INS>\t60\tPASS\tSVTYPE=INS;SVLEN=350\n"
        "chr1\t500\t.\tG\t<DEL>\t60\tPASS\tSVTYPE=DEL;SVLEN=-220\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("Sniffles2SV", (), sv_dir)[0][0])

    # 3. Epigenomics & 3D Genome & CRISPR: Peaks, HOMER, Bismark, Hi-C Insulation, MAGeCK
    peak_dir = tmp_path / "peaks"
    peak_dir.mkdir()
    (peak_dir / "atac_peaks.narrowPeak").write_text(
        "chr22\t100\t450\tp1\t10\t.\nchr22\t1000\t2400\tp2\t20\t.\n",
        encoding="utf-8",
    )
    (peak_dir / "atac_peaks.annotated.tsv").write_text(
        "PeakID\tChr\tStart\tEnd\tStrand\tScore\tFocus\tAnnotation\n"
        "p1\tchr22\t100\t450\t+\t10\t0\tpromoter-TSS (NM_1)\n"
        "p2\tchr22\t1000\t2400\t+\t20\t0\tIntron (NM_2)\n",
        encoding="utf-8",
    )
    ep_prevs, _ = collect_node_previews("HomerAnnotatePeaks", (), peak_dir)
    assert len(ep_prevs) == 2
    for item in ep_prevs:
        _assert_valid_svg(item)

    meth_dir = tmp_path / "bismark"
    meth_dir.mkdir()
    (meth_dir / "wgbs_splitting_report.txt").write_text(
        "Total number of C's analysed:\t210\n"
        "C methylated in CpG context:\t58.5%\n"
        "C methylated in CHG context:\t9.6%\n"
        "C methylated in CHH context:\t10.3%\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("BismarkMethylationExtractor", (), meth_dir)[0][0])

    hic_dir = tmp_path / "hic"
    hic_dir.mkdir()
    (hic_dir / "hic.10000.insulation.tsv").write_text(
        "chrom\tstart\tend\tlog2_insulation_score_100000\tis_boundary_100000\n"
        "chr1\t0\t10000\t0.5\tFalse\nchr1\t10000\t20000\t-0.8\tTrue\nchr1\t20000\t30000\t0.4\tFalse\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("CooltoolsInsulation", (), hic_dir)[0][0])

    mag_dir = tmp_path / "mageck"
    mag_dir.mkdir()
    (mag_dir / "mageck.gene_summary.txt").write_text(
        "id\tnum\tneg|score\tneg|p-value\tneg|fdr\tneg|lfc\tpos|score\tpos|p-value\tpos|fdr\tpos|lfc\n"
        "BCR\t10\t1e-8\t1e-5\t0.002\t-2.7\t1.0\t1.0\t0.99\t-2.7\n"
        "TP53\t10\t0.9\t0.9\t0.99\t1.9\t1e-6\t1e-4\t0.01\t1.9\n",
        encoding="utf-8",
    )
    assert _assert_valid_svg(collect_node_previews("MageckTest", (), mag_dir)[0][0])

    # 4. Metagenomics: Bracken (no double preview with .report.txt), Phyloseq, DADA2 Quality/Stats, Diversity
    brk_dir = tmp_path / "bracken"
    brk_dir.mkdir()
    (brk_dir / "reads.bracken.S.tsv").write_text(
        "name\ttaxonomy_id\tfraction_total_reads\nHomo sapiens\t9606\t0.85\nEscherichia coli\t562\t0.15\n",
        encoding="utf-8",
    )
    (brk_dir / "reads.bracken.S.report.txt").write_text("100.0\t100\t0\tS\t9606\tHomo sapiens\n", encoding="utf-8")
    brk_prevs, _ = collect_node_previews("BrackenAbundance", (), brk_dir)
    assert len(brk_prevs) == 1
    assert _assert_valid_svg(brk_prevs[0])

    amp_dir = tmp_path / "ampliseq"
    amp_dir.mkdir()
    (amp_dir / "qual_stats.tsv").write_text(
        "Direction\tCycle\tCount\tMean\tMedian\nFW\t1\t100\t36\t37\nFW\t100\t95\t28\t30\nRV\t1\t100\t34\t35\nRV\t100\t90\t22\t24\n",
        encoding="utf-8",
    )
    (amp_dir / "trunclen.tsv").write_text("Direction\tTruncLen\nFW\t0\nRV\t90\n", encoding="utf-8")
    (amp_dir / "DADA2_stats.tsv").write_text(
        "sample\tinput\tfiltered\tdenoisedF\tmerged\tnonchim\ns1\t2500\t1800\t1500\t1200\t1000\n",
        encoding="utf-8",
    )
    (amp_dir / "alpha_diversity.tsv").write_text(
        "Sample\tObserved\tChao1\tShannon\tSimpson\tPielou_Evenness\ns1\t34\t34\t3.16\t0.95\t0.89\n",
        encoding="utf-8",
    )
    (amp_dir / "community_summary.tsv").write_text(
        "ASV_ID\tRel_Abundance_Pct\tPhylum\tGenus\nASV1\t65.0\tBacillota\tBacillus\nASV2\t35.0\tPseudomonadota\tPseudomonas\n",
        encoding="utf-8",
    )
    amp_prevs, _ = collect_node_previews("AmpliseqTest", (), amp_dir)
    assert {p["title"] for p in amp_prevs} >= {
        "DADA2 Quality Profile",
        "DADA2 Read Tracking",
        "Alpha Diversity Metrics",
        "Taxonomic Composition",
    }

    # 5. Assembly & Sequencing QC & Long Read: BUSCO, QUAST, SeqKit, Mosdepth, Picard
    asm_dir = tmp_path / "assembly"
    asm_dir.mkdir()
    (asm_dir / "short_summary.generic.bacteria.txt").write_text(
        "# The lineage dataset is: bacteria_odb12\n\tC:98.0%[S:96.0%,D:2.0%],F:1.0%,M:1.0%,n:100\n",
        encoding="utf-8",
    )
    (asm_dir / "report.tsv").write_text(
        "Assembly\ta\nTotal length (>= 0 bp)\t200000\nTotal length (>= 10000 bp)\t180000\n# contigs\t12\nLargest contig\t90000\nN50\t45000\nN90\t12000\nGC (%)\t33.1\nL50\t3\n",
        encoding="utf-8",
    )
    (asm_dir / "seqkit_stats.tsv").write_text(
        "file\tformat\ttype\tnum_seqs\tsum_len\tavg_len\nreads.fq\tFASTQ\tDNA\t500\t75000\t150.0\n",
        encoding="utf-8",
    )
    asm_prevs, _ = collect_node_previews("BuscoQuast", (), asm_dir)
    assert {p["title"] for p in asm_prevs} >= {"BUSCO Completeness", "QUAST Assembly Metrics", "SeqKit Sequence Stats"}

    mp_dir = tmp_path / "metaphlan"
    mp_dir.mkdir()
    (mp_dir / "MetaPhlAnProfile.summary.txt").write_text("OK MetaPhlAnProfile\n", encoding="utf-8")
    (mp_dir / "meta.metaphlan.txt").write_text(
        "#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\nUNCLASSIFIED\t-1\t100.0\t\n",
        encoding="utf-8",
    )
    mp_prevs, _ = collect_node_previews("MetaPhlAnProfile", (), mp_dir)
    assert [p["title"] for p in mp_prevs] == ["Taxonomic Composition"]

    qc_dir = tmp_path / "depth"
    qc_dir.mkdir()
    (qc_dir / "s1.mosdepth.global.dist.txt").write_text("total\t0\t1.00\ntotal\t10\t0.82\ntotal\t20\t0.41\n", encoding="utf-8")
    (qc_dir / "s1.mosdepth.summary.txt").write_text("chrom\tmean\tmax\ntotal\t18.5\t42\n", encoding="utf-8")
    (qc_dir / "s1.insert_size_metrics").write_text(
        "## METRICS CLASS\nMEDIAN_INSERT_SIZE\tMEAN_INSERT_SIZE\n220\t225.4\n\n"
        "## HISTOGRAM\tjava.lang.Integer\ninsert_size\tAll_Reads.fr_count\n150\t10\n220\t95\n300\t12\n",
        encoding="utf-8",
    )
    qc_prevs, _ = collect_node_previews("MosdepthPicard", (), qc_dir)
    assert {p["title"] for p in qc_prevs} >= {"Mosdepth Coverage Curve", "Picard Insert Size"}

    # 6. Comparative, Pangenome, Virology & Structural Fallback
    comp_dir = tmp_path / "comp"
    comp_dir.mkdir()
    (comp_dir / "tree.nwk").write_text("((TaxonA:0.1,TaxonB:0.2)0.95:0.15,TaxonC:0.3);\n", encoding="utf-8")
    (comp_dir / "query.maf").write_text(
        "a score=100\ns ref 10 50 + 200\ns qry 20 50 + 200\n",
        encoding="utf-8",
    )
    (comp_dir / "nextclade.tsv").write_text(
        "seqName\tclade\tNextclade_pango\tqc.overallStatus\ttotalSubstitutions\ttotalDeletions\ttotalInsertions\ttotalMissing\ttotalFrameShifts\n"
        "s1\t20A\tB.1\tgood\t12\t1\t0\t15\t0\n",
        encoding="utf-8",
    )
    (comp_dir / "pan.odgi_stats.tsv").write_text("#length\tnodes\tedges\tpaths\n1250\t42\t58\t4\n", encoding="utf-8")
    comp_prevs, _ = collect_node_previews("CompTest", (), comp_dir)
    assert {p["title"] for p in comp_prevs} >= {
        "Phylogenetic Tree",
        "LAST Alignment Dotplot",
        "Nextclade Mutation Profile",
        "Pangenome Graph Stats",
    }

    af_dir = tmp_path / "colabfold"
    af_dir.mkdir()
    (af_dir / "prot_scores_rank_001.json").write_text('{"plddt": [82.0, 91.5, 94.0, 88.2]}', encoding="utf-8")
    af_prevs, _ = collect_node_previews("ColabFoldPredict", (), af_dir)
    assert [p["title"] for p in af_prevs] == ["ColabFold pLDDT"]
    _assert_valid_svg(af_prevs[0])

    # Fallback must be suppressed if native ColabFold PNG already exists
    (af_dir / "prot__plddt.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    af_prevs2, _ = collect_node_previews("ColabFoldPredict", (), af_dir)
    assert [p["title"] for p in af_prevs2] == ["ColabFold pLDDT"]
    assert af_prevs2[0]["filename"] == "prot__plddt.png"
