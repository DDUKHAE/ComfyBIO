"""Semantic bioinformatics port type system compatible with ComfyUI runtime and LiteGraph."""

from __future__ import annotations

from typing import Any

# Canonical 12 semantic BIO_* port types
BIO_FASTQ = "BIO_FASTQ"
BIO_ALIGNMENT = "BIO_ALIGNMENT"
BIO_VCF = "BIO_VCF"
BIO_FASTA = "BIO_FASTA"
BIO_ANNOTATION = "BIO_ANNOTATION"
BIO_INDEX = "BIO_INDEX"
BIO_MATRIX = "BIO_MATRIX"
BIO_H5AD = "BIO_H5AD"
BIO_TRACK = "BIO_TRACK"
BIO_METADATA = "BIO_METADATA"
BIO_DIR = "BIO_DIR"
BIO_WORKSPACE = "BIO_WORKSPACE"

# Finite polymorphic comma-union types supported natively by ComfyUI validate_node_input()
BIO_ANY = ",".join(
    [
        BIO_FASTQ,
        BIO_ALIGNMENT,
        BIO_VCF,
        BIO_FASTA,
        BIO_ANNOTATION,
        BIO_INDEX,
        BIO_MATRIX,
        BIO_H5AD,
        BIO_TRACK,
        BIO_METADATA,
        BIO_DIR,
        "STRING",
    ]
)
BIO_SEQ = f"{BIO_FASTQ},{BIO_FASTA}"
BIO_ALN_OR_BED = f"{BIO_ALIGNMENT},{BIO_ANNOTATION}"
BIO_ALN_OR_MAT = f"{BIO_ALIGNMENT},{BIO_MATRIX}"
BIO_TAB_OR_ANN = f"{BIO_MATRIX},{BIO_ANNOTATION}"
BIO_TAB_OR_META = f"{BIO_MATRIX},{BIO_METADATA}"
BIO_DIR_OR_MATRIX = f"{BIO_DIR},{BIO_MATRIX}"
BIO_DIR_OR_FASTA = f"{BIO_DIR},{BIO_FASTA}"
BIO_DIR_OR_H5AD = f"{BIO_DIR},{BIO_H5AD}"
BIO_TRACK_OR_ALN = f"{BIO_TRACK},{BIO_ALIGNMENT}"
BIO_TRACK_OR_MAT = f"{BIO_TRACK},{BIO_MATRIX}"
BIO_H5AD_OR_MATRIX = f"{BIO_H5AD},{BIO_MATRIX}"
BIO_ANN_OR_STR = f"{BIO_ANNOTATION},STRING"

BIO_CORE_TYPES: tuple[str, ...] = (
    BIO_FASTQ,
    BIO_ALIGNMENT,
    BIO_VCF,
    BIO_FASTA,
    BIO_ANNOTATION,
    BIO_INDEX,
    BIO_MATRIX,
    BIO_H5AD,
    BIO_TRACK,
    BIO_METADATA,
    BIO_DIR,
    BIO_WORKSPACE,
)

BIO_UNION_TYPES: tuple[str, ...] = (
    BIO_ANY,
    BIO_SEQ,
    BIO_ALN_OR_BED,
    BIO_ALN_OR_MAT,
    BIO_TAB_OR_ANN,
    BIO_TAB_OR_META,
    BIO_DIR_OR_MATRIX,
    BIO_DIR_OR_FASTA,
    BIO_DIR_OR_H5AD,
    BIO_TRACK_OR_ALN,
    BIO_TRACK_OR_MAT,
    BIO_H5AD_OR_MATRIX,
    BIO_ANN_OR_STR,
)

BIO_ALL_WIDGET_TYPES: tuple[str, ...] = BIO_CORE_TYPES + BIO_UNION_TYPES

BIO_TYPE_METADATA: dict[str, dict[str, Any]] = {
    BIO_FASTQ: {
        "label": "FASTQ Reads",
        "color": "#22c55e",
        "extensions": [".fastq", ".fq", ".fastq.gz", ".fq.gz"],
    },
    BIO_ALIGNMENT: {
        "label": "Alignment (BAM/SAM/CRAM/PAF)",
        "color": "#3b82f6",
        "extensions": [".bam", ".sam", ".cram", ".paf", ".paf.gz", ".bai", ".csi"],
    },
    BIO_VCF: {
        "label": "Variants (VCF/BCF)",
        "color": "#a855f7",
        "extensions": [".vcf", ".vcf.gz", ".bcf", ".tbi"],
    },
    BIO_FASTA: {
        "label": "Reference / Sequence FASTA",
        "color": "#f59e0b",
        "extensions": [".fa", ".fasta", ".fna", ".faa", ".fa.gz", ".fasta.gz", ".gfa"],
    },
    BIO_ANNOTATION: {
        "label": "Annotation / Intervals / Peaks",
        "color": "#ec4899",
        "extensions": [".gtf", ".gtf.gz", ".gff", ".gff3", ".bed", ".bed.gz", ".narrowPeak", ".broadPeak", ".nwk", ".treefile"],
    },
    BIO_INDEX: {
        "label": "Aligner / Quantifier Index",
        "color": "#64748b",
        "extensions": [],
    },
    BIO_MATRIX: {
        "label": "Counts / Results Matrix / Table",
        "color": "#06b6d4",
        "extensions": [".tsv", ".csv", ".txt", ".sf", ".tab", ".rds", ".tsv.gz", ".csv.gz"],
    },
    BIO_H5AD: {
        "label": "Single-Cell AnnData (.h5ad)",
        "color": "#e11d48",
        "extensions": [".h5ad"],
    },
    BIO_TRACK: {
        "label": "Genome Track / Coverage",
        "color": "#14b8a6",
        "extensions": [".bw", ".bigWig", ".bedGraph", ".bedgraph", ".bg", ".cool", ".mcool"],
    },
    BIO_METADATA: {
        "label": "Metadata / SampleSheet / Pair Map",
        "color": "#8b5cf6",
        "extensions": [".csv", ".tsv", ".json"],
    },
    BIO_DIR: {
        "label": "Report / Output / Database Directory",
        "color": "#94a3b8",
        "extensions": [".html", ".htm", ".json", ".zip"],
    },
    BIO_WORKSPACE: {
        "label": "Project Workspace Context",
        "color": "#0f172a",
        "extensions": [".json"],
    },
}

# Explicit non-path string parameters that MUST remain plain STRING widgets
NON_PATH_STRING_PARAMS: frozenset[str] = frozenset(
    {
        "amplicon_seq",
        "guide_seq",
        "extra_command",
        "condition_col",
        "contrast_reference",
        "contrast_target",
        "covariate_cols",
        "design_formula",
        "contrasts_csv",
        "genome_size",
        "project_name",
        "run_id",
        "sample_names",
        "sample_labels",
        "treatment_samples",
        "control_samples",
        "normal_sample_name",
        "mt_prefix",
        "sort_memory",
        "groupby",
        "batch_key",
        "id_column",
        "event_types",
        "gene_sets",
        "strand",
        "trim_5",
        "threads",
        "bc_pattern",
        "adapter",
        "adapter_r1",
        "adapter_r2",
        "primers",
        "primer_fwd",
        "primer_rev",
        "model",
        "kmer",
        "mode",
        "chemistry",
        "regions",
        "chromosome",
        "ploidy",
        "filter_expression",
        "filter_name",
        "extra_args",
        "custom_args",
        "species",
        "lineage",
        "kingdom",
        "genus",
        "target_taxon",
        "prefix",
        "title",
        "validation_summary",
    }
)

# Explicit port-level overrides for exact workflow/tool polymorphism
INPUT_TYPE_OVERRIDES: dict[tuple[str, str], str] = {
    ("MultiQC", "input_paths"): BIO_ANY,
    ("SeqKitStats", "sequences"): BIO_SEQ,
    ("SeqKitRmdup", "sequences"): BIO_SEQ,
    ("SourmashSketch", "sequences"): BIO_SEQ,
    ("MashSketch", "sequences"): BIO_SEQ,
    ("Kraken2Classify", "read1"): BIO_SEQ,
    ("BrackenAbundance", "kraken_report"): BIO_MATRIX,
    ("MACS3Callpeak", "treatment_bam"): BIO_ALN_OR_BED,
    ("MACS3Callpeak", "control_bam"): BIO_ALN_OR_BED,
    ("ParacluCluster", "ctss_bed"): BIO_TAB_OR_ANN,
    ("DESeq2", "sample_metadata_csv"): BIO_TAB_OR_META,
    ("EdgeRDifferential", "sample_metadata_csv"): BIO_TAB_OR_META,
    ("SamplePCA", "sample_metadata_csv"): BIO_TAB_OR_META,
    ("SamplePCA", "normalized_counts_csv"): BIO_DIR_OR_MATRIX,
    ("MageckCount", "library_csv"): BIO_TAB_OR_META,
    ("MageckTest", "count_table"): BIO_DIR_OR_MATRIX,
    ("GeneIdMapper", "annotation_tsv_or_gtf"): BIO_TAB_OR_ANN,
    ("GSEAPathway", "gene_sets"): BIO_ANN_OR_STR,
    ("ProjectWorkspace", "base_output_dir"): BIO_DIR,
    ("SampleSheet", "samplesheet_csv"): BIO_METADATA,
    ("SampleSheet", "reads_dir"): BIO_DIR,
    ("AlevinFryToH5ad", "af_quant_dir"): BIO_DIR,
    ("CountsMatrixToH5ad", "counts_input"): BIO_DIR_OR_MATRIX,
    ("AnnDataInspect", "h5ad_file"): BIO_DIR_OR_H5AD,
    ("ScanpyQC", "h5ad_file"): BIO_DIR_OR_H5AD,
    ("RaconPolish", "overlaps_paf_or_sam"): BIO_ALIGNMENT,
    ("RaconPolish", "target_fasta"): BIO_FASTA,
    ("RaconPolish", "reads"): BIO_FASTQ,
    ("Minimap2Align", "reference"): BIO_FASTA,
    ("DeepToolsPlotHeatmap", "matrix_gz"): BIO_TRACK_OR_MAT,
    ("DeepToolsPlotProfile", "matrix_gz"): BIO_TRACK_OR_MAT,
    ("AmpliseqSummaryReport", "multiqc_html"): BIO_DIR,
    ("SEACRCallpeak", "target_bedgraph"): BIO_TRACK,
    ("SEACRCallpeak", "control_bedgraph"): BIO_TRACK,
    ("ChromosightDetect", "cool_file"): BIO_TRACK,
    ("CooltoolsInsulation", "cool_file"): BIO_TRACK,
    ("CoolerBalance", "cool_file"): BIO_TRACK,
    ("CoolerCload", "pairs_file"): BIO_MATRIX,
    ("FastQC", "reads"): BIO_FASTQ,
}

OUTPUT_TYPE_OVERRIDES: dict[tuple[str, str], str] = {
    ("ProjectWorkspace", "workspace_cfg"): BIO_WORKSPACE,
    ("ProjectWorkspace", "run_output_dir"): BIO_DIR,
    ("ReferenceBundle", "genome_fasta"): BIO_FASTA,
    ("ReferenceBundle", "gtf_file"): BIO_ANNOTATION,
    ("ReferenceBundle", "transcriptome_fasta"): BIO_FASTA,
    ("ReferenceBundle", "known_sites_vcf"): BIO_VCF,
    ("ReferenceBundle", "aligner_index_dir"): BIO_INDEX,
    ("ReferenceBundle", "db_dir"): BIO_DIR,
    ("ReferenceBundle", "tx2gene_tsv"): BIO_MATRIX,
    ("SampleSheet", "read1_paths"): BIO_FASTQ,
    ("SampleSheet", "read2_paths"): BIO_FASTQ,
    ("SampleSheet", "metadata_csv"): BIO_METADATA,
    ("SampleSheet", "pair_map_json"): BIO_METADATA,
    ("SampleSheet", "validation_summary"): "STRING",
    ("AlevinFryToH5ad", "h5ad_file"): BIO_H5AD,
    ("CountsMatrixToH5ad", "h5ad_file"): BIO_H5AD,
    ("MageckCount", "count_table"): BIO_MATRIX,
    ("ConcatenateMultiFasta", "multi_fasta"): BIO_FASTA,
    ("BedgraphToCtss", "ctss_tsv"): BIO_ANNOTATION,
    ("FastTreePhylogeny", "treefile_nwk"): BIO_ANNOTATION,
    ("IqTreePhylogeny", "treefile_nwk"): BIO_ANNOTATION,
    ("ParacluCluster", "clusters_tsv"): BIO_MATRIX,
    ("BarrnaprRNA", "rrna_gff"): BIO_ANNOTATION,
    ("BedtoolsGenomeCoverage", "fwd_bedgraph"): BIO_TRACK,
    ("BedtoolsGenomeCoverage", "rev_bedgraph"): BIO_TRACK,
    ("DeepToolsBamCoverage", "bigwig"): BIO_TRACK,
    ("PairtoolsParseSort", "pairs_gz"): BIO_MATRIX,
    ("CoolerCload", "cool_file"): BIO_TRACK,
    ("CoolerBalance", "balanced_cool"): BIO_TRACK,
    ("PairGenomeAlign", "alignments_paf"): BIO_ALIGNMENT,
    ("WfmashAlign", "alignments_paf"): BIO_ALIGNMENT,
    ("SeqwishInduce", "graph_gfa"): BIO_FASTA,
    ("SmoothxgPolish", "smoothed_gfa"): BIO_FASTA,
    ("SimpleafQuant", "af_quant_dir"): BIO_DIR,
    ("IsoQuantLongRead", "transcript_counts_tsv"): BIO_MATRIX,
    ("BcftoolsConsensus", "consensus_fasta"): BIO_FASTA,
    ("IvarConsensus", "consensus_fasta"): BIO_FASTA,
    ("MultiQC", "report_html"): BIO_DIR,
    ("MultiQC", "report_dir"): BIO_DIR,
    ("FastQC", "report_dir"): BIO_DIR,
    ("Kraken2Classify", "kraken_report"): BIO_MATRIX,
    ("SourmashSketch", "signature_sig"): BIO_MATRIX,
}

ADVANCED_OPTIONAL_PARAMS: frozenset[str] = frozenset(
    {
        "output_dir",
        "threads",
        "cores",
        "max_parallel",
        "extra_command",
        "extra_args",
        "custom_args",
        "sort_memory",
        "lane_mode",
        "seed",
        "allow_shared_normal",
    }
)

ADVANCED_NODE_PARAMS: dict[str, frozenset[str]] = {
    "DESeq2": frozenset(
        {
            "alpha",
            "lfc_threshold",
            "fit_type",
            "covariate_cols",
            "sf_type",
            "use_tximport",
            "lfc_shrinkage",
            "design_formula",
            "contrasts_csv",
        }
    ),
    "ReferenceBundle": frozenset(
        {
            "known_sites_vcf",
            "aligner_index_dir",
            "db_dir",
            "auto_tx2gene",
            "auto_faidx",
        }
    ),
    "TrimGalore": frozenset({"adapter", "adapter2", "stringency", "error_rate", "rrbs", "rrbs_library"}),
    "Fastp": frozenset(
        {
            "unqualified_percent_limit",
            "n_base_limit",
            "detect_adapter_for_pe",
            "correction",
            "cut_front",
            "cut_tail",
            "cut_window_size",
            "cut_mean_quality",
        }
    ),
    "SalmonQuantReads": frozenset({"validate_mappings", "gc_bias", "seq_bias"}),
    "Tximport": frozenset({"sample_names", "quant_type", "tx_out", "ignore_tx_version", "ignore_after_bar"}),
    "STARAlignReads": frozenset({"quant_mode", "twopass_mode", "out_unmapped_fastx"}),
    "HISAT2Align": frozenset({"min_intronlen", "max_intronlen", "dta", "no_spliced_alignment", "out_unmapped_fastq"}),
    "Bowtie2Align": frozenset({"pair_orientation", "minins", "maxins", "out_unmapped_fastq"}),
    "BwaMem2Align": frozenset({"minimum_seed_length", "band_width", "minimum_score"}),
    "StringTie": frozenset(
        {
            "read_mode",
            "long_reads_bam",
            "cram_reference",
            "estimate_only",
            "ballgown",
            "min_transcript_length",
            "min_coverage",
            "min_isoform_fraction",
        }
    ),
    "Preseq": frozenset({"extrap", "step", "boots", "cval", "seg_len"}),
    "Cutadapt": frozenset({"error_rate", "overlap"}),
    "BBDuk": frozenset({"k", "mink", "hdist", "qtrim", "trimq", "minlen"}),
    "MACS3Callpeak": frozenset({"nomodel", "keep_dup"}),
    "KallistoQuant": frozenset({"fragment_length", "fragment_sd", "bootstrap_samples"}),
    "SamtoolsMarkdup": frozenset({"optical_distance", "prepare_mates", "output_format"}),
}


def is_advanced_optional_param(node_name: str, param_name: str) -> bool:
    """Return True when an optional parameter should fold under ComfyUI's native advanced toggle."""
    return param_name in ADVANCED_OPTIONAL_PARAMS or param_name in ADVANCED_NODE_PARAMS.get(node_name, ())


def bio_input(bio_type: str, default: Any = "", **extra_cfg) -> tuple[str, dict[str, Any]]:
    """Build a ComfyUI-compatible INPUT_TYPES tuple annotated with BIO_* extensions."""
    cfg = {"default": default, "bio_widget": "path"}
    meta = BIO_TYPE_METADATA.get(bio_type)
    if meta and meta.get("extensions"):
        cfg["bio_extensions"] = list(meta["extensions"])
    cfg.update(extra_cfg)
    return (bio_type, cfg)


def is_bio_or_string_type(type_name: Any) -> bool:
    """Return True if *type_name* is STRING or a valid semantic BIO_* type/union."""
    if type_name == "STRING":
        return True
    if not isinstance(type_name, str) or not type_name.strip():
        return False
    parts = [p.strip() for p in type_name.split(",") if p.strip()]
    return bool(parts) and all(p == "STRING" or p in BIO_TYPE_METADATA for p in parts)


def validate_bio_connection(src_type: str, dst_type: str) -> bool:
    """Mirror comfy_execution.validation.validate_node_input comma-set intersection logic."""
    if not src_type or not dst_type:
        return False
    if src_type == "*" or dst_type == "*" or src_type == dst_type:
        return True
    src_set = {t.strip() for t in str(src_type).split(",") if t.strip()}
    dst_set = {t.strip() for t in str(dst_type).split(",") if t.strip()}
    if "*" in src_set or "*" in dst_set:
        return True
    return len(src_set & dst_set) > 0


def infer_port_bio_type(port_name: str, *, is_output: bool = False, node_name: str = "") -> str | None:
    """Infer canonical BIO_* type for a path/directory/workspace port; return None for non-path STRING params."""
    if is_output and (node_name, port_name) in OUTPUT_TYPE_OVERRIDES:
        return OUTPUT_TYPE_OVERRIDES[(node_name, port_name)]
    if not is_output and (node_name, port_name) in INPUT_TYPE_OVERRIDES:
        return INPUT_TYPE_OVERRIDES[(node_name, port_name)]

    if port_name in NON_PATH_STRING_PARAMS:
        return None
    if port_name == "workspace" or port_name == "workspace_cfg":
        return BIO_WORKSPACE
    if port_name == "output_dir":
        return BIO_DIR

    low = port_name.lower()
    if low == "h5ad_file" or low.endswith("_h5ad") or low == "adata":
        return BIO_H5AD
    if "index_dir" in low or low.endswith("_index") or low in {"indexed_reference", "star_index_dir", "hisat2_index", "bowtie2_index", "bowtie_index_dir", "bwa_index_dir", "salmon_index_dir", "simpleaf_index_dir", "bismark_index_dir", "lastdb_dir"}:
        return BIO_INDEX
    if "bedgraph" in low or "bigwig" in low or low.endswith((".bw", "_bw", "_cool", "_mcool")) or low == "cool_file" or low == "balanced_cool":
        return BIO_TRACK
    if "vcf" in low or "bcf" in low:
        return BIO_VCF
    if "pair_map" in low or "samplesheet" in low or "metadata" in low:
        return BIO_METADATA
    if any(k in low for k in ("gtf", "gff", "peaks", "utr_bed", "primers_bed", "intervals_bed", "_bed", "tree_nwk", "treefile", "ctss")):
        return BIO_ANNOTATION
    if any(k in low for k in ("fasta", "reference_fa", "genome_fa", "contigs", "assembly", "transcripts", "polished_fasta", "consensus", "amplicon_fasta", "_gfa")):
        if "index" in low:
            return BIO_INDEX
        return BIO_FASTA
    if "bam" in low or "sam" in low or "cram" in low or "_paf" in low or low == "input_alignment":
        return BIO_ALIGNMENT
    if any(k in low for k in ("read1", "read2", "reads", "fastq", "_fq", "collapsed_reads", "clean_read", "filtered_read", "trimmed_reads", "unmapped_reads")):
        return BIO_FASTQ
    if any(k in low for k in ("matrix", "counts", "count_", "_tsv", "_csv", "_sf", "_rds", "_txt", "stats", "summary", "profile", "abundance", "quant_files", "deg_or_ranked", "factors", "junctions", "fusions", "ob_priors", "f1r2_tar_gz", "recal_table", "signature")):
        if low.endswith("_json") and "summary" in low:
            return BIO_DIR
        return BIO_MATRIX
    if any(k in low for k in ("_dir", "_folder", "_db", "_html", "_zip", "_png", "_jpg", "_svg", "report", "multiqc", "archive")):
        return BIO_DIR
    return None


def apply_bio_types_to_registry(node_class_mappings: dict[str, type]) -> None:
    """Attach semantic BIO_* types onto RETURN_TYPES and wrapped path INPUT_TYPES across all nodes."""
    for node_name, cls in node_class_mappings.items():
        if getattr(cls, "_comfybio_biotypes_applied", False):
            continue

        ret_names = getattr(cls, "RETURN_NAMES", ()) or ()
        ret_types = list(getattr(cls, "RETURN_TYPES", ()) or ())
        if ret_types:
            new_rets = []
            for idx, orig_t in enumerate(ret_types):
                rname = ret_names[idx] if idx < len(ret_names) else ""
                inferred = infer_port_bio_type(rname, is_output=True, node_name=node_name) if orig_t == "STRING" else None
                new_rets.append(inferred if inferred else orig_t)
            cls.RETURN_TYPES = tuple(new_rets)

        orig_input_types = cls.__dict__.get("INPUT_TYPES") or getattr(cls, "INPUT_TYPES", None)
        if orig_input_types is not None:
            @classmethod
            def _typed_input_types(inner_cls, _orig=orig_input_types, _node=node_name):
                spec = _orig.__func__(inner_cls) if isinstance(_orig, classmethod) else _orig()
                if not isinstance(spec, dict):
                    return spec
                out_spec: dict[str, Any] = {}
                for sec, entries in spec.items():
                    if not isinstance(entries, dict):
                        out_spec[sec] = entries
                        continue
                    new_entries: dict[str, Any] = {}
                    for pname, pdecl in entries.items():
                        entry = pdecl
                        if isinstance(pdecl, tuple) and len(pdecl) >= 1 and pdecl[0] == "STRING":
                            inferred = infer_port_bio_type(pname, is_output=False, node_name=_node)
                            if inferred:
                                cfg = dict(pdecl[1]) if len(pdecl) > 1 and isinstance(pdecl[1], dict) else {}
                                meta = BIO_TYPE_METADATA.get(inferred.split(",", 1)[0])
                                if meta and meta.get("extensions") and "bio_extensions" not in cfg:
                                    cfg["bio_extensions"] = list(meta["extensions"])
                                cfg.setdefault("bio_widget", "path" if inferred != BIO_WORKSPACE else "workspace")
                                entry = (inferred, cfg) if len(pdecl) <= 2 else (inferred, cfg, *pdecl[2:])
                        if (
                            sec == "optional"
                            and is_advanced_optional_param(_node, pname)
                            and isinstance(entry, tuple)
                            and len(entry) >= 1
                        ):
                            adv_cfg = dict(entry[1]) if len(entry) > 1 and isinstance(entry[1], dict) else {}
                            adv_cfg.setdefault("advanced", True)
                            entry = (entry[0], adv_cfg) if len(entry) <= 2 else (entry[0], adv_cfg, *entry[2:])
                        new_entries[pname] = entry
                    out_spec[sec] = new_entries
                return out_spec

            cls.INPUT_TYPES = _typed_input_types

        cls._comfybio_biotypes_applied = True
