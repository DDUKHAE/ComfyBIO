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


def _node(graph, title):
    return next(n for n in graph["nodes"] if n["title"] == title)


def _widget(node_type, graph_node, name):
    api = json.loads(Path("workflows/paper_gse110004_methods.api.json").read_text())
    saved_node = api[str(graph_node["id"])]
    assert saved_node["class_type"] == node_type
    # The API export retains the input order used to serialize the saved UI widgets.
    names = list(saved_node["inputs"])
    return graph_node["widgets_values"][names.index(name)]


def test_committed_workflows_match_generator():
    mod = load_module()
    assert [w[0] for w in mod.WORKFLOWS] == ["paper_gse110004_methods", "e3_airway_parallel"]
    for name, steps, title, benchmark in mod.WORKFLOWS:
        graph = mod.build(steps, title, benchmark)
        mod.validate(graph)
        assert "/Users/" not in str(graph)
        committed = json.loads(Path(f"workflows/{name}.json").read_text())
        committed_api = json.loads(Path(f"workflows/{name}.api.json").read_text())
        # Compare saved widget values by name when the live UI input order changes.
        for node in committed["nodes"]:
            if node["type"] not in NODE_CLASS_MAPPINGS:
                continue
            saved_names = list(committed_api[str(node["id"])]["inputs"])
            assert len(saved_names) == len(node["widgets_values"])
            saved_values = dict(zip(saved_names, node["widgets_values"]))
            spec = NODE_CLASS_MAPPINGS[node["type"]].INPUT_TYPES()
            names = [*spec.get("required", {}), *spec.get("optional", {})]
            assert set(saved_names) == set(names)
            node["widgets_values"] = [saved_values[key] for key in names]
        assert committed == json.loads(json.dumps(graph)), f"{name}.json is stale; rerun the generator"
        assert committed_api == json.loads(json.dumps(mod.build_api(steps))), f"{name}.api.json is stale"


def test_paper_workflow_carries_published_parameters():
    """GEO GSM2879618 Methods: the parameters live in the workflow, not in node defaults."""
    graph = json.loads(Path("workflows/paper_gse110004_methods.json").read_text())

    cut = _node(graph, "cutadapt 1.9.1 (paper parameters)")
    assert _widget("Cutadapt", cut, "quality_cutoff") == 20
    assert _widget("Cutadapt", cut, "minimum_length") == 25

    star = _node(graph, "STAR 2.5.2a (RSEM --star parameters)")
    assert _widget("STARAlignReads", star, "twopass_mode") == "None"
    assert _widget("STARAlignReads", star, "quant_mode") == "TranscriptomeSAM"
    assert "--outFilterType BySJout" in _widget("STARAlignReads", star, "extra_command")

    rsem = _node(graph, "RSEM 1.3.0 (--forward-prob 0)")
    assert _widget("RSEMCalculateExpression", rsem, "strandedness") == "reverse"

    deseq = _node(graph, "DESeq2 1.12 (padj <= 0.01)")
    assert _widget("DESeq2", deseq, "alpha") == 0.01
    assert _widget("DESeq2", deseq, "contrast_reference") == "WT"

    view = _node(graph, "BamTools-equivalent filter")
    assert [_widget("SamtoolsView", view, k) for k in ("min_mapq", "require_flags", "exclude_flags")] == [255, 3, 268]

    cov = _node(graph, "genomeCoverageBed -bg -split -du -scale")
    assert _widget("BedtoolsGenomeCoverage", cov, "negate_strand") == "+"
    scale_link = next(i["link"] for i in cov["inputs"] if i["name"] == "scale_factors")
    assert next(l for l in graph["links"] if l[0] == scale_link)[1] == deseq["id"]


def test_all_workflows_have_non_overlapping_layout():
    mod = load_module()
    ui_files = sorted(p for p in Path("workflows").glob("*.json") if not p.name.endswith(".api.json"))
    assert len(ui_files) == 64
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
    assert list(Path("workflows").glob("nfcore_*.api.json")) == []
    assert sorted(p.name for p in Path("workflows").glob("*.api.json")) == [
        "e3_airway_parallel.api.json",
        "paper_gse110004_methods.api.json",
    ]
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
        "paper_gse110004_methods",
        "e3_airway_parallel",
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
        "TrimGalore",
        "SalmonIndex",
        "SalmonQuantReads",
        "Tximport",
        "DESeq2SampleQC",
        "DESeq2",
    } <= by_type
    assert not (
        {
            "InferStrandedness",
            "RSeQCInferExperiment",
            "QualimapRNASeq",
            "STARAlignReads",
            "FeatureCounts",
            "StringTie",
        }
        & by_type
    ), "Redundant parallel RNA-seq tools/QC duplicates should be pruned from nfcore_rnaseq"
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

