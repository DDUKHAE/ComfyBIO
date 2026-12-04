import os
import time

from nodes.common import find_tool, run_tool
from nodes.registry import NODE_CLASS_MAPPINGS


def test_every_node_has_input_fingerprint(tmp_path):
    assert all(hasattr(c, "IS_CHANGED") for c in NODE_CLASS_MAPPINGS.values())
    reads = tmp_path / "a.fastq.gz"
    reads.write_text("x")
    key = NODE_CLASS_MAPPINGS["Cutadapt"].IS_CHANGED
    first = key(read1=str(reads), quality_cutoff=20)
    assert key(read1=str(reads), quality_cutoff=20) == first  # unchanged -> reuse
    assert key(read1=str(reads), quality_cutoff=25) != first  # parameter changed
    time.sleep(0.01)
    reads.write_text("xy")
    assert key(read1=str(reads), quality_cutoff=20) != first  # file content changed


def test_tool_path_override_and_env_bin_on_path(tmp_path, monkeypatch):
    tool = tmp_path / "mytool"
    tool.write_text("#!/bin/sh\necho \"$PATH\"\n")
    tool.chmod(0o755)
    monkeypatch.setenv("COMFYBIO_TOOL_PATH", str(tmp_path))
    found = find_tool("mytool")
    assert found == str(tool)
    out = run_tool([found], capture_output=True, text=True).stdout
    assert out.split(os.pathsep)[0] == str(tmp_path)


def test_wrapped_node_returns_bio_node_result_with_summary(tmp_path):
    from nodes.common import BioNodeResult, LAST_NODE_SUMMARIES, wrap_node_run_with_summary

    sample_tsv = tmp_path / "counts.tsv"
    sample_tsv.write_text("gene\ts1\nG1\t10\nG2\t20\n", encoding="utf-8")

    class DummyNode:
        OUTPUT_NODE = True
        FUNCTION = "run"
        RETURN_TYPES = ("STRING",)
        RETURN_NAMES = ("counts_tsv",)

        def run(self):
            return (str(sample_tsv),)

    wrap_node_run_with_summary(DummyNode)
    res = DummyNode().run()
    assert isinstance(res, tuple)
    assert isinstance(res, BioNodeResult)
    assert res == (str(sample_tsv),)
    assert "OK DummyNode" in res.summary
    assert "counts_tsv" in res.summary
    assert "2 rows" in res.summary
    assert res.ui["text"] == [res.summary]
    assert LAST_NODE_SUMMARIES["DummyNode"]["sample_count"] == 1
    assert (tmp_path / "DummyNode.summary.json").is_file()


def test_hybrid_file_hash_small_copy_and_large_sampled_edits(tmp_path):
    from bioflow.runtime.artifacts import hybrid_file_hash

    small_a = tmp_path / "a.fa"
    small_b = tmp_path / "b.fa"
    small_a.write_bytes(b"ABCD1234")
    small_b.write_bytes(b"ABCD1234")
    st_a = small_a.stat()
    os.utime(small_b, ns=(st_a.st_atime_ns, st_a.st_mtime_ns + 5_000_000_000))

    ha = hybrid_file_hash(small_a)
    assert ha.startswith("full:")
    assert ha == hybrid_file_hash(small_b), "mtime difference must not alter content hash"

    # Same-size, same-mtime byte mutation in small file is detected
    small_a.write_bytes(b"WXYZ1234")
    os.utime(small_a, ns=(st_a.st_atime_ns, st_a.st_mtime_ns))
    assert hybrid_file_hash(small_a) != ha

    # Large file sampled hashing detects head/mid/tail edits and size changes
    big = tmp_path / "big.fastq"
    orig = bytearray(b"A" * 512)
    big.write_bytes(orig)
    h_big = hybrid_file_hash(big, full_threshold=100, sample_bytes=32)
    assert h_big.startswith("sample:")

    for offset in (0, 256, 511):
        mod = bytearray(orig)
        mod[offset] = ord("T")
        big.write_bytes(mod)
        assert hybrid_file_hash(big, full_threshold=100, sample_bytes=32) != h_big

    big.write_bytes(bytes(orig) + b"N")
    assert hybrid_file_hash(big, full_threshold=100, sample_bytes=32) != h_big


def test_disk_cache_reuse_and_auto_numbered_isolation(tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    from types import SimpleNamespace
    from nodes.common import CACHE_FILENAME, resolve_output_dir, wrap_node_run_with_summary

    out_root = tmp_path / "comfy_out"
    out_root.mkdir()
    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_output_directory=lambda: str(out_root)))
    monkeypatch.delenv("COMFYBIO_DISABLE_DISK_CACHE", raising=False)

    inp_file = tmp_path / "reads.fq"
    v1_bytes = b"@r1\nACGT\n+\nIIII\n"
    inp_file.write_bytes(v1_bytes)
    st_v1 = inp_file.stat()

    calls = {"count": 0}

    class DummyAlignedNode:
        OUTPUT_NODE = True
        FUNCTION = "run"
        RETURN_TYPES = ("STRING", "STRING")
        RETURN_NAMES = ("result_file", "bundle_dir")

        def run(self, reads, cutoff=20, threads=1, max_parallel=1, output_dir=""):
            calls["count"] += 1
            out = resolve_output_dir(output_dir, "DummyAlignedNode")
            bundle = out / "bundle"
            bundle.mkdir(exist_ok=True)
            f_out = out / "out.txt"
            f_out.write_text(f"{Path(reads).read_bytes().hex()}:{cutoff}\n", encoding="utf-8")
            (bundle / "part.bin").write_text(f"run={calls['count']}", encoding="utf-8")
            return (str(f_out), str(bundle))

    wrap_node_run_with_summary(DummyAlignedNode)
    node = DummyAlignedNode()

    # Pre-existing uncached dirty base folder must be skipped without error -> _2 allocated
    dirty_sub = out_root / "DummyAlignedNode" / "star_index"
    dirty_sub.mkdir(parents=True)
    (dirty_sub / "legacy.txt").write_text("stale", encoding="utf-8")

    # Run 1 -> DummyAlignedNode_2
    r1 = node.run(reads=str(inp_file), cutoff=20, threads=1, max_parallel=1)
    assert calls["count"] == 1
    assert Path(r1[0]).parent == (out_root / "DummyAlignedNode_2").resolve()
    assert r1.summary.startswith("OK DummyAlignedNode")
    assert (out_root / "DummyAlignedNode_2" / CACHE_FILENAME).is_file()

    # Run 2: identical input, different threads/max_parallel -> CACHED reuse from _2
    r2 = node.run(reads=str(inp_file), cutoff=20, threads=8, max_parallel=4)
    assert calls["count"] == 1
    assert tuple(r2) == tuple(r1)
    assert r2.summary.startswith("CACHED DummyAlignedNode")

    # Run 3: same-size same-mtime input content edit -> MISS -> allocates _3
    inp_file.write_bytes(b"@r1\nTGCA\n+\nIIII\n")
    os.utime(inp_file, ns=(st_v1.st_atime_ns, st_v1.st_mtime_ns))
    r3 = node.run(reads=str(inp_file), cutoff=20, threads=4, max_parallel=1)
    assert calls["count"] == 2
    assert Path(r3[0]).parent == (out_root / "DummyAlignedNode_3").resolve()

    # Run 4: revert input to v1 -> CACHED hit back on _2
    inp_file.write_bytes(v1_bytes)
    r4 = node.run(reads=str(inp_file), cutoff=20, threads=2, max_parallel=1)
    assert calls["count"] == 2
    assert tuple(r4) == tuple(r1)
    assert r4.summary.startswith("CACHED DummyAlignedNode")

    # Run 5: delete an output inside _2 -> integrity check fails -> allocates _4
    Path(r1[0]).unlink()
    r5 = node.run(reads=str(inp_file), cutoff=20, threads=1, max_parallel=1)
    assert calls["count"] == 3
    assert Path(r5[0]).parent == (out_root / "DummyAlignedNode_4").resolve()

    # Run 6: explicit output_dir bypasses default disk cache
    custom_dir = tmp_path / "custom"
    r6 = node.run(reads=str(inp_file), cutoff=20, threads=1, max_parallel=1, output_dir=str(custom_dir))
    assert calls["count"] == 4
    assert Path(r6[0]).parent == custom_dir.resolve()

    # Run 7: COMFYBIO_DISABLE_DISK_CACHE=1 bypasses reuse and allocates _5
    monkeypatch.setenv("COMFYBIO_DISABLE_DISK_CACHE", "1")
    r7 = node.run(reads=str(inp_file), cutoff=20, threads=1, max_parallel=1)
    assert calls["count"] == 5
    assert Path(r7[0]).parent == (out_root / "DummyAlignedNode_5").resolve()


def test_star_out_helper_isolates_nonempty_legacy_index_dir(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from nodes.alignment import star

    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_output_directory=lambda: str(tmp_path)))
    legacy_idx = tmp_path / "STARGenomeGenerate" / "star_index"
    legacy_idx.mkdir(parents=True)
    (legacy_idx / "Genome").write_text("stale", encoding="utf-8")

    isolated = star._out("", "STARGenomeGenerate")
    assert isolated == (tmp_path / "STARGenomeGenerate_2").resolve()


def test_comfyui_context_returns_ui_dict_and_outside_returns_tuple(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from nodes.common import resolve_output_dir, wrap_node_run_with_summary

    out_root = tmp_path / "comfy_out"
    out_root.mkdir()
    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_output_directory=lambda: str(out_root)))
    monkeypatch.delenv("COMFYBIO_DISABLE_DISK_CACHE", raising=False)

    inp = tmp_path / "sample.fq"
    inp.write_text("@r1\nACGT\n+\nIIII\n", encoding="utf-8")

    class DummyUiNode:
        OUTPUT_NODE = True
        FUNCTION = "run"
        RETURN_TYPES = ("STRING",)
        RETURN_NAMES = ("out_file",)

        def run(self, reads, threads=1, output_dir=""):
            out = resolve_output_dir(output_dir, "DummyUiNode")
            target = out / "res.txt"
            target.write_text(f"reads={reads}\n", encoding="utf-8")
            return (str(target),)

    wrap_node_run_with_summary(DummyUiNode)
    node = DummyUiNode()

    # Outside ComfyUI context -> returns BioNodeResult tuple subclass for unit tests
    direct_res = node.run(reads=str(inp), output_dir=str(tmp_path / "direct"))
    assert isinstance(direct_res, tuple)
    assert direct_res.ui["text"][0].startswith("OK DummyUiNode")
    assert "Output:" in direct_res.ui["text"][0]

    # Simulated ComfyUI execution context -> returns {"ui": ..., "result": ...} dict
    fake_utils = SimpleNamespace(
        get_executing_context=lambda: SimpleNamespace(prompt_id="p1", node_id="42", list_index=0)
    )
    monkeypatch.setitem(sys.modules, "comfy_execution", SimpleNamespace(utils=fake_utils))
    monkeypatch.setitem(sys.modules, "comfy_execution.utils", fake_utils)

    comfy_res = node.run(reads=str(inp), threads=1)
    assert isinstance(comfy_res, dict)
    assert len(comfy_res["result"]) == 1
    assert comfy_res["ui"]["text"][0].startswith("OK DummyUiNode")
    assert "Output:" in comfy_res["ui"]["text"][0]
    assert comfy_res["ui"]["comfybio_summary"][0]["node_id"] == "42"
    assert comfy_res["ui"]["comfybio_summary"][0]["status"] == "SUCCESS"

    # Re-running inside ComfyUI context hits disk cache and returns CACHED ui dict
    cached_res = node.run(reads=str(inp), threads=8)
    assert isinstance(cached_res, dict)
    assert cached_res["result"] == comfy_res["result"]
    assert cached_res["ui"]["text"][0].startswith("CACHED DummyUiNode")
    assert cached_res["ui"]["comfybio_summary"][0]["node_id"] == "42"
    assert cached_res["ui"]["comfybio_summary"][0]["status"] == "CACHED"


def test_analysis_highlights_parsers(tmp_path):
    import json
    import zipfile
    from nodes.common import summarize_node_output

    # 1. Fastp JSON
    fp_json = tmp_path / "s1.fastp.json"
    fp_json.write_text(json.dumps({
        "summary": {
            "before_filtering": {"total_reads": 10000},
            "after_filtering": {"total_reads": 9800, "q30_rate": 0.952, "gc_content": 0.481},
        }
    }), encoding="utf-8")
    txt, data = summarize_node_output("Fastp", ("json_report",), (str(fp_json),), 0.5)
    assert any("Fastp" in l and "10,000 -> 9,800 reads (98.0%)" in l and "Q30=95.2%" in l for l in data["analysis_lines"])

    # 2. Cutadapt text
    cut_txt = tmp_path / "s1.cutadapt.txt"
    cut_txt.write_text(
        "Total read pairs processed:            5,000\n"
        "Pairs written (passing filters):       4,950 (99.0%)\n",
        encoding="utf-8",
    )
    _, data = summarize_node_output("Cutadapt", ("report",), (str(cut_txt),), 0.2)
    assert any("Cutadapt" in l and "5,000 -> 4,950 (99.0%)" in l for l in data["analysis_lines"])

    # 3. FastQC zip
    fqc_dir = tmp_path / "fqc"
    fqc_dir.mkdir()
    with zipfile.ZipFile(fqc_dir / "s1_fastqc.zip", "w") as zf:
        zf.writestr("s1_fastqc/summary.txt", "PASS\tBasic Statistics\ts1\nWARN\tGC Content\ts1\nFAIL\tAdapters\ts1\n")
    _, data = summarize_node_output("FastQC", ("report_dir",), (str(fqc_dir),), 0.3)
    assert any("FastQC" in l and "PASS=1, WARN=1, FAIL=1 (fail: Adapters)" in l for l in data["analysis_lines"])

    # 4. STAR Log.final.out
    star_log = tmp_path / "s1.Log.final.out"
    star_log.write_text(
        "Number of input reads |\t10000\n"
        "Uniquely mapped reads number |\t8500\n"
        "Uniquely mapped reads % |\t85.00%\n"
        "% of reads mapped to multiple loci |\t3.20%\n",
        encoding="utf-8",
    )
    _, data = summarize_node_output("STARAlignReads", ("log_final",), (str(star_log),), 1.0)
    assert any("STAR" in l and "in=10,000" in l and "uniq=8,500 (85.00%)" in l and "multi=3.20%" in l for l in data["analysis_lines"])

    # 5. Salmon quant.sf + aux_info/meta_info.json
    sal_dir = tmp_path / "s1_sal"
    (sal_dir / "aux_info").mkdir(parents=True)
    qsf = sal_dir / "quant.sf"
    qsf.write_text("Name\tLength\tEffectiveLength\tTPM\tNumReads\n", encoding="utf-8")
    (sal_dir / "aux_info" / "meta_info.json").write_text(json.dumps({
        "num_processed": 10000, "num_mapped": 8200, "percent_mapped": 82.0, "library_types": ["ISR"]
    }), encoding="utf-8")
    _, data = summarize_node_output("SalmonQuantReads", ("quant_sf",), (str(qsf),), 0.4)
    assert any("Salmon (s1_sal): 8,200 / 10,000 mapped (82.00%, ISR)" in l for l in data["analysis_lines"])

    # 6. FeatureCounts .summary
    fc_counts = tmp_path / "fc.tsv"
    fc_counts.write_text("Geneid\ts1\t s2\ng1\t10\t20\n", encoding="utf-8")
    (tmp_path / "fc.tsv.summary").write_text(
        "Status\ts1\ts2\nAssigned\t80\t120\nUnassigned_NoFeatures\t20\t30\n",
        encoding="utf-8",
    )
    _, data = summarize_node_output("FeatureCounts", ("counts_tsv",), (str(fc_counts),), 0.2)
    assert any("FeatureCounts: Assigned=200 / 250 (80.0%)" in l for l in data["analysis_lines"])

    # 7. SamtoolsStats
    st_txt = tmp_path / "s1.stats.txt"
    st_txt.write_text(
        "SN\traw total sequences:\t1000\n"
        "SN\treads mapped:\t950\n"
        "SN\treads paired:\t1000\n"
        "SN\treads properly paired:\t900\n"
        "SN\terror rate:\t0.002\n",
        encoding="utf-8",
    )
    _, data = summarize_node_output("SamtoolsStats", ("stats_txt",), (str(st_txt),), 0.1)
    assert any("Samtools" in l and "mapped=95.0%" in l and "proper_pair=90.0%" in l for l in data["analysis_lines"])

    # 8. RSeQC infer_experiment
    rs_txt = tmp_path / "s1.infer_experiment.txt"
    rs_txt.write_text(
        "This is PairEnd Data\n"
        "Fraction of reads failed to determine: 0.1000\n"
        'Fraction of reads explained by "1++,1--,2+-,2-+": 0.0500\n'
        'Fraction of reads explained by "1+-,1-+,2++,2--": 0.8500\n',
        encoding="utf-8",
    )
    _, data = summarize_node_output("RSeQCInferExperiment", ("report",), (str(rs_txt),), 0.1)
    assert any("RSeQC" in l and "PairEnd" in l and "85.0%" in l for l in data["analysis_lines"])

    # 9. DESeq2 summary + top DEGs
    de_dir = tmp_path / "deseq"
    de_dir.mkdir()
    res_csv = de_dir / "deseq2_results.csv"
    res_csv.write_text(
        "gene,baseMean,log2FoldChange,pvalue,padj\n"
        "G_LOW,10,0.5,0.5,0.8\n"
        "G_TOP,100,-2.5,1e-6,1e-4\n",
        encoding="utf-8",
    )
    sum_json = de_dir / "summary.json"
    sum_json.write_text(json.dumps({
        "total_genes_tested": 2, "total_significant_degs": 1,
        "significant_upregulated": 0, "significant_downregulated": 1,
        "alpha": 0.05, "contrast_reference": "WT", "contrast_target": "MUT",
    }), encoding="utf-8")
    _, data = summarize_node_output("DESeq2", ("deseq2_results_csv", "deg_summary_json"), (str(res_csv), str(sum_json)), 1.0)
    assert any("DEG (MUT vs WT): 1/2 sig" in l for l in data["analysis_lines"])
    assert any("Top DEGs: G_TOP (LFC=-2.50, padj=0.0001)" in l for l in data["analysis_lines"])

    # 10. Plain VCF
    vcf = tmp_path / "calls.vcf"
    vcf.write_text("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\nc1\t10\t.\tA\tG\nc1\t20\t.\tAT\tA\n", encoding="utf-8")
    _, data = summarize_node_output("BcftoolsMpileup", ("vcf",), (str(vcf),), 0.1)
    assert any("VCF (calls.vcf): 2 variants (1 SNPs, 1 Indels)" in l for l in data["analysis_lines"])

    # 11. QUAST report.tsv
    q_tsv = tmp_path / "report.tsv"
    q_tsv.write_text("Assembly\tpolished\n# contigs\t3\nTotal length\t12000\nN50\t5000\nGC (%)\t51.2\n", encoding="utf-8")
    _, data = summarize_node_output("QuastQC", ("report_tsv",), (str(q_tsv),), 0.1)
    assert any("QUAST: # contigs=3, Total length=12000, N50=5000, GC (%)=51.2" in l for l in data["analysis_lines"])

    # 12. Fallback generic TSV preview
    gen_dir = tmp_path / "generic"
    gen_dir.mkdir()
    gen_tsv = gen_dir / "metrics.tsv"
    gen_tsv.write_text("sample\treads\ns1\t42\n", encoding="utf-8")
    _, data = summarize_node_output("GenericNode", ("out_tsv",), (str(gen_tsv),), 0.1)
    assert any("Preview (metrics.tsv): sample | reads" in l for l in data["analysis_lines"])


def test_live_progress_tracker_and_streaming_run_tool(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from nodes import common

    events = []

    class FakeServer:
        def send_sync(self, event, payload):
            events.append((event, dict(payload)))

    fake_inst = FakeServer()
    monkeypatch.setitem(sys.modules, "server", SimpleNamespace(PromptServer=SimpleNamespace(instance=fake_inst)))

    tracker = common._NodeProgressTracker("DummyProgNode", node_id="7")
    tok = common._CURRENT_PROGRESS.set(tracker)
    try:
        def work(sample):
            sid = sample[0]
            proc = common.run_tool(
                [
                    sys.executable,
                    "-u",
                    "-c",
                    f"import sys; sys.stdout.write('step1\\rstep2 {sid}\\n'); sys.stderr.write('err {sid}\\n')",
                ],
                capture_output=True,
                text=True,
            )
            assert proc.returncode == 0
            assert proc.stdout == f"step1\rstep2 {sid}\n"
            assert proc.stderr == f"err {sid}\n"
            return sid

        res_seq = common.run_per_sample(work, [("a",), ("b",)], max_parallel=1)
        assert res_seq == ["a", "b"]
        res_par = common.run_per_sample(work, [("p1",), ("p2",), ("p3",)], max_parallel=2)
        assert res_par == ["p1", "p2", "p3"]
    finally:
        common._CURRENT_PROGRESS.reset(tok)

    prog_events = [p for ev, p in events if ev == "comfybio.node_progress"]
    assert prog_events
    assert any(p.get("node_id") == "7" and p.get("total") == 3 and p.get("percent") == 100 for p in prog_events)
    all_streamed = "\n".join("\n".join(p.get("lines", [])) for p in prog_events)
    assert "step2 a" in all_streamed and "err p3" in all_streamed


def test_preview_plots_native_zip_and_svg_generators_and_cache_invariance(tmp_path):
    import json
    import xml.etree.ElementTree as ET
    import zipfile

    from bioflow.runtime.artifacts import CACHE_IGNORE_SUFFIXES, compute_input_fingerprint, hybrid_dir_hash
    from nodes.common import summarize_node_output
    from nodes.preview_plots import collect_node_previews

    # Tiny valid 1x1 PNG bytes
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    # 1) Tier 1A native image (fallback when sample_pca.tsv is absent still gives clean title, not folder name)
    pca_dir = tmp_path / "pca"
    pca_dir.mkdir()
    pca_png = pca_dir / "sample_pca.png"
    pca_png.write_bytes(tiny_png)
    pca_previews, pca_html = collect_node_previews("SamplePCA", (str(pca_png),), pca_dir)
    assert len(pca_previews) == 1
    assert pca_previews[0]["kind"] == "image"
    assert pca_previews[0]["title"] == "Sample PCA"
    assert "/comfybio/preview?path=" in pca_previews[0]["url"]
    assert pca_previews[0]["download_url"].endswith("&download=1")
    assert pca_previews[0]["filename"] == "sample_pca.png"
    assert pca_html == []

    # 2) Tier 1B FastQC zip + Tier 1C HTML
    fqc_dir = tmp_path / "fastqc"
    fqc_dir.mkdir()
    fqc_html = fqc_dir / "S1_fastqc.html"
    fqc_html.write_text("<html><body>FastQC</body></html>", encoding="utf-8")
    fqc_zip = fqc_dir / "S1_fastqc.zip"
    with zipfile.ZipFile(fqc_zip, "w") as zf:
        zf.writestr("S1_fastqc/summary.txt", "PASS\tPer base sequence quality\tS1\n")
        zf.writestr("S1_fastqc/Images/per_base_quality.png", tiny_png)
        zf.writestr("S1_fastqc/Images/per_sequence_gc_content.png", tiny_png)

    # Cache fingerprint before vs after generating preview files inside fqc_dir
    fp_before = compute_input_fingerprint("MultiQC", {"input_dir": str(fqc_dir)})
    _, dhash_before, _ = hybrid_dir_hash(fqc_dir, ignore_suffixes=CACHE_IGNORE_SUFFIXES)

    fqc_previews, fqc_htmls = collect_node_previews("FastQC", (str(fqc_dir),), fqc_dir)
    assert len(fqc_previews) == 2
    assert all(item["kind"] == "zip_image" for item in fqc_previews)
    assert any(item["filename"] == "S1_per_base_quality.png" for item in fqc_previews)
    assert any(item["path"].endswith(".comfybio_preview.png") for item in fqc_previews)
    assert len(fqc_htmls) == 1 and fqc_htmls[0]["title"] == "S1_fastqc.html"

    fp_after = compute_input_fingerprint("MultiQC", {"input_dir": str(fqc_dir)})
    _, dhash_after, _ = hybrid_dir_hash(fqc_dir, ignore_suffixes=CACHE_IGNORE_SUFFIXES)
    assert fp_before == fp_after
    assert dhash_before == dhash_after

    # 3) Tier 2 all 10 pure-SVG generators
    cases = []

    de_dir = tmp_path / "deseq2"
    de_dir.mkdir()
    de_csv = de_dir / "deseq2_results.csv"
    de_csv.write_text(
        "gene_id,log2FoldChange,padj\nGENE1,2.4,1e-5\nGENE2,-1.8,0.002\nGENE3,0.1,0.8\n",
        encoding="utf-8",
    )
    (de_dir / "summary.json").write_text(
        json.dumps({"alpha": 0.05, "contrast_reference": "ctrl", "contrast_target": "trt"}),
        encoding="utf-8",
    )
    cases.append(("DESeq2Differential", (str(de_csv),), de_dir))

    fp_dir = tmp_path / "fastp"
    fp_dir.mkdir()
    fp_json = fp_dir / "S1.fastp.json"
    fp_json.write_text(
        json.dumps({
            "summary": {
                "before_filtering": {"total_reads": 1000000},
                "after_filtering": {"total_reads": 950000, "q30_rate": 0.92, "gc_content": 0.48},
            }
        }),
        encoding="utf-8",
    )
    fp_html = fp_dir / "S1.fastp.html"
    fp_html.write_text("<html>fastp</html>", encoding="utf-8")
    cases.append(("Fastp", (str(fp_json), str(fp_html)), fp_dir))

    ca_dir = tmp_path / "cutadapt"
    ca_dir.mkdir()
    ca_txt = ca_dir / "S1.cutadapt.txt"
    ca_txt.write_text(
        "Total read pairs processed:         1,000\nPairs written (passing filters):     910 (91.0%)\n",
        encoding="utf-8",
    )
    cases.append(("Cutadapt", (str(ca_txt),), ca_dir))

    st_dir = tmp_path / "star"
    st_dir.mkdir()
    st_log = st_dir / "S1.Log.final.out"
    st_log.write_text(
        "Number of input reads |\t100000\nUniquely mapped reads % |\t82.5%\n% of reads mapped to multiple loci |\t8.2%\n",
        encoding="utf-8",
    )
    cases.append(("STARAlign", (str(st_log),), st_dir))

    sl_dir = tmp_path / "salmon"
    sl_dir.mkdir()
    qsf = sl_dir / "S1" / "quant.sf"
    (sl_dir / "S1" / "aux_info").mkdir(parents=True)
    qsf.write_text("Name\tLength\tEffectiveLength\tTPM\tNumReads\n", encoding="utf-8")
    (sl_dir / "S1" / "aux_info" / "meta_info.json").write_text(
        json.dumps({"num_processed": 50000, "num_mapped": 41200, "percent_mapped": 82.4}),
        encoding="utf-8",
    )
    cases.append(("SalmonQuant", (str(qsf),), sl_dir))

    fc_dir = tmp_path / "fc"
    fc_dir.mkdir()
    fc_sum = fc_dir / "counts.txt.summary"
    fc_sum.write_text("Status\tS1.bam\tS2.bam\nAssigned\t750\t800\nUnassigned_Ambiguity\t50\t40\nUnassigned_NoFeatures\t200\t160\n", encoding="utf-8")
    cases.append(("FeatureCounts", (str(fc_sum),), fc_dir))

    sm_dir = tmp_path / "samtools"
    sm_dir.mkdir()
    sm_txt = sm_dir / "S1.stats.txt"
    sm_txt.write_text(
        "SN\traw total sequences:\t10000\nSN\treads mapped:\t9600\nSN\treads paired:\t10000\nSN\treads properly paired:\t9100\nSN\treads duplicated:\t500\n",
        encoding="utf-8",
    )
    cases.append(("SamtoolsStats", (str(sm_txt),), sm_dir))

    rs_dir = tmp_path / "rseqc"
    rs_dir.mkdir()
    rs_txt = rs_dir / "S1.infer_experiment.txt"
    rs_txt.write_text(
        'This is PairEnd Data\nFraction of reads failed to determine: 0.0200\n'
        'Fraction of reads explained by "1++,1--,2+-,2-+": 0.9600\n'
        'Fraction of reads explained by "1+-,1-+,2++,2--": 0.0200\n',
        encoding="utf-8",
    )
    cases.append(("RSeQCInferExperiment", (str(rs_txt),), rs_dir))

    dr_dir = tmp_path / "dupradar"
    dr_dir.mkdir()
    dr_tsv = dr_dir / "S1.dupradar.tsv"
    dr_tsv.write_text(
        "ID\tgeneLength\tallCounts\tfilteredCounts\tdupRate\tRPK\tRPKM\n"
        "g1\t1000\t100\t80\t0.20\t100\t10.0\n"
        "g2\t1000\t500\t250\t0.50\t500\t50.0\n"
        "g3\t1000\t2000\t600\t0.70\t2000\t200.0\n",
        encoding="utf-8",
    )
    cases.append(("DupRadar", (str(dr_tsv),), dr_dir))

    ps_dir = tmp_path / "preseq"
    ps_dir.mkdir()
    ps_txt = ps_dir / "S1.lc_extrap.txt"
    ps_txt.write_text(
        "TOTAL_READS\tEXPECTED_DISTINCT\tLOWER_0.95CI\tUPPER_0.95CI\n"
        "0\t0\t0\t0\n1000000\t950000\t940000\t960000\n2000000\t1750000\t1720000\t1780000\n",
        encoding="utf-8",
    )
    cases.append(("Preseq", (str(ps_txt),), ps_dir))

    for node_name, outputs, odir in cases:
        prevs, _ = collect_node_previews(node_name, outputs, odir)
        assert prevs, f"{node_name} generated no preview"
        svg_item = next((p for p in prevs if p["kind"] == "svg"), None)
        assert svg_item is not None, f"{node_name} missing SVG preview"
        svg_path = odir / svg_item["path"]
        assert svg_path.is_file()
        assert ".comfybio_preview" not in svg_item["filename"]
        root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        assert root.tag.endswith("svg")

    # Verify summarize_node_output propagates previews + html_reports + cache invariance on odir
    _, data = summarize_node_output("Fastp", ("json", "html"), (str(fp_json), str(fp_html)), duration_s=0.5, status="SUCCESS")
    assert len(data["previews"]) == 1
    assert len(data["html_reports"]) == 1
    assert compute_input_fingerprint("STARAlign", {"read1": str(fp_dir)}) == compute_input_fingerprint(
        "STARAlign", {"read1": str(fp_dir)}
    )


def test_preview_route_security_guard(tmp_path, monkeypatch):
    import asyncio
    import importlib.util
    import urllib.parse
    from pathlib import Path

    root_dir = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("comfybio_root_entry", root_dir / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    out_root = tmp_path / "out_root"
    out_root.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    monkeypatch.setattr(mod, "get_default_output_root", lambda: out_root)
    mod.LAST_NODE_SUMMARIES.clear()

    allowed_svg = out_root / "fastp_summary.comfybio_preview.svg"
    allowed_svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    disallowed_ext = out_root / "secret.py"
    disallowed_ext.write_text("SECRET = 1", encoding="utf-8")
    outside_png = outside_dir / "leak.png"
    outside_png.write_bytes(b"\x89PNG\r\n\x1a\n")
    whitelisted_outside = outside_dir / "recorded.png"
    whitelisted_outside.write_bytes(b"\x89PNG\r\n\x1a\n")

    assert mod._resolve_allowed_preview_path(str(allowed_svg)) == allowed_svg.resolve()
    assert mod._resolve_allowed_preview_path(str(disallowed_ext)) is None
    assert mod._resolve_allowed_preview_path(str(outside_png)) is None
    assert mod._resolve_allowed_preview_path(f"{out_root}/../outside/leak.png") is None
    assert mod._resolve_allowed_preview_path(str(out_root / "missing.png")) is None

    # Explicitly recorded preview path in LAST_NODE_SUMMARIES is allowed even in custom output_dir
    mod.LAST_NODE_SUMMARIES["custom_node"] = {
        "previews": [{"path": str(whitelisted_outside)}],
        "html_reports": [],
    }
    assert mod._resolve_allowed_preview_path(str(whitelisted_outside)) == whitelisted_outside.resolve()

    # If aiohttp is available, exercise the live /comfybio/preview handler
    try:
        from aiohttp.test_utils import make_mocked_request  # type: ignore
    except ImportError:
        return

    routes = {}

    class FakeRouter:
        def get(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

    class FakeServer:
        routes = FakeRouter()
        _comfybio_routes_registered = False

    mod._register_summary_route(server_instance=FakeServer())
    handler = routes["/comfybio/preview"]

    def _q(p):
        return urllib.parse.quote(str(p), safe="")

    async def _exercise():
        resp_inline = await handler(make_mocked_request("GET", f"/comfybio/preview?path={_q(allowed_svg)}"))
        assert resp_inline.status == 200
        assert "image/svg+xml" in resp_inline.headers.get("Content-Type", "")
        assert "Content-Disposition" not in resp_inline.headers

        resp_dl = await handler(make_mocked_request("GET", f"/comfybio/preview?path={_q(allowed_svg)}&download=1"))
        assert resp_dl.status == 200
        assert resp_dl.headers.get("Content-Disposition") == 'attachment; filename="fastp_summary.svg"'

        resp_403 = await handler(make_mocked_request("GET", f"/comfybio/preview?path={_q(outside_png)}"))
        assert resp_403.status == 403

        resp_404 = await handler(
            make_mocked_request("GET", f"/comfybio/preview?path={_q(out_root / 'missing.svg')}")
        )
        assert resp_404.status == 404

    asyncio.run(_exercise())


def test_interactive_preview_sliders_render_and_route_security(tmp_path, monkeypatch):
    import asyncio
    import importlib.util
    import urllib.parse
    import xml.etree.ElementTree as ET
    from pathlib import Path

    from bioflow.runtime.artifacts import compute_input_fingerprint
    from nodes.preview_plots import collect_node_previews, render_interactive_preview

    out_root = tmp_path / "out_root"
    out_root.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    # 1) Prepare realistic files covering all 6 interactive renderers
    de_dir = out_root / "deseq2"
    de_dir.mkdir()
    de_csv = de_dir / "deseq2_results.csv"
    de_rows = [
        "gene_id,baseMean,log2FoldChange,padj",
        "GENE1,500.0,3.1,1e-6",
        "GENE2,250.0,-2.4,0.002",
        "GENE3,120.0,0.8,0.08",
        "GENE4,40.0,-0.4,0.4",
    ] + [f"GENE{i},80.0,{1.5 if i % 2 else -1.5},0.02" for i in range(5, 13)]
    de_csv.write_text("\n".join(de_rows) + "\n", encoding="utf-8")
    norm_csv = de_dir / "normalized_counts.csv"
    norm_rows = [
        "gene_id,S1,S2,S3,S4",
        "GENE1,10,12,80,95",
        "GENE2,90,88,15,12",
        "GENE3,30,35,55,60",
        "GENE4,50,48,52,49",
    ] + [f"GENE{i},{10 + i},{12 + i},{60 + i},{70 + i}" for i in range(5, 13)]
    norm_csv.write_text("\n".join(norm_rows) + "\n", encoding="utf-8")

    tx_dir = out_root / "tximport"
    tx_dir.mkdir()
    (tx_dir / "gene_counts.tsv").write_text(
        "gene_id\tS1\tS2\tS3\nG1\t10\t20\t80\nG2\t50\t45\t5\nG3\t12\t15\t18\n",
        encoding="utf-8",
    )

    fc_dir = out_root / "featurecounts"
    fc_dir.mkdir()
    (fc_dir / "featureCounts.txt").write_text(
        "# Program:featureCounts v2.0\n"
        "Geneid\tChr\tStart\tEnd\tStrand\tLength\t/tmp/S1.picard.markdup.bam\t/tmp/S2.sorted.bam\n"
        "G1\tchr1\t1\t100\t+\t100\t5\t90\n"
        "G2\tchr1\t200\t300\t+\t100\t80\t10\n",
        encoding="utf-8",
    )
    (fc_dir / "featureCounts.txt.summary").write_text(
        "Status\tS1.bam\tS2.bam\nAssigned\t85\t100\nUnassigned_NoFeatures\t15\t10\n",
        encoding="utf-8",
    )

    pca_dir = out_root / "pca"
    pca_dir.mkdir()
    pca_tsv = pca_dir / "sample_pca.tsv"
    pca_tsv.write_text("PC1\tPC2\tsample\n-4.2\t1.5\tCtrl_1\n3.9\t-1.2\tTrt_1\n", encoding="utf-8")
    (pca_dir / "sample_pca.png").write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    dr_dir = out_root / "dupradar"
    dr_dir.mkdir()
    dr_tsv = dr_dir / "S1.dupradar.tsv"
    dr_tsv.write_text(
        "ID\tgeneLength\tallCounts\tfilteredCounts\tdupRate\tRPK\tRPKM\n"
        "g1\t1000\t10\t8\t0.10\t10\t5.0\n"
        "g2\t1000\t200\t120\t0.40\t200\t80.0\n"
        "g3\t1000\t2000\t400\t0.80\t2000\t500.0\n",
        encoding="utf-8",
    )

    ps_dir = out_root / "preseq"
    ps_dir.mkdir()
    ps_txt = ps_dir / "S1.lc_extrap.txt"
    ps_txt.write_text(
        "TOTAL_READS\tEXPECTED_DISTINCT\tLOWER_0.95CI\tUPPER_0.95CI\n"
        "0\t0\t0\t0\n1000000\t920000\t900000\t940000\n2000000\t1650000\t1600000\t1700000\n4000000\t2700000\t2600000\t2800000\n",
        encoding="utf-8",
    )

    # Verify all 6 interactive renderers + meaningful parameter effects + valid XML
    vol_lo, _ = render_interactive_preview("volcano", [de_csv], params={"lfc": "2.0", "padj": "0.01", "top_n": "1"})
    vol_hi, vol_dl = render_interactive_preview("volcano", [de_csv], params={"lfc": "0.5", "padj": "0.1", "top_n": "3"})
    assert vol_lo != vol_hi and "Up=1, Down=1" in vol_lo and "Up=6, Down=5" in vol_hi
    assert vol_dl.endswith("_volcano_lfc0.5_padj0.1.svg")
    assert ET.fromstring(vol_hi).tag.endswith("svg")
    vol_styled, _ = render_interactive_preview("volcano", [de_csv], params={"lfc": "0.5", "padj": "0.1", "top_n": "3", "dot_r": "5", "font": "13"})
    assert 'r="5"' in vol_styled and 'font-size="13.0"' in vol_styled

    ma_lo, _ = render_interactive_preview("ma", [de_csv], params={"lfc": "2.0", "padj": "0.01", "top_n": "1"})
    ma_hi, _ = render_interactive_preview("ma", [de_csv], params={"lfc": "0.5", "padj": "0.1", "top_n": "2"})
    assert ma_lo != ma_hi and "MA Plot" in ma_hi
    assert ET.fromstring(ma_hi).tag.endswith("svg")
    ma_styled, _ = render_interactive_preview("ma", [de_csv], params={"lfc": "0.5", "padj": "0.1", "top_n": "2", "dot_r": "5", "font": "13"})
    assert 'r="5"' in ma_styled and 'font-size="13.0"' in ma_styled

    hm_a, _ = render_interactive_preview("heatmap", [norm_csv], de_csv, params={"top_n": "5", "zclip": "1.5", "palette": "Warm"})
    hm_b, hm_dl = render_interactive_preview("heatmap", [norm_csv], de_csv, params={"top_n": "10", "zclip": "3.0", "palette": "Viridis"})
    assert hm_a != hm_b and "5 genes" in hm_a and "10 genes" in hm_b
    assert "Viridis" in hm_b and hm_dl.endswith("Viridis.svg")
    assert ET.fromstring(hm_b).tag.endswith("svg")

    pca_a, _ = render_interactive_preview("pca", [pca_tsv], params={"dot_r": "3", "font": "0", "pad": "0.10"})
    pca_b, _ = render_interactive_preview("pca", [pca_tsv], params={"dot_r": "10", "font": "12", "pad": "0.35"})
    assert pca_a != pca_b and "Ctrl_1" not in pca_a and "Ctrl_1" in pca_b
    assert ET.fromstring(pca_b).tag.endswith("svg")

    dr_a, _ = render_interactive_preview("dupradar", [dr_tsv], params={"bins": "4", "min_rpkm": "0", "alpha": "0.2"})
    dr_b, _ = render_interactive_preview("dupradar", [dr_tsv], params={"bins": "16", "min_rpkm": "50", "alpha": "0.9"})
    assert dr_a != dr_b and "3 genes" in dr_a and "2 genes" in dr_b
    assert ET.fromstring(dr_b).tag.endswith("svg")

    ps_on, _ = render_interactive_preview("preseq", [ps_txt], params={"x_pct": "100", "ci": "on"})
    ps_off, ps_dl = render_interactive_preview("preseq", [ps_txt], params={"x_pct": "50", "ci": "off"})
    assert ps_on != ps_off and "<polygon " in ps_on and "<polygon " not in ps_off
    assert ps_dl == "preseq_complexity_50pct_ci_off.svg"
    assert ET.fromstring(ps_off).tag.endswith("svg")

    # Verify collect_node_previews attaches interactive metadata cleanly & keeps cache invariance
    fp_before = compute_input_fingerprint("DESeq2", {"dir": str(de_dir)})
    de_prevs, _ = collect_node_previews("DESeq2", (str(de_csv), str(norm_csv)), de_dir)
    assert [p.get("interactive", {}).get("renderer") for p in de_prevs] == ["volcano", "heatmap", "ma"]
    for prev in de_prevs:
        ctrls = prev["interactive"]["controls"]
        assert any(not c.get("advanced") for c in ctrls), f"{prev['interactive']['renderer']} missing quick controls"
        assert any(c.get("advanced") for c in ctrls), f"{prev['interactive']['renderer']} missing advanced controls"
    assert de_prevs[1]["title"] == "Normalized DEG Heatmap"
    assert de_prevs[1]["interactive"]["aux_source"] == str(de_csv.resolve())
    assert compute_input_fingerprint("DESeq2", {"dir": str(de_dir)}) == fp_before

    pca_prevs, _ = collect_node_previews("SamplePCA", (str(pca_tsv),), pca_dir)
    pca_ctrls = pca_prevs[0]["interactive"]["controls"]
    assert any(not c.get("advanced") for c in pca_ctrls) and any(c.get("advanced") for c in pca_ctrls)

    dr_prevs, _ = collect_node_previews("DupRadar", (str(dr_tsv),), dr_dir)
    dr_ctrls = dr_prevs[0]["interactive"]["controls"]
    assert any(not c.get("advanced") for c in dr_ctrls) and any(c.get("advanced") for c in dr_ctrls)

    ps_prevs, _ = collect_node_previews("Preseq", (str(ps_txt),), ps_dir)
    ps_ctrls = ps_prevs[0]["interactive"]["controls"]
    assert any(not c.get("advanced") for c in ps_ctrls) and any(c.get("advanced") for c in ps_ctrls)

    tx_prevs, _ = collect_node_previews("Tximport", (str(tx_dir / "gene_counts.tsv"),), tx_dir)
    assert [p.get("interactive", {}).get("renderer") for p in tx_prevs] == ["heatmap"]
    assert tx_prevs[0]["title"] == "Abundance Heatmap"

    fc_prevs, _ = collect_node_previews(
        "FeatureCounts", (str(fc_dir / "featureCounts.txt"), str(fc_dir / "featureCounts.txt.summary")), fc_dir
    )
    assert [p.get("interactive", {}).get("renderer") for p in fc_prevs] == ["heatmap", None]

    # When sample_pca.tsv is present, static sample_pca.png is suppressed so Sample PCA appears only once
    pca_prevs, _ = collect_node_previews("SamplePCA", (str(pca_tsv), str(pca_dir / "sample_pca.png")), pca_dir)
    assert len(pca_prevs) == 1
    assert pca_prevs[0]["interactive"]["renderer"] == "pca"
    assert pca_prevs[0]["title"] == "Sample PCA"

    dr_prevs, _ = collect_node_previews("DupRadar", (str(dr_tsv),), dr_dir)
    assert dr_prevs[0]["interactive"]["renderer"] == "dupradar"

    ps_prevs, _ = collect_node_previews("Preseq", (str(ps_txt),), ps_dir)
    assert ps_prevs[0]["interactive"]["renderer"] == "preseq"

    # Security guard & route handler tests for /comfybio/preview_render
    root_dir = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("comfybio_root_entry_render", root_dir / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    monkeypatch.setattr(mod, "get_default_output_root", lambda: out_root)
    mod.LAST_NODE_SUMMARIES.clear()

    outside_csv = outside_dir / "secret.csv"
    outside_csv.write_text("gene_id,log2FoldChange,padj\nG,2.0,0.01\n", encoding="utf-8")
    bad_ext = out_root / "evil.py"
    bad_ext.write_text("x=1", encoding="utf-8")
    whitelisted_csv = outside_dir / "recorded_results.csv"
    whitelisted_csv.write_text("gene_id,log2FoldChange,padj\nG,2.0,0.01\n", encoding="utf-8")

    assert mod._is_authorized_data_source(de_csv.resolve()) is True
    assert mod._is_authorized_data_source(outside_csv.resolve()) is False
    assert mod._is_authorized_data_source(bad_ext.resolve()) is False

    mod.LAST_NODE_SUMMARIES["ext_node"] = {
        "previews": [{"interactive": {"renderer": "volcano", "source": str(whitelisted_csv), "aux_source": ""}}],
        "html_reports": [],
    }
    assert mod._is_authorized_data_source(whitelisted_csv.resolve()) is True

    try:
        from aiohttp.test_utils import make_mocked_request  # type: ignore
    except ImportError:
        return

    routes = {}

    class FakeRouter:
        def get(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

    class FakeServer:
        routes = FakeRouter()
        _comfybio_routes_registered = False

    mod._register_summary_route(server_instance=FakeServer())
    handler = routes["/comfybio/preview_render"]

    def _q(v):
        return urllib.parse.quote(str(v), safe="")

    async def _exercise_render():
        r_ok = await handler(
            make_mocked_request(
                "GET",
                f"/comfybio/preview_render?renderer=volcano&source={_q(de_csv)}&lfc=1.5&padj=0.05&top_n=2",
            )
        )
        assert r_ok.status == 200
        assert "image/svg+xml" in r_ok.headers.get("Content-Type", "")
        assert "Content-Disposition" not in r_ok.headers
        assert ET.fromstring(r_ok.body.decode("utf-8")).tag.endswith("svg")

        r_dl = await handler(
            make_mocked_request(
                "GET",
                f"/comfybio/preview_render?renderer=heatmap&source={_q(norm_csv)}&aux_source={_q(de_csv)}&top_n=3&palette=Viridis&download=1",
            )
        )
        assert r_dl.status == 200
        assert "Viridis.svg" in r_dl.headers.get("Content-Disposition", "")

        r_400 = await handler(make_mocked_request("GET", f"/comfybio/preview_render?renderer=unknown&source={_q(de_csv)}"))
        assert r_400.status == 400

        r_403_ext = await handler(make_mocked_request("GET", f"/comfybio/preview_render?renderer=volcano&source={_q(outside_csv)}"))
        assert r_403_ext.status == 403

        r_403_py = await handler(make_mocked_request("GET", f"/comfybio/preview_render?renderer=volcano&source={_q(bad_ext)}"))
        assert r_403_py.status == 403

        r_404 = await handler(make_mocked_request("GET", f"/comfybio/preview_render?renderer=volcano&source={_q(out_root / 'missing.csv')}"))
        assert r_404.status == 404

    asyncio.run(_exercise_render())


def test_multiqc_summary_aggregation_and_routes(tmp_path, monkeypatch):
    import asyncio
    import importlib.util
    import json
    from pathlib import Path

    from nodes.common import summarize_node_output
    from nodes.multiqc_summary import _canonical_sample_id, build_multiqc_summary

    assert _canonical_sample_id("SRR1_1.fastq.gz_trimming_report.txt") == "SRR1"
    assert _canonical_sample_id("SRR1.picard.markdup.bam") == "SRR1"
    assert _canonical_sample_id("SRR1.sorted.bam") == "SRR1"
    assert _canonical_sample_id("SRR1_1") == "SRR1"

    out_root = tmp_path / "output"
    out_root.mkdir()

    # 1) TrimGalore
    tg_dir = out_root / "TrimGalore" / "SRR1"
    tg_dir.mkdir(parents=True)
    tg_fq = tg_dir / "SRR1_1_val_1.fq.gz"
    tg_fq.write_bytes(b"fq")
    (tg_dir / "SRR1_1.fastq.gz_trimming_report.txt").write_text(
        "Total reads processed:               50,000\n"
        "Reads with adapters:                 10,000 (20.0%)\n"
        "Reads written (passing filters):     49,500 (99.0%)\n",
        encoding="utf-8",
    )
    _, tg_sum = summarize_node_output("TrimGalore", ("read1",), (str(tg_fq),), 1.2)
    assert any("TrimGalore" in l and "kept=99.0%" in l for l in tg_sum["analysis_lines"])

    # 2) STAR
    star_dir = out_root / "STARAlignReads"
    star_dir.mkdir()
    (star_dir / "SRR1.Log.final.out").write_text(
        "Number of input reads |\t100000\nUniquely mapped reads % |\t86.5%\n",
        encoding="utf-8",
    )

    # 3) Salmon
    sal_dir = out_root / "SalmonQuantReads" / "SRR1" / "aux_info"
    sal_dir.mkdir(parents=True)
    (sal_dir / "meta_info.json").write_text(
        json.dumps({"num_processed": 100000, "num_mapped": 84000, "percent_mapped": 84.0}),
        encoding="utf-8",
    )

    # 4) SamtoolsStats
    st_dir = out_root / "SamtoolsStats"
    st_dir.mkdir()
    (st_dir / "SRR1.stats.txt").write_text(
        "SN\traw total sequences:\t100000\nSN\treads mapped:\t95000\n"
        "SN\treads paired:\t100000\nSN\treads properly paired:\t91000\n",
        encoding="utf-8",
    )

    # 5) PicardMarkDuplicates
    pic_dir = out_root / "PicardMarkDuplicates"
    pic_dir.mkdir()
    pic_bam = pic_dir / "SRR1.picard.markdup.bam"
    pic_bam.write_bytes(b"bam")
    (pic_dir / "SRR1.markdup.metrics.txt").write_text(
        "## METRICS CLASS\n"
        "LIBRARY\tREAD_PAIRS_EXAMINED\tPERCENT_DUPLICATION\n"
        "lib1\t45000\t0.152\n",
        encoding="utf-8",
    )
    _, pic_sum = summarize_node_output("PicardMarkDuplicates", ("bam",), (str(pic_bam),), 0.9)
    assert any("Picard" in l and "dup=15.2%" in l for l in pic_sum["analysis_lines"])

    # 6) FeatureCounts
    fc_dir = out_root / "FeatureCounts"
    fc_dir.mkdir()
    (fc_dir / "counts.txt.summary").write_text(
        "Status\t/tmp/SRR1.picard.markdup.bam\nAssigned\t780\nUnassigned_NoFeatures\t220\n",
        encoding="utf-8",
    )

    # 7) RSeQC
    rs_dir = out_root / "RSeQCInferExperiment"
    rs_dir.mkdir()
    (rs_dir / "SRR1.infer_experiment.txt").write_text(
        'This is PairEnd Data\nFraction of reads explained by "1+-,1-+,2++,2--": 0.96\n',
        encoding="utf-8",
    )

    # 8) QualimapRNASeq
    qm_dir = out_root / "QualimapRNASeq" / "SRR1"
    qm_dir.mkdir(parents=True)
    (qm_dir / "rnaseq_qc_results.txt").write_text(
        "    exonic =  65,000 (82.50%)\n    intronic = 5,000 (6.35%)\n"
        "    intergenic = 8,700 (11.15%)\n    5'-3' bias = 0.91\n",
        encoding="utf-8",
    )
    _, qm_sum = summarize_node_output("QualimapRNASeq", ("report_dir",), (str(out_root / "QualimapRNASeq"),), 1.5)
    assert any("Qualimap" in l and "exonic=82.50%" in l for l in qm_sum["analysis_lines"])

    # 9) DESeq2 stage summary
    de_dir = out_root / "DESeq2"
    de_dir.mkdir()
    (de_dir / "summary.json").write_text(
        json.dumps({"total_genes_tested": 100, "total_significant_degs": 12, "significant_upregulated": 7, "significant_downregulated": 5, "contrast_target": "trt", "contrast_reference": "ctrl"}),
        encoding="utf-8",
    )

    # Build MultiQC summary from output_root fallback (empty LAST_NODE_SUMMARIES) & from recorded summaries
    mq = build_multiqc_summary({}, out_root)
    assert len(mq["rows"]) == 1
    row = mq["rows"][0]
    assert row["sample"] == "SRR1"
    assert row["trim_kept_pct"] == 99.0
    assert row["trim_adapter_pct"] == 20.0
    assert row["star_uniq_pct"] == 86.5
    assert row["salmon_pct"] == 84.0
    assert row["mapped_pct"] == 95.0
    assert row["proper_pct"] == 91.0
    assert row["dup_pct"] == 15.2
    assert row["assigned_pct"] == 78.0
    assert row["exonic_pct"] == 82.5
    assert "96%" in str(row["strand_dom"])
    assert "Sample,Trim Kept %" in mq["csv_text"]
    assert len(mq["stages"]) >= 1

    # Also test route GET /comfybio/multiqc_summary if aiohttp installed
    root_dir = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("comfybio_root_entry_mq", root_dir / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "get_default_output_root", lambda: out_root)
    mod.LAST_NODE_SUMMARIES.clear()
    mod.LAST_NODE_SUMMARIES["n1"] = pic_sum

    try:
        from aiohttp.test_utils import make_mocked_request  # type: ignore
    except ImportError:
        return

    routes = {}

    class FakeRouter:
        def get(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

        def post(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

    class FakeServer:
        routes = FakeRouter()
        _comfybio_routes_registered = False

    mod._register_summary_route(server_instance=FakeServer())
    mq_handler = routes["/comfybio/multiqc_summary"]

    async def _exercise_mq():
        r_json = await mq_handler(make_mocked_request("GET", "/comfybio/multiqc_summary"))
        assert r_json.status == 200
        payload = json.loads(r_json.body.decode("utf-8"))
        assert payload["rows"][0]["sample"] == "SRR1"
        assert payload["rows"][0]["dup_pct"] == 15.2

        r_csv = await mq_handler(make_mocked_request("GET", "/comfybio/multiqc_summary?download=csv"))
        assert r_csv.status == 200
        assert "text/csv" in r_csv.headers.get("Content-Type", "")
        assert "comfybio_multiqc_summary.csv" in r_csv.headers.get("Content-Disposition", "")
        assert "SRR1" in r_csv.text

    asyncio.run(_exercise_mq())


def test_result_inspector_and_routes(tmp_path, monkeypatch):
    import asyncio
    import gzip
    import importlib.util
    import json
    import struct
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    from nodes.common import summarize_node_output
    from nodes.result_inspector import inspect_node_results, preview_output_file

    out_root = tmp_path / "output"
    out_root.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_output_directory=lambda: str(out_root)))

    # 1) Multi-sample summarize_node_output lifts to common parent dir & records paths
    tg_dir = out_root / "TrimGalore_2"
    (tg_dir / "SRR1").mkdir(parents=True)
    (tg_dir / "SRR2").mkdir(parents=True)
    tg1_fq = tg_dir / "SRR1" / "SRR1.trimmed.R1.fq.gz"
    tg2_fq = tg_dir / "SRR2" / "SRR2.trimmed.R1.fq.gz"
    with gzip.open(tg1_fq, "wt", encoding="utf-8") as fh:
        fh.write("@read1\nACGTACGT\n+\nIIIIIIII\n@read2\nTGCATGCA\n+\nIIIIIIII\n")
    with gzip.open(tg2_fq, "wt", encoding="utf-8") as fh:
        fh.write("@readA\nGGGGCCCC\n+\nIIIIIIII\n")
    (tg_dir / "SRR1" / "SRR1_1.fastq.gz_trimming_report.txt").write_text(
        "Total reads processed:               10,000\n"
        "Reads with adapters:                  1,500 (15.0%)\n"
        "Reads written (passing filters):      9,800 (98.0%)\n",
        encoding="utf-8",
    )
    (tg_dir / "SRR2" / "SRR2_1.fastq.gz_trimming_report.txt").write_text(
        "Total reads processed:               20,000\n"
        "Reads with adapters:                  2,000 (10.0%)\n"
        "Reads written (passing filters):     19,400 (97.0%)\n",
        encoding="utf-8",
    )
    _, tg_sum = summarize_node_output("TrimGalore", ("read1",), (f"{tg1_fq},{tg2_fq}",), 1.5)
    assert Path(tg_sum["output_dir"]) == tg_dir.resolve()
    assert len(tg_sum["outputs"][0]["paths"]) == 2

    # Even if an old cached summary had only the child sample dir, resolve_node_output_dir lifts to TrimGalore_2
    tg_inspected = inspect_node_results("TrimGalore", {"node_class": "TrimGalore", "output_dir": str(tg_dir / "SRR1")}, out_root)
    assert Path(tg_inspected["output_dir"]) == tg_dir.resolve()
    assert len(tg_inspected["tables"][0]["rows"]) == 2
    assert any(k["label"] == "Samples" and k["value"] == "2" for k in tg_inspected["kpis"])
    fq_pv = preview_output_file(tg1_fq)
    assert fq_pv["kind"] == "text" and "@read1" in fq_pv["text"]

    # 2) STARAlignReads multi-sample lift
    star_dir = out_root / "STARAlignReads_3"
    (star_dir / "S1").mkdir(parents=True)
    (star_dir / "S2").mkdir(parents=True)
    (star_dir / "S1" / "S1.Log.final.out").write_text(
        "Number of input reads |\t10000\nUniquely mapped reads number |\t8500\n"
        "Uniquely mapped reads % |\t85.00%\n% of reads mapped to multiple loci |\t3.00%\nAverage mapped length |\t148.5\n",
        encoding="utf-8",
    )
    (star_dir / "S2" / "S2.Log.final.out").write_text(
        "Number of input reads |\t12000\nUniquely mapped reads number |\t10800\n"
        "Uniquely mapped reads % |\t90.00%\n% of reads mapped to multiple loci |\t2.00%\nAverage mapped length |\t149.1\n",
        encoding="utf-8",
    )
    star_res = inspect_node_results("STARAlignReads", {"node_class": "STARAlignReads", "output_dir": str(star_dir / "S1")}, out_root)
    assert Path(star_res["output_dir"]) == star_dir.resolve()
    assert len(star_res["tables"][0]["rows"]) == 2
    assert any("10,000" in row for row in star_res["tables"][0]["rows"])

    # 3) PicardMarkDuplicates
    pic_dir = out_root / "PicardMarkDuplicates"
    pic_dir.mkdir()
    pic_m = pic_dir / "S1.markdup.metrics.txt"
    pic_m.write_text(
        "## METRICS CLASS\n"
        "LIBRARY\tUNMAPPED_READS\tREAD_PAIRS_EXAMINED\tREAD_PAIR_DUPLICATES\tREAD_PAIR_OPTICAL_DUPLICATES\tPERCENT_DUPLICATION\tESTIMATED_LIBRARY_SIZE\n"
        "lib1\t100\t50000\t5000\t200\t0.10\t120000\n\n"
        "## HISTOGRAM\nBIN\tVALUE\n1.0\t100\n",
        encoding="utf-8",
    )
    pic_res = inspect_node_results("PicardMarkDuplicates", {"node_class": "PicardMarkDuplicates", "output_dir": str(pic_dir)}, out_root)
    assert len(pic_res["tables"][0]["rows"]) == 1
    assert "10.00%" in pic_res["tables"][0]["rows"][0]
    pic_pv = preview_output_file(pic_m)
    assert pic_pv["kind"] == "table" and pic_pv["total_rows"] == 1

    # 4) FeatureCounts
    fc_dir = out_root / "FeatureCounts"
    fc_dir.mkdir()
    (fc_dir / "featureCounts.txt").write_text(
        "# Program:featureCounts v2.0.6\nGeneid\tChr\tStart\tEnd\tStrand\tLength\tS1\n"
        "G1\tchr1\t1\t100\t+\t100\t42\n",
        encoding="utf-8",
    )
    (fc_dir / "featureCounts.txt.summary").write_text(
        "Status\t/tmp/S1.bam\nAssigned\t800\nUnassigned_Ambiguity\t50\nUnassigned_MultiMapping\t50\nUnassigned_NoFeatures\t100\n",
        encoding="utf-8",
    )
    fc_res = inspect_node_results("FeatureCounts", {"node_class": "FeatureCounts", "output_dir": str(fc_dir)}, out_root)
    assert fc_res["default_file"]["name"] == "featureCounts.txt.summary"
    assert fc_res["tables"][0]["rows"][0][2] == "80.0%"

    # 5) DESeq2 & JSON preview
    de_dir = out_root / "DESeq2"
    de_dir.mkdir()
    (de_dir / "summary.json").write_text(
        json.dumps({"total_genes_tested": 200, "total_significant_degs": 5, "significant_upregulated": 3, "significant_downregulated": 2, "contrast_target": "trt", "contrast_reference": "ctrl", "alpha": 0.05}),
        encoding="utf-8",
    )
    de_csv = de_dir / "deseq2_results.csv"
    de_csv.write_text("gene_id,baseMean,log2FoldChange,lfcSE,pvalue,padj\nG1,120.5,2.4,0.3,1e-6,5e-5\nG2,45.0,-1.8,0.4,1e-4,0.002\n", encoding="utf-8")
    de_res = inspect_node_results("DESeq2", {"node_class": "DESeq2", "output_dir": str(de_dir)}, out_root)
    assert any(k["label"] == "Significant DEGs" and k["value"] == "5" for k in de_res["kpis"])
    assert de_res["default_file"]["name"] == "deseq2_results.csv"
    assert de_res["default_preview"]["kind"] == "table" and de_res["default_preview"]["rows"][0][0] == "G1"

    # 6) StringTie & Salmon
    st_dir = out_root / "StringTie" / "S1"
    st_dir.mkdir(parents=True)
    (st_dir / "S1.gene_abund.tsv").write_text("Gene ID\tGene Name\tTPM\nG1\tACTB\t155.2\nG2\tZERO\t0.0\n", encoding="utf-8")
    gtf_p = st_dir / "S1.transcripts.gtf"
    gtf_p.write_text('chr1\tStringTie\ttranscript\t1\t500\t1000\t+\t.\tgene_id "G1";\nchr1\tStringTie\texon\t1\t200\t1000\t+\t.\tgene_id "G1";\n', encoding="utf-8")
    st_res = inspect_node_results("StringTie", {"node_class": "StringTie", "output_dir": str(st_dir)}, out_root)
    assert Path(st_res["output_dir"]) == (out_root / "StringTie").resolve()
    assert "ACTB (155.2)" in st_res["tables"][0]["rows"][0]
    assert preview_output_file(gtf_p)["columns"][0] == "seqname"

    sal_dir = out_root / "SalmonQuantReads" / "S1" / "aux_info"
    sal_dir.mkdir(parents=True)
    (sal_dir / "meta_info.json").write_text(json.dumps({"num_processed": 50000, "num_mapped": 42000, "percent_mapped": 84.0, "library_types": ["ISR"], "num_targets": 6000}), encoding="utf-8")
    sal_res = inspect_node_results("SalmonQuantReads", {"node_class": "SalmonQuantReads", "output_dir": str(out_root / "SalmonQuantReads" / "S1")}, out_root)
    assert sal_res["tables"][0]["rows"][0][3] == "84.00%"

    # 7) Synthetic BAM BGZF header + .bai index
    bam_dir = out_root / "SamtoolsSort"
    bam_dir.mkdir()
    bam_p = bam_dir / "S1.sorted.bam"
    Path(f"{bam_p}.bai").write_bytes(b"BAI\x01")
    sam_hdr = b"@HD\tVN:1.6\tSO:coordinate\n@RG\tID:rg1\tSM:S1\n@PG\tID:STAR\tPN:STAR\tVN:2.7.11b\n"
    ref_name = b"chrI\x00"
    with gzip.open(bam_p, "wb") as fh:
        fh.write(b"BAM\x01")
        fh.write(struct.pack("<I", len(sam_hdr)))
        fh.write(sam_hdr)
        fh.write(struct.pack("<i", 1))
        fh.write(struct.pack("<I", len(ref_name)))
        fh.write(ref_name)
        fh.write(struct.pack("<i", 230218))
    bam_res = inspect_node_results("SamtoolsSort", {"node_class": "SamtoolsSort", "output_dir": str(bam_dir)}, out_root)
    assert bam_res["tables"][0]["rows"][0][3] == "coordinate"
    assert bam_res["default_preview"]["kind"] == "bam"
    assert bam_res["default_preview"]["has_index"] is True
    assert bam_res["default_preview"]["total_ref_bp"] == 230218

    # 8) Synthetic BigWig header (0x888FFC26 little-endian)
    bw_dir = out_root / "BedGraphToBigWig"
    bw_dir.mkdir()
    bw_p = bw_dir / "S1.fwd.bw"
    bw_hdr = struct.pack("<IHHQQQHHQQIQ", 0x888FFC26, 4, 5, 0, 0, 0, 0, 0, 0, 64, 32768, 0)
    bw_sum = struct.pack("<Qdddd", 1000, 0.0, 42.5, 5000.0, 45000.0)
    bw_p.write_bytes(bw_hdr + bw_sum)
    bw_res = inspect_node_results("BedGraphToBigWig", {"node_class": "BedGraphToBigWig", "output_dir": str(bw_dir)}, out_root)
    assert bw_res["default_preview"]["kind"] == "bigwig"
    assert bw_res["default_preview"]["bases_covered"] == 1000
    assert bw_res["default_preview"]["mean"] == 5.0
    assert bw_res["default_preview"]["max"] == 42.5

    # 9) Route tests for /comfybio/node_results & /comfybio/file_preview
    root_dir = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("comfybio_root_entry_inspector", root_dir / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "get_default_output_root", lambda: out_root)
    mod.LAST_NODE_SUMMARIES.clear()
    mod.LAST_NODE_SUMMARIES["DESeq2"] = {"node_class": "DESeq2", "node_id": "12", "output_dir": str(de_dir)}
    (de_dir / ".comfybio_cache.json").write_text('{"secret":true}', encoding="utf-8")
    outside_txt = outside_dir / "secret.txt"
    outside_txt.write_text("top secret", encoding="utf-8")

    try:
        from aiohttp.test_utils import make_mocked_request  # type: ignore
    except ImportError:
        return

    routes = {}

    class FakeRouter:
        def get(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

        def post(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

    class FakeServer:
        routes = FakeRouter()
        _comfybio_routes_registered = False

    mod._register_summary_route(server_instance=FakeServer())
    nr_handler = routes["/comfybio/node_results"]
    fp_handler = routes["/comfybio/file_preview"]

    async def _exercise_routes():
        r_nr = await nr_handler(make_mocked_request("GET", "/comfybio/node_results?node_class=DESeq2&node_id=12"))
        assert r_nr.status == 200
        nr_payload = json.loads(r_nr.body.decode("utf-8"))
        assert nr_payload["default_file"]["name"] == "deseq2_results.csv"

        r_nr_403 = await nr_handler(make_mocked_request("GET", f"/comfybio/node_results?node_class=DESeq2&output_dir={outside_dir}"))
        assert r_nr_403.status == 403

        r_fp = await fp_handler(make_mocked_request("GET", f"/comfybio/file_preview?path={de_csv}&max_rows=50"))
        assert r_fp.status == 200
        fp_payload = json.loads(r_fp.body.decode("utf-8"))
        assert fp_payload["kind"] == "table" and fp_payload["rows"][0][0] == "G1"

        r_dl = await fp_handler(make_mocked_request("GET", f"/comfybio/file_preview?path={de_csv}&download=1"))
        assert r_dl.status == 200
        assert "deseq2_results.csv" in r_dl.headers.get("Content-Disposition", "")
        assert b"log2FoldChange" in r_dl.body

        r_dot = await fp_handler(make_mocked_request("GET", f"/comfybio/file_preview?path={de_dir / '.comfybio_cache.json'}"))
        assert r_dot.status == 403

        r_out = await fp_handler(make_mocked_request("GET", f"/comfybio/file_preview?path={outside_txt}"))
        assert r_out.status == 403

        r_404 = await fp_handler(make_mocked_request("GET", f"/comfybio/file_preview?path={de_dir / 'does_not_exist.tsv'}"))
        assert r_404.status == 404

    asyncio.run(_exercise_routes())


def test_scoped_multiqc_summary_isolates_active_workflow(tmp_path, monkeypatch):
    import asyncio
    import importlib.util
    import json
    from pathlib import Path

    from nodes.multiqc_summary import build_multiqc_summary

    out_root = tmp_path / "output"
    out_root.mkdir()
    outside_dir = tmp_path / "outside_forbidden"
    outside_dir.mkdir()

    # Unrelated RNA-seq outputs (Qualimap, TrimGalore, Picard) with SRR1
    rna_qm = out_root / "QualimapRNASeq_2" / "SRR1"
    rna_qm.mkdir(parents=True)
    (rna_qm / "rnaseq_qc_results.txt").write_text(
        "    exonic =  65,000 (82.50%)\n    intronic = 5,000 (6.35%)\n    intergenic = 8,700 (11.15%)\n    5'-3' bias = 0.91\n",
        encoding="utf-8",
    )
    rna_tg = out_root / "TrimGalore_2" / "SRR1"
    rna_tg.mkdir(parents=True)
    (rna_tg / "SRR1_1.fastq.gz_trimming_report.txt").write_text(
        "Total reads processed:               50,000\nReads with adapters:                 5,000 (10.0%)\nReads written (passing filters):     49,500 (99.0%)\n",
        encoding="utf-8",
    )
    rna_pic = out_root / "PicardMarkDuplicates_2"
    rna_pic.mkdir(parents=True)
    (rna_pic / "SRR1.markdup.metrics.txt").write_text(
        "## METRICS CLASS\nLIBRARY\tREAD_PAIRS_EXAMINED\tPERCENT_DUPLICATION\nlib1\t45000\t0.15\n",
        encoding="utf-8",
    )

    # Active Ribo-seq workflow outputs (Cutadapt, STAR nested under /ribo, SamtoolsStats, FeatureCounts)
    ribo_cut = out_root / "Cutadapt_4"
    ribo_cut.mkdir(parents=True)
    (ribo_cut / "ribo.cutadapt.txt").write_text(
        "Total reads processed:            10,000\nReads with adapters:              500 (5.0%)\nReads written (passing filters):  9,800 (98.0%)\n",
        encoding="utf-8",
    )
    ribo_star = out_root / "STARAlignReads_6" / "ribo"
    ribo_star.mkdir(parents=True)
    (ribo_star / "ribo.Log.final.out").write_text(
        "Number of input reads |\t10000\nUniquely mapped reads % |\t77.2%\n",
        encoding="utf-8",
    )
    ribo_st = out_root / "SamtoolsStats_6"
    ribo_st.mkdir(parents=True)
    (ribo_st / "ribo.stats.txt").write_text(
        "SN\traw total sequences:\t9500\nSN\treads mapped:\t9500\n",
        encoding="utf-8",
    )
    ribo_fc = out_root / "FeatureCounts_3"
    ribo_fc.mkdir(parents=True)
    (ribo_fc / "featureCounts.txt.summary").write_text(
        "Status\t/tmp/ribo.sorted.bam\nAssigned\t700\nUnassigned_NoFeatures\t300\n",
        encoding="utf-8",
    )

    summaries = {
        "QualimapRNASeq": {
            "node_class": "QualimapRNASeq",
            "status": "SUCCESS",
            "output_dir": str(out_root / "QualimapRNASeq_2"),
            "analysis_lines": ["Qualimap (SRR1): exonic=82.50%"],
        },
        "TrimGalore": {
            "node_class": "TrimGalore",
            "status": "SUCCESS",
            "output_dir": str(out_root / "TrimGalore_2"),
            "analysis_lines": ["TrimGalore (SRR1): kept=99.0%"],
        },
        "Cutadapt": {
            "node_class": "Cutadapt",
            "status": "SUCCESS",
            "output_dir": str(ribo_cut),
            "analysis_lines": ["Cutadapt (ribo): kept=98.0%"],
        },
        "STARAlignReads": {
            "node_class": "STARAlignReads",
            "status": "SUCCESS",
            "output_dir": str(ribo_star),
            "analysis_lines": ["STAR (ribo): uniq=77.2%"],
        },
        "SamtoolsStats": {
            "node_class": "SamtoolsStats",
            "status": "SUCCESS",
            "output_dir": str(ribo_st),
            "analysis_lines": ["Samtools (ribo): mapped=100.0%"],
        },
        "FeatureCounts": {
            "node_class": "FeatureCounts",
            "status": "SUCCESS",
            "output_dir": str(ribo_fc),
            "analysis_lines": ["FeatureCounts: Assigned=70.0%"],
        },
    }

    ribo_nodes = ["Cutadapt", "STARAlignReads", "SamtoolsStats", "FeatureCounts", "RiboTishPredict"]
    ribo_dirs = [ribo_cut, ribo_star, ribo_st, ribo_fc]
    mq_scoped = build_multiqc_summary(
        summaries,
        out_root,
        scoped=True,
        scoped_dirs=ribo_dirs,
        scoped_node_classes=ribo_nodes,
    )
    assert [r["sample"] for r in mq_scoped["rows"]] == ["ribo"]
    col_keys = {c["key"] for c in mq_scoped["columns"]}
    assert "exonic_pct" not in col_keys
    assert "dup_pct" not in col_keys
    assert "star_uniq_pct" in col_keys
    assert "assigned_pct" in col_keys
    stage_names = {s["node_class"] for s in mq_scoped["stages"]}
    assert "QualimapRNASeq" not in stage_names
    assert "TrimGalore" not in stage_names
    assert stage_names == {"Cutadapt", "STARAlignReads", "SamtoolsStats", "FeatureCounts"}
    assert mq_scoped["existing_html_url"] == ""
    assert str((out_root / "STARAlignReads_6").resolve()) in mq_scoped["scan_dirs"]

    # Empty scoped_dirs returns completely clean empty payload (no global leakage)
    mq_empty = build_multiqc_summary(
        summaries,
        out_root,
        scoped=True,
        scoped_dirs=[],
        scoped_node_classes=ribo_nodes,
    )
    assert mq_empty["rows"] == []
    assert mq_empty["stages"] == []
    assert mq_empty["scan_dirs"] == []
    assert mq_empty["columns"] == [{"key": "sample", "label": "Sample"}]

    # Route tests for GET /comfybio/multiqc_summary?scoped=1&nodes=...&dir=...
    root_dir = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("comfybio_root_entry_scoped_mq", root_dir / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "get_default_output_root", lambda: out_root)
    mod.LAST_NODE_SUMMARIES.clear()
    mod.LAST_NODE_SUMMARIES.update(summaries)

    try:
        from aiohttp.test_utils import make_mocked_request  # type: ignore
    except ImportError:
        return

    routes = {}

    class FakeRouter:
        def get(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

        def post(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

    class FakeServer:
        routes = FakeRouter()
        _comfybio_routes_registered = False

    mod._register_summary_route(server_instance=FakeServer())
    mq_handler = routes["/comfybio/multiqc_summary"]

    async def _exercise_scoped_route():
        qs = (
            f"scoped=1&nodes=Cutadapt,STARAlignReads,SamtoolsStats,FeatureCounts"
            f"&dir={ribo_cut}&dir={ribo_star}&dir={ribo_st}&dir={ribo_fc}"
        )
        r_ok = await mq_handler(make_mocked_request("GET", f"/comfybio/multiqc_summary?{qs}"))
        assert r_ok.status == 200
        payload = json.loads(r_ok.body.decode("utf-8"))
        assert [r["sample"] for r in payload["rows"]] == ["ribo"]
        assert "QualimapRNASeq" not in {s["node_class"] for s in payload["stages"]}

        r_csv = await mq_handler(make_mocked_request("GET", f"/comfybio/multiqc_summary?{qs}&download=csv"))
        assert r_csv.status == 200
        assert "ribo" in r_csv.text and "SRR1" not in r_csv.text

        r_403 = await mq_handler(make_mocked_request("GET", f"/comfybio/multiqc_summary?scoped=1&dir={outside_dir}"))
        assert r_403.status == 403

    asyncio.run(_exercise_scoped_route())


def test_multi_instance_node_summaries_preserved_by_node_id(tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    from nodes.common import LAST_NODE_SUMMARIES, resolve_output_dir, wrap_node_run_with_summary
    from nodes.multiqc_summary import build_multiqc_summary

    out_root = tmp_path / "comfy_out"
    out_root.mkdir()
    monkeypatch.setitem(sys.modules, "folder_paths", SimpleNamespace(get_output_directory=lambda: str(out_root)))
    monkeypatch.setenv("COMFYBIO_DISABLE_DISK_CACHE", "1")

    cur_id = {"val": "5"}
    fake_utils = SimpleNamespace(
        get_executing_context=lambda: SimpleNamespace(prompt_id="p_multi", node_id=cur_id["val"], list_index=0)
    )
    monkeypatch.setitem(sys.modules, "comfy_execution", SimpleNamespace(utils=fake_utils))
    monkeypatch.setitem(sys.modules, "comfy_execution.utils", fake_utils)

    class DummyMultiNode:
        OUTPUT_NODE = True
        FUNCTION = "run"
        RETURN_TYPES = ("STRING",)
        RETURN_NAMES = ("result_txt",)

        def run(self, tag="a", output_dir=""):
            out = resolve_output_dir(output_dir, "DummyMultiNode")
            target = out / f"{tag}.txt"
            target.write_text(f"tag={tag}\n", encoding="utf-8")
            return (str(target),)

    wrap_node_run_with_summary(DummyMultiNode)
    LAST_NODE_SUMMARIES.clear()
    inst = DummyMultiNode()

    cur_id["val"] = "5"
    res5 = inst.run(tag="first")
    cur_id["val"] = "8"
    res8 = inst.run(tag="second")

    assert "DummyMultiNode#5" in LAST_NODE_SUMMARIES
    assert "DummyMultiNode#8" in LAST_NODE_SUMMARIES
    assert LAST_NODE_SUMMARIES["DummyMultiNode#5"]["output_dir"] != LAST_NODE_SUMMARIES["DummyMultiNode#8"]["output_dir"]
    assert res5["ui"]["comfybio_summary"][0]["node_id"] == "5"
    assert res8["ui"]["comfybio_summary"][0]["node_id"] == "8"

    mq = build_multiqc_summary(dict(LAST_NODE_SUMMARIES), out_root)
    multi_stages = [s for s in mq["stages"] if s["node_class"] == "DummyMultiNode"]
    assert {s["node_id"] for s in multi_stages} == {"5", "8"}


def test_node_results_strict_mode_blocks_cross_workflow_fallback(tmp_path, monkeypatch):
    import asyncio
    import importlib.util
    import json
    from pathlib import Path

    from nodes.result_inspector import inspect_node_results

    out_root = tmp_path / "comfy_out"
    fastp_dir = out_root / "Fastp"
    fastp_dir.mkdir(parents=True)
    (fastp_dir / "S1.fastp.json").write_text(
        json.dumps({"summary": {"before_filtering": {"total_reads": 100}, "after_filtering": {"total_reads": 98, "q30_rate": 0.95}}}),
        encoding="utf-8",
    )

    # Strict inspect with no summary must NOT fall back to Fastp on disk
    strict_res = inspect_node_results("Fastp", None, out_root, allow_latest_fallback=False)
    assert strict_res["output_dir"] == ""
    assert strict_res["files"] == []

    root_dir = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("comfybio_root_strict_results", root_dir / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "get_default_output_root", lambda: out_root)
    mod.LAST_NODE_SUMMARIES.clear()
    mod.LAST_NODE_SUMMARIES["Fastp#2"] = {
        "node_class": "Fastp",
        "node_id": "2",
        "output_dir": str(fastp_dir),
    }

    try:
        from aiohttp.test_utils import make_mocked_request  # type: ignore
    except ImportError:
        return

    routes = {}

    class FakeRouter:
        def get(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

        def post(self, path):
            def _dec(fn):
                routes[path] = fn
                return fn
            return _dec

    class FakeServer:
        routes = FakeRouter()
        _comfybio_routes_registered = False

    mod._register_summary_route(server_instance=FakeServer())
    nr_handler = routes["/comfybio/node_results"]

    async def _check():
        # Unexecuted Fastp#99 with strict=1 returns empty even though Fastp#2 exists on disk
        r_miss = await nr_handler(make_mocked_request("GET", "/comfybio/node_results?node_class=Fastp&node_id=99&strict=1"))
        assert r_miss.status == 200
        p_miss = json.loads(r_miss.body.decode("utf-8"))
        assert p_miss["output_dir"] == ""
        assert p_miss["files"] == []

        # Executed Fastp#2 with strict=1 returns its exact directory & files
        r_hit = await nr_handler(make_mocked_request("GET", "/comfybio/node_results?node_class=Fastp&node_id=2&strict=1"))
        assert r_hit.status == 200
        p_hit = json.loads(r_hit.body.decode("utf-8"))
        assert Path(p_hit["output_dir"]) == fastp_dir.resolve()
        assert any(f["name"] == "S1.fastp.json" for f in p_hit["files"])

    asyncio.run(_check())


def test_seed_inputs_disable_control_after_generate():
    bad = []
    for ntype, cls in NODE_CLASS_MAPPINGS.items():
        spec = cls.INPUT_TYPES()
        for sec in ("required", "optional"):
            for name, val in spec.get(sec, {}).items():
                if name in ("seed", "noise_seed") and isinstance(val, (list, tuple)) and val[0] == "INT":
                    cfg = val[1] if len(val) > 1 and isinstance(val[1], dict) else {}
                    if cfg.get("control_after_generate") is not False:
                        bad.append((ntype, name, cfg))
    assert not bad, f"seed INT inputs must set control_after_generate=False: {bad}"


def test_resolve_repo_relative_path_handles_repo_names_and_cwd(tmp_path, monkeypatch):
    from pathlib import Path
    from nodes import common

    repo_root = Path(__file__).resolve().parents[1]
    expected = (repo_root / "data" / "download_all_workflow_data.py").resolve()
    assert expected.is_file()

    monkeypatch.chdir(tmp_path)
    for raw in (
        "custom_nodes/ComfyBIO/data/download_all_workflow_data.py",
        "./custom_nodes/ComfyBIO/data/download_all_workflow_data.py",
        "custom_nodes/ComfyBioWMS/data/download_all_workflow_data.py",
        "data/download_all_workflow_data.py",
        "./data/download_all_workflow_data.py",
    ):
        resolved = common.resolve_repo_relative_path(raw)
        assert Path(resolved).resolve() == expected

    # Missing repo-relative custom_nodes/<repo>/data/... also normalizes to this checkout's data/ dir.
    missing = common.resolve_repo_relative_path("custom_nodes/ComfyBIO/data/nonexistent_dataset/reads")
    assert Path(missing) == (repo_root / "data" / "nonexistent_dataset" / "reads")

    # Comma-separated list preserves non-empty resolution across tokens
    multi = common.resolve_repo_relative_path(
        "custom_nodes/ComfyBIO/data/download_all_workflow_data.py,./data/download_all_workflow_data.py"
    )
    parts = multi.split(",")
    assert len(parts) == 2
    assert Path(parts[0]).resolve() == expected
    assert Path(parts[1]).resolve() == expected


def test_is_changed_and_resolve_input_path_handle_repo_relative_data_paths(tmp_path, monkeypatch):
    from pathlib import Path
    from bioflow.runtime.artifacts import resolve_input_path

    expected = (Path(__file__).resolve().parents[1] / "data" / "download_all_workflow_data.py").resolve()
    assert expected.is_file()

    monkeypatch.chdir(tmp_path)
    fastp_is_changed = NODE_CLASS_MAPPINGS["Fastp"].IS_CHANGED
    fingerprints = []
    for raw in (
        "custom_nodes/ComfyBIO/data/download_all_workflow_data.py",
        "custom_nodes/ComfyBioWMS/data/download_all_workflow_data.py",
        "./custom_nodes/ComfyBIO/data/download_all_workflow_data.py",
        "data/download_all_workflow_data.py",
    ):
        assert resolve_input_path(raw) == expected
        fingerprints.append(fastp_is_changed(read1=raw))

    assert len(set(fingerprints)) == 1
    assert fastp_is_changed(read1="custom_nodes/ComfyBIO/data/download_all_workflow_data.py") == fingerprints[0]


def test_scoped_prompt_workflow_env_beats_async_queue_race(monkeypatch, tmp_path):
    """Running Workflow A keeps its prompt_queue Conda env even after Workflow B is queued."""
    import sys
    from types import SimpleNamespace
    from bioflow.runtime import command_runner as cr
    from nodes.common import run_per_sample, wrap_node_run_with_summary

    monkeypatch.delenv("COMFYBIO_WORKFLOW_ENV", raising=False)
    cr.set_active_workflow_env(None)

    fake_queue = SimpleNamespace(
        get_current_queue_volatile=lambda: (
            [(0, "prompt-A", {}, {"comfybio": {"conda_env": "nfcore_rnaseq"}}, [])],
            [(1, "prompt-B", {}, {"comfybio": {"conda_env": "nfcore_sarek"}}, [])],
        )
    )
    fake_server_mod = SimpleNamespace(
        PromptServer=SimpleNamespace(instance=SimpleNamespace(prompt_queue=fake_queue))
    )
    fake_exec_mod = SimpleNamespace(
        get_executing_context=lambda: SimpleNamespace(prompt_id="prompt-A", node_id="1", list_index=0)
    )
    monkeypatch.setitem(sys.modules, "server", fake_server_mod)
    monkeypatch.setitem(sys.modules, "comfy_execution", SimpleNamespace(utils=fake_exec_mod))
    monkeypatch.setitem(sys.modules, "comfy_execution.utils", fake_exec_mod)

    observed_envs: list[str | None] = []

    class DummyScopedNode:
        OUTPUT_NODE = True
        FUNCTION = "run"
        RETURN_TYPES = ("STRING",)
        RETURN_NAMES = ("out",)

        def run(self, out_dir):
            # Simulate queued Workflow B mutating the module-global fallback mid-flight.
            cr.set_active_workflow_env("nfcore_sarek")
            observed_envs.append(cr.get_active_workflow_env())
            # Also verify ContextVar propagation across run_per_sample worker threads.
            worker_envs = run_per_sample(lambda _s: cr.get_active_workflow_env(), ["s1", "s2"], max_parallel=2)
            observed_envs.extend(worker_envs)
            return (str(out_dir),)

    wrap_node_run_with_summary(DummyScopedNode)
    res = DummyScopedNode().run(out_dir=str(tmp_path))
    assert res["ui"]["comfybio_summary"][0]["status"] == "SUCCESS"
    assert observed_envs == ["nfcore_rnaseq", "nfcore_rnaseq", "nfcore_rnaseq"]
    # Outside Workflow A execution, module fallback resumes cleanly.
    assert cr.get_active_workflow_env() == "nfcore_sarek"
    cr.set_active_workflow_env(None)

