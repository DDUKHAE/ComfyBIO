# End-to-End ComfyBIO Workflow Execution Report

**Execution Host:** Linux x86_64 workstation (`<REPO>`)  
**Execution Mode:** Cold run (`COMFYBIO_DISABLE_DISK_CACHE=1`, `0` cached nodes) with prompt-level Conda binding (`--use-prompt-env` -> `extra.comfybio.conda_env`) across 4 parallel ComfyUI HTTP API shards (`ports 8191–8194`)  
**Runner:** [`results/paper_validation/run_all_workflows_e2e.py`](run_all_workflows_e2e.py) executing finalized streamlined `workflows/nfcore_*.json` templates against bundled test datasets (`data/download_all_workflow_data.py`)  
**Extra Conda Environment Search Path:** `--extra-envs-dirs <CONDA_ENVS_DIR>`

---

## Overall Verification Status (`62 / 62 PASS`)

- **Total Verified:** **62 / 62 PASS** (`0` failed, `0` skipped, **`cached_nodes = 0`** across all 62 runs, `summary_count == node_count` for all 62 runs, `use_prompt_env == true` for all 62 runs)
- **Wall-Clock Time Range:** **12.0 s** (`nfcore_methylseq_rrbs`) to **2617.4 s** (`nfcore_proteinfold`), **median 73.4 s**
- **Peak RSS Range (MiB, `psutil` tree):** **874.2 MiB** (`nfcore_methylseq`) to **17,197.6 MiB** (16.79 GiB; `nfcore_genomeassembler_hifi`), **median 1,892.8 MiB** (1.85 GiB)
- **Clean-Directory Onboarding Rehearsal:** Isolated checkout without `data/nf_core_*` or `_runs/` ran `python3 data/download_all_workflow_data.py --filter nf_core_rnaseq` (`26 / 26 OK`, `0` failed) followed by cold 5-node `nfcore_rnaseq` HTTP API execution (`PASS` in `30.11 s`, peak RSS `1.55 GiB` / `1,589.6 MiB`, `5 / 5` summaries, `0` cached nodes).
- **Offline Unit & Contract Suite:** `COMFYBIO_CREATE_ENVS=0 pytest` across 14 test suites passed **178 / 178 checks** (`0` failed).
- **All-Domain Visualization Audit:** Evaluation across all 62 cold-run workflow output trees verified automated domain-specific previews for **62 / 62 workflows across 11 / 11 domains** (`0` errors, `0` plot-free workflows).

---

## 1. Per-Workflow Cold-Run Verification Table (`62 / 62 PASS`)

| Workflow | Domain | Nodes | Summaries | Cached | Conda Env | Status | Wall (s) | Peak RSS (MiB) |
|---|---|---:|---:|---:|---|---|---:|---:|
| `nfcore_ampliseq` | Metagenomics | 20 | 20 | 0 | `nfcore_ampliseq` | **PASS** | 164.47 | 1934.9 |
| `nfcore_ampliseq_its` | Metagenomics | 19 | 19 | 0 | `nfcore_ampliseq` | **PASS** | 184.45 | 2539.5 |
| `nfcore_ampliseq_nanopore` | Metagenomics | 22 | 22 | 0 | `nfcore_ampliseq` | **PASS** | 220.69 | 2380.0 |
| `nfcore_ampliseq_se` | Metagenomics | 20 | 20 | 0 | `nfcore_ampliseq` | **PASS** | 180.44 | 2377.7 |
| `nfcore_atacseq` | Epigenomics | 11 | 11 | 0 | `nfcore_atacseq` | **PASS** | 18.05 | 1084.8 |
| `nfcore_bacass` | Genome Assembly | 5 | 5 | 0 | `nfcore_bacass` | **PASS** | 2556.13 | 12482.1 |
| `nfcore_bacass_longread` | Genome Assembly | 7 | 7 | 0 | `nfcore_bacass` | **PASS** | 1653.20 | 2648.4 |
| `nfcore_bactmap` | Variant Calling | 13 | 13 | 0 | `nfcore_bactmap` | **PASS** | 228.74 | 997.9 |
| `nfcore_bamtofastq` | Read Preprocessing | 4 | 4 | 0 | `nfcore_bamtofastq` | **PASS** | 14.04 | 971.1 |
| `nfcore_cageseq` | Transcriptomics | 9 | 9 | 0 | `nfcore_cageseq` | **PASS** | 18.04 | 970.1 |
| `nfcore_chipseq` | Epigenomics | 11 | 11 | 0 | `nfcore_chipseq` | **PASS** | 42.11 | 1947.3 |
| `nfcore_clipseq` | Transcriptomics | 10 | 10 | 0 | `nfcore_clipseq` | **PASS** | 198.43 | 2868.7 |
| `nfcore_crisprseq` | Epigenomics | 2 | 2 | 0 | `nfcore_crisprseq` | **PASS** | 44.11 | 2134.1 |
| `nfcore_crisprseq_screening` | Epigenomics | 2 | 2 | 0 | `nfcore_crisprseq` | **PASS** | 14.04 | 933.5 |
| `nfcore_cutandrun` | Epigenomics | 9 | 9 | 0 | `nfcore_cutandrun` | **PASS** | 1378.00 | 2350.4 |
| `nfcore_denovotranscript` | Transcriptomics | 7 | 7 | 0 | `nfcore_denovotranscript` | **PASS** | 704.05 | 4999.8 |
| `nfcore_detaxizer` | Metagenomics | 4 | 4 | 0 | `nfcore_detaxizer` | **PASS** | 22.06 | 8733.9 |
| `nfcore_differentialabundance` | Transcriptomics | 2 | 2 | 0 | `nfcore_differentialabundance` | **PASS** | 28.22 | 1724.2 |
| `nfcore_dualrnaseq` | Transcriptomics | 5 | 5 | 0 | `nfcore_dualrnaseq` | **PASS** | 28.08 | 1807.1 |
| `nfcore_eager` | Variant Calling | 11 | 11 | 0 | `nfcore_eager` | **PASS** | 413.02 | 1394.6 |
| `nfcore_eager_se` | Variant Calling | 11 | 11 | 0 | `nfcore_eager` | **PASS** | 348.99 | 1350.3 |
| `nfcore_fastqrepair` | Read Preprocessing | 3 | 3 | 0 | `nfcore_fastqrepair` | **PASS** | 12.07 | 875.0 |
| `nfcore_funcprofiler` | Metagenomics | 3 | 3 | 0 | `nfcore_funcprofiler` | **PASS** | 122.38 | 4186.1 |
| `nfcore_funcscan` | Metagenomics | 3 | 3 | 0 | `nfcore_funcscan` | **PASS** | 22.15 | 964.9 |
| `nfcore_genomeassembler` | Genome Assembly | 7 | 7 | 0 | `nfcore_genomeassembler` | **PASS** | 1209.87 | 1859.0 |
| `nfcore_genomeassembler_hifi` | Genome Assembly | 4 | 4 | 0 | `nfcore_genomeassembler` | **PASS** | 1095.86 | 17197.6 |
| `nfcore_genomeqc` | Genome Assembly | 4 | 4 | 0 | `nfcore_genomeqc` | **PASS** | 204.91 | 1890.6 |
| `nfcore_hic` | Epigenomics | 10 | 10 | 0 | `nfcore_hic` | **PASS** | 228.56 | 2014.9 |
| `nfcore_hicar` | Epigenomics | 12 | 12 | 0 | `nfcore_hicar` | **PASS** | 332.76 | 2773.8 |
| `nfcore_isoseq` | Long-Read & Genomics | 5 | 5 | 0 | `nfcore_isoseq` | **PASS** | 1124.16 | 4291.5 |
| `nfcore_kmermaid` | Metagenomics | 3 | 3 | 0 | `nfcore_kmermaid` | **PASS** | 16.05 | 1100.1 |
| `nfcore_mag` | Metagenomics | 10 | 10 | 0 | `nfcore_mag` | **PASS** | 118.57 | 1888.2 |
| `nfcore_mag_longread` | Metagenomics | 6 | 6 | 0 | `nfcore_mag` | **PASS** | 230.98 | 1894.9 |
| `nfcore_metatdenovo` | Metagenomics | 10 | 10 | 0 | `nfcore_metatdenovo` | **PASS** | 30.08 | 980.7 |
| `nfcore_methylseq` | Epigenomics | 8 | 8 | 0 | `nfcore_methylseq` | **PASS** | 14.05 | 874.2 |
| `nfcore_methylseq_rrbs` | Epigenomics | 7 | 7 | 0 | `nfcore_methylseq` | **PASS** | 12.02 | 875.8 |
| `nfcore_mnaseseq` | Epigenomics | 9 | 9 | 0 | `nfcore_mnaseseq` | **PASS** | 28.05 | 1843.3 |
| `nfcore_multiplesequencealign` | Comparative Genomics | 3 | 3 | 0 | `nfcore_multiplesequencealign` | **PASS** | 224.53 | 896.2 |
| `nfcore_nanoseq` | Long-Read & Genomics | 8 | 8 | 0 | `nfcore_nanoseq` | **PASS** | 18.06 | 967.8 |
| `nfcore_nanoseq_rna` | Long-Read & Genomics | 6 | 6 | 0 | `nfcore_nanoseq` | **PASS** | 20.04 | 988.7 |
| `nfcore_nascent` | Transcriptomics | 10 | 10 | 0 | `nfcore_nascent` | **PASS** | 84.61 | 1846.5 |
| `nfcore_pairgenomealign` | Comparative Genomics | 3 | 3 | 0 | `nfcore_pairgenomealign` | **PASS** | 12.03 | 876.0 |
| `nfcore_pangenome` | Comparative Genomics | 5 | 5 | 0 | `nfcore_pangenome` | **PASS** | 46.23 | 1800.0 |
| `nfcore_proteinfold` | Structural Biology | 2 | 2 | 0 | `nfcore_proteinfold` | **PASS** | 2617.43 | 4623.1 |
| `nfcore_readsimulator` | Read Preprocessing | 2 | 2 | 0 | `nfcore_readsimulator` | **PASS** | 24.05 | 1448.3 |
| `nfcore_riboseq` | Transcriptomics | 9 | 9 | 0 | `nfcore_riboseq` | **PASS** | 182.56 | 2877.6 |
| `nfcore_rnafusion` | Transcriptomics | 7 | 7 | 0 | `nfcore_rnafusion` | **PASS** | 297.17 | 2529.8 |
| `nfcore_rnaseq` | Transcriptomics | 5 | 5 | 0 | `nfcore_rnaseq` | **PASS** | 28.07 | 1589.6 |
| `nfcore_rnasplice` | Transcriptomics | 5 | 5 | 0 | `nfcore_rnasplice` | **PASS** | 22.05 | 1136.0 |
| `nfcore_rnavar` | Variant Calling | 11 | 11 | 0 | `nfcore_rnavar` | **PASS** | 166.50 | 9382.2 |
| `nfcore_sarek` | Variant Calling | 10 | 10 | 0 | `nfcore_sarek` | **PASS** | 32.31 | 7402.4 |
| `nfcore_sarek_somatic` | Variant Calling | 11 | 11 | 0 | `nfcore_sarek` | **PASS** | 36.09 | 9748.9 |
| `nfcore_scnanoseq` | Single-Cell | 10 | 10 | 0 | `nfcore_scnanoseq` | **PASS** | 855.26 | 4075.5 |
| `nfcore_scrnaseq` | Single-Cell | 6 | 6 | 0 | `nfcore_scrnaseq` | **PASS** | 62.20 | 1628.8 |
| `nfcore_seqinspector` | Quality Control | 10 | 10 | 0 | `nfcore_seqinspector` | **PASS** | 48.17 | 2000.6 |
| `nfcore_slamseq` | Transcriptomics | 2 | 2 | 0 | `nfcore_slamseq` | **PASS** | 120.66 | 2956.2 |
| `nfcore_smrnaseq` | Transcriptomics | 8 | 8 | 0 | `nfcore_smrnaseq` | **PASS** | 32.08 | 2574.6 |
| `nfcore_taxprofiler` | Metagenomics | 4 | 4 | 0 | `nfcore_taxprofiler` | **PASS** | 30.28 | 2033.9 |
| `nfcore_taxprofiler_longread` | Metagenomics | 4 | 4 | 0 | `nfcore_taxprofiler` | **PASS** | 210.90 | 2268.7 |
| `nfcore_viralrecon` | Metagenomics | 13 | 13 | 0 | `nfcore_viralrecon` | **PASS** | 50.14 | 1099.3 |
| `nfcore_viralrecon_metagenomic` | Metagenomics | 13 | 13 | 0 | `nfcore_viralrecon` | **PASS** | 46.15 | 1898.8 |
| `nfcore_viralrecon_nanopore` | Metagenomics | 11 | 11 | 0 | `nfcore_viralrecon` | **PASS** | 114.30 | 1314.7 |

---

## 2. Verified Runtime & Engineering Fixes

1. **Portable Repo-Relative Paths (`nodes/common.py`, `engine/src/bioflow/runtime/artifacts.py`):** Dynamically resolves `custom_nodes/<repo>/data/...` relative to checkout root regardless of directory name and preserves `IS_CHANGED` determinism.
2. **Execution-Scoped Prompt Conda Binding (`engine/src/bioflow/runtime/command_runner.py`, `nodes/common.py`, `__init__.py`):** Binds `extra.comfybio.conda_env` per `exec_ctx.prompt_id` via `PromptServer` queue lookup and `ContextVar` scoping (propagated through `run_per_sample` thread pools), eliminating async queue race conditions across concurrently queued prompts.
3. **Main-Node Integrated Visualizations & All-11-Domain Previews (`nodes/differential_expression/deseq2.py`, `nodes/single_cell/scanpy.py`, `nodes/metagenomics/ampliseq_tools.py`, `nodes/preview_plots.py`, `nodes/domain_preview_plots.py`, `nodes/visualization/`):** Integrates sample PCA (`sample_pca.tsv` with group labels and variance %) and sample-to-sample distance matrix (`sample_distance.tsv`) directly inside `DESeq2`, adds native QC metric plots inside `ScanpyQC` and `Dada2Err`, moves standby visualization-only nodes (`SamplePCA`, `DeepToolsPlotProfile`, `DeepToolsPlotHeatmap`) to `ComfyBIO/Visualization`, and generates zero-dependency Pure-SVG previews across all 11 domains without duplicate or raw folder titles.
4. **Complete Workflow Test-Data Fetcher (`data/download_all_workflow_data.py`):** Covers `74 / 74` unique `data/*` asset references across all 62 streamlined `workflows/nfcore_*.json` templates.
