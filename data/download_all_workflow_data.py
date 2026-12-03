#!/usr/bin/env python3
"""Download and prepare lightweight input datasets required by all 62 ComfyBIO nf-core workflows.

Provisions every ``data/<dataset>/<path>`` input and role subfolder referenced across
all 62 ``workflows/nfcore_*.json`` templates (plus the 2 paper RNA-seq workflows) into
``data/``, writing real-time progress logs and ``data/workflow_data_status.json``.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import defaultdict
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
REPO_ROOT = DATA_DIR.parent
WORKFLOWS_DIR = REPO_ROOT / "workflows"
STATUS_PATH = DATA_DIR / "workflow_data_status.json"

MODULES_SHA = "3170f64e3b73600f2cabe1db39a1d14bbae009e4"
RNASEQ_SHA = "e07c1b158d1c4c9ea7978959d31e651098bec581"
SORTMERNA_SHA = "b4c35da71188cc09ebb060426372920f3d691396"

BRANCH_SHAS = {
    "ampliseq": "3cc618ea14e8",
    "atacseq": "cd022b097372",
    "bacass": "32853ba6db10b45dce00b3986b9be39f9aaab038",
    "bactmap": "59053751cc",
    "bamtofastq": "e228f0e5412e",
    "cageseq": "8ff063763753",
    "chipseq": "dc342f94ec86",
    "clipseq": "82cdbefd2912",
    "crisprseq": "6057ae142db3",
    "cutandrun": "42442e98ff32",
    "denovotranscript": "e9bb8e3275",
    "detaxizer": "9ee5a0224d",
    "differentialabundance": "96f0de878b5a",
    "dualrnaseq": "ae2d4fcfdb5e",
    "eager": "a3a3dc48261d",
    "fastqrepair": "f72c633f2547",
    "funcprofiler": "74c0e03e26c1",
    "funcscan": "6612875ff5d8",
    "genomeassembler": "d9c53c2f4a",
    "genomeqc": "b3829fa561b2",
    "hic": "bdf213098d5c",
    "hicar": "9d779140e293",
    "isoseq": "e034af3f484b",
    "kmermaid": "913867fabd3b",
    "mag": "33e0ab58b26d",
    "metatdenovo": "b7656b0f8790",
    "methylseq": "611792026dd4",
    "mnaseseq": "5de3f9cb5a",
    "multiplesequencealign": "0c05bf190339",
    "nanoseq": "d52651a35433",
    "nascent": "a9010a0c5ff9",
    "pangenome": "4e36a16cb5dd",
    "proteinfold": "d391fd5d4280",
    "readsimulator": "f4f42e404c7b",
    "riboseq": "49d698638283",
    "rnafusion": "06a88a55d6a5",
    "rnasplice": "474c43d1ac",
    "rnavar": "31ce3ee8b047",
    "sarek": "24cdbea48c4415a29f668a724ce602fef8fed813",
    "scrnaseq": "d934d6e8367f",
    "scnanoseq": "3fc8e5aede",
    "slamseq": "a41c6433f0",
    "smrnaseq": "d5a042224362",
    "taxprofiler": "c9601c9ed3c44e7808e4b01bf128f27d4ee46b9c",
    "viralrecon": "5f09ab078a74",
}


def nfc(branch: str, rel_path: str) -> str:
    sha = RNASEQ_SHA if branch == "rnaseq" else (MODULES_SHA if branch == "modules" else BRANCH_SHAS[branch])
    return f"https://raw.githubusercontent.com/nf-core/test-datasets/{sha}/{rel_path}"


# Each entry: (dest_relative_to_data, spec)
# spec kinds:
#   ("url", url)                        -> download binary/text directly
#   ("gunzip_url", url)                 -> download .gz and decompress to dest
#   ("extract_tar", url)                -> download archive and extract flat into dest directory
#   ("symlink", rel_target_from_dest)   -> relative symlink within data/
#   ("derive", kind, args...)           -> derive auxiliary index/bed/metadata from downloaded files
ASSET_SPECS: list[tuple[str, tuple]] = [
    # 1. ampliseq
    ("nf_core_ampliseq/amp_R1.fastq.gz", ("url", nfc("ampliseq", "testdata/1_S103_L001_R1_001.fastq.gz"))),
    ("nf_core_ampliseq/amp_R2.fastq.gz", ("url", nfc("ampliseq", "testdata/1_S103_L001_R2_001.fastq.gz"))),
    # 2. atacseq
    ("nf_core_atacseq/atac_rep1_R1.fastq.gz", ("url", nfc("atacseq", "testdata/SRR1822153_1.fastq.gz"))),
    ("nf_core_atacseq/atac_rep1_R2.fastq.gz", ("url", nfc("atacseq", "testdata/SRR1822153_2.fastq.gz"))),
    ("nf_core_atacseq/genome.fasta", ("url", nfc("atacseq", "reference/genome.fa"))),
    # 3. bacass
    ("nf_core_bacass/reads_R1.fastq.gz", ("url", nfc("bacass", "ERR044595_1M_1.fastq.gz"))),
    ("nf_core_bacass/reads_R2.fastq.gz", ("url", nfc("bacass", "ERR044595_1M_2.fastq.gz"))),
    # 4. bactmap
    ("nf_core_bactmap/bact_R1.fastq.gz", ("url", nfc("modules", "data/genomics/prokaryotes/bacteroides_fragilis/illumina/fastq/test1_1.fastq.gz"))),
    ("nf_core_bactmap/bact_R2.fastq.gz", ("url", nfc("modules", "data/genomics/prokaryotes/bacteroides_fragilis/illumina/fastq/test1_2.fastq.gz"))),
    ("nf_core_bactmap/genome.fasta", ("gunzip_url", nfc("modules", "data/genomics/prokaryotes/bacteroides_fragilis/genome/genome.fna.gz"))),
    ("nf_core_bactmap/core_alignment.fasta", ("gunzip_url", nfc("modules", "data/genomics/prokaryotes/haemophilus_influenzae/genome/genome.aln.gz"))),
    # 5. bamtofastq
    ("nf_core_bamtofastq/test.bam", ("url", nfc("bamtofastq", "test-datasets/data/genomics/homo_sapiens/illumina/bam/test.paired_end.sorted.bam"))),
    # 6. cageseq
    ("nf_core_cageseq/cage_R1.fastq.gz", ("url", nfc("cageseq", "testdata/v2/fastq/S1.fastq.gz"))),
    ("nf_core_cageseq/genome.fasta", ("url", nfc("cageseq", "reference/v2/sacCer3chrIII.fa"))),
    ("nf_core_cageseq/genes.gtf", ("url", nfc("cageseq", "reference/v2/sacCer3chrIII.gtf"))),
    ("nf_core_cageseq/rrna.fasta", ("url", f"https://raw.githubusercontent.com/biocore/sortmerna/{SORTMERNA_SHA}/test_data/refs/rfam-5.8s-database-id98.fasta")),
    ("nf_core_cageseq/ctss.bed", ("derive", "gtf_to_ctss_bed", "nf_core_cageseq/genes.gtf")),
    # 7. chipseq
    ("nf_core_chipseq/chip_R1.fastq.gz", ("url", nfc("chipseq", "testdata/SRR5204809_Spt5-ChIP_Input1_SacCer_ChIP-Seq_ss100k_R1.fastq.gz"))),
    ("nf_core_chipseq/chip_R2.fastq.gz", ("url", nfc("chipseq", "testdata/SRR5204809_Spt5-ChIP_Input1_SacCer_ChIP-Seq_ss100k_R2.fastq.gz"))),
    ("nf_core_chipseq/genome.fasta", ("url", nfc("chipseq", "reference/genome.fa"))),
    # 8. clipseq
    ("nf_core_clipseq/clip_R1.fastq.gz", ("url", nfc("clipseq", "reads/prpf8-hela-eif4a3-sirna-20190611-ju_trimmed_chr20_0_64444167.fq.gz"))),
    ("nf_core_clipseq/genome.fasta", ("gunzip_url", nfc("clipseq", "reference/chr20.fa.gz"))),
    ("nf_core_clipseq/genes.gtf", ("url", nfc("modules", "data/genomics/homo_sapiens/riboseq_expression/Homo_sapiens.GRCh38.111_chr20.gtf"))),
    # 9. crisprseq
    ("nf_core_crisprseq/crispr_R1.fastq.gz", ("url", nfc("crisprseq", "testdata/SRR23101364_1.small.fastq.gz"))),
    ("nf_core_crisprseq/crispr_R2.fastq.gz", ("url", nfc("crisprseq", "testdata/SRR23101364_2.small.fastq.gz"))),
    ("nf_core_crisprseq/.sgrna_counts.raw.tsv", ("url", nfc("crisprseq", "testdata/count_table.tsv"))),
    ("nf_core_crisprseq/sgrna_counts.txt", ("derive", "crispr_counts", "nf_core_crisprseq/.sgrna_counts.raw.tsv")),
    ("nf_core_crisprseq/library/sgrna_library.csv", ("derive", "crispr_screening_assets", "nf_core_crisprseq/sgrna_counts.txt")),
    ("nf_core_crisprseq/screening_reads/ctrl1_R1.fastq.gz", ("derive", "crispr_screening_reads", "nf_core_crisprseq/sgrna_counts.txt", "ctrl1")),
    ("nf_core_crisprseq/screening_reads/treat1_R1.fastq.gz", ("derive", "crispr_screening_reads", "nf_core_crisprseq/sgrna_counts.txt", "treat1")),
    # 10. cutandrun
    ("nf_core_cutandrun/cut_R1.fastq.gz", ("url", nfc("cutandrun", "testdata/GSE145187/h3k27me3_rep1_r1.fastq.gz"))),
    ("nf_core_cutandrun/cut_R2.fastq.gz", ("url", nfc("cutandrun", "testdata/GSE145187/h3k27me3_rep1_r2.fastq.gz"))),
    ("nf_core_cutandrun/genome.fasta", ("gunzip_url", nfc("cutandrun", "reference/genomes/hg38-chr20.fa.gz"))),
    # 11. denovotranscript
    ("nf_core_denovotranscript/rna_R1.fastq.gz", ("url", nfc("denovotranscript", "data/full/SRX9161265_SRR12681119_80k_1.fastq.gz"))),
    ("nf_core_denovotranscript/rna_R2.fastq.gz", ("url", nfc("denovotranscript", "data/full/SRX9161265_SRR12681119_80k_2.fastq.gz"))),
    # 12. detaxizer
    ("nf_core_detaxizer/host.fasta", ("url", nfc("detaxizer", "host_reference/genome.hg38.chr21_10000bp_region.fa"))),
    ("nf_core_detaxizer/reads_R1.fastq.gz", ("url", nfc("detaxizer", "test_data/test_minigut_hg38host_R1.fastq.gz"))),
    ("nf_core_detaxizer/reads_R2.fastq.gz", ("url", nfc("detaxizer", "test_data/test_minigut_hg38host_R2.fastq.gz"))),
    ("nf_core_detaxizer/kraken2_db", ("extract_tar", nfc("detaxizer", "test_data/minigut_kraken.tgz"))),
    # 13. differentialabundance
    ("nf_core_differentialabundance/gene_counts.tsv", ("url", nfc("modules", "data/genomics/mus_musculus/rnaseq_expression/SRP254919.salmon.merged.gene_counts.top1000cov.tsv"))),
    ("nf_core_differentialabundance/.samplesheet.raw.csv", ("url", nfc("modules", "data/genomics/mus_musculus/rnaseq_expression/SRP254919.samplesheet.csv"))),
    ("nf_core_differentialabundance/samplesheet.csv", ("derive", "diff_abundance_meta", "nf_core_differentialabundance/gene_counts.tsv", "nf_core_differentialabundance/.samplesheet.raw.csv")),
    # 14. dualrnaseq
    ("nf_core_dualrnaseq/combined_transcriptome.fasta", ("url", nfc("dualrnaseq", "references/host_pathogen_transcriptome.fasta"))),
    ("nf_core_dualrnaseq/dual_s1_R1.fastq.gz", ("url", nfc("dualrnaseq", "PE_reads/sample_R1_1.fq.gz"))),
    ("nf_core_dualrnaseq/dual_s1_R2.fastq.gz", ("url", nfc("dualrnaseq", "PE_reads/sample_R1_2.fq.gz"))),
    ("nf_core_dualrnaseq/dual_s2_R1.fastq.gz", ("url", nfc("dualrnaseq", "PE_reads/sample_R2_1.fq.gz"))),
    ("nf_core_dualrnaseq/dual_s2_R2.fastq.gz", ("url", nfc("dualrnaseq", "PE_reads/sample_R2_2.fq.gz"))),
    ("nf_core_dualrnaseq/dual_s3_R1.fastq.gz", ("url", nfc("dualrnaseq", "PE_reads/sample_R3_1.fq.gz"))),
    ("nf_core_dualrnaseq/dual_s3_R2.fastq.gz", ("url", nfc("dualrnaseq", "PE_reads/sample_R3_2.fq.gz"))),
    ("nf_core_dualrnaseq/sample_metadata.csv", ("derive", "dualrnaseq_meta")),
    # 15. eager
    ("nf_core_eager/adna_R1.fastq.gz", ("url", nfc("eager", "testdata/Mammoth/fastq/JK2782_TGGCCGATCAACGA_L007_R1_001.fastq.gz.tengrand.fq.gz"))),
    ("nf_core_eager/adna_R2.fastq.gz", ("url", nfc("eager", "testdata/Mammoth/fastq/JK2782_TGGCCGATCAACGA_L007_R2_001.fastq.gz.tengrand.fq.gz"))),
    ("nf_core_eager/genome.fasta", ("url", nfc("eager", "reference/Mammoth/Mammoth_MT_Krause.fasta"))),
    # 16. fastqrepair (intentionally malformed fixture for repair testing)
    ("nf_core_fastqrepair/broken_R1.fastq.gz", ("url_nocheck", nfc("fastqrepair", "testdata/test_30reads_R1.fastq.gz"))),
    ("nf_core_fastqrepair/broken_R2.fastq.gz", ("url", nfc("fastqrepair", "testdata/test_30reads_R2.fastq.gz"))),
    # 17. funcprofiler
    ("nf_core_funcprofiler/meta_R1.fastq.gz", ("url", nfc("mag", "test_data/test_minigut_R1.fastq.gz"))),
    ("nf_core_funcprofiler/meta_R2.fastq.gz", ("url", nfc("mag", "test_data/test_minigut_R2.fastq.gz"))),
    ("nf_core_funcprofiler/metaphlan_db", ("extract_tar", nfc("funcprofiler", "data/database/metaphlan/metaphlan_demo_for_humann4.tar.gz"))),
    ("nf_core_funcprofiler/chocophlan_db", ("extract_tar", nfc("funcprofiler", "data/database/humann/v3/chocophlan_nfDEMO.tar.gz"))),
    ("nf_core_funcprofiler/uniref_db", ("extract_tar", nfc("funcprofiler", "data/database/humann/v3/uniref_nfDEMO.tar.gz"))),
    # 18. funcscan
    ("nf_core_funcscan/contigs.fasta", ("gunzip_url", nfc("funcscan", "sample_1.fasta.gz"))),
    # 19. genomeassembler
    ("nf_core_genomeassembler/ont.fastq.gz", ("url", nfc("genomeassembler", "A_thaliana_Col-0_2mb/ONT-Col-0_test_data.fastq.gz"))),
    # 20. genomeqc
    ("nf_core_genomeqc/genome.fasta", ("gunzip_url", nfc("genomeqc", "testdata/GCF_000027325.1_ASM2732v1_genomic.tiny.fna.gz"))),
    # 21. hic
    ("nf_core_hic/hic_R1.fastq.gz", ("url", nfc("hic", "data/SRR4292758_00_R1.fastq.gz"))),
    ("nf_core_hic/hic_R2.fastq.gz", ("url", nfc("hic", "data/SRR4292758_00_R2.fastq.gz"))),
    ("nf_core_hic/genome.fasta", ("url", nfc("hic", "reference/W303_SGD_2015_JRIU00000000.fsa"))),
    ("nf_core_hic/chrom.sizes", ("derive", "fasta_chrom_sizes", "nf_core_hic/genome.fasta")),
    # 22. hicar
    ("nf_core_hicar/hicar_R1.fastq.gz", ("url", nfc("hicar", "data/genomics/homo_sapiens/T1/WT_rep1_R1.fastq.gz"))),
    ("nf_core_hicar/hicar_R2.fastq.gz", ("url", nfc("hicar", "data/genomics/homo_sapiens/T1/WT_rep1_R2.fastq.gz"))),
    ("nf_core_hicar/genome.fasta", ("gunzip_url", nfc("hicar", "data/genomics/homo_sapiens/fasta/chr22.fa.gz"))),
    ("nf_core_hicar/chrom.sizes", ("derive", "fasta_chrom_sizes", "nf_core_hicar/genome.fasta")),
    # 23. isoseq
    ("nf_core_isoseq/isoseq.fastq.gz", ("url", nfc("modules", "data/genomics/homo_sapiens/pacbio/fastq/alz.ccs.fastq.gz"))),
    ("nf_core_isoseq/genome.fasta", ("url", nfc("isoseq", "reference/Homo_sapiens.GRCh38.dna.chromosome.19.fasta"))),
    ("nf_core_isoseq/genes.gtf", ("url", nfc("isoseq", "reference/Homo_sapiens.GRCh38.104.chr.13_18_19.gtf"))),
    # 24. kmermaid
    ("nf_core_kmermaid/reads_R1.fastq.gz", ("url", nfc("kmermaid", "testdata/SRR4050379_pass_1.fastq.gz"))),
    ("nf_core_kmermaid/reads_R2.fastq.gz", ("url", nfc("kmermaid", "testdata/SRR4050379_pass_2.fastq.gz"))),
    # 25. mag
    ("nf_core_mag/mag_R1.fastq.gz", ("url", nfc("mag", "test_data/test_minigut_R1.fastq.gz"))),
    ("nf_core_mag/mag_R2.fastq.gz", ("url", nfc("mag", "test_data/test_minigut_R2.fastq.gz"))),
    # 26. metatdenovo
    ("nf_core_metatdenovo/mt_R1.fastq.gz", ("url", nfc("metatdenovo", "test_data/SRR6357070_1.fastq.gz"))),
    ("nf_core_metatdenovo/mt_R2.fastq.gz", ("url", nfc("metatdenovo", "test_data/SRR6357070_2.fastq.gz"))),
    # 27. methylseq
    ("nf_core_methylseq/wgbs_R1.fastq.gz", ("url", nfc("methylseq", "testdata/Ecoli_10K_methylated_R1.fastq.gz"))),
    ("nf_core_methylseq/wgbs_R2.fastq.gz", ("url", nfc("methylseq", "testdata/Ecoli_10K_methylated_R2.fastq.gz"))),
    ("nf_core_methylseq/genome.fasta", ("url", nfc("modules", "data/genomics/prokaryotes/escherichia_coli/genome/genome.fa"))),
    # 28. mnaseseq
    ("nf_core_mnaseseq/mnase_R1.fastq.gz", ("url", nfc("mnaseseq", "fastq/NGS-12720_S1_L001_R1_001.fastq.gz"))),
    ("nf_core_mnaseseq/mnase_R2.fastq.gz", ("url", nfc("mnaseseq", "fastq/NGS-12720_S1_L001_R2_001.fastq.gz"))),
    ("nf_core_mnaseseq/genome.fasta", ("url", nfc("modules", "data/genomics/eukaryotes/saccharomyces_cerevisiae/genome/genome.fa"))),
    # 29. multiplesequencealign
    ("nf_core_multiplesequencealign/seqs.fasta", ("url", nfc("multiplesequencealign", "testdata/toxin-ref.fa"))),
    # 30. nanoseq
    ("nf_core_nanoseq/ont_reads.fastq.gz", ("url", nfc("nanoseq", "fastq/demultiplexed/quantification/bambu/K562_directRNA_replicate6.fastq.gz"))),
    ("nf_core_nanoseq/genome.fasta", ("url", nfc("nanoseq", "reference/chr22_1-17550000.fa"))),
    # 31. nascent
    ("nf_core_nascent/gro_R1.fastq.gz", ("url", nfc("nascent", "testdata/SRX882903_T1.fastq.gz"))),
    ("nf_core_nascent/genome.fasta", ("url", nfc("nascent", "reference/GRCh38_chr21.fa"))),
    # 32. pairgenomealign
    ("nf_core_pairgenomealign/target.fasta", ("gunzip_url", nfc("modules", "data/genomics/prokaryotes/bacteroides_fragilis/genome/genome.fna.gz"))),
    ("nf_core_pairgenomealign/query.fasta", ("url", nfc("modules", "data/genomics/prokaryotes/escherichia_coli/genome/genome.fa"))),
    # 33. pangenome
    ("nf_core_pangenome/haplotypes.fasta", ("gunzip_url", nfc("pangenome", "data/DRB1-3123/DRB1-3123.fa.gz"))),
    # 34. proteinfold
    ("nf_core_proteinfold/proteins.fasta", ("url", nfc("proteinfold", "testdata/sequences/T1024.fasta"))),
    # 35. readsimulator
    ("nf_core_readsimulator/genome.fasta", ("gunzip_url", nfc("readsimulator", "testdata/GCF_024334085.1_ASM2433408v1_genomic.fna.gz"))),
    # 36. riboseq
    ("nf_core_riboseq/ribo_R1.fastq.gz", ("url", nfc("riboseq", "testdata/GSE182201/SRX11780885_SRR15480788_chr20_1.fastq.gz"))),
    ("nf_core_riboseq/genome.fasta", ("gunzip_url", nfc("modules", "data/genomics/homo_sapiens/riboseq_expression/Homo_sapiens.GRCh38.dna.chromosome.20.fa.gz"))),
    ("nf_core_riboseq/genes.gtf", ("url", nfc("modules", "data/genomics/homo_sapiens/riboseq_expression/Homo_sapiens.GRCh38.111_chr20.gtf"))),
    ("nf_core_riboseq/rrna.fasta", ("symlink", "../nf_core_cageseq/rrna.fasta")),
    # 37. rnafusion
    ("nf_core_rnafusion/fusion_R1.fastq.gz", ("url", nfc("rnafusion", "testdata/human/reads_1.fq.gz"))),
    ("nf_core_rnafusion/fusion_R2.fastq.gz", ("url", nfc("rnafusion", "testdata/human/reads_2.fq.gz"))),
    ("nf_core_rnafusion/genome.fasta", ("url", nfc("rnafusion", "testdata/reference/ensembl/Homo_sapiens.GRCh38.102.chr4.1700000-54900000.fa"))),
    ("nf_core_rnafusion/genes.gtf", ("url", nfc("rnafusion", "testdata/reference/ensembl/Homo_sapiens.GRCh38.102.chr4.gtf"))),
    ("nf_core_rnafusion/fusion_report_db/README.txt", ("derive", "write_text", "FusionReport runs offline with --no-cosmic --no-fusiongdb2 --no-mitelman unless external SQLite databases are supplied.\n")),
    # 38. rnaseq base assets + derived BED12 and metadata
    ("nf_core_rnaseq/genome.fasta", ("url", nfc("rnaseq", "reference/genome.fasta"))),
    ("nf_core_rnaseq/genes.gtf", ("url", nfc("rnaseq", "reference/genes.gtf"))),
    ("nf_core_rnaseq/transcriptome.fasta", ("url", nfc("rnaseq", "reference/transcriptome.fasta"))),
    ("nf_core_rnaseq/SRR6357070_1.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357070_1.fastq.gz"))),
    ("nf_core_rnaseq/SRR6357070_2.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357070_2.fastq.gz"))),
    ("nf_core_rnaseq/SRR6357072_1.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357072_1.fastq.gz"))),
    ("nf_core_rnaseq/SRR6357072_2.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357072_2.fastq.gz"))),
    ("nf_core_rnaseq/SRR6357076_1.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357076_1.fastq.gz"))),
    ("nf_core_rnaseq/SRR6357076_2.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357076_2.fastq.gz"))),
    ("nf_core_rnaseq/SRR6357077_1.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357077_1.fastq.gz"))),
    ("nf_core_rnaseq/SRR6357077_2.fastq.gz", ("url", nfc("rnaseq", "testdata/GSE110004/SRR6357077_2.fastq.gz"))),
    ("nf_core_rnaseq/sample_metadata.csv", ("derive", "write_text", "sample_id,condition\nSRR6357070,WT\nSRR6357072,WT\nSRR6357076,RAP1_IAA_30M\nSRR6357077,RAP1_IAA_30M\n")),
    ("nf_core_rnaseq/genes.bed", ("derive", "gtf_to_bed12", "nf_core_rnaseq/genes.gtf")),
    # 39. rnasplice
    ("nf_core_rnasplice/reads_R1.fastq.gz", ("url", nfc("rnasplice", "chrX_subset/testdata/ERR188383_chrX_1.fastq.gz"))),
    ("nf_core_rnasplice/reads_R2.fastq.gz", ("url", nfc("rnasplice", "chrX_subset/testdata/ERR188383_chrX_2.fastq.gz"))),
    ("nf_core_rnasplice/genome.fasta", ("gunzip_url", nfc("rnasplice", "chrX_subset/reference/X.fa.gz"))),
    ("nf_core_rnasplice/genes.gtf", ("url", nfc("rnasplice", "chrX_subset/reference/genes_chrX.gtf"))),
    ("nf_core_rnasplice/transcriptome.fasta", ("derive", "extract_transcriptome", "nf_core_rnasplice/genome.fasta", "nf_core_rnasplice/genes.gtf")),
    # 40. rnavar
    ("nf_core_rnavar/genome.fasta", ("url", nfc("rnavar", "data/genomics/homo_sapiens/genome/genome.fasta"))),
    ("nf_core_rnavar/genes.gtf", ("url", nfc("rnavar", "data/genomics/homo_sapiens/genome/genome.gtf"))),
    ("nf_core_rnavar/rna_R1.fastq.gz", ("url", nfc("rnavar", "data/genomics/homo_sapiens/illumina/fastq/test_rnaseq_1.fastq.gz"))),
    ("nf_core_rnavar/rna_R2.fastq.gz", ("url", nfc("rnavar", "data/genomics/homo_sapiens/illumina/fastq/test_rnaseq_2.fastq.gz"))),
    # 41. sarek
    ("nf_core_sarek/genome.fasta", ("url", nfc("sarek", "reference/human_g1k_v37_decoy.small.fasta"))),
    ("nf_core_sarek/genome.fasta.fai", ("url", nfc("sarek", "reference/human_g1k_v37_decoy.small.fasta.fai"))),
    ("nf_core_sarek/sample1_R1.fastq.gz", ("url", nfc("sarek", "testdata/tiny/normal/tiny_n_L001_R1_xxx.fastq.gz"))),
    ("nf_core_sarek/sample1_R2.fastq.gz", ("url", nfc("sarek", "testdata/tiny/normal/tiny_n_L001_R2_xxx.fastq.gz"))),
    # 42. scnanoseq
    ("nf_core_scnanoseq/ont_sc.fastq.gz", ("url", nfc("scnanoseq", "fastq/sub_ERR9958133.fastq.gz"))),
    ("nf_core_scnanoseq/genome.fasta", ("url", nfc("scnanoseq", "reference/chr21.fa"))),
    ("nf_core_scnanoseq/genes.gtf", ("url", nfc("scnanoseq", "reference/chr21.gtf"))),
    ("nf_core_scnanoseq/sc_long.h5ad", ("url", nfc("modules", "data/genomics/homo_sapiens/scrnaseq/h5ad/pbmc1k.h5ad"))),
    # 43. scrnaseq
    ("nf_core_scrnaseq/sc_R1.fastq.gz", ("url", nfc("scrnaseq", "testdata/cellranger/Sample_X_S1_L001_R1_001.fastq.gz"))),
    ("nf_core_scrnaseq/sc_R2.fastq.gz", ("url", nfc("scrnaseq", "testdata/cellranger/Sample_X_S1_L001_R2_001.fastq.gz"))),
    ("nf_core_scrnaseq/genome.fasta", ("url", nfc("scrnaseq", "reference/GRCm38.p6.genome.chr19.fa"))),
    ("nf_core_scrnaseq/genes.gtf", ("url", nfc("scrnaseq", "reference/gencode.vM19.annotation.chr19.gtf"))),
    ("nf_core_scrnaseq/sample.h5ad", ("url", nfc("modules", "data/genomics/homo_sapiens/scrnaseq/h5ad/pbmc1k.h5ad"))),
    # 44. seqinspector
    ("nf_core_seqinspector/genome.fasta", ("url", nfc("modules", "data/genomics/homo_sapiens/genome/genome.fasta"))),
    ("nf_core_seqinspector/reads_R1.fastq.gz", ("url", nfc("modules", "data/genomics/homo_sapiens/illumina/fastq/test_1.fastq.gz"))),
    ("nf_core_seqinspector/reads_R2.fastq.gz", ("url", nfc("modules", "data/genomics/homo_sapiens/illumina/fastq/test_2.fastq.gz"))),
    # 45. slamseq
    ("nf_core_slamseq/slam_R1.fastq.gz", ("url", nfc("slamseq", "testdata/MOLM-13_dmso_1_chr8.fastq.gz"))),
    ("nf_core_slamseq/genome.fasta", ("gunzip_url", nfc("slamseq", "reference/hg38_chr8.fa.gz"))),
    ("nf_core_slamseq/utr.bed", ("url", nfc("slamseq", "reference/hg38_refseq_3UTR.chr8.bed"))),
    # 46. smrnaseq
    ("nf_core_smrnaseq/smrna_R1.fastq.gz", ("url", nfc("smrnaseq", "testdata/sample_1.fastq.gz"))),
    ("nf_core_smrnaseq/hairpin.fasta", ("url", nfc("smrnaseq", "miRBase/hairpin.fa"))),
    ("nf_core_smrnaseq/hsa.gff3", ("url", nfc("smrnaseq", "miRBase/hsa.gff3"))),
    # 47. taxprofiler
    ("nf_core_taxprofiler/kraken2_db", ("extract_tar", nfc("taxprofiler", "data/database/kraken2/testdb-kraken2.tar.gz"))),
    ("nf_core_taxprofiler/bracken_db", ("extract_tar", nfc("taxprofiler", "data/database/bracken/testdb-bracken.tar.gz"))),
    ("nf_core_taxprofiler/sylph_db.syldb", ("url", nfc("taxprofiler", "data/database/sylph/testdb-sylph.syldb"))),
    ("nf_core_taxprofiler/reads_R1.fastq.gz", ("url", nfc("taxprofiler", "data/fastq/ERX5474932_ERR5766176_1.fastq.gz"))),
    ("nf_core_taxprofiler/reads_R2.fastq.gz", ("url", nfc("taxprofiler", "data/fastq/ERX5474932_ERR5766176_2.fastq.gz"))),
    ("nf_core_taxprofiler/reads_longread/ont_meta.fastq.gz", ("url", nfc("taxprofiler", "data/fastq/ERR3201952.fastq.gz"))),
    # 48. viralrecon
    ("nf_core_viralrecon/viral_R1.fastq.gz", ("url", nfc("viralrecon", "illumina/amplicon/sample1_R1.fastq.gz"))),
    ("nf_core_viralrecon/viral_R2.fastq.gz", ("url", nfc("viralrecon", "illumina/amplicon/sample1_R2.fastq.gz"))),
    ("nf_core_viralrecon/genome.fasta", ("gunzip_url", nfc("viralrecon", "genome/MN908947.3/GCA_009858895.3_ASM985889v3_genomic.200409.fna.gz"))),
    ("nf_core_viralrecon/primers.bed", ("url", nfc("viralrecon", "genome/MN908947.3/amplicon/nCoV-2019.artic.V3.bed"))),
    # 49. Multi-role and branched input subfolders (12 datasets referenced by nfcore_*.json)
    ("nf_core_ampliseq/reads/amp_R1.fastq.gz", ("symlink", "../amp_R1.fastq.gz")),
    ("nf_core_ampliseq/reads/amp_R2.fastq.gz", ("symlink", "../amp_R2.fastq.gz")),
    ("nf_core_ampliseq/reads_se/amp_R1.fastq.gz", ("symlink", "../amp_R1.fastq.gz")),
    ("nf_core_bactmap/reads/bact_R1.fastq.gz", ("symlink", "../bact_R1.fastq.gz")),
    ("nf_core_bactmap/reads/bact_R2.fastq.gz", ("symlink", "../bact_R2.fastq.gz")),
    ("nf_core_bactmap/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_bactmap/alignment/core_alignment.fasta", ("symlink", "../core_alignment.fasta")),
    ("nf_core_cageseq/reads/cage_R1.fastq.gz", ("symlink", "../cage_R1.fastq.gz")),
    ("nf_core_cageseq/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_cageseq/reference/genes.gtf", ("symlink", "../genes.gtf")),
    ("nf_core_cageseq/reference/ctss.bed", ("symlink", "../ctss.bed")),
    ("nf_core_cageseq/rrna/rrna.fasta", ("symlink", "../rrna.fasta")),
    ("nf_core_differentialabundance/counts/gene_counts.tsv", ("symlink", "../gene_counts.tsv")),
    ("nf_core_differentialabundance/metadata/samplesheet.csv", ("symlink", "../samplesheet.csv")),
    ("nf_core_eager/reads/adna_R1.fastq.gz", ("symlink", "../adna_R1.fastq.gz")),
    ("nf_core_eager/reads/adna_R2.fastq.gz", ("symlink", "../adna_R2.fastq.gz")),
    ("nf_core_eager/reads_se/adna_R1.fastq.gz", ("symlink", "../adna_R1.fastq.gz")),
    ("nf_core_eager/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_isoseq/reads/isoseq.fastq.gz", ("symlink", "../isoseq.fastq.gz")),
    ("nf_core_isoseq/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_isoseq/reference/genes.gtf", ("symlink", "../genes.gtf")),
    ("nf_core_pairgenomealign/target/target.fasta", ("symlink", "../target.fasta")),
    ("nf_core_pairgenomealign/query/query.fasta", ("symlink", "../query.fasta")),
    ("nf_core_riboseq/reads/ribo_R1.fastq.gz", ("symlink", "../ribo_R1.fastq.gz")),
    ("nf_core_riboseq/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_riboseq/reference/genes.gtf", ("symlink", "../genes.gtf")),
    ("nf_core_riboseq/rrna/rrna.fasta", ("symlink", "../rrna.fasta")),
    ("nf_core_rnaseq/reads/SRR6357070_1.fastq.gz", ("symlink", "../SRR6357070_1.fastq.gz")),
    ("nf_core_rnaseq/reads/SRR6357070_2.fastq.gz", ("symlink", "../SRR6357070_2.fastq.gz")),
    ("nf_core_rnaseq/reads/SRR6357072_1.fastq.gz", ("symlink", "../SRR6357072_1.fastq.gz")),
    ("nf_core_rnaseq/reads/SRR6357072_2.fastq.gz", ("symlink", "../SRR6357072_2.fastq.gz")),
    ("nf_core_rnaseq/reads/SRR6357076_1.fastq.gz", ("symlink", "../SRR6357076_1.fastq.gz")),
    ("nf_core_rnaseq/reads/SRR6357076_2.fastq.gz", ("symlink", "../SRR6357076_2.fastq.gz")),
    ("nf_core_rnaseq/reads/SRR6357077_1.fastq.gz", ("symlink", "../SRR6357077_1.fastq.gz")),
    ("nf_core_rnaseq/reads/SRR6357077_2.fastq.gz", ("symlink", "../SRR6357077_2.fastq.gz")),
    ("nf_core_rnaseq/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_rnaseq/reference/genes.gtf", ("symlink", "../genes.gtf")),
    ("nf_core_rnaseq/reference/genes.bed", ("symlink", "../genes.bed")),
    ("nf_core_rnaseq/transcriptome/transcriptome.fasta", ("symlink", "../transcriptome.fasta")),
    ("nf_core_rnaseq/metadata/sample_metadata.csv", ("symlink", "../sample_metadata.csv")),
    ("nf_core_rnasplice/reads/reads_R1.fastq.gz", ("symlink", "../reads_R1.fastq.gz")),
    ("nf_core_rnasplice/reads/reads_R2.fastq.gz", ("symlink", "../reads_R2.fastq.gz")),
    ("nf_core_rnasplice/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_rnasplice/reference/genes.gtf", ("symlink", "../genes.gtf")),
    ("nf_core_rnasplice/transcriptome/transcriptome.fasta", ("symlink", "../transcriptome.fasta")),
    ("nf_core_taxprofiler/reads/reads_R1.fastq.gz", ("symlink", "../reads_R1.fastq.gz")),
    ("nf_core_taxprofiler/reads/reads_R2.fastq.gz", ("symlink", "../reads_R2.fastq.gz")),
    ("nf_core_viralrecon/reads/viral_R1.fastq.gz", ("symlink", "../viral_R1.fastq.gz")),
    ("nf_core_viralrecon/reads/viral_R2.fastq.gz", ("symlink", "../viral_R2.fastq.gz")),
    ("nf_core_viralrecon/reads_nanopore/viral_ont.fastq.gz", ("symlink", "../viral_R1.fastq.gz")),
    ("nf_core_viralrecon/reference/genome.fasta", ("symlink", "../genome.fasta")),
    ("nf_core_viralrecon/reference/primers.bed", ("symlink", "../primers.bed")),
]


def _curl_download(url: str, dest: Path, max_tries: int = 8) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    last_err = None
    for attempt in range(1, max_tries + 1):
        cmd = [
            "curl", "-fL", "--retry", "3", "--retry-delay", "3",
            "--connect-timeout", "30", "--speed-limit", "512", "--speed-time", "60",
            "-sS", "-C", "-", "-o", str(part), url,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and part.exists() and part.stat().st_size > 0:
            part.rename(dest)
            return dest.stat().st_size
        last_err = res.stderr.strip() or f"curl exit {res.returncode}"
        # Some servers reject byte-range resume if full file already or changed
        if "416" in last_err or "range" in last_err.lower():
            part.unlink(missing_ok=True)
        time.sleep(min(10, attempt * 2))
    raise RuntimeError(f"Failed downloading {url} -> {dest}: {last_err}")


def _verify_gzip(path: Path) -> None:
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as gz:
            while gz.read(1 << 20):
                pass


def _gunzip_url(url: str, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    gz_tmp = dest.with_name(dest.name + ".gz.tmp")
    raw_tmp = dest.with_name(dest.name + ".tmp")
    _curl_download(url, gz_tmp)
    _verify_gzip(gz_tmp)
    with gzip.open(gz_tmp, "rb") as src, open(raw_tmp, "wb") as out:
        shutil.copyfileobj(src, out, 1 << 20)
    gz_tmp.unlink(missing_ok=True)
    raw_tmp.rename(dest)
    return dest.stat().st_size


def _extract_tar(url: str, dest_dir: Path) -> int:
    if dest_dir.is_dir() and any(dest_dir.iterdir()):
        return sum(p.stat().st_size for p in dest_dir.rglob("*") if p.is_file())
    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    archive = dest_dir.parent / f".{dest_dir.name}.tar.tmp"
    _curl_download(url, archive)
    with tempfile.TemporaryDirectory(dir=dest_dir.parent) as tmp:
        tmp_path = Path(tmp)
        with tarfile.open(archive) as tf:
            tf.extractall(tmp_path)
        archive.unlink(missing_ok=True)
        kids = [p for p in tmp_path.iterdir() if not p.name.startswith("._")]
        src_root = kids[0] if len(kids) == 1 and kids[0].is_dir() else tmp_path
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        for child in src_root.iterdir():
            shutil.move(str(child), str(dest_dir / child.name))
    return sum(p.stat().st_size for p in dest_dir.rglob("*") if p.is_file())


def _parse_gtf_attrs(attr_str: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for item in attr_str.strip().split(";"):
        item = item.strip()
        if not item:
            continue
        if " " in item:
            k, v = item.split(" ", 1)
            attrs[k] = v.strip().strip('"')
        elif "=" in item:
            k, v = item.split("=", 1)
            attrs[k] = v.strip().strip('"')
    return attrs


def _derive_gtf_to_bed12(gtf_path: Path, out_bed: Path) -> int:
    """Convert GTF exons to valid 12-column BED sorted by chrom and start."""
    tx_exons: dict[str, list[tuple[str, int, int, str]]] = defaultdict(list)
    with open(gtf_path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 9 or parts[2] != "exon":
                continue
            chrom, start, end, strand = parts[0], int(parts[3]) - 1, int(parts[4]), parts[6]
            attrs = _parse_gtf_attrs(parts[8])
            tx_id = attrs.get("transcript_id") or attrs.get("gene_id") or f"{chrom}_{start}"
            tx_exons[tx_id].append((chrom, max(0, start), end, strand if strand in ("+", "-") else "+"))
    rows = []
    for tx_id, exons in tx_exons.items():
        chrom = exons[0][0]
        strand = exons[0][3]
        exons_sorted = sorted(exons, key=lambda x: x[1])
        tx_start = exons_sorted[0][1]
        tx_end = max(x[2] for x in exons_sorted)
        sizes = ",".join(str(max(1, e - s)) for _, s, e, _ in exons_sorted) + ","
        starts = ",".join(str(s - tx_start) for _, s, _, _ in exons_sorted) + ","
        rows.append((chrom, tx_start, tx_end, tx_id, 0, strand, tx_start, tx_end, "0", len(exons_sorted), sizes, starts))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    out_bed.write_text("\n".join("\t".join(map(str, r)) for r in rows) + "\n", encoding="utf-8")
    return out_bed.stat().st_size


def _derive_gtf_to_ctss_bed(gtf_path: Path, out_bed: Path) -> int:
    """Create valid 6-column CTSS BED entries on the first GTF exon TSS sites."""
    lines = []
    with open(gtf_path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 9 or parts[2] not in ("transcript", "gene", "exon"):
                continue
            chrom, start, end, strand = parts[0], max(0, int(parts[3]) - 1), int(parts[4]), parts[6]
            attrs = _parse_gtf_attrs(parts[8])
            name = attrs.get("transcript_id") or attrs.get("gene_id") or f"tss_{len(lines) + 1}"
            tss = start if strand != "-" else max(0, end - 1)
            lines.append(f"{chrom}\t{tss}\t{tss + 1}\t{name}\t10\t{strand if strand in ('+', '-') else '+'}")
            if len(lines) >= 200:
                break
    out_bed.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_bed.stat().st_size


def _derive_fasta_chrom_sizes(fasta_path: Path, out_sizes: Path) -> int:
    lengths: list[tuple[str, int]] = []
    curr_name: str | None = None
    curr_len = 0
    with open(fasta_path, encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith(">"):
                if curr_name is not None:
                    lengths.append((curr_name, curr_len))
                curr_name = s[1:].split()[0]
                curr_len = 0
            else:
                curr_len += len(s)
        if curr_name is not None:
            lengths.append((curr_name, curr_len))
    out_sizes.write_text("\n".join(f"{n}\t{l}" for n, l in lengths) + "\n", encoding="utf-8")
    return out_sizes.stat().st_size


def _derive_extract_transcriptome(fasta_path: Path, gtf_path: Path, out_fasta: Path) -> int:
    """Build transcript FASTA from reference genome FASTA and GTF exons for Salmon indexing."""
    seqs: dict[str, list[str]] = defaultdict(list)
    curr: str | None = None
    with open(fasta_path, encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith(">"):
                curr = s[1:].split()[0]
            elif curr is not None:
                seqs[curr].append(s.upper())
    genome = {k: "".join(v) for k, v in seqs.items()}

    tx_exons: dict[str, list[tuple[str, int, int, str]]] = defaultdict(list)
    with open(gtf_path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) < 9 or p[2] != "exon":
                continue
            attrs = _parse_gtf_attrs(p[8])
            tx_id = attrs.get("transcript_id")
            if tx_id and p[0] in genome:
                tx_exons[tx_id].append((p[0], int(p[3]) - 1, int(p[4]), p[6]))

    comp = str.maketrans("ACGTNacgtn", "TGCANtgcan")
    out_lines = []
    for tx_id, exons in tx_exons.items():
        chrom = exons[0][0]
        strand = exons[0][3]
        gseq = genome[chrom]
        frag = "".join(gseq[s:e] for _, s, e, _ in sorted(exons, key=lambda x: x[1]))
        if strand == "-":
            frag = frag.translate(comp)[::-1]
        if len(frag) >= 50:
            out_lines.append(f">{tx_id}\n{frag}")
    out_fasta.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return out_fasta.stat().st_size


def _derive_crispr_counts(raw_tsv: Path, out_txt: Path) -> int:
    lines = raw_tsv.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise ValueError(f"Empty count table: {raw_tsv}")
    hdr = lines[0].split("\t")
    renamed = ["ctrl1" if c == "control1" else ("treat1" if c == "treatment1" else c) for c in hdr]
    out_txt.write_text("\n".join(["\t".join(renamed)] + lines[1:]) + "\n", encoding="utf-8")
    (out_txt.parent / "sgrna_counts.raw.tsv").unlink(missing_ok=True)
    return out_txt.stat().st_size


def _crispr_guide_seq(idx: int) -> str:
    """Deterministic unique 20-bp guide sequence (no homopolymers) keyed by index."""
    bases = "ACGT"
    seq = []
    val = idx + 12345
    for pos in range(20):
        seq.append(bases[(val + pos * 7) % 4])
        val //= 2
    return "".join(seq)


def _derive_crispr_screening_library(counts_txt: Path, out_csv: Path) -> int:
    lines = [ln for ln in counts_txt.read_text(encoding="utf-8").splitlines() if ln.strip()]
    out_lines = []
    seen_seqs = set()
    guide_idx = 0
    for row_idx, ln in enumerate(lines[1:401]):
        cols = ln.split("\t")
        if len(cols) < 2:
            continue
        sgrna_id, gene = cols[0].strip(), cols[1].strip()
        seq = _crispr_guide_seq(row_idx + guide_idx)
        while seq in seen_seqs:
            guide_idx += 1
            seq = _crispr_guide_seq(row_idx + guide_idx)
        seen_seqs.add(seq)
        out_lines.append(f"{sgrna_id},{seq},{gene}")
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_csv.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return out_csv.stat().st_size


def _derive_crispr_screening_reads(counts_txt: Path, sample_col: str, out_fq_gz: Path) -> int:
    import gzip

    lines = [ln for ln in counts_txt.read_text(encoding="utf-8").splitlines() if ln.strip()]
    hdr = lines[0].split("\t")
    col_idx = hdr.index(sample_col) if sample_col in hdr else -1
    scaffold = "GTTTTAGAGCTAGAAATAGCAAGTTAAAAT"
    qual = "I" * 50
    seen_seqs = set()
    guide_idx = 0
    out_fq_gz.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out_fq_gz, "wt", encoding="utf-8") as fh:
        read_no = 0
        for row_idx, ln in enumerate(lines[1:401]):
            cols = ln.split("\t")
            seq = _crispr_guide_seq(row_idx + guide_idx)
            while seq in seen_seqs:
                guide_idx += 1
                seq = _crispr_guide_seq(row_idx + guide_idx)
            seen_seqs.add(seq)
            try:
                raw_cnt = int(float(cols[col_idx])) if 0 <= col_idx < len(cols) else 10
            except ValueError:
                raw_cnt = 10
            n_reads = max(1, min(30, raw_cnt // 50))
            full_seq = seq + scaffold
            for _ in range(n_reads):
                read_no += 1
                fh.write(f"@{sample_col}_{read_no}\n{full_seq}\n+\n{qual}\n")
    return out_fq_gz.stat().st_size


def _derive_diff_abundance_meta(counts_tsv: Path, raw_csv: Path, out_csv: Path) -> int:
    import csv

    header = counts_tsv.read_text(encoding="utf-8").splitlines()[0].split("\t")
    count_samples = [c for c in header if c not in ("gene_id", "gene_name")]
    cond_by_sample: dict[str, str] = {}
    with open(raw_csv, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            sid = row.get("sample", "").strip()
            title = (row.get("sample_title") or row.get("condition") or "").lower()
            if sid:
                cond_by_sample[sid] = "treated" if "hnd6" in title else "control"
    rows = ["sample_id,condition"]
    for idx, sid in enumerate(count_samples):
        cond = cond_by_sample.get(sid) or ("control" if idx < len(count_samples) // 2 else "treated")
        rows.append(f"{sid},{cond}")
    out_csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
    (out_csv.parent / "samplesheet.raw.csv").unlink(missing_ok=True)
    return out_csv.stat().st_size


def _derive_dualrnaseq_meta(out_csv: Path) -> int:
    content = "sample_id,condition\ndual_s1,control\ndual_s2,treated\ndual_s3,treated\n"
    out_csv.write_text(content, encoding="utf-8")
    if (out_csv.parent / "dual_s1_R1.fastq.gz").exists():
        for legacy in ("dual_R1.fastq.gz", "dual_R2.fastq.gz"):
            (out_csv.parent / legacy).unlink(missing_ok=True)
    return out_csv.stat().st_size


def _run_derive(spec: tuple, dest: Path) -> int:
    kind = spec[1]
    if kind == "gtf_to_bed12":
        return _derive_gtf_to_bed12(DATA_DIR / spec[2], dest)
    if kind == "gtf_to_ctss_bed":
        return _derive_gtf_to_ctss_bed(DATA_DIR / spec[2], dest)
    if kind == "fasta_chrom_sizes":
        return _derive_fasta_chrom_sizes(DATA_DIR / spec[2], dest)
    if kind == "extract_transcriptome":
        return _derive_extract_transcriptome(DATA_DIR / spec[2], DATA_DIR / spec[3], dest)
    if kind == "crispr_counts":
        return _derive_crispr_counts(DATA_DIR / spec[2], dest)
    if kind == "crispr_screening_assets":
        return _derive_crispr_screening_library(DATA_DIR / spec[2], dest)
    if kind == "crispr_screening_reads":
        return _derive_crispr_screening_reads(DATA_DIR / spec[2], spec[3], dest)
    if kind == "diff_abundance_meta":
        return _derive_diff_abundance_meta(DATA_DIR / spec[2], DATA_DIR / spec[3], dest)
    if kind == "dualrnaseq_meta":
        return _derive_dualrnaseq_meta(dest)
    if kind == "write_text":
        dest.write_text(spec[2], encoding="utf-8")
        return dest.stat().st_size
    raise ValueError(f"Unknown derive kind: {kind}")


def _strip_data_prefix(raw: str) -> str:
    part = raw.strip()
    for prefix in ("custom_nodes/ComfyBIO/", "custom_nodes/ComfyBioWMS/"):
        if part.startswith(prefix):
            return part[len(prefix):]
    return part


def check_workflow_coverage() -> tuple[list[str], list[str]]:
    present, missing = [], []
    if not WORKFLOWS_DIR.is_dir():
        return present, missing
    refs = set()
    for f in sorted(WORKFLOWS_DIR.glob("nfcore_*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for node in d.get("nodes", []):
            for v in node.get("widgets_values") or ():
                if isinstance(v, str):
                    for tok in v.split(","):
                        part = _strip_data_prefix(tok)
                        if part.startswith("data/"):
                            refs.add(part.rstrip("/"))
    for rel in sorted(refs):
        target = REPO_ROOT / rel
        if target.exists() and (target.is_dir() and any(target.iterdir()) or target.is_file() and target.stat().st_size > 0):
            present.append(rel)
        else:
            missing.append(rel)
    return present, missing


def _write_status(state: dict) -> None:
    tmp = STATUS_PATH.with_name(STATUS_PATH.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(STATUS_PATH)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="Re-download existing files")
    ap.add_argument("--with-original-studies", action="store_true", help="Also run data/original_studies/download_reads.py afterwards")
    ap.add_argument("--filter", default="", help="Only process paths containing this substring")
    args = ap.parse_args()

    entries = [item for item in ASSET_SPECS if not args.filter or args.filter in item[0]]
    state = {
        "pid": os.getpid(),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "finished_utc": None,
        "total_items": len(entries),
        "completed": 0,
        "skipped": 0,
        "failed": [],
        "items": {},
    }
    _write_status(state)
    print(f"[start] pid={os.getpid()} items={len(entries)} data_dir={DATA_DIR}", flush=True)

    for idx, (rel_dest, spec) in enumerate(entries, start=1):
        dest = DATA_DIR / rel_dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        kind = spec[0]
        t0 = time.time()
        try:
            if not args.force and kind != "derive":
                if dest.is_symlink() and dest.exists():
                    state["skipped"] += 1
                    state["items"][rel_dest] = {"status": "exists_symlink"}
                    print(f"[{idx}/{len(entries)}] SKIP {rel_dest} (symlink)", flush=True)
                    _write_status(state)
                    continue
                if kind == "extract_tar" and dest.is_dir() and any(dest.iterdir()):
                    state["skipped"] += 1
                    state["items"][rel_dest] = {"status": "exists_dir"}
                    print(f"[{idx}/{len(entries)}] SKIP {rel_dest}/ (exists)", flush=True)
                    _write_status(state)
                    continue
                if kind != "extract_tar" and dest.is_file() and dest.stat().st_size > 0:
                    if kind != "url_nocheck":
                        _verify_gzip(dest)
                    state["skipped"] += 1
                    state["items"][rel_dest] = {"status": "exists", "bytes": dest.stat().st_size}
                    print(f"[{idx}/{len(entries)}] SKIP {rel_dest} ({dest.stat().st_size:,} B)", flush=True)
                    _write_status(state)
                    continue

            if kind == "url":
                size = _curl_download(spec[1], dest)
                _verify_gzip(dest)
            elif kind == "url_nocheck":
                size = _curl_download(spec[1], dest)
            elif kind == "gunzip_url":
                size = _gunzip_url(spec[1], dest)
            elif kind == "extract_tar":
                size = _extract_tar(spec[1], dest)
            elif kind == "symlink":
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                dest.symlink_to(spec[1])
                if not dest.exists():
                    raise FileNotFoundError(f"Broken symlink target for {dest} -> {spec[1]}")
                size = dest.stat().st_size
            elif kind == "derive":
                size = _run_derive(spec, dest)
            else:
                raise ValueError(f"Unsupported spec kind: {kind}")

            dt = time.time() - t0
            state["completed"] += 1
            state["items"][rel_dest] = {"status": "ok", "bytes": size, "seconds": round(dt, 2)}
            print(f"[{idx}/{len(entries)}] OK   {rel_dest} ({size:,} B, {dt:.1f}s)", flush=True)
        except Exception as exc:
            state["failed"].append({"path": rel_dest, "error": str(exc)})
            state["items"][rel_dest] = {"status": "error", "error": str(exc)}
            print(f"[{idx}/{len(entries)}] FAIL {rel_dest}: {exc}", flush=True)
        _write_status(state)

    present, missing = check_workflow_coverage()
    state["workflow_coverage"] = {"present": len(present), "missing": missing}
    print(f"[coverage] present={len(present)} missing={len(missing)}", flush=True)
    if missing:
        print("[missing]", missing, flush=True)

    if args.with_original_studies:
        orig_script = DATA_DIR / "original_studies" / "download_reads.py"
        if orig_script.is_file():
            print("[original_studies] starting download_reads.py", flush=True)
            subprocess.run([sys.executable, "-u", str(orig_script)], check=False)

    state["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _write_status(state)
    print(f"[done] completed={state['completed']} skipped={state['skipped']} failed={len(state['failed'])}", flush=True)
    if state["failed"] or (not args.filter and missing):
        sys.exit(1)


if __name__ == "__main__":
    main()
