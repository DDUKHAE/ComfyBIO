# ComfyBIO

**ComfyBIO** modularizes established multi-omics bioinformatics workflows into composable visual node graphs atop [ComfyUI](https://github.com/Comfy-Org/ComfyUI) (tested on v0.37.0). It provides **201 registered analysis nodes** across **13 modules** (12 analysis modules + 1 standby `Visualization` module; **140** wired in streamlined default workflows plus **61** alternative/standby nodes), **62 ready-to-run visual workflows constructed by referencing nf-core pipeline templates** (48 base default-path pipelines plus 14 protocol/read-type branches across **11 analysis domains**), **automatic per-workflow Conda environment management**, and an integrated **All Results** modal for workflow-scoped MultiQC reporting, file inspection, and automated all-11-domain visualizations.

## Requirements

- **Linux x86_64** (primary target required by many Bioconda packages such as `star`, `bwa-mem2`, `strelka`, `gatk4`, `preseq`, `ucsc-bedgraphtobigwig`, `colabfold`)
- **Python 3.10–3.12** with [ComfyUI](https://github.com/Comfy-Org/ComfyUI) (tested with v0.37.0)
- **Conda or Mamba** (Miniforge recommended; creating multiple pipeline Conda environments requires tens of GB of disk space, and heavy workflows such as HiFi assembly or ColabFold require higher RAM/GPU)

## Installation

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/DDUKHAE/ComfyBIO.git ComfyBIO
```

Download the lightweight test datasets referenced by the bundled workflows:

```bash
cd ComfyBIO
python3 data/download_all_workflow_data.py
```

Restart ComfyUI and load any template graph from `workflows/nfcore_*.json`. Nodes appear under the `ComfyBIO/...` canvas categories. Input widgets using `custom_nodes/ComfyBIO/data/...` resolve automatically relative to this checkout even if ComfyUI is launched from another working directory.

## Conda Environment Management & Runtime Controls

Software dependencies are isolated in `engine/envs/*.yaml` (**53 Conda specifications**: **48 per-pipeline `nfcore_*.yaml` specs + 5 shared domain/tool specs**). The YAML files use unpinned Bioconda channel specifications for solver portability across releases; exact resolved executable paths and command arguments are logged per node to `commands.jsonl`, and users needing bit-exact archival lockfiles can export any active prefix via `conda env export --from-history`:

1. When executing a workflow in ComfyUI, ComfyBIO reads `extra.comfybio.conda_env` and pins tool resolution per prompt execution (`scoped_workflow_env`) without cross-workflow races.
2. Executables are resolved in strict order: `COMFYBIO_TOOL_PATH` override → active workflow / matching existing Conda environments across `<conda_base>/envs`, `CONDA_ENVS_PATH`, `.condarc` `envs_dirs`, and `COMFYBIO_EXTRA_ENVS_DIRS` → automatic first-run creation from `engine/envs/<env>.yaml` (disabled when `COMFYBIO_CREATE_ENVS=0`) → system `PATH` fallback.
3. Every node execution records exact subprocess commands and resolved executable paths to per-node `commands.jsonl`, scans directory inputs with automatic paired-end R1/R2 pairing, supports per-sample concurrency (`max_parallel`), and avoids redundant reruns via content-hashed disk caching (`IS_CHANGED` + `.comfybio_cache.json`).

## Catalogs, Supplementary Data & Verification

- **Workflow Catalog (62 templates)**: [`workflows/README.md`](workflows/README.md), [`supplementary_table_s1_workflow_catalog_en.md`](supplementary_table_s1_workflow_catalog_en.md)
- **Node Catalog (201 nodes)**: [`supplementary_table_s2_node_catalog_en.md`](supplementary_table_s2_node_catalog_en.md)
- **WMS Comparison & Full Workbook**: [`supplementary_table_s3_wms_comparison_en.md`](supplementary_table_s3_wms_comparison_en.md), [`Supplementary_Tables.xlsx`](Supplementary_Tables.xlsx)
- **End-to-End Verification (`62/62 PASS`)**: [`results/paper_validation/e2e_validation_report.md`](results/paper_validation/e2e_validation_report.md)
- **Unit & Contract Tests**:

```bash
COMFYBIO_CREATE_ENVS=0 pytest tests/test_cache_and_tool_env.py tests/test_comparator_fault_injection.py tests/test_domain_preview_plots.py tests/test_env_autocreate.py tests/test_env_specs_integrity.py tests/test_execution_contract.py tests/test_final_case_study_workflows.py tests/test_graph_checks.py tests/test_input_format.py tests/test_no_absolute_paths.py tests/test_node_mappings.py tests/test_rnaseq_nodes_comfyui_contract.py tests/test_standalone_batch_samples.py tests/test_web_directory.py -q
```

## License

GNU General Public License v3.0.
