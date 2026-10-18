# DESeq2 validation

## Implementation and environment

- `nodes/deseq2.py` implements the existing `DESeq2` workflow interface, including four STRING output paths in the original order: `deseq2_results_csv`, `normalized_counts_csv`, `deg_summary_json`, `coverage_scale_factors`.
- `nodes/registry.py` registers the module. No Conda environment, environment YAML, or input data was changed. The existing mapping `Rscript -> bulk_rna_seq` already applies.
- Installed and tested: bioconda `bioconductor-deseq2` **1.50.2**, Rscript **4.5.3**, environment `bulk_rna_seq`. Bioconda's recipe lists 1.50.2: https://bioconda.github.io/recipes/bioconductor-deseq2/README.html . This is distinct from the newer Bioconductor release version.
- `Rscript --help`, package versions, native function formals and R help were inspected. DESeq2 is an R package with no separate `deseq2` executable or CLI subcommands. Function help is saved in `_runs/deseq2/tool_help.txt`.
- Native defaults: alpha 0.1, lfcThreshold 0, fitType parametric, sfType ratio, serial execution. Both contrast levels must be explicitly selected. Covariates precede the condition in the design. Estimated fragment counts are rounded, as in DESeqDataSetFromTximport; the adjacent tximport RDS supplies length correction for unscaled tximport counts.
- `extra_command` accepts native R named argument lists, e.g. `deseq=list(test="LRT", reduced=~1), results=list(independentFiltering=FALSE)`. Widget-managed, unknown and duplicate arguments fail. Expressions have the same trusted-local-R execution semantics as the repository's Tximport node.
- All-zero genes are retained. No pseudocounts, substituted dispersions, or error-driven retries are used. DESeq2's own internal behavior is retained.

## Official data and numerical comparison

The DESeq2 project's official pasilla count matrix and sample annotation, used in its vignette, are fixed at commit `76c5f8523716804dbe0a9500b4b7e216c6af225c`:

- https://github.com/thelovelab/DESeq2/tree/76c5f8523716804dbe0a9500b4b7e216c6af225c/inst/extdata
- Both file URLs and SHA256 hashes are registered in `tests/official_data.json`; tests fetch them with `fetch_official_data`.
- The complete matrix is used. The metadata's `fb` sample suffix is removed according to the official vignette so sample ids match the original matrix. No counts are generated or modified for concordance.
- The independent native R script builds the dataset, calls DESeq/results directly, and exports results, normalized counts and reciprocal size factors. It does not import the node's R script. Native execution is repeated three times with identical arguments and one worker.
- Per-cell tolerance is the maximum pairwise difference across the three native runs. All observed tolerances are **0**; node differences are **0** for all three outputs. Gene ids, column ids/order and missing-value positions must match exactly. No relative tolerance is added.
- **Excluded data lines: none.** Generated commands, R source, version, execution diagnostics and JSON summaries are separate artifacts, not rows removed from result tables.
- Commands and numerical evidence: `_runs/deseq2/validation/concordance.json`, `native_*/`, `node/commands.jsonl`.

## ComfyUI and scope limits

The server is launched on CPU at `127.0.0.1:8190` with the authorized Python and an output directory inside this work tree. API tests assert empty `node_errors`, successful history, and actual output files. The single-node API output is compared against every native repetition with tolerance zero.

The connection test uses **Tximport -> DESeq2 -> PreviewAny**, with both `countsFromAbundance=lengthScaledTPM` and `no` (length offsets retained). Official counts are represented as Salmon-format estimates with one transcript per gene and constant effective lengths solely for the adapter test; these are derived fixtures, not original Salmon quantification output. Seven sample columns are supplied in reversed order, and that exact order is checked in the Tximport count matrix/summary, DESeq2 normalized matrix/summary and scale-factor file. PreviewAny is a ComfyUI core terminal and previews the resulting summary path. There is no implemented repository analysis node consuming these outputs: BedtoolsGenomeCoverage, the downstream analysis node in the paper workflow, is absent. Thus a three-node chain consisting entirely of repository analysis nodes cannot be claimed.

Unmodified `pytest tests/test_comfyui_integration.py -q`: **2 passed, 2 failed**. Missing unrelated classes: BedGraphToBigWig, BedtoolsGenomeCoverage, Preseq, RSeQCInferExperiment, StringTie. Assertions were not weakened and placeholder classes were not registered.

- Unmodified `paper_gse110004_methods.api.json` was submitted to `/prompt`: HTTP 400, `missing_node_type: BedtoolsGenomeCoverage`, node 9. `_runs/deseq2/paper_workflow_response.json`. An empty node_errors object on this rejected request is not counted as success.
- `e3_airway_parallel.api.json` was not executed: its data directory is a symlink to another ComfyBIOWMS copy outside `/home/ydj/cbw_regen`, and the user explicitly forbids opening those files. No symlink target data was read. `_runs/deseq2/airway_workflow_boundary.json`.

Full user success criteria therefore remain unmet due to the missing downstream analysis nodes and inaccessible case-study data, independently of the DESeq2 numerical concordance.

## Final results

- `tests/test_standalone_deseq2.py`: **7 passed** (177.03 s), including independent native concordance, API single-node execution, both Tximport connection modes, CSV/gzip TSV matrix lists, metadata-directory input and native extra arguments. `_runs/deseq2/standalone.log`.
- Existing covariate-design / failure-hint tests: **2 passed, 21 deselected**. `_runs/deseq2/batch.log`.
- API single-node results, normalized counts and scale factors match all three native repetitions exactly. Both connection requests have empty node_errors, successful history, all expected files, seven finite positive scale factors, preserved sample order/ids, and the expected summary path in PreviewAny's text output. Submission/history JSON files are under `_runs/deseq2/validation/`.
- The validation server on 8190 was stopped after validation.

## Reproduction

From the repository, set `COMFYBIO_TOOL_PATH` to the installed bulk_rna_seq bin and `PYTHONPATH=engine/src:.`. With ComfyUI running on 8190, run:

```bash
DESEQ2_VALIDATION_DIR="$PWD/_runs/deseq2/validation" COMFYBIO_TEST_API=http://127.0.0.1:8190 python -m pytest tests/test_standalone_deseq2.py -q --basetemp=_runs/deseq2/pytest_tmp
```

Without COMFYBIO_TEST_API, API execution is explicitly skipped. The numerical tests require Rscript with DESeq2. The API test expects the native-concordance test in the same suite to run first. Logs are saved under `_runs/deseq2/`.
