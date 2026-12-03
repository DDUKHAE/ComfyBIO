"""Centralized node descriptions and parameter tooltips injected cleanly at registration time."""

from __future__ import annotations

import inspect
from typing import Any

COMMON_PARAM_TOOLTIPS: dict[str, str] = {
    "reads": "Path to input FASTQ file, comma-separated FASTQ list, or directory containing FASTQ files.",
    "read1": "Forward (R1) or single-end FASTQ file(s) or directory.",
    "read2": "Optional reverse (R2) FASTQ file(s) or directory for paired-end reads.",
    "reads_fwd": "Forward (R1) or single-end FASTQ file(s) or directory.",
    "reads_rev": "Optional reverse (R2) FASTQ file(s) or directory for paired-end reads.",
    "lane_mode": "Multi-lane FASTQ handling: 'merge' concatenates lanes per sample; 'separate' keeps lanes distinct; 'error' fails fast.",
    "genome_fasta": "Path to reference genome FASTA file (or directory containing one FASTA).",
    "reference_fasta": "Path to reference genome FASTA file (or directory containing one FASTA).",
    "transcripts_fasta": "Path to transcriptome cDNA FASTA file (or directory containing one FASTA).",
    "gtf_file": "Path to gene annotation GTF/GFF file (or directory containing one GTF).",
    "tx2gene_tsv": "Two-column headerless TSV mapping transcript_id to gene_id for gene-level tximport aggregation.",
    "input_bam": "Input BAM/SAM/CRAM alignment file(s) or directory.",
    "input_vcf": "Input VCF/BCF variant call file(s) or directory.",
    "unfiltered_vcf": "Unfiltered somatic or germline VCF file produced by an upstream variant caller.",
    "output_dir": "Explicit output directory path. Leave blank to use the isolated ComfyBIO / ProjectWorkspace run directory.",
    "extra_command": "Additional tool flags or arguments appended safely (managed I/O flags are reserved).",
    "threads": "Worker threads/CPU cores per sample (clamped automatically by ProjectWorkspace.total_cpu_budget).",
    "max_parallel": "Maximum number of samples processed concurrently in batch mode.",
    "pair_map_json": "JSON mapping or file from SampleSheet linking {tumor_or_treatment_id: normal_or_control_id}.",
    "sample_metadata_csv": "Sample metadata CSV/TSV whose first column matches count matrix sample names.",
    "count_matrix_csv": "Gene/transcript count matrix CSV/TSV file or directory.",
    "condition_col": "Metadata column name defining experimental condition groups.",
    "contrast_reference": "Control/reference factor level in condition_col (denominator for log2FoldChange).",
    "contrast_target": "Treatment/target factor level in condition_col (numerator for log2FoldChange).",
    "alpha": "Adjusted p-value (FDR) significance threshold (default 0.05 or 0.1).",
    "lfc_threshold": "Minimum absolute log2 fold-change threshold for hypothesis testing.",
    "lfc_shrinkage": "Empirical Bayes log2 fold-change shrinkage method (ashr, apeglm, normal, or none).",
    "design_formula": "Optional R model formula (e.g. '~ batch + condition'); validated against unsafe expressions.",
    "contrasts_csv": "Optional multi-contrast table (contrast_name,target,reference) for batch contrast testing.",
    "strandedness": "Library strand specificity ('auto', 'unstranded', 'forward', or 'reverse').",
    "h5ad_file": "Single-cell AnnData (.h5ad) dataset file.",
    "min_genes": "Minimum number of detected genes required to retain a cell.",
    "min_cells": "Minimum number of cells expressing a gene required to retain the gene.",
    "max_pct_mt": "Maximum allowed mitochondrial read percentage per cell.",
    "mt_prefix": "Mitochondrial gene prefix (e.g. 'MT-', 'mt-', or 'auto' to inspect symbols and GTF).",
    "output_format": "Preferred output alignment format ('sorted_bam' streams through samtools sort; 'sam' writes plain SAM).",
    "sort_memory": "Memory budget per samtools sort thread (e.g. '2G').",
    "allow_shared_normal": "Permit using a single shared normal sample across multiple tumor samples when paired.",
    "normal_sample_name": "Explicit @RG SM tag of the normal sample in BAM when automatic detection is ambiguous.",
    "germline_resource_vcf": "gnomAD/population allele frequency VCF for Mutect2 germline filtering.",
    "panel_of_normals_vcf": "Mutect2 Panel-of-Normals (PoN) VCF to filter recurrent technical artifacts.",
    "intervals_bed": "Genomic target intervals BED/interval_list file to restrict analysis.",
    "workspace": "Optional JSON configuration emitted by ProjectWorkspace to bind output root and resource limits.",
}

NODE_DOCS: dict[str, dict[str, Any]] = {
    "ProjectWorkspace": {
        "description": "Configure isolated project/run output directories and global CPU, RAM, JVM heap, GPU, and container backend guards.",
        "docs_url": "https://github.com/ComfyBIOWMS/ComfyBIO#projectworkspace",
        "when_to_use": "Place at the start of any multi-sample or shared-server workflow to isolate outputs and prevent CPU/OOM oversubscription.",
    },
    "ReferenceBundle": {
        "description": "Provide standardized reference genome FASTA, GTF annotation, indexes, databases, and auto-derived tx2gene mappings from one node.",
        "docs_url": "https://github.com/ComfyBIOWMS/ComfyBIO#referencebundle",
        "when_to_use": "Use to supply consistent references across alignment, quantification, variant calling, and enrichment nodes.",
    },
    "SampleSheet": {
        "description": "Validate nf-core sample sheets or FASTQ directories, merge Illumina lanes, emit clean DESeq2 metadata, and derive tumor/normal or ChIP/input pair maps.",
        "docs_url": "https://nf-co.re/docs/usage/getting_started",
        "when_to_use": "Use for cohort metadata, multi-lane merging, or paired somatic/epigenomics calling.",
    },
    "SalmonQuantReads": {
        "description": "Quasi-map RNA-seq reads to a transcriptome index with Salmon using selective alignment and optional automatic library type inference.",
        "docs_url": "https://salmon.readthedocs.io/",
        "when_to_use": "Fast, GC-bias-aware transcript quantification feeding directly into Tximport and DESeq2.",
    },
    "GtfToTx2Gene": {
        "description": "Extract two-column transcript-to-gene (tx2gene.tsv) and gene symbol tables from GTF/GFF3 annotations in pure Python.",
        "when_to_use": "Connect between GTF annotations and Tximport (gene-level) or GeneIdMapper.",
    },
    "GeneIdMapper": {
        "description": "Map Ensembl/RefSeq IDs in DEG or expression CSV/TSV tables to gene symbols cleanly with configurable duplicate resolution.",
        "when_to_use": "Connect between DESeq2/EdgeR and GSEAPathway when expression data uses Ensembl IDs.",
    },
    "DESeq2": {
        "description": "Perform negative-binomial differential gene expression testing with optional tximport length offsets, LFC shrinkage, custom designs, and Sample PCA/Distance QC.",
        "docs_url": "https://bioconductor.org/packages/DESeq2/",
        "when_to_use": "Standard differential expression for bulk RNA-seq with >= 2 replicates per condition.",
    },
    "GatkMutect2": {
        "description": "Call somatic SNVs and indels with GATK4 Mutect2, pairing tumor/normal BAMs via @RG SM tags, pair_map_json, PoN, germline resources, and f1r2 orientation counts.",
        "docs_url": "https://gatk.broadinstitute.org/",
    },
    "GatkFilterMutectCalls": {
        "description": "Filter raw Mutect2 somatic VCF calls using mutect_stats contamination and optional orientation bias priors.",
        "docs_url": "https://gatk.broadinstitute.org/",
    },
    "AlevinFryToH5ad": {
        "description": "Convert Simpleaf / alevin-fry sparse count directories (quants_mat.mtx) into multi-sample AnnData (.h5ad) files for Scanpy.",
    },
    "CountsMatrixToH5ad": {
        "description": "Convert IsoQuant barcode/transcript counts, 10x MTX folders, or generic TSV/CSV matrices into AnnData (.h5ad).",
    },
    "ScanpyDoubletDetect": {
        "description": "Compute single-cell doublet scores and optional doublet filtering using Scrublet.",
    },
    "ScanpyIntegrate": {
        "description": "Perform batch-effect integration across samples using Harmony or BBKNN and recompute neighborhood UMAP.",
    },
    "ScanpyRankGenes": {
        "description": "Identify cluster marker genes via Scanpy rank_genes_groups (Wilcoxon/t-test/logreg) with CSV and DotPlot PNG.",
    },
    "MageckCount": {
        "description": "Quantify pooled CRISPR screen FASTQ reads against an sgRNA library CSV with MAGeCK count.",
    },
    "ConcatenateMultiFasta": {
        "description": "Merge consensus FASTAs across multiple samples into one sample-ID-normalized multi-FASTA alignment input.",
    },
    "BedgraphToCtss": {
        "description": "Convert strand-specific CAGE BedGraph coverage tracks into 4-column Paraclu CTSS tag clusters.",
    },
    "BwaMem2Align": {
        "description": "Align reads with BWA-MEM2, streaming directly into samtools sort for compressed sorted_bam output by default.",
    },
}


def _infer_param_tooltip(param_name: str, spec_entry: Any) -> str:
    if param_name in COMMON_PARAM_TOOLTIPS:
        return COMMON_PARAM_TOOLTIPS[param_name]
    low = param_name.lower()
    if low.endswith(("_fastq", "_fq", "_reads")) or "fastq" in low:
        return "Path to FASTQ file(s) or directory."
    if low.endswith("_bam") or low.startswith("bam_"):
        return "Path to BAM/SAM/CRAM alignment file(s) or directory."
    if low.endswith("_vcf") or "vcf" in low:
        return "Path to VCF/BCF variant file(s) or directory."
    if low.endswith(("_fasta", "_fa", "_fna")) or "fasta" in low:
        return "Path to FASTA nucleotide or protein sequence file."
    if low.endswith(("_gtf", "_gff", "_gff3")):
        return "Path to gene annotation GTF/GFF3 file."
    if low.endswith(("_bed", "_bedgraph")):
        return "Path to genomic interval BED or BedGraph file."
    if low.endswith(("_tsv", "_csv", "_txt", "_table", "_matrix")):
        return "Path to delimited tabular input file (TSV/CSV/TXT)."
    if low.endswith(("_dir", "_folder", "_db", "_index")):
        return f"Directory path for {param_name.replace('_', ' ')}."
    if low.startswith(("min_", "max_")):
        return f"Threshold setting for {param_name.replace('_', ' ')}."
    if low.startswith(("n_", "num_")):
        return f"Count or dimension parameter: {param_name.replace('_', ' ')}."
    kind = spec_entry[0] if isinstance(spec_entry, tuple) and spec_entry else "STRING"
    if isinstance(kind, list):
        return f"Select option for {param_name.replace('_', ' ')} ({', '.join(map(str, kind[:5]))})."
    if kind == "BOOLEAN":
        return f"Enable or disable {param_name.replace('_', ' ')}."
    if kind in ("INT", "FLOAT"):
        return f"Numeric parameter for {param_name.replace('_', ' ')}."
    return f"Input value for {param_name.replace('_', ' ')}."


def apply_node_docs(cls: type) -> None:
    """Inject DESCRIPTION and merge missing parameter tooltips onto a ComfyBIO node class."""
    cls_name = cls.__name__
    meta = NODE_DOCS.get(cls_name, {})

    if not getattr(cls, "DESCRIPTION", "").strip():
        desc = meta.get("description")
        if not desc:
            doc = inspect.getdoc(cls) or inspect.getdoc(inspect.getmodule(cls)) or ""
            first_para = doc.split("\n\n", 1)[0].strip() if doc else ""
            stage = getattr(cls, "CATEGORY", "ComfyBIO").removeprefix("ComfyBIO/")
            outs = ", ".join(getattr(cls, "RETURN_NAMES", ()) or ())
            if first_para and "Python packages:" not in first_para:
                desc = first_para
            else:
                desc = f"{cls_name} ({stage})" + (f" -> outputs: {outs}." if outs else ".")
        when = meta.get("when_to_use")
        url = meta.get("docs_url")
        parts = [desc]
        if when:
            parts.append(f"When to use: {when}")
        if url:
            parts.append(f"Docs: {url}")
        cls.DESCRIPTION = " ".join(parts)

    if getattr(cls, "_comfybio_docs_wrapped", False):
        return
    orig_input_types = cls.__dict__.get("INPUT_TYPES") or getattr(cls, "INPUT_TYPES", None)
    if orig_input_types is None:
        return

    node_tooltips = meta.get("tooltips") or {}

    @classmethod
    def _wrapped_input_types(inner_cls):
        spec = orig_input_types.__func__(inner_cls) if isinstance(orig_input_types, classmethod) else orig_input_types()
        if not isinstance(spec, dict):
            return spec
        enriched = {}
        for section, entries in spec.items():
            if not isinstance(entries, dict):
                enriched[section] = entries
                continue
            new_entries = {}
            for pname, pdecl in entries.items():
                if isinstance(pdecl, tuple):
                    ptype = pdecl[0]
                    cfg = dict(pdecl[1]) if len(pdecl) > 1 and isinstance(pdecl[1], dict) else {}
                    if not str(cfg.get("tooltip") or "").strip():
                        cfg["tooltip"] = node_tooltips.get(pname) or _infer_param_tooltip(pname, pdecl)
                    new_entries[pname] = (ptype, cfg) if len(pdecl) <= 2 else (ptype, cfg, *pdecl[2:])
                else:
                    new_entries[pname] = pdecl
            enriched[section] = new_entries
        return enriched

    cls.INPUT_TYPES = _wrapped_input_types
    cls._comfybio_docs_wrapped = True
