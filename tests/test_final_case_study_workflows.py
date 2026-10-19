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
