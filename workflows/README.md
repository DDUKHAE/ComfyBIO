# ComfyBIO Workflow Catalog

This directory contains **62 modularized `nf-core` template workflows** (48 base defaults + 14 data/protocol branches in `workflows/nfcore_*.json`) together with **2 archival paper case-study validation workflows** (`paper_gse110004_methods`, `e3_airway_parallel`, provided in both `.json` and `.api.json` formats = **66 JSON files total**), backed by **201 registered ComfyBIO analysis nodes** (`nodes/registry.py`).

All JSONs are generated deterministically by [`engine/scripts/generate_case_study_workflows.py`](../engine/scripts/generate_case_study_workflows.py) from the specifications in [`engine/scripts/nfcore_templates.py`](../engine/scripts/nfcore_templates.py) and use repo-relative paths (`custom_nodes/ComfyBIO/data/...`) resolved automatically at runtime regardless of installation directory name.

> **Node Count Convention:** Throughout Section 2 and Section 3 (matching Supplementary Table S1), **Analysis Nodes** counts registered ComfyBIO analysis nodes only and excludes ComfyUI display/preview utility nodes (`PreviewAny`). **Total Nodes** reports the total serialized LiteGraph node count in each JSON (`Analysis Nodes` + `PreviewAny`).

---

## Workflow Organization Rules

1. **Default Tool Path per Workflow (Rule 1)**: When an analysis stage has alternative tool choices (e.g., `HISAT2`/`Bowtie2`/`Kallisto` in RNA-seq, `DNA SV` vs `cDNA/directRNA` in nanoseq, multiple MSAs or assemblers), each base workflow wires a single default tool path (`STAR` + `Salmon` for `nfcore_rnaseq`). Alternative tools remain implemented and registered as standalone ComfyBIO nodes in `nodes/`.
2. **1:1 `nf-core` `main.nf` Module Mapping (Rule 2)**: Both Phase-1 core and Phase-2 expanded workflows map 1:1 to `nf-core` `workflows/<pipeline>.nf` bioinformatics analysis, preprocessing, QC, and postprocessing steps (excluding archive/plumbing helpers such as `GUNZIP`, `UNTAR`, and `DUMPSOFTWAREVERSIONS`).
3. **Data-Driven Branch Workflows (Rule 3)**: Pipelines that diverge structurally by input data type, sequencing platform, or experimental protocol receive dedicated branched workflow JSONs named `nfcore_<pipeline>_<branch>.json`, sharing the base pipeline Conda specification (`engine/envs/nfcore_<pipeline>.yaml`).

---

## Folder-Based Input Discovery & Data Layout

- **Directory-First Entry Inputs (`62` `nf-core` workflows)**: All 62 `nf-core` template workflows supply directory paths (`custom_nodes/ComfyBIO/data/nf_core_<pipeline>/` or role subfolders) directly in `workflows/nfcore_*.json` entry widgets rather than separate `.api.json` exports, hardcoded single filenames, or comma-separated lists. Nodes resolve repo-relative paths automatically across any repository folder name, scan input directories for supported file extensions (prioritizing top-level non-hidden files with recursive fallback), and auto-pair R1/R2 FASTQ reads, while staying backward-compatible with explicit file paths and comma-separated path lists.
- **Multi-Role & Branched Role Subfolders (`12` datasets)**: Pipelines with same-extension roles across distinct inputs (e.g., reference vs. transcriptome vs. rRNA FASTAs, or PE vs. SE/long-read FASTQs) isolate inputs into clean role subfolders (`reads/`, `reads_se/`, `reads_longread/`, `reads_nanopore/`, `reference/`, `transcriptome/`, `rrna/`, `metadata/`, `counts/`, `target/`, `query/`, `alignment/`): `nf_core_rnaseq`, `nf_core_rnasplice`, `nf_core_cageseq`, `nf_core_riboseq`, `nf_core_bactmap`, `nf_core_pairgenomealign`, `nf_core_differentialabundance`, `nf_core_ampliseq`, `nf_core_eager`, `nf_core_taxprofiler`, `nf_core_viralrecon`, and `nf_core_isoseq`.
- **Manuscript Reproducibility Preservation (`2` paper workflows)**: `paper_gse110004_methods` and `e3_airway_parallel` (plus their `.api.json` graphs) retain their exact explicit file inputs unchanged.

---

## Regenerating Workflows

```bash
python3 engine/scripts/generate_case_study_workflows.py --nfcore-data-root custom_nodes/ComfyBIO/data
```

---

## 1. Paper Case-Study Workflows (2)

| Workflow | Nodes | Links | Summary |
|---|---:|---:|---|
| `paper_gse110004_methods` | 17 | 20 | End-to-end GSE110004 bulk RNA-seq reproduction (Cutadapt, STAR, RSEM, tximport, DESeq2, Samtools, Bedtools, bedGraphToBigWig, Previews) |
| `e3_airway_parallel` | 6 | 5 | Parallel Salmon + tximport + DESeq2 airway RNA-seq benchmark (`max_parallel` scaling case study) |

---

## 2. Data-Branched `nf-core` Workflows (14)

| Workflow | Base Pipeline | Conda Env | Analysis Nodes | Total Nodes | Links | Actual Nodes in Graph |
|---|---|---|---:|---:|---:|---|
| `nfcore_ampliseq_its` | `nf-core/ampliseq` | `nfcore_ampliseq` | 20 | 24 | 48 | FastQC, Cutadapt, MultiQC, Dada2Quality, Dada2FiltNTrim, Dada2Err, Dada2Denoising, Dada2RmChimera, Dada2Stats, Dada2Merge, ItsxCutASV, FilterLenASV, MafftAlign, Dada2Taxonomy, FastTreePhylogeny, Dada2AddSpecies, AmpliseqDiversity, PhyloseqAnalyze, TreeSummarizedExperimentBuild, AmpliseqSummaryReport |
| `nfcore_ampliseq_nanopore` | `nf-core/ampliseq` | `nfcore_ampliseq` | 23 | 27 | 51 | FastQC, Porechop, MultiQC, ChopperFilter, Cutadapt, Dada2Quality, Dada2FiltNTrim, Dada2Err, Dada2Denoising, Dada2RmChimera, Dada2Stats, Dada2Merge, BarrnaprRNA, FilterSSU, FilterLenASV, MafftAlign, Dada2Taxonomy, FastTreePhylogeny, Dada2AddSpecies, AmpliseqDiversity, PhyloseqAnalyze, TreeSummarizedExperimentBuild, AmpliseqSummaryReport |
| `nfcore_ampliseq_se` | `nf-core/ampliseq` | `nfcore_ampliseq` | 21 | 25 | 49 | FastQC, Cutadapt, MultiQC, Dada2Quality, Dada2FiltNTrim, Dada2Err, Dada2Denoising, Dada2RmChimera, Dada2Stats, Dada2Merge, BarrnaprRNA, FilterSSU, FilterLenASV, MafftAlign, Dada2Taxonomy, FastTreePhylogeny, Dada2AddSpecies, AmpliseqDiversity, PhyloseqAnalyze, TreeSummarizedExperimentBuild, AmpliseqSummaryReport |
| `nfcore_bacass_longread` | `nf-core/bacass` | `nfcore_bacass` | 7 | 9 | 11 | Porechop, FlyeAssemble, Minimap2Align, RaconPolish, QuastQC, ProkkaAnnotate, BuscoAssess |
| `nfcore_crisprseq_screening` | `nf-core/crisprseq` | `nfcore_crisprseq` | 2 | 3 | 1 | Fastp, MageckTest |
| `nfcore_eager_se` | `nf-core/eager` | `nfcore_eager` | 13 | 14 | 13 | AdapterRemoval, BwaIndex, BwaMem, SamtoolsSort, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, Preseq, MapDamage2, QualimapBamQC, BcftoolsMpileup, BcftoolsCall, BcftoolsStats |
| `nfcore_genomeassembler_hifi` | `nf-core/genomeassembler` | `nfcore_genomeassembler` | 4 | 5 | 3 | SeqKitStats, HifiasmAssemble, QuastQC, BuscoAssess |
| `nfcore_mag_longread` | `nf-core/mag` | `nfcore_mag` | 7 | 9 | 11 | Porechop, FlyeAssemble, Minimap2Align, RaconPolish, QuastQC, ProkkaAnnotate, ProdigalPredict |
| `nfcore_methylseq_rrbs` | `nf-core/methylseq` | `nfcore_methylseq` | 9 | 10 | 10 | TrimGalore, BismarkGenomePreparation, BismarkAlign, SamtoolsSort, BismarkMethylationExtractor, SamtoolsIndex, SamtoolsStats, QualimapBamQC, Preseq |
| `nfcore_nanoseq_rna` | `nf-core/nanoseq` | `nfcore_nanoseq` | 6 | 7 | 6 | Porechop, Minimap2Align, SamtoolsSort, StringTie, SamtoolsIndex, SamtoolsStats |
| `nfcore_sarek_somatic` | `nf-core/sarek` | `nfcore_sarek` | 12 | 13 | 13 | Fastp, BwaMem2Index, BwaMem2Align, SamtoolsSort, GatkMarkDuplicates, SamtoolsIndex, GatkMutect2, SamtoolsStats, Mosdepth, GatkVariantFiltration, BcftoolsNorm, BcftoolsStats |
| `nfcore_taxprofiler_longread` | `nf-core/taxprofiler` | `nfcore_taxprofiler` | 4 | 5 | 4 | Porechop, ChopperFilter, Kraken2Classify, BrackenAbundance |
| `nfcore_viralrecon_metagenomic` | `nf-core/viralrecon` | `nfcore_viralrecon` | 14 | 15 | 15 | Fastp, Bowtie2Build, Bowtie2Align, SamtoolsSort, PicardMarkDuplicates, BcftoolsMpileup, Mosdepth, BcftoolsCall, BcftoolsNorm, BcftoolsConsensus, BcftoolsStats, QuastQC, NextcladeClassify, PangolinLineage |
| `nfcore_viralrecon_nanopore` | `nf-core/viralrecon` | `nfcore_viralrecon` | 13 | 14 | 13 | Porechop, Minimap2Align, SamtoolsSort, BcftoolsMpileup, SamtoolsIndex, SamtoolsStats, Mosdepth, BcftoolsCall, BcftoolsNorm, BcftoolsConsensus, BcftoolsStats, NextcladeClassify, PangolinLineage |
---

## 3. Base Default `nf-core` Workflows (48)

### Transcriptomics (12)

| Workflow | Base Pipeline | Ref. Release | Conda Env | Analysis Nodes | Total Nodes | Links | Actual Nodes in Graph |
|---|---|---|---|---:|---:|---:|---|
| `nfcore_cageseq` | `nf-core/cageseq` | `1.0.2` | `nfcore_cageseq` | 9 | 10 | 8 | ParacluCluster, Cutadapt, SortMeRNA, STARGenomeGenerate, STARAlignReads, SamtoolsSort, SamtoolsIndex, SamtoolsStats, BedtoolsGenomeCoverage |
| `nfcore_clipseq` | `nf-core/clipseq` | `1.0.0` | `nfcore_clipseq` | 10 | 11 | 11 | Cutadapt, UmiToolsExtract, STARGenomeGenerate, STARAlignReads, SamtoolsSort, UmiToolsDedup, SamtoolsIndex, SamtoolsStats, BedtoolsGenomeCoverage, PureClipPeak |
| `nfcore_denovotranscript` | `nf-core/denovotranscript` | `1.2.1` | `nfcore_denovotranscript` | 7 | 8 | 10 | Fastp, RnaSpadesAssemble, SalmonIndex, BuscoAssess, SeqKitStats, QuastQC, SalmonQuantReads |
| `nfcore_differentialabundance` | `nf-core/differentialabundance` | `2.0.0` | `nfcore_differentialabundance` | 3 | 5 | 3 | DESeq2SampleQC, DESeq2, GSEAPathway |
| `nfcore_dualrnaseq` | `nf-core/dualrnaseq` | `1.0.0` | `nfcore_dualrnaseq` | 6 | 7 | 7 | Fastp, SalmonIndex, SalmonQuantReads, Tximport, DESeq2, DESeq2SampleQC |
| `nfcore_nascent` | `nf-core/nascent` | `2.3.0` | `nfcore_nascent` | 12 | 13 | 12 | Fastp, HISAT2Build, HISAT2Align, SamtoolsSort, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, Preseq, BedtoolsGenomeCoverage, HomerMakeTagDirectory, DeepToolsBamCoverage, HomerFindPeaks |
| `nfcore_riboseq` | `nf-core/riboseq` | `2.0.0` | `nfcore_riboseq` | 11 | 12 | 11 | Cutadapt, SortMeRNA, SeqKitStats, STARGenomeGenerate, STARAlignReads, SamtoolsSort, RiboTishPredict, SamtoolsIndex, SamtoolsStats, FeatureCounts, BedtoolsGenomeCoverage |
| `nfcore_rnafusion` | `nf-core/rnafusion` | `4.2.0` | `nfcore_rnafusion` | 10 | 11 | 11 | Fastp, STARGenomeGenerate, STARAlignReads, PicardMarkDuplicates, ArribaFusion, SamtoolsIndex, SamtoolsStats, PicardCollectMultipleMetrics, StringTie, FusionReport |
| `nfcore_rnaseq` | `nf-core/rnaseq` | `3.28.0` | `nfcore_rnaseq` | 21 | 22 | 24 | SalmonIndex, TrimGalore, STARGenomeGenerate, SalmonQuantReads, STARAlignReads, Tximport, SamtoolsSort, DESeq2, DESeq2SampleQC, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, BedtoolsGenomeCoverage, StringTie, FeatureCounts, RSeQCInferExperiment, InferStrandedness, DupRadar, QualimapRNASeq, Preseq, BedGraphToBigWig |
| `nfcore_rnasplice` | `nf-core/rnasplice` | `2.0.1` | `nfcore_rnasplice` | 13 | 14 | 16 | SalmonIndex, Fastp, STARGenomeGenerate, SalmonQuantReads, STARAlignReads, Tximport, SamtoolsSort, Suppa2Events, BedtoolsGenomeCoverage, SamtoolsIndex, SamtoolsStats, FeatureCounts, BedGraphToBigWig |
| `nfcore_slamseq` | `nf-core/slamseq` | `1.0.0` | `nfcore_slamseq` | 2 | 3 | 2 | TrimGalore, SlamdunkAll |
| `nfcore_smrnaseq` | `nf-core/smrnaseq` | `2.4.1` | `nfcore_smrnaseq` | 8 | 9 | 8 | BowtieBuild, Fastp, BowtieAlign, MiRTraceQC, SamtoolsSort, MirtopQuant, SamtoolsIndex, SamtoolsStats |

### Epigenomics & 3D Genome (8)

| Workflow | Base Pipeline | Ref. Release | Conda Env | Analysis Nodes | Total Nodes | Links | Actual Nodes in Graph |
|---|---|---|---|---:|---:|---:|---|
| `nfcore_atacseq` | `nf-core/atacseq` | `2.1.2` | `nfcore_atacseq` | 17 | 19 | 20 | TrimGalore, Bowtie2Build, Bowtie2Align, SamtoolsSort, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, Preseq, SamtoolsView, MACS3Callpeak, DeepToolsBamCoverage, BamtoolsStats, PicardCollectMultipleMetrics, HomerAnnotatePeaks, DeepToolsComputeMatrix, DeepToolsPlotProfile, DeepToolsPlotHeatmap |
| `nfcore_chipseq` | `nf-core/chipseq` | `2.1.0` | `nfcore_chipseq` | 17 | 19 | 20 | TrimGalore, BwaMem2Index, BwaMem2Align, SamtoolsSort, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, Preseq, SamtoolsView, MACS3Callpeak, DeepToolsBamCoverage, BamtoolsStats, PicardCollectMultipleMetrics, HomerAnnotatePeaks, DeepToolsComputeMatrix, DeepToolsPlotProfile, DeepToolsPlotHeatmap |
| `nfcore_crisprseq` | `nf-core/crisprseq` | `2.3.0` | `nfcore_crisprseq` | 2 | 3 | 3 | Fastp, CRISPresso2 |
| `nfcore_cutandrun` | `nf-core/cutandrun` | `3.2.2` | `nfcore_cutandrun` | 14 | 15 | 16 | TrimGalore, Bowtie2Build, Bowtie2Align, SamtoolsSort, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, Preseq, BedtoolsGenomeCoverage, DeepToolsBamCoverage, SEACRCallpeak, DeepToolsComputeMatrix, DeepToolsPlotProfile, DeepToolsPlotHeatmap |
| `nfcore_hic` | `nf-core/hic` | `3.0.0` | `nfcore_hic` | 10 | 12 | 12 | Fastp, Bowtie2Build, Bowtie2Align, PairtoolsParseSort, SamtoolsSort, CoolerCload, SamtoolsStats, CoolerBalance, CooltoolsInsulation, ChromosightDetect |
| `nfcore_hicar` | `nf-core/hicar` | `1.0.0` | `nfcore_hicar` | 12 | 14 | 14 | Fastp, BwaMem2Index, BwaMem2Align, SamtoolsSort, PairtoolsParseSort, MACS3Callpeak, SamtoolsIndex, SamtoolsStats, DeepToolsBamCoverage, CoolerCload, HomerAnnotatePeaks, CoolerBalance |
| `nfcore_methylseq` | `nf-core/methylseq` | `4.2.0` | `nfcore_methylseq` | 11 | 12 | 12 | TrimGalore, BismarkGenomePreparation, BismarkAlign, BismarkDeduplicate, SamtoolsSort, BismarkMethylationExtractor, Preseq, SamtoolsIndex, SamtoolsStats, QualimapBamQC |
| `nfcore_mnaseseq` | `nf-core/mnaseseq` | `1.0.0` | `nfcore_mnaseseq` | 11 | 12 | 12 | TrimGalore, BwaIndex, BwaMem, SamtoolsSort, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, Preseq, DanposDpos, PicardCollectMultipleMetrics, DeepToolsBamCoverage |

### Variant Calling & Ancient DNA (4)

| Workflow | Base Pipeline | Ref. Release | Conda Env | Analysis Nodes | Total Nodes | Links | Actual Nodes in Graph |
|---|---|---|---|---:|---:|---:|---|
| `nfcore_bactmap` | `nf-core/bactmap` | `1.0.0` | `nfcore_bactmap` | 13 | 15 | 14 | IqTreePhylogeny, Fastp, BwaMem2Index, BwaMem2Align, SamtoolsSort, BcftoolsMpileup, SamtoolsIndex, SamtoolsStats, Mosdepth, BcftoolsCall, BcftoolsNorm, BcftoolsConsensus, BcftoolsStats |
| `nfcore_eager` | `nf-core/eager` | `2.5.3` | `nfcore_eager` | 13 | 14 | 13 | AdapterRemoval, BwaIndex, BwaMem, SamtoolsSort, PicardMarkDuplicates, SamtoolsIndex, SamtoolsStats, Preseq, MapDamage2, QualimapBamQC, BcftoolsMpileup, BcftoolsCall, BcftoolsStats |
| `nfcore_rnavar` | `nf-core/rnavar` | `1.3.0` | `nfcore_rnavar` | 11 | 12 | 12 | Fastp, STARGenomeGenerate, STARAlignReads, GatkMarkDuplicates, SamtoolsIndex, GatkSplitNCigarReads, GatkHaplotypeCaller, SamtoolsStats, Mosdepth, GatkVariantFiltration, BcftoolsStats |
| `nfcore_sarek` | `nf-core/sarek` | `3.12.0` | `nfcore_sarek` | 14 | 15 | 15 | Fastp, BwaMem2Index, BwaMem2Align, SamtoolsSort, GatkMarkDuplicates, SamtoolsIndex, GatkHaplotypeCaller, BcftoolsMpileup, SamtoolsStats, Mosdepth, GatkVariantFiltration, BcftoolsCall, BcftoolsStats, BcftoolsNorm |

### Metagenomics & Viral (9)

| Workflow | Base Pipeline | Ref. Release | Conda Env | Analysis Nodes | Total Nodes | Links | Actual Nodes in Graph |
|---|---|---|---|---:|---:|---:|---|
| `nfcore_ampliseq` | `nf-core/ampliseq` | `3.1.0` | `nfcore_ampliseq` | 21 | 25 | 53 | FastQC, Cutadapt, MultiQC, Dada2Quality, Dada2FiltNTrim, Dada2Err, Dada2Denoising, Dada2RmChimera, Dada2Stats, Dada2Merge, BarrnaprRNA, FilterSSU, FilterLenASV, MafftAlign, Dada2Taxonomy, FastTreePhylogeny, Dada2AddSpecies, AmpliseqDiversity, PhyloseqAnalyze, TreeSummarizedExperimentBuild, AmpliseqSummaryReport |
| `nfcore_detaxizer` | `nf-core/detaxizer` | `1.4.0` | `nfcore_detaxizer` | 4 | 5 | 6 | Fastp, BBSplit, SeqKitStats, Kraken2Classify |
| `nfcore_funcprofiler` | `nf-core/funcprofiler` | `1.0.0` | `nfcore_funcprofiler` | 3 | 4 | 5 | Fastp, MetaPhlAnProfile, HumannPathway |
| `nfcore_funcscan` | `nf-core/funcscan` | `4.0.0` | `nfcore_funcscan` | 3 | 5 | 2 | SeqKitStats, ProkkaAnnotate, AmrFinderPlus |
| `nfcore_kmermaid` | `nf-core/kmermaid` | `0.1.0-alpha` | `nfcore_kmermaid` | 3 | 4 | 3 | Fastp, SourmashSketch, SourmashCompare |
| `nfcore_mag` | `nf-core/mag` | `5.5.0` | `nfcore_mag` | 12 | 15 | 18 | Fastp, MegahitAssemble, Bowtie2Build, QuastQC, BuscoAssess, ProdigalPredict, ProkkaAnnotate, Bowtie2Align, SamtoolsSort, MetaBat2Binning, SamtoolsIndex, SamtoolsStats |
| `nfcore_metatdenovo` | `nf-core/metatdenovo` | `2.0.0` | `nfcore_metatdenovo` | 10 | 11 | 14 | Fastp, MegahitAssemble, BwaMem2Index, ProdigalPredict, QuastQC, BwaMem2Align, SamtoolsSort, FeatureCounts, SamtoolsIndex, SamtoolsStats |
| `nfcore_taxprofiler` | `nf-core/taxprofiler` | `2.0.1` | `nfcore_taxprofiler` | 4 | 5 | 5 | Fastp, Kraken2Classify, SeqKitStats, BrackenAbundance |
| `nfcore_viralrecon` | `nf-core/viralrecon` | `3.0.0` | `nfcore_viralrecon` | 16 | 18 | 18 | Fastp, Bowtie2Build, Bowtie2Align, SamtoolsSort, IvarTrim, SamtoolsIndex, IvarConsensus, SamtoolsStats, Mosdepth, PicardCollectMultipleMetrics, IvarVariants, NextcladeClassify, PangolinLineage, QuastQC |

### Genome Assembly, Comparative, Single-Cell, Long-Read, QC & Preprocessing, Structural Biology (15)

| Workflow | Base Pipeline | Ref. Release | Conda Env | Analysis Nodes | Total Nodes | Links | Actual Nodes in Graph |
|---|---|---|---|---:|---:|---:|---|
| `nfcore_bacass` | `nf-core/bacass` | `2.7.0` | `nfcore_bacass` | 5 | 7 | 7 | Fastp, UnicyclerAssemble, QuastQC, ProkkaAnnotate, BuscoAssess |
| `nfcore_bamtofastq` | `nf-core/bamtofastq` | `2.2.1` | `nfcore_bamtofastq` | 4 | 5 | 3 | SamtoolsStats, SamtoolsSort, SamtoolsFastq, FastQC |
| `nfcore_fastqrepair` | `nf-core/fastqrepair` | `1.1.1` | `nfcore_fastqrepair` | 3 | 4 | 3 | BBRepair, SeqKitStats, FastQC |
| `nfcore_genomeassembler` | `nf-core/genomeassembler` | `2.0.1` | `nfcore_genomeassembler` | 7 | 8 | 10 | Porechop, FlyeAssemble, SeqKitStats, Minimap2Align, RaconPolish, QuastQC, BuscoAssess |
| `nfcore_genomeqc` | `nf-core/genomeqc` | `1.0.1` | `nfcore_genomeqc` | 4 | 6 | 2 | ProdigalPredict, SeqKitStats, QuastQC, BuscoAssess |
| `nfcore_isoseq` | `nf-core/isoseq` | `3.0.1` | `nfcore_isoseq` | 5 | 6 | 5 | Minimap2Align, SamtoolsSort, IsoQuantLongRead, SamtoolsIndex, SamtoolsStats |
| `nfcore_multiplesequencealign` | `nf-core/multiplesequencealign` | `1.1.1` | `nfcore_multiplesequencealign` | 3 | 4 | 2 | BiopythonSeqIOStats, MafftAlign, IqTreePhylogeny |
| `nfcore_nanoseq` | `nf-core/nanoseq` | `3.1.0` | `nfcore_nanoseq` | 8 | 9 | 8 | Porechop, ChopperFilter, Minimap2Align, SamtoolsSort, Sniffles2SV, SamtoolsIndex, SamtoolsStats, Mosdepth |
| `nfcore_pairgenomealign` | `nf-core/pairgenomealign` | `3.0.5` | `nfcore_pairgenomealign` | 3 | 4 | 2 | SeqKitStats, LastDb, LastAl |
| `nfcore_pangenome` | `nf-core/pangenome` | `1.1.3` | `nfcore_pangenome` | 5 | 6 | 4 | SeqKitStats, WfmashAlign, SeqwishInduce, SmoothxgPolish, OdgiStats |
| `nfcore_proteinfold` | `nf-core/proteinfold` | `2.0.0` | `nfcore_proteinfold` | 2 | 3 | 1 | BiopythonSeqIOStats, ColabFoldPredict |
| `nfcore_readsimulator` | `nf-core/readsimulator` | `1.0.1` | `nfcore_readsimulator` | 2 | 3 | 2 | InSilicoSeqSimulate, FastQC |
| `nfcore_scnanoseq` | `nf-core/scnanoseq` | `1.3.0` | `nfcore_scnanoseq` | 10 | 11 | 9 | ScanpyQC, UmiToolsExtract, ScanpyNormalize, Minimap2Align, ScanpyCluster, SamtoolsSort, IsoQuantLongRead, SamtoolsIndex, SamtoolsStats, PicardMarkDuplicates |
| `nfcore_scrnaseq` | `nf-core/scrnaseq` | `4.2.0` | `nfcore_scrnaseq` | 6 | 7 | 5 | SimpleafIndex, AnnDataInspect, SimpleafQuant, ScanpyQC, ScanpyNormalize, ScanpyCluster |
| `nfcore_seqinspector` | `nf-core/seqinspector` | `1.1.2` | `nfcore_seqinspector` | 10 | 10 | 10 | BwaMem2Index, Fastp, BwaMem2Align, SeqKitStats, SamtoolsSort, SamtoolsIndex, SamtoolsStats, PicardCollectMultipleMetrics, Mosdepth, Preseq |
