# End-to-End ComfyBIO Workflow Execution Report

**Execution Host:** Linux x86_64 workstation (`<REPO>`)
**Runner:** [`results/paper_validation/run_all_workflows_e2e.py`](run_all_workflows_e2e.py) executing `.api.json` / `.json` graphs through live ComfyUI HTTP API (`127.0.0.1:8188`)
**Extra Conda Environment Search Path:** `--extra-envs-dirs <CONDA_ENVS_DIR>`

---

## Overall Verification Status (`64 / 64 PASS`)

Across the entire ComfyBIO catalog (**62 `nf-core` workflows + 2 paper case-study workflows = 64 workflows / 128 JSON files**):

- **Phase-2 Reorganized, 1:1 Expanded & Branched Workflows**: **40 / 40 PASS** (`_runs/e2e_phase2_reorg`)
- **Phase-1 Reorganized, Data-Branched & Remediated Workflows (Unchanged in Phase 2)**: **18 / 18 PASS** (`_runs/e2e_phase1_reorg`)
- **Unmodified Baseline & Paper Case-Study Workflows**: **6 / 6 PASS** (`nfcore_ampliseq`, `nfcore_fastqrepair`, `nfcore_genomeqc`, `nfcore_readsimulator`, `paper_gse110004_methods`, `e3_airway_parallel` in `_runs/e2e_all_workflows`)
- **Total Verified**: **64 / 64 PASS** (**62 / 62 `nf-core` workflows PASS**, **0 failed**, **0 missing**)

---

## 1. Phase-2 Reorganized, 1:1 Expanded & Data-Branched E2E Verification (`40 / 40 PASS`)

| Workflow | Batch / Category | Nodes | Status | Wall (s) | Peak RSS (MB) | Output Location |
|---|---|---:|---|---:|---:|---|
| `nfcore_hic` | Batch 1 (Epigenomics) | 14 | **PASS** | 196.61 | 2011.7 | `_runs/e2e_phase2_reorg/nfcore_hic` |
| `nfcore_hicar` | Batch 1 (Epigenomics) | 16 | **PASS** | 304.92 | 2776.6 | `_runs/e2e_phase2_reorg/nfcore_hicar` |
| `nfcore_cutandrun` | Batch 1 (Epigenomics) | 18 | **PASS** | 1051.69 | 2341.7 | `_runs/e2e_phase2_reorg/nfcore_cutandrun` |
| `nfcore_mnaseseq` | Batch 1 (Epigenomics) | 15 | **PASS** | 40.10 | 1788.8 | `_runs/e2e_phase2_reorg/nfcore_mnaseseq` |
| `nfcore_methylseq` | Batch 1 (Epigenomics) | 15 | **PASS** | 20.27 | 1047.6 | `_runs/e2e_phase2_reorg/nfcore_methylseq` |
| `nfcore_methylseq_rrbs` | Batch 1 (Rule-3 RRBS Branch) | 13 | **PASS** | 20.09 | 1031.6 | `_runs/e2e_phase2_reorg/nfcore_methylseq_rrbs` |
| `nfcore_slamseq` | Batch 2 (Transcriptomics) | 5 | **PASS** | 120.47 | 2957.8 | `_runs/e2e_phase2_reorg/nfcore_slamseq` |
| `nfcore_smrnaseq` | Batch 2 (Transcriptomics) | 11 | **PASS** | 44.14 | 2558.3 | `_runs/e2e_phase2_reorg/nfcore_smrnaseq` |
| `nfcore_cageseq` | Batch 2 (Transcriptomics) | 12 | **PASS** | 24.17 | 1069.0 | `_runs/e2e_phase2_reorg/nfcore_cageseq` |
| `nfcore_clipseq` | Batch 2 (Transcriptomics) | 13 | **PASS** | 180.56 | 2860.8 | `_runs/e2e_phase2_reorg/nfcore_clipseq` |
| `nfcore_riboseq` | Batch 2 (Transcriptomics) | 14 | **PASS** | 148.46 | 2841.5 | `_runs/e2e_phase2_reorg/nfcore_riboseq` |
| `nfcore_rnafusion` | Batch 2 (Transcriptomics) | 14 | **PASS** | 278.96 | 2633.7 | `_runs/e2e_phase2_reorg/nfcore_rnafusion` |
| `nfcore_nascent` | Batch 2 (Transcriptomics) | 15 | **PASS** | 74.22 | 1069.6 | `_runs/e2e_phase2_reorg/nfcore_nascent` |
| `nfcore_rnasplice` | Batch 2 (Transcriptomics) | 17 | **PASS** | 36.12 | 1069.0 | `_runs/e2e_phase2_reorg/nfcore_rnasplice` |
| `nfcore_denovotranscript` | Batch 2 (Transcriptomics) | 10 | **PASS** | 395.79 | 4996.9 | `_runs/e2e_phase2_reorg/nfcore_denovotranscript` |
| `nfcore_dualrnaseq` | Batch 2 (Transcriptomics) | 10 | **PASS** | 98.30 | 3117.4 | `_runs/e2e_phase2_reorg/nfcore_dualrnaseq` |
| `nfcore_funcprofiler` | Batch 3 (Metagenomics) | 6 | **PASS** | 114.38 | 4010.8 | `_runs/e2e_phase2_reorg/nfcore_funcprofiler` |
| `nfcore_funcscan` | Batch 3 (Metagenomics) | 6 | **PASS** | 24.09 | 1205.2 | `_runs/e2e_phase2_reorg/nfcore_funcscan` |
| `nfcore_kmermaid` | Batch 3 (Metagenomics) | 6 | **PASS** | 22.06 | 1040.3 | `_runs/e2e_phase2_reorg/nfcore_kmermaid` |
| `nfcore_detaxizer` | Batch 3 (Metagenomics) | 7 | **PASS** | 32.10 | 10534.3 | `_runs/e2e_phase2_reorg/nfcore_detaxizer` |
| `nfcore_taxprofiler` | Batch 3 (Metagenomics) | 7 | **PASS** | 44.13 | 2032.6 | `_runs/e2e_phase2_reorg/nfcore_taxprofiler` |
| `nfcore_taxprofiler_longread` | Batch 3 (Rule-3 Long-Read Branch) | 7 | **PASS** | 212.87 | 2268.5 | `_runs/e2e_phase2_reorg/nfcore_taxprofiler_longread` |
| `nfcore_metatdenovo` | Batch 3 (Metagenomics) | 13 | **PASS** | 34.10 | 1058.2 | `_runs/e2e_phase2_reorg/nfcore_metatdenovo` |
| `nfcore_rnavar` | Batch 3 (Variant Calling) | 14 | **PASS** | 144.51 | 8633.7 | `_runs/e2e_phase2_reorg/nfcore_rnavar` |
| `nfcore_bactmap` | Batch 3 (Variant Calling) | 17 | **PASS** | 226.68 | 1107.2 | `_runs/e2e_phase2_reorg/nfcore_bactmap` |
| `nfcore_eager` | Batch 3 (Variant Calling) | 16 | **PASS** | 323.08 | 1378.4 | `_runs/e2e_phase2_reorg/nfcore_eager` |
| `nfcore_eager_se` | Batch 3 (Rule-3 SE Branch) | 16 | **PASS** | 317.09 | 1372.8 | `_runs/e2e_phase2_reorg/nfcore_eager_se` |
| `nfcore_pairgenomealign` | Batch 4 (Comparative Genomics) | 4 | **PASS** | 10.03 | 872.9 | `_runs/e2e_phase2_reorg/nfcore_pairgenomealign` |
| `nfcore_bamtofastq` | Batch 4 (Read Preprocessing) | 6 | **PASS** | 16.05 | 1061.3 | `_runs/e2e_phase2_reorg/nfcore_bamtofastq` |
| `nfcore_pangenome` | Batch 4 (Comparative Genomics) | 6 | **PASS** | 34.31 | 1059.5 | `_runs/e2e_phase2_reorg/nfcore_pangenome` |
| `nfcore_genomeassembler_hifi` | Batch 4 (Rule-3 HiFi Branch) | 7 | **PASS** | 708.92 | 17278.4 | `_runs/e2e_phase2_reorg/nfcore_genomeassembler_hifi` |
| `nfcore_bacass` | Batch 4 (Genome Assembly) | 9 | **PASS** | 1642.38 | 11356.3 | `_runs/e2e_phase2_reorg/nfcore_bacass` |
| `nfcore_nanoseq_rna` | Batch 4 (Rule-3 cDNA/RNA Branch) | 9 | **PASS** | 26.08 | 1045.7 | `_runs/e2e_phase2_reorg/nfcore_nanoseq_rna` |
| `nfcore_genomeassembler` | Batch 4 (Genome Assembly) | 10 | **PASS** | 871.42 | 2138.0 | `_runs/e2e_phase2_reorg/nfcore_genomeassembler` |
| `nfcore_bacass_longread` | Batch 4 (Rule-3 Long-Read Branch) | 11 | **PASS** | 939.84 | 2437.8 | `_runs/e2e_phase2_reorg/nfcore_bacass_longread` |
| `nfcore_nanoseq` | Batch 4 (Long-Read DNA SV) | 11 | **PASS** | 24.07 | 1089.0 | `_runs/e2e_phase2_reorg/nfcore_nanoseq` |
| `nfcore_seqinspector` | Batch 4 (Quality Control) | 13 | **PASS** | 56.16 | 1998.0 | `_runs/e2e_phase2_reorg/nfcore_seqinspector` |
| `nfcore_isoseq` | Batch 4 (Long-Read & Genomics) | 8 | **PASS** | 985.80 | 4146.2 | `_runs/e2e_phase2_reorg/nfcore_isoseq` |
| `nfcore_multiplesequencealign` | Batch 4 (Comparative Genomics) | 4 | **PASS** | 202.78 | 894.0 | `_runs/e2e_phase2_reorg/nfcore_multiplesequencealign` |
| `nfcore_scnanoseq` | Batch 4 (Single-Cell) | 13 | **PASS** | 766.84 | 4728.3 | `_runs/e2e_phase2_reorg/nfcore_scnanoseq` |

---

## 2. Phase-1 Reorganized & Branched Workflows Retained (`18 / 18 PASS`, `_runs/e2e_phase1_reorg`)

| Workflow | Category | Nodes | Status | Wall (s) | Peak RSS (MB) |
|---|---|---:|---|---:|---:|
| `nfcore_rnaseq` | Phase-1 1:1 Expanded Default | 25 | **PASS** | 309.08 | 2721.3 |
| `nfcore_atacseq` | Phase-1 1:1 Expanded Default | 21 | **PASS** | 24.06 | 1628.0 |
| `nfcore_chipseq` | Phase-1 1:1 Expanded Default | 21 | **PASS** | 48.14 | 1933.9 |
| `nfcore_viralrecon` | Phase-1 1:1 Expanded Default | 20 | **PASS** | 78.27 | 1549.1 |
| `nfcore_viralrecon_metagenomic` | Rule-3 Data Branch (Metagenomic) | 17 | **PASS** | 78.27 | 1909.3 |
| `nfcore_viralrecon_nanopore` | Rule-3 Data Branch (Nanopore) | 16 | **PASS** | 128.29 | 1455.4 |
| `nfcore_sarek` | Phase-1 1:1 Expanded Default | 17 | **PASS** | 38.11 | 6433.7 |
| `nfcore_sarek_somatic` | Rule-3 Data Branch (Somatic) | 15 | **PASS** | 46.10 | 8793.4 |
| `nfcore_mag` | Phase-1 1:1 Expanded Default | 17 | **PASS** | 440.05 | 2881.7 |
| `nfcore_mag_longread` | Rule-3 Data Branch (Long-Read) | 11 | **PASS** | 232.88 | 1842.4 |
| `nfcore_ampliseq_its` | Rule-3 Data Branch (ITS PE) | 24 | **PASS** | 136.36 | 2535.6 |
| `nfcore_ampliseq_se` | Rule-3 Data Branch (SE/PacBio/IonTorrent) | 25 | **PASS** | 140.38 | 1784.4 |
| `nfcore_ampliseq_nanopore` | Rule-3 Data Branch (Nanopore) | 27 | **PASS** | 156.70 | 2308.8 |
| `nfcore_scrnaseq` | Phase-1 1:1 Expanded Default | 10 | **PASS** | 58.11 | 1880.2 |
| `nfcore_crisprseq` | Phase-1 Default (Targeted) | 5 | **PASS** | 48.23 | 1515.0 |
| `nfcore_crisprseq_screening` | Rule-3 Data Branch (MAGeCK Screen) | 5 | **PASS** | 22.04 | 1906.9 |
| `nfcore_differentialabundance` | Rule-1 Cleaned | 5 | **PASS** | 24.13 | 1687.8 |
| `nfcore_proteinfold` | Rule-1 Cleaned & Env Remediated | 3 | **PASS** | 2997.61 | 4630.6 |

---

## 3. Baseline & Paper Case-Study Workflows (`6 / 6 PASS`, `_runs/e2e_all_workflows`)

| Workflow | Nodes | Status | Wall (s) | Peak RSS (MB) |
|---|---:|---|---:|---:|
| `paper_gse110004_methods` | 17 | **PASS** | 296.89 | 1700.5 |
| `e3_airway_parallel` | 6 | **PASS** | 1399.35 | 3672.5 |
| `nfcore_ampliseq` | 25 | **PASS** | 152.45 | 2536.4 |
| `nfcore_fastqrepair` | 5 | **PASS** | 16.06 | 988.8 |
| `nfcore_genomeqc` | 7 | **PASS** | 184.58 | 2025.8 |
| `nfcore_readsimulator` | 4 | **PASS** | 46.14 | 2548.9 |

---

## 4. Runtime & Environment Fixes Verified During E2E

1. **Picard 3.5.0 Read Group & Plot Fixes (`nodes/bam_processing/picard.py`)**:
   - Added `PicardMarkDuplicates._ensure_read_group` (auto-runs `picard AddOrReplaceReadGroups` when `@RG\t` is absent) and passed `--DO_NOT_CREATE_PLOTS true` in `PicardCollectMultipleMetrics`.
2. **Multi-Instance `Samtools*` & Legacy `samtools 0.1.19` Guard (`nodes/bam_processing/samtools.py`, `engine/envs/nfcore_mnaseseq.yaml`)**:
   - Passed `target_names` to `_out(...)` in `SamtoolsIndex`, `SamtoolsFastq`, `SamtoolsStats`, and `SamtoolsConsensus` to isolate multi-instance node outputs; added `_resolve_samtools()` validating `--version` (`rc == 0`) with fallback to `bulk_rna_seq` / `samtools` / `PATH` when legacy `samtools 0.1.19` shadows modern flags, and pinned `samtools>=1.10` in `nfcore_mnaseseq.yaml`.
3. **`Preseq` CLI Flag, Pre-Dedup Wiring & `c_curve` Fallback (`nodes/qc/preseq.py`, `engine/scripts/nfcore_templates.py`)**:
   - Wired `Preseq` in `nfcore_atacseq`, `nfcore_chipseq`, and `nfcore_methylseq` to pre-dedup coordinate-sorted BAMs, configured `rrbs_library="directional"` on `nfcore_methylseq_rrbs`, detected `preseq 3.2.0` `-bootstraps` vs `-boots` via `lc_extrap -help`, and matched `'max count before zero'` / `'sample not sufficiently deep'` for `preseq c_curve` fallback on shallow libraries.
4. **`DupRadar`, `StringTie`, `DESeq2SampleQC`, `Qualimap`, `GATK4` & `deepTools`/BWA Hardening**:
   - Fixed `bioconductor-dupradar` in [`engine/envs/nfcore_rnaseq.yaml`](../../engine/envs/nfcore_rnaseq.yaml), set `r-base` resolution + base-R fallback in [`DupRadar`](../../nodes/qc/dupradar.py), configured `strandedness="rf"` on `StringTie`, added zero-variance row guard in [`DESeq2SampleQC`](../../nodes/differential_expression/rnaseq_pca.py), normalized non-BED6 strand fields (e.g., SEACR `.stringent.bed`) in `DeepToolsComputeMatrix` (`nodes/bam_processing/deeptools.py`), added `.truncated.gz`/`.collapsed.gz` FASTQ suffixes in `nodes/alignment/bwa.py`, and hardened `QualimapRNASeq`, `GatkMutect2`, and `GatkVariantFiltration`.
5. **`AMRFinderPlus` DB Resolution (`nodes/metagenomics/amr_tools.py`)**:
   - Added `database_dir` optional input, env/`share/amrfinderplus/data/latest`/cache DB resolution, and automatic `amrfinder_update` cache population when absent; installed official DB (`2024-07-22.1`) on remote.
6. **`MetaPhlAn 4.2.5` & `HUMAnN3` Flag/DB Wiring (`nodes/metagenomics/metaphlan.py`, `nodes/metagenomics/humann.py`, `engine/envs/nfcore_funcprofiler.yaml`)**:
   - Pinned `python>=3.11,<3.13` so `humann` (`v3.9`) and `metaphlan` (`4.2.5`) run under Python 3.12; added automatic detection of MetaPhlAn 4.2 flags (`--db_dir`, `--mapout`, `-x`, `--offline`) and `--index` detection; added `--taxonomic-profile` + `--bypass-prescreen` fallback in `HumannPathway`; installed official `nf-core/test-datasets` MetaPhlAn4 & HUMAnN3 demo DBs.
7. **`Arriba` + `FusionReport` (`nodes/quantification/rnafusion_tools.py`, `engine/envs/nfcore_rnafusion.yaml`)**:
   - Pinned `python>=3.13,<3.14` and `fusion-report=4.0.1`; updated `ArribaFusion` (`-i *`), STAR chimeric flags (`--chimOutType WithinBAM`), and matched official `nf-core/test-datasets` `chr4` reference (`Homo_sapiens.GRCh38.102.chr4`); added `sqlite3` empty-table initialization for `fusiongdb2.db` alongside `mitelman.db` and `--no-cosmic` handling to bypass upstream `fusion-report 4.0.1` swapped checks.
8. **`ColabFold` (`engine/envs/nfcore_proteinfold.yaml`)**:
   - Pinned `python>=3.10,<3.11`, `colabfold=1.5.5`, `dm-haiku=0.0.10`, `jax=0.4.23`, `jaxlib=0.4.23`, `numpy<2`, `pandas<2`, `chex`, `immutabledict`, and `fair-esm` (`num_models=1`, `num_recycle=1` in template).
9. **Long-Read `MAG` (`engine/envs/nfcore_mag.yaml`, `engine/scripts/nfcore_templates.py`)**:
   - Added `porechop`, `flye`, `minimap2`, `racon` to `nfcore_mag.yaml` and wired `nfcore_mag_longread` to real Nanopore reads (`data/nf_core_genomeassembler/ont.fastq.gz`).
10. **Sample ID Regex Refinement (`nodes/common.py`)**:
    - Restricted `_S\d+` stripping inside `_UNAMBIGUOUS_MATE_RE` and `_NUMERIC_MATE_RE` to `(?:(?:_S\d+)?_L\d{3})?` so sample names like `dual_s1`..`dual_s4` in `nfcore_dualrnaseq` are preserved while Illumina `SampleA_S1_L001_R1_001` tags still strip cleanly.
11. **`QUAST` Python 3.13 `distutils` Guard (`nodes/assembly/quast.py`, `engine/envs/nfcore_denovotranscript.yaml`)**:
    - Pinned `python>=3.11,<3.12` in `nfcore_denovotranscript.yaml` and added `_resolve_quast()` checking `quast.py --version` (`rc == 0`) with fallback to `nfcore_genomeqc` / `nfcore_bacass` / `nfcore_mag` / `genome_assembly`.
12. **`Biopython` & `Scanpy`/`leidenalg` Runtime Resolution (`nodes/structural_biology/biopython.py`, `nodes/single_cell/scanpy.py`, `engine/envs/nfcore_multiplesequencealign.yaml`, `engine/envs/nfcore_scnanoseq.yaml`)**:
    - Added `- biopython` to `nfcore_multiplesequencealign.yaml` and `_resolve_biopython()` verifying `import Bio`; added `- leidenalg` and `- python-igraph` to `nfcore_scnanoseq.yaml`, `_resolve_scanpy(need_leiden=...)` verifying `scanpy`/`leidenalg`/`igraph`, and set `min_genes=5, min_cells=1` on `nfcore_scnanoseq` `ScanpyQC`.

---

## 5. Local Unit Test & Manuscript Audit Status

- `pytest tests/test_standalone_batch_samples.py tests/test_standalone_preseq.py tests/test_standalone_samtools.py tests/test_node_mappings.py tests/test_final_case_study_workflows.py tests/test_rnaseq_nodes_comfyui_contract.py tests/test_no_absolute_paths.py -q`: **120 passed, 20 skipped** (live API tests skipped when `COMFYBIO_TEST_API_URL` is unset).
- `python3 results/paper_validation/audit_manuscript_numbers.py`: **0 mismatches of 92**.
