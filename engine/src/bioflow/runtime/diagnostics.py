"""Rule-based error diagnostic classifier for bioinformatics subprocess & validation failures."""

from __future__ import annotations

import re
from typing import Any, Optional

DIAGNOSTIC_RULES: list[dict[str, Any]] = [
    {
        "code": "ERR_OOM_KILLED",
        "patterns": (r"\bexit\s+137\b", r"\bKilled\b", r"OutOfMemoryError", r"Java heap space", r"Cannot allocate memory"),
        "title": "Out of Memory (OOM / Exit 137)",
        "cause": "A bioinformatics tool exceeded available RAM or JVM heap limits during indexing, sorting, or variant calling.",
        "suggested_fix": (
            "Increase ProjectWorkspace.max_memory_gb / java_xmx_gb, reduce BwaMem2Align.sort_memory, "
            "or set max_parallel=1 and lower threads."
        ),
    },
    {
        "code": "ERR_STAR_SMALL_GENOME",
        "patterns": (r"genomeSAindexNbases", r"genomeChrBinNbits", r"Suffix array index.*too large"),
        "title": "STAR Small-Genome Index Parameter Mismatch",
        "cause": "STAR default genomeSAindexNbases=14 is too large for short test chromosomes or microbial genomes.",
        "suggested_fix": (
            "Lower STARGenomeGenerate.genome_sa_index_nbases to min(14, floor(log2(genome_len)/2 - 1)), "
            "e.g., 8-10 for small genomes."
        ),
    },
    {
        "code": "ERR_CHR_NAMING_MISMATCH",
        "patterns": (
            r"0\s+assigned",
            r"no features aligned",
            r"chromosome.*mismatch",
            r"seqname.*mismatch",
            r"not found in reference dictionary",
            r"Contig .* does not exist",
        ),
        "title": "FASTA / GTF / BED Chromosome Name Mismatch",
        "cause": "Contig names differ between reference FASTA and annotation GTF/BED/VCF (e.g., 'chr1' vs '1').",
        "suggested_fix": (
            "Verify FASTA headers match GTF/BED/VCF seqnames cleanly (both UCSC 'chr*' or both Ensembl numeric '1..X')."
        ),
    },
    {
        "code": "ERR_SAMPLE_ID_MISMATCH",
        "patterns": (
            r"sample ids must match count columns",
            r"not in metadata",
            r"Duplicate sample ids",
            r"pair_map_json",
            r"matched normal",
        ),
        "title": "Metadata / Count Matrix Sample ID Mismatch",
        "cause": "Sample IDs in sample_metadata_csv or pair_map_json do not match the column names in the matrix or BAM @RG SM tags.",
        "suggested_fix": (
            "Use the SampleSheet node / Edit Sheet modal to verify exact sample IDs and condition/control assignments."
        ),
    },
    {
        "code": "ERR_LOW_REPLICATES_DISPERSION",
        "patterns": (r"all gene-wise dispersion estimates", r"dispersion", r"design formula has zero degrees of freedom"),
        "title": "Insufficient Biological Replicates for Differential Expression",
        "cause": "DESeq2/edgeR require replicate variability (>= 2 replicates per condition) to estimate dispersion.",
        "suggested_fix": "Provide at least 2-3 biological replicates per condition in sample_metadata_csv.",
    },
    {
        "code": "ERR_MISSING_EXTERNAL_DB",
        "patterns": (r"No such file.*(k2d|mpa_|snpEff|bakta|busco|humann|diamond)", r"database.*not found", r"hash\.k2d"),
        "title": "Missing External Reference Database",
        "cause": "A metagenomics/annotation tool requires a prebuilt local reference database directory.",
        "suggested_fix": "Specify a downloaded DB directory in ReferenceBundle or the node's database path input.",
    },
    {
        "code": "ERR_ENSEMBL_GENE_SYMBOL_MISMATCH",
        "patterns": (r"Ensembl gene IDs.*Convert to Gene Symbols", r"No gene sets passed filtering"),
        "title": "Ensembl ID vs Gene Symbol Mismatch in Pathway Enrichment",
        "cause": "Enrichr / KEGG / MSigDB GMT gene sets expect HUGO Gene Symbols while DESeq2 output uses Ensembl IDs.",
        "suggested_fix": "Insert a GeneIdMapper node (using ReferenceBundle GTF/gene_annotation) between DESeq2 and GSEAPathway.",
    },
    {
        "code": "ERR_MULTILANE_FASTQ",
        "patterns": (r"Multiple Illumina lanes detected", r"Mismatched Illumina lane counts"),
        "title": "Multi-Lane Illumina FASTQ Configuration Issue",
        "cause": "Multiple sequencing lanes (_L001/_L002) exist under one sample with lane_mode='error' or incomplete R1/R2 lanes.",
        "suggested_fix": "Set lane_mode='merge' (concatenate lanes per sample) or lane_mode='separate', or connect SampleSheet.",
    },
    {
        "code": "ERR_INTERRUPTED",
        "patterns": (r"ComfyBioInterruptedError", r"Execution cancelled by user interrupt"),
        "title": "Workflow Cancelled by User",
        "cause": "ComfyUI Interrupt terminated active tool subprocesses and child process groups.",
        "suggested_fix": "Re-run the workflow when ready; completed batch samples resume automatically from .comfybio_batch_state.json.",
    },
]


def diagnose_error(
    exc: BaseException | str,
    stderr_text: str = "",
    returncode: Optional[int] = None,
    node_class: str = "",
) -> dict[str, Any]:
    """Classify an execution failure into a structured user-actionable diagnosis card."""
    exc_text = f"{type(exc).__name__}: {exc}" if isinstance(exc, BaseException) else str(exc)
    combined = "\n".join(part for part in (exc_text, stderr_text, f"exit {returncode}" if returncode is not None else "") if part)
    tail_source = (stderr_text or exc_text).strip().splitlines()
    raw_tail = "\n".join(tail_source[-25:]) if tail_source else ""

    for rule in DIAGNOSTIC_RULES:
        for pat in rule["patterns"]:
            if re.search(pat, combined, flags=re.IGNORECASE):
                return {
                    "code": rule["code"],
                    "title": rule["title"],
                    "cause": rule["cause"],
                    "suggested_fix": rule["suggested_fix"],
                    "node_class": node_class,
                    "raw_stderr_tail": raw_tail,
                }

    return {
        "code": "ERR_EXECUTION_FAILED",
        "title": f"{node_class or 'Node'} Execution Error",
        "cause": exc_text.splitlines()[0][:240] if exc_text else "Subprocess returned a non-zero exit status.",
        "suggested_fix": "Inspect the raw stderr log below and verify input file formats, parameters, and Conda environment packages.",
        "node_class": node_class,
        "raw_stderr_tail": raw_tail,
    }


diagnose_node_error = diagnose_error
