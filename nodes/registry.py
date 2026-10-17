"""Registry of the nodes used in the paper experiments (one module per tool)."""

from importlib import import_module

_MODULES = [
    "fastp", "trim_galore", "trimmomatic", "cutadapt", "star", "hisat2", "bowtie2", "bwa_mem2",
    "salmon", "kallisto", "rsem", "stringtie", "tximport", "deseq2", "samtools", "bedtools",
    "ucsc_tools", "rseqc", "preseq",
]

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
for _name in _MODULES:
    _mod = import_module(f".{_name}", __package__)
    NODE_CLASS_MAPPINGS.update(_mod.NODE_CLASS_MAPPINGS)
    NODE_DISPLAY_NAME_MAPPINGS.update(_mod.NODE_DISPLAY_NAME_MAPPINGS)

def _input_fingerprint(cls, **kwargs):
    """Same inputs, parameters and input files (path, size, mtime) -> same value, so ComfyUI
    reuses the previous result; any change re-runs the node and everything downstream."""
    try:
        from bioflow.runtime.artifacts import compute_input_fingerprint
        return compute_input_fingerprint(**kwargs)
    except Exception:
        return float("NaN")  # NaN != NaN: cannot fingerprint, so always re-run


# ponytail: in-memory ComfyUI cache only; it is empty after a server restart
for _cls in NODE_CLASS_MAPPINGS.values():
    if not hasattr(_cls, "IS_CHANGED"):
        _cls.IS_CHANGED = classmethod(_input_fingerprint)
NODE_CLASS_ALIASES = {f"{k}Node": v for k, v in NODE_CLASS_MAPPINGS.items()}


def resolve_node_class(node_type):
    if node_type in NODE_CLASS_MAPPINGS:
        return NODE_CLASS_MAPPINGS[node_type]
    if node_type in NODE_CLASS_ALIASES:
        return NODE_CLASS_ALIASES[node_type]
    raise KeyError(f"No verified ComfyBIO node registered for {node_type}")


__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "NODE_CLASS_ALIASES",
    "resolve_node_class",
]
