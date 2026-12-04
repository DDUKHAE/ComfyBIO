import importlib.util
import json
from pathlib import Path

from nodes.registry import NODE_CLASS_MAPPINGS


MODULE = Path("engine/scripts/generate_case_study_workflows.py").resolve()


def load_module():
    spec = importlib.util.spec_from_file_location("case_study_workflows", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _widget_value(node_type: str, graph_node: dict, name: str):
    spec = NODE_CLASS_MAPPINGS[node_type].INPUT_TYPES()
    names = [*spec.get("required", {}), *spec.get("optional", {})]
    return graph_node["widgets_values"][names.index(name)]


def test_committed_nfcore_workflows_match_generator():
    mod = load_module()
    assert len(mod.NFCORE_WORKFLOWS) == 62
    for name, domain, title, steps in mod.NFCORE_WORKFLOWS:
        raw_branch = name.removeprefix("nfcore_")
        base_pipeline = raw_branch.split("_", 1)[0]
        env_name = name if (Path("engine/envs") / f"{name}.yaml").is_file() else f"nfcore_{base_pipeline}"
        meta = {
            "nfcore_pipeline": f"nf-core/{base_pipeline}",
            "conda_env": env_name,
            "conda_env_spec": f"engine/envs/{env_name}.yaml",
            "test_dataset_branch": base_pipeline,
            "domain": domain,
            "branch": raw_branch,
        }
        rewritten = mod._prune_disconnected_qc_steps(mod._rewrite_nfcore_steps(steps, mod.DEFAULT_DATA_ROOT))
        graph = mod.build(rewritten, title, comfybio_meta=meta)
        mod.validate(graph)
        assert "/Users/" not in str(graph)
        committed = json.loads((Path("workflows") / f"{name}.json").read_text(encoding="utf-8"))
        assert committed == json.loads(json.dumps(graph)), f"{name}.json is stale; rerun generate_case_study_workflows.py"


def test_rnaseq_default_workflow_carries_clean_quant_and_deseq2_parameters():
    graph = json.loads(Path("workflows/nfcore_rnaseq.json").read_text(encoding="utf-8"))
    by_type = {n["type"]: n for n in graph["nodes"]}

    trim = by_type["TrimGalore"]
    assert _widget_value("TrimGalore", trim, "quality") == 20
    assert _widget_value("TrimGalore", trim, "length") == 20

    salmon = by_type["SalmonQuantReads"]
    assert _widget_value("SalmonQuantReads", salmon, "strandedness") == "auto"

    tx = by_type["Tximport"]
    assert _widget_value("Tximport", tx, "counts_from_abundance") == "lengthScaledTPM"

    deseq = by_type["DESeq2"]
    assert _widget_value("DESeq2", deseq, "alpha") == 0.1
    assert _widget_value("DESeq2", deseq, "contrast_reference") == "WT"
    assert _widget_value("DESeq2", deseq, "contrast_target") == "RAP1_IAA_30M"
    assert _widget_value("DESeq2", deseq, "use_tximport") is False


def test_all_workflows_have_non_overlapping_layout():
    mod = load_module()
    ui_files = sorted(p for p in Path("workflows").glob("*.json") if not p.name.endswith(".api.json"))
    assert len(ui_files) == 62
    for path in ui_files:
        graph = json.loads(path.read_text(encoding="utf-8"))
        mod.validate(graph)
        cols = {}
        for node in graph["nodes"]:
            cols.setdefault(node["pos"][0], []).append(node)
        for col_nodes in cols.values():
            col_nodes.sort(key=lambda item: item["pos"][1])
            for above, below in zip(col_nodes, col_nodes[1:]):
                extra_h = 0 if above["type"] in (mod.PREVIEW_ANY, mod.PREVIEW_IMAGE) else mod.LOG_OPEN_EXTRA_H
                gap = below["pos"][1] - mod.NODE_TITLE_HEIGHT - (above["pos"][1] + above["size"][1] + extra_h)
                assert gap >= 60, (
                    f"{path.name}: insufficient expanded vertical gap ({gap}px) between {above['type']} and {below['type']}"
                )


def test_nfcore_workflows_use_directory_inputs():
    assert list(Path("workflows").glob("*.api.json")) == []
    ui_files = sorted(Path("workflows").glob("nfcore_*.json"))
    assert len(ui_files) == 62
    for path in ui_files:
        graph = json.loads(path.read_text(encoding="utf-8"))
        found_dirs = 0
        for node in graph["nodes"]:
            ntype = node["type"]
            assert ntype in NODE_CLASS_MAPPINGS, (
                f"{path.name}: unexpected non-analysis utility node {ntype!r}; "
                "standalone path-preview nodes are omitted because all outputs appear in the All Results modal"
            )
            spec = NODE_CLASS_MAPPINGS[ntype].INPUT_TYPES()
            names = [*spec.get("required", {}), *spec.get("optional", {})]
            for key, val in zip(names, node.get("widgets_values", [])):
                if isinstance(val, str) and (val.startswith("data/nf_core_") or "/data/nf_core_" in val):
                    found_dirs += 1
                    assert val.startswith("custom_nodes/ComfyBIO/data/nf_core_"), (
                        f"{path.name}:{key} should use ComfyUI-cwd path custom_nodes/ComfyBIO/data/nf_core_*, got {val!r}"
                    )
                    assert "," not in val, f"{path.name}:{key} still uses comma list {val!r}"
                    assert "." not in Path(val).name, f"{path.name}:{key} points to file-like path {val!r}"
                    assert "/Users/" not in val, f"{path.name}:{key} contains local /Users/ path {val!r}"
        assert found_dirs >= 1, f"{path.name} has no nf_core directory inputs"


def test_rnaseq_and_core_workflows_have_zero_crossings_and_stage_groups():
    for name in (
        "nfcore_rnaseq",
        "nfcore_sarek",
        "nfcore_atacseq",
        "nfcore_ampliseq",
        "nfcore_mag",
    ):
        graph = json.loads((Path("workflows") / f"{name}.json").read_text(encoding="utf-8"))
        by_id = {n["id"]: n for n in graph["nodes"]}
        cols = {n["pos"][0] for n in graph["nodes"]}
        assert len(graph.get("groups", [])) == len(cols), f"{name}: expected one Stage Group per column"

        edges = [(s, d) for _, s, _, d, _, _ in graph["links"]]
        crossings = 0
        for i, (s1, d1) in enumerate(edges):
            for s2, d2 in edges[i + 1:]:
                if s1 == s2 or d1 == d2:
                    continue
                if by_id[s1]["pos"][0] == by_id[s2]["pos"][0] and by_id[d1]["pos"][0] == by_id[d2]["pos"][0]:
                    if (by_id[s1]["pos"][1] - by_id[s2]["pos"][1]) * (by_id[d1]["pos"][1] - by_id[d2]["pos"][1]) < 0:
                        crossings += 1
        assert crossings == 0, f"{name}: expected 0 same-column crossings, found {crossings}"

    rna = json.loads(Path("workflows/nfcore_rnaseq.json").read_text(encoding="utf-8"))
    by_title = {n["title"]: n for n in rna["nodes"]}
    by_type = {n["type"] for n in rna["nodes"]}
    assert not ({"FastQC", "MultiQC"} & by_type), "Disconnected FastQC/MultiQC islands should be pruned from nfcore_rnaseq"
    assert "MultiQC Report" not in by_title
    # Connected QC workflows preserve MultiQC / FastQC
    ampliseq = json.loads(Path("workflows/nfcore_ampliseq.json").read_text(encoding="utf-8"))
    assert "MultiQC" in {n["type"] for n in ampliseq["nodes"]}
    bam2fq = json.loads(Path("workflows/nfcore_bamtofastq.json").read_text(encoding="utf-8"))
    assert "FastQC" in {n["type"] for n in bam2fq["nodes"]}
    assert {
        "SampleSheet",
        "ReferenceBundle",
        "TrimGalore",
        "SalmonIndex",
        "GtfToTx2Gene",
        "SalmonQuantReads",
        "Tximport",
        "DESeq2",
    } == by_type
    rna_by_id = {n["id"]: n for n in rna["nodes"]}
    tx_node = next(n for n in rna["nodes"] if n["type"] == "Tximport")
    assert _widget_value("Tximport", tx_node, "tx_out") is False
    tx_in_links = {
        inp["name"]: rna_by_id[link_src]["type"]
        for inp in tx_node["inputs"]
        for lid, link_src, _, dst, _, _ in rna["links"]
        if dst == tx_node["id"] and inp["link"] == lid
    }
    assert tx_in_links.get("tx2gene_tsv") == "GtfToTx2Gene"

    diff = json.loads(Path("workflows/nfcore_differentialabundance.json").read_text(encoding="utf-8"))
    assert [n["type"] for n in diff["nodes"]] == ["DESeq2", "GeneIdMapper", "GSEAPathway"]

    for bwa_wf in (
        "nfcore_sarek",
        "nfcore_sarek_somatic",
        "nfcore_chipseq",
        "nfcore_seqinspector",
        "nfcore_bactmap",
        "nfcore_metatdenovo",
    ):
        bw_graph = json.loads((Path("workflows") / f"{bwa_wf}.json").read_text(encoding="utf-8"))
        bw_types = {n["type"] for n in bw_graph["nodes"]}
        assert "SamtoolsSort" not in bw_types, f"{bwa_wf}: redundant SamtoolsSort after streaming BwaMem2Align"

    hicar = json.loads(Path("workflows/nfcore_hicar.json").read_text(encoding="utf-8"))
    hicar_by_type = {n["type"]: n for n in hicar["nodes"]}
    assert _widget_value("BwaMem2Align", hicar_by_type["BwaMem2Align"], "output_format") == "sam"
    assert "SamtoolsSort" in hicar_by_type

    for sc_wf in ("nfcore_scrnaseq", "nfcore_scnanoseq"):
        sc_graph = json.loads((Path("workflows") / f"{sc_wf}.json").read_text(encoding="utf-8"))
        sc_types = {n["type"] for n in sc_graph["nodes"]}
        assert {"ReferenceBundle", "ScanpyRankGenes"}.issubset(sc_types), f"{sc_wf} missing upgraded single-cell nodes"
    assert not (
        {
            "DESeq2SampleQC",
            "InferStrandedness",
            "RSeQCInferExperiment",
            "QualimapRNASeq",
            "STARAlignReads",
            "FeatureCounts",
            "StringTie",
        }
        & by_type
    ), "Redundant parallel RNA-seq tools/QC duplicates should be pruned from nfcore_rnaseq"

    for name, node_cls in (
        ("SamplePCA", NODE_CLASS_MAPPINGS["SamplePCA"]),
        ("DeepToolsPlotProfile", NODE_CLASS_MAPPINGS["DeepToolsPlotProfile"]),
        ("DeepToolsPlotHeatmap", NODE_CLASS_MAPPINGS["DeepToolsPlotHeatmap"]),
    ):
        assert node_cls.CATEGORY == "ComfyBIO/Visualization", f"{name} should live under ComfyBIO/Visualization"
    assert "DESeq2SampleQC" not in NODE_CLASS_MAPPINGS
    for wf_path in sorted(Path("workflows").glob("nfcore_*.json")):
        wf_types = {n["type"] for n in json.loads(wf_path.read_text(encoding="utf-8"))["nodes"]}
        assert "DESeq2SampleQC" not in wf_types, f"{wf_path.name} still references DESeq2SampleQC"
    spine_ys = {
        by_title[t]["pos"][1]
        for t in (
            "SalmonQuantReads",
            "Tximport",
            "DESeq2",
        )
    }
    assert len(spine_ys) == 1, f"Salmon->DESeq2 main spine should share one horizontal Y lane, got {spine_ys}"


def test_download_all_workflow_data_covers_every_nfcore_path():
    import importlib.util

    dl_path = Path("data/download_all_workflow_data.py")
    spec = importlib.util.spec_from_file_location("dl_all_wf_data", str(dl_path))
    dl_mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(dl_mod)

    dests = {dest.rstrip("/") for dest, _ in dl_mod.ASSET_SPECS}
    missing = []
    for path in sorted(Path("workflows").glob("nfcore_*.json")):
        graph = json.loads(path.read_text(encoding="utf-8"))
        for node in graph["nodes"]:
            for val in node.get("widgets_values") or ():
                if isinstance(val, str) and "/data/" in val:
                    for tok in val.split(","):
                        sub = tok.strip().split("/data/", 1)[-1].rstrip("/")
                        if sub and sub not in dests and not any(d.startswith(sub + "/") for d in dests):
                            missing.append((path.name, sub))
    assert not missing, f"Paths referenced by nfcore_*.json missing in ASSET_SPECS: {missing}"


def test_download_all_workflow_data_materialized_discovery_and_metadata(tmp_path):
    import csv
    import importlib.util
    from nodes.common import discover_files, discover_samples

    dl_path = Path("data/download_all_workflow_data.py")
    spec = importlib.util.spec_from_file_location("dl_all_wf_data_mat", str(dl_path))
    dl_mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(dl_mod)

    data_root = tmp_path / "data"
    for rel_dest, asset_spec in dl_mod.ASSET_SPECS:
        dest = data_root / rel_dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        kind = asset_spec[0]
        if kind == "extract_tar":
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "hash.k2d").write_text("db\n", encoding="utf-8")
        elif kind == "symlink":
            dest.symlink_to(asset_spec[1])
        elif kind == "derive":
            if asset_spec[1] == "crispr_counts":
                (data_root / asset_spec[2]).write_text("sgRNA\tGene\tcontrol1\ttreatment1\ng1\tTP53\t10\t5\n", encoding="utf-8")
                dl_mod._derive_crispr_counts(data_root / asset_spec[2], dest)
            elif asset_spec[1] == "crispr_screening_assets":
                dl_mod._derive_crispr_screening_library(data_root / asset_spec[2], dest)
            elif asset_spec[1] == "crispr_screening_reads":
                dl_mod._derive_crispr_screening_reads(data_root / asset_spec[2], asset_spec[3], dest)
            elif asset_spec[1] == "dualrnaseq_meta":
                dl_mod._derive_dualrnaseq_meta(dest)
            elif asset_spec[1] == "write_text":
                dest.write_text(asset_spec[2], encoding="utf-8")
            else:
                dest.write_text("derived\n", encoding="utf-8")
        else:
            dest.write_text("placeholder\n", encoding="utf-8")

    # 1. Hidden .sgrna_counts.raw.tsv must be ignored so MageckTest receives sgrna_counts.txt
    crispr_tabs = discover_files(str(data_root / "nf_core_crisprseq"), "count_table", (".txt", ".tsv", ".csv"))
    assert [p.name for p in crispr_tabs] == ["sgrna_counts.txt"]

    # 2. DualRNA-seq reads and metadata share exact sample IDs and balanced contrast levels
    dual_samples = discover_samples(str(data_root / "nf_core_dualrnaseq"), extensions=(".fastq.gz", ".fq.gz"))
    dual_ids = [sid for sid, _, rev in dual_samples if rev is not None]
    assert dual_ids == ["dual_s1", "dual_s2", "dual_s3"]
    with open(data_root / "nf_core_dualrnaseq" / "sample_metadata.csv", encoding="utf-8") as fh:
        meta_rows = list(csv.DictReader(fh))
    assert [r["sample_id"] for r in meta_rows] == dual_ids
    assert {r["condition"] for r in meta_rows} == {"control", "treated"}

    # 3. Every path widget in all 62 nfcore_*.json resolves cleanly against materialized tree
    for wf_path in sorted(Path("workflows").glob("nfcore_*.json")):
        graph = json.loads(wf_path.read_text(encoding="utf-8"))
        for node in graph["nodes"]:
            for val in node.get("widgets_values") or ():
                if isinstance(val, str) and "/data/" in val:
                    for tok in val.split(","):
                        rel = tok.strip().split("/data/", 1)[-1]
                        target = data_root / rel
                        assert target.exists(), f"{wf_path.name}: missing target {target}"
                        if target.is_dir():
                            for child in target.iterdir():
                                if child.is_symlink():
                                    assert child.exists(), f"{wf_path.name}: broken symlink {child}"


def test_connected_workflows_form_single_analysis_dag():
    """Excluding known standalone utility templates and parallel QC leaves, analysis spines form a single DAG."""
    standalone_multi_root = {"nfcore_funcscan", "nfcore_genomeqc", "nfcore_proteinfold"}
    qc_leaf_types = {"FastQC", "MultiQC", "SeqKitStats", "BiopythonSeqIOStats", "SamtoolsStats"}

    for wf_name in (
        "nfcore_scrnaseq",
        "nfcore_scnanoseq",
        "nfcore_crisprseq_screening",
        "nfcore_bactmap",
        "nfcore_cageseq",
    ):
        wf_path = Path("workflows") / f"{wf_name}.json"
        graph = json.loads(wf_path.read_text(encoding="utf-8"))
        spine_nodes = [n for n in graph["nodes"] if n["type"] not in qc_leaf_types]
        ids = {n["id"] for n in spine_nodes}
        adj = {nid: set() for nid in ids}
        for _, src, _, dst, _, _ in graph["links"]:
            if src in ids and dst in ids:
                adj[src].add(dst)
                adj[dst].add(src)
        visited = set()
        stack = [next(iter(ids))]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            stack.extend(adj[cur] - visited)
        assert visited == ids, f"{wf_name}: main analysis spine is disconnected: missing {ids - visited}"

    for wf_path in sorted(Path("workflows").glob("nfcore_*.json")):
        if wf_path.stem in standalone_multi_root:
            continue
        graph = json.loads(wf_path.read_text(encoding="utf-8"))
        spine_nodes = [n for n in graph["nodes"] if n["type"] not in qc_leaf_types]
        if len(spine_nodes) <= 1:
            continue
        ids = {n["id"] for n in spine_nodes}
        adj = {nid: set() for nid in ids}
        for _, src, _, dst, _, _ in graph["links"]:
            if src in ids and dst in ids:
                adj[src].add(dst)
                adj[dst].add(src)
        visited = set()
        stack = [next(iter(ids))]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            stack.extend(adj[cur] - visited)
        assert visited == ids, f"{wf_path.name}: main analysis spine has disconnected nodes {ids - visited}"


