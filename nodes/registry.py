"""Registry of all ComfyBIO nodes discovered across analysis-stage subdirectories."""

from importlib import import_module
from pathlib import Path
import sys

try:
    from .common import LAST_NODE_SUMMARIES, wrap_node_run_with_summary
    from .node_docs import apply_node_docs
    from .bio_types import apply_bio_types_to_registry
except (ImportError, ValueError):
    from nodes.common import LAST_NODE_SUMMARIES, wrap_node_run_with_summary
    from nodes.node_docs import apply_node_docs
    from nodes.bio_types import apply_bio_types_to_registry

STAGE_MODULES = {
    "inputs": [
        "workspace",
        "reference",
        "samplesheet",
    ],
    "preprocessing": [
        "fastp",
        "cutadapt",
        "trim_galore",
        "trimmomatic",
        "sortmerna",
        "bbtools",
        "umi_tools",
        "cat_fastq",
        "adapterremoval",
        "porechop",
        "seqkit",
        "read_simulators",
    ],
    "qc": [
        "rseqc",
        "preseq",
        "fastqc",
        "multiqc",
        "qualimap",
        "dupradar",
        "mosdepth",
        "strandedness",
        "mirtrace",
    ],
    "alignment": [
        "star",
        "hisat2",
        "bowtie2",
        "bwa_mem2",
        "bowtie",
        "bwa",
        "minimap2",
        "last",
        "msa",
    ],
    "bam_processing": [
        "samtools",
        "bedtools",
        "ucsc_tools",
        "picard",
        "bamtools",
        "deeptools",
    ],
    "quantification": [
        "salmon",
        "rsem",
        "kallisto",
        "stringtie",
        "tximport",
        "featurecounts",
        "smrna",
        "rnafusion_tools",
        "splicing_rna",
    ],
    "differential_expression": [
        "deseq2",
        "edger",
        "dexseq",
        "gseapy",
        "gene_mapper",
    ],
    "variant_calling": [
        "bcftools",
        "gatk4",
        "strelka",
        "snpeff",
        "ivar",
        "structural_variants",
        "ancient_dna",
    ],
    "epigenomics": [
        "macs3",
        "seacr",
        "homer",
        "bismark",
        "methyldackel",
        "hic_tools",
        "mnase_tools",
        "crispr_tools",
    ],
    "assembly": [
        "spades",
        "megahit",
        "unicycler",
        "shovill",
        "flye",
        "hifiasm",
        "polishing",
        "trinity",
        "quast",
        "busco",
        "annotation",
        "pangenome_tools",
    ],
    "metagenomics": [
        "kraken2",
        "bracken",
        "sylph",
        "metaphlan",
        "humann",
        "metabat2",
        "ampliseq_tools",
        "amr_tools",
        "viral_typing",
        "phylogenetics",
        "kmer_tools",
    ],
    "single_cell": [
        "simpleaf",
        "cellbender",
        "anndata",
        "scanpy",
        "isoquant",
    ],
    "structural_biology": [
        "colabfold",
        "esmfold",
        "autodock_vina",
        "biopython",
    ],
    "visualization": [
        "sample_pca",
        "deeptools_plots",
    ],
}

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
NODE_STAGE_MAPPINGS = {}

_pkg_prefix = __package__ or "nodes"
_pkg_obj = sys.modules.get(_pkg_prefix)

for _stage, _modules in STAGE_MODULES.items():
    for _name in _modules:
        _alias_name = f"{_pkg_prefix}.{_name}"
        _full_name = f"{_pkg_prefix}.{_stage}.{_name}"
        if _alias_name in sys.modules:
            _mod = sys.modules[_alias_name]
            sys.modules[_full_name] = _mod
        elif _full_name in sys.modules:
            _mod = sys.modules[_full_name]
            sys.modules[_alias_name] = _mod
        else:
            _mod = import_module(f".{_stage}.{_name}", _pkg_prefix)
            sys.modules[_alias_name] = _mod
        if _pkg_obj is not None and not hasattr(_pkg_obj, _name):
            setattr(_pkg_obj, _name, _mod)

        NODE_CLASS_MAPPINGS.update(_mod.NODE_CLASS_MAPPINGS)
        NODE_DISPLAY_NAME_MAPPINGS.update(_mod.NODE_DISPLAY_NAME_MAPPINGS)
        for _cls_name in _mod.NODE_CLASS_MAPPINGS:
            NODE_STAGE_MAPPINGS[_cls_name] = _stage


def _input_fingerprint(cls, **kwargs):
    """Same inputs, parameters and input files (path, size, mtime) -> same value, so ComfyUI
    reuses the previous result; any change re-runs the node and everything downstream."""
    try:
        from bioflow.runtime.artifacts import compute_input_fingerprint
        return compute_input_fingerprint(**kwargs)
    except Exception:
        return float("NaN")  # NaN != NaN: cannot fingerprint, so always re-run


for _cls in NODE_CLASS_MAPPINGS.values():
    if not hasattr(_cls, "IS_CHANGED"):
        _cls.IS_CHANGED = classmethod(_input_fingerprint)
    apply_node_docs(_cls)
    wrap_node_run_with_summary(_cls)

apply_bio_types_to_registry(NODE_CLASS_MAPPINGS)

NODE_CLASS_ALIASES = {f"{k}Node": v for k, v in NODE_CLASS_MAPPINGS.items()}


def resolve_node_class(node_type):
    if node_type in NODE_CLASS_MAPPINGS:
        return NODE_CLASS_MAPPINGS[node_type]
    if node_type in NODE_CLASS_ALIASES:
        return NODE_CLASS_ALIASES[node_type]
    raise KeyError(f"No verified ComfyBIO node registered for {node_type}")


__all__ = [
    "STAGE_MODULES",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "NODE_STAGE_MAPPINGS",
    "NODE_CLASS_ALIASES",
    "LAST_NODE_SUMMARIES",
    "resolve_node_class",
]
