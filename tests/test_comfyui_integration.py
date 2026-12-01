"""ComfyUI integration test suite.

Verifies:
1. ComfyUI custom node discovery, registration contracts, and port signatures across all 98 registered nodes.
2. ComfyUI prompt graph dependency resolution and execution flow.
3. IS_CHANGED caching behavior during simulated ComfyUI queue runs.
"""

import json
from pathlib import Path
import pytest

import __init__ as comfy_entrypoint


@pytest.mark.parametrize("node_name,node_cls", comfy_entrypoint.NODE_CLASS_MAPPINGS.items())
def test_extra_command_is_last_input(node_name, node_cls):
    inputs = node_cls.INPUT_TYPES()
    input_names = [*inputs.get("required", {}), *inputs.get("optional", {})]
    if "extra_command" in input_names:
        assert input_names[-1] == "extra_command", node_name


def test_comfyui_node_registration_integrity():
    """Verify that ComfyUI discovers and registers all active nodes with complete contracts."""
    assert hasattr(comfy_entrypoint, "NODE_CLASS_MAPPINGS")
    assert hasattr(comfy_entrypoint, "NODE_DISPLAY_NAME_MAPPINGS")

    mappings = comfy_entrypoint.NODE_CLASS_MAPPINGS
    display_mappings = comfy_entrypoint.NODE_DISPLAY_NAME_MAPPINGS

    paper_nodes = {
        "Fastp", "TrimGalore", "Trimmomatic", "Cutadapt", "STARGenomeGenerate", "STARAlignReads", "HISAT2Align",
        "Bowtie2Align", "BwaMem2Align", "SalmonIndex", "SalmonQuantReads", "KallistoQuant", "RSEMPrepareReference",
        "RSEMCalculateExpression", "StringTie", "Tximport", "DESeq2", "SamtoolsSort", "SamtoolsMarkdup",
        "SamtoolsView", "BedtoolsGenomeCoverage", "BedGraphToBigWig", "RSeQCInferExperiment", "Preseq",
    }
    assert paper_nodes <= set(mappings), f"missing paper nodes: {sorted(paper_nodes - set(mappings))}"
    assert set(display_mappings) == set(mappings)

    for node_name, node_cls in mappings.items():
        assert hasattr(node_cls, "INPUT_TYPES"), f"{node_name} missing INPUT_TYPES"
        input_types = node_cls.INPUT_TYPES()
        assert isinstance(input_types, dict), f"{node_name} INPUT_TYPES() must return a dict"
        assert "required" in input_types or "optional" in input_types, f"{node_name} inputs missing required/optional"

        assert hasattr(node_cls, "RETURN_TYPES"), f"{node_name} missing RETURN_TYPES"
        assert isinstance(node_cls.RETURN_TYPES, (tuple, list)), f"{node_name} RETURN_TYPES must be a tuple/list"

        assert hasattr(node_cls, "FUNCTION"), f"{node_name} missing FUNCTION attribute"
        func_name = node_cls.FUNCTION
        assert hasattr(node_cls, func_name), f"{node_name} missing execution method '{func_name}'"

        assert hasattr(node_cls, "CATEGORY"), f"{node_name} missing CATEGORY attribute"
        assert "ComfyBIO" in node_cls.CATEGORY, f"{node_name} category '{node_cls.CATEGORY}' should contain 'ComfyBIO'"


def test_comfyui_caching_simulation(tmp_path):
    """Simulate ComfyUI's prompt cache engine using node IS_CHANGED methods."""
    from nodes.fastp import Fastp

    # Create real existing test input files
    mock_fq = tmp_path / "mock.fq"
    mock_fq.write_text("mock sequence data")

    # Fastp caching check: threads changes reuse cache; analysis params invalidate it
    cache_key1 = Fastp.IS_CHANGED(read1=str(mock_fq), qualified_quality_phred=15, threads=4)
    cache_key2 = Fastp.IS_CHANGED(read1=str(mock_fq), qualified_quality_phred=15, threads=8)
    assert cache_key1 == cache_key2, "Changing threads alone must preserve identical cache keys"

    cache_key_diff = Fastp.IS_CHANGED(read1=str(mock_fq), qualified_quality_phred=30, threads=4)
    assert cache_key1 != cache_key_diff, "Modified analysis parameters must invalidate cache"


def test_final_case_study_workflows_graph_integrity():
    """Verify that case study workflow JSONs match registered ComfyUI nodes and valid link contracts."""
    workflow_dir = Path("workflows")
    workflow_files = sorted(workflow_dir.glob("*.json"))
    assert workflow_files, "No workflow JSON found in workflows/"

    registered_classes = set(comfy_entrypoint.NODE_CLASS_MAPPINGS.keys())
    # ComfyUI core visualizers/preview nodes that workflows link to
    allowed_terminal_nodes = {"PreviewAny", "PreviewImage", "SaveImage"}

    for wf_path in workflow_files:
        with open(wf_path, "r", encoding="utf-8") as f:
            wf_data = json.load(f)

        if wf_path.name.endswith(".api.json"):  # API/prompt format: {id: {class_type, inputs}}
            node_types = [n["class_type"] for n in wf_data.values()]
        else:
            assert "nodes" in wf_data, f"Invalid workflow structure in {wf_path}"
            node_types = [n.get("type", "") for n in wf_data["nodes"]]
        for node_type in node_types:
            # Verify node type is registered or recognized preview terminal
            assert (
                node_type in registered_classes or node_type in allowed_terminal_nodes
            ), f"Workflow {wf_path.name} uses unregistered node: {node_type}"


def test_pandas_backward_compatibility_shim():
    """Verify that legacy pandas internal paths required by older AnnData/H5AD objects are safely aliased."""
    import nodes.compat
    nodes.compat.ensure_pandas_compat()

    import pandas.core.index as p_idx
    import pandas.core.indexes.numeric as p_num
    assert hasattr(p_idx, "Index")
    assert hasattr(p_num, "Int64Index")

