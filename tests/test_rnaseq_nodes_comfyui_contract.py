import importlib
import inspect
from pathlib import Path
import pytest

NODE_MODULES = [
    "nodes.tximport",
    "nodes.fastp",
    "nodes.trim_galore",
    "nodes.trimmomatic",
    "nodes.cutadapt",
    "nodes.star",
    "nodes.hisat2",
    "nodes.bowtie2",
    "nodes.bwa_mem2",
    "nodes.salmon",
    "nodes.kallisto",
    "nodes.rsem",
    "nodes.stringtie",
    "nodes.deseq2",
    "nodes.samtools",
    "nodes.bedtools",
    "nodes.ucsc_tools",
    "nodes.rseqc",
    "nodes.preseq",
]
CLI_MODULES = [m for m in NODE_MODULES if m != "nodes.tximport"]

@pytest.mark.parametrize("mod_name", NODE_MODULES)
def test_rnaseq_modules_export_mappings(mod_name):
    mod = importlib.import_module(mod_name)
    assert hasattr(mod, "NODE_CLASS_MAPPINGS"), f"{mod_name} missing NODE_CLASS_MAPPINGS"
    assert hasattr(mod, "NODE_DISPLAY_NAME_MAPPINGS"), f"{mod_name} missing NODE_DISPLAY_NAME_MAPPINGS"
    assert set(mod.NODE_CLASS_MAPPINGS) == set(mod.NODE_DISPLAY_NAME_MAPPINGS)

@pytest.mark.parametrize("mod_name", NODE_MODULES)
def test_rnaseq_nodes_comply_with_comfyui_spec(mod_name):
    mod = importlib.import_module(mod_name)
    for name, node_cls in mod.NODE_CLASS_MAPPINGS.items():
        assert inspect.isclass(node_cls), f"{name} is not a class"
        assert hasattr(node_cls, "INPUT_TYPES"), f"{name} missing INPUT_TYPES"
        inputs = node_cls.INPUT_TYPES()
        assert "required" in inputs, f"{name} INPUT_TYPES missing required"
        assert hasattr(node_cls, "RETURN_TYPES"), f"{name} missing RETURN_TYPES"
        assert isinstance(node_cls.RETURN_TYPES, tuple), f"{name} RETURN_TYPES not tuple"
        assert hasattr(node_cls, "FUNCTION"), f"{name} missing FUNCTION"
        assert hasattr(node_cls, node_cls.FUNCTION), f"{name} missing function {node_cls.FUNCTION}"
        assert hasattr(node_cls, "CATEGORY"), f"{name} missing CATEGORY"
        assert node_cls.CATEGORY.startswith("ComfyBIO/"), f"{name} invalid CATEGORY {node_cls.CATEGORY}"

@pytest.mark.parametrize("mod_name", CLI_MODULES)
def test_rnaseq_cli_nodes_have_extra_command_if_configurable(mod_name):
    mod = importlib.import_module(mod_name)
    for name, node_cls in mod.NODE_CLASS_MAPPINGS.items():
        # Nodes that take CLI options should offer extra_command
        inputs = node_cls.INPUT_TYPES()
        optional = inputs.get("optional", {})
        # Note: CatFastq, DupRadar, and BedGraphToBigWig have fixed syntax with no extra CLI flags needed
        if name not in ("CatFastq", "DupRadar", "BedGraphToBigWig", "RSeQCInferExperiment"):
            assert "extra_command" in optional, f"{name} missing extra_command in optional"
