# DESeq2 validation

## Paper-tool compatibility validation (2026-10-18)

DESeq2 inspects `formals(DESeq)` in the selected R runtime. DESeq2 1.12.4
has no `sfType` argument: for `sf_type=ratio`, the node omits that argument
and uses the native ratio default. Other size-factor methods produce an
explicit version-support error. DESeq2 1.50.2 retains its previous call.
No counts, dispersions, beta-prior defaults or result thresholds are substituted.
Public inputs, outputs and widgets are unchanged.

A new independent native comparison calls `DESeq` without `sfType` and compares
results, normalized counts and reciprocal size factors with zero tolerance.
It passes with both DESeq2 1.12.4/R 3.3.1 and DESeq2 1.50.2/R 4.5.3.
The earlier input-link boundary below is superseded by the user's explicit
read authorization for `data/nf_core_rnaseq` in this revision.
Validation artifacts are under `_runs/paper_versions/`:

- `paper_history.json`: unchanged 17-node API graph succeeded in 276.47 s,
  with no cached nodes; four input samples, 124 genes and eight bigWig files.
- `modern_history.json`: the same unchanged graph succeeded in 283.77 s,
  with no cached nodes and all 17 nodes required by the six previews.
- `verification.json`: both submitted graphs equal the source JSON; each run
  produced 36 recorded tool commands, four samples, 124 genes and eight bigWigs.
- `paper_versions.json`, `modern_versions.json`: executable paths and versions.
  Paper tools: Cutadapt 1.9.1, STAR 2.5.2a, RSEM 1.3.0, R 3.3.1/DESeq2 1.12.4.
  Default tools: Cutadapt 5.2, STAR 2.7.11b, RSEM 1.3.1,
  R 4.5.3/DESeq2 1.50.2, tximport 1.38.2.
- `paper_quant_import_comparison.json`: all three matrices imported from the
  actual paper RSEM outputs match installed modern tximport byte-for-byte.
- `old_tests.log`: **9 passed**, 52 deselected (paper tools; synthetic DESeq2,
  independent native ratio comparison, fallback import and option tests,
  and Cutadapt capability tests). `old_gene_order.log` adds **1 passed**
  for the mismatched-gene-order regression under paper R.
- `modern_tests.log`: **42 passed, 20 skipped** across the three changed node
  suites; skips are API cases without a configured API URL.
- `api_tests_final.log`: **19 passed**, 43 deselected with the live server.
  This covers Cutadapt CLI/API concordance and chains, the full paper graph,
  five tximport numerical modes, Salmon-to-Tximport and five DESeq2 API cases.
  The unrelated airway workflow case was excluded because its data link points
  outside the authorized tree; those inputs were not read.
- `contracts.log`: **61 passed** for RNA-seq node contracts, tool environment
  selection, absolute-path checks and case-study workflow parameters.

Both servers use ComfyUI 0.37.0 on CPU at port 8190, with the repository root
as their working directory. Workflow JSON parameters, input data, installed
tools, Conda environments and environment YAML files were not changed.
Both validation servers were stopped after testing.

The older notes below describe earlier revisions. Their missing-node and
input-boundary blockers are superseded by the successful full runs above.

## Implementation and environment

- `nodes/deseq2.py` implements the existing `DESeq2` workflow interface, including four STRING output paths in the original order: `deseq2_results_csv`, `normalized_counts_csv`, `deg_summary_json`, `coverage_scale_factors`.
- `nodes/registry.py` registers the module. No Conda environment, environment YAML, or input data was changed. The existing mapping `Rscript -> bulk_rna_seq` already applies.
- Installed and tested: bioconda `bioconductor-deseq2` **1.50.2**, Rscript **4.5.3**, environment `bulk_rna_seq`. Bioconda's recipe lists 1.50.2: https://bioconda.github.io/recipes/bioconductor-deseq2/README.html . This is distinct from the newer Bioconductor release version.
- `Rscript --help`, package versions, native function formals and R help were inspected. DESeq2 is an R package with no separate `deseq2` executable or CLI subcommands. Function help is saved in `_runs/deseq2/tool_help.txt`.
- Native defaults: alpha 0.1, lfcThreshold 0, fitType parametric, sfType ratio, serial execution. Both contrast levels must be explicitly selected. Covariates precede the condition in the design. Estimated fragment counts are rounded, as in DESeqDataSetFromTximport. The appended optional `use_tximport` widget defaults to `True`, preserving adjacent-RDS length correction for unscaled tximport counts. Set it to `False` to use `DESeqDataSetFromMatrix(round(counts), ...)` without reading the RDS, including for Tximport outputs. Existing inputs, widgets, positional arguments and four output names/order are preserved. The summary records the selected option.
- `extra_command` accepts native R named argument lists, e.g. `deseq=list(test="LRT", reduced=~1), results=list(independentFiltering=FALSE)`. Widget-managed, unknown and duplicate arguments fail. Expressions have the same trusted-local-R execution semantics as the repository's Tximport node.
- With `use_tximport=True` and `countsFromAbundance=no`, nonpositive or nonfinite lengths fail before dataset construction with the affected gene count, up to five gene/sample examples, and instructions to disable `use_tximport` or correct upstream lengths. Lengths are never invented and genes are never silently dropped. Scaled tximport counts retain native DESeq2 behavior.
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

The connection test uses **Tximport -> DESeq2 -> PreviewAny**, with both `countsFromAbundance=lengthScaledTPM` and `no`, each with `use_tximport=True` and `False`. Official counts are represented as Salmon-format estimates with one transcript per gene and constant effective lengths solely for the adapter test; these are derived fixtures, not original Salmon quantification output. Seven sample columns are supplied in reversed order, and that exact order is checked in the Tximport count matrix/summary, DESeq2 normalized matrix/summary and scale-factor file. PreviewAny is a ComfyUI core terminal and previews the resulting summary path. The current server registers all node classes required by the paper workflow, including BedtoolsGenomeCoverage and BedGraphToBigWig.

### Paper workflow rerun boundary (2026-10-18)

Both `workflows/paper_gse110004_methods.api.json` and the matching UI workflow now set node 7 to `use_tximport=False`; node 6 remains `counts_from_abundance=no`. This selects rounded RSEM expected counts without average-transcript-length offsets.

The original full workflow **was not submitted** in this revision: `data/nf_core_rnaseq` is a symlink to `/home/ydj/main/ComfyUI/custom_nodes/ComfyBioWMS/data/nf_core_rnaseq`, outside the user-authorized `/home/ydj/cbw_regen` tree. The target files were not opened. An in-workspace location for those inputs was requested. `_runs/deseq2_revision/paper_workflow_boundary.json` records this boundary. Full original-data completion remains unverified.

A separate API regression uses paper nodes **6 -> 7 -> 12**, with generated RSEM-format fixtures (120 genes, six samples) and matching fixture metadata. One gene has zero effective length and zero expected count in every sample. The test checks that Tximport preserves the zero lengths, node 7 finishes in counts-only mode, all 120 genes remain, and the zero-count gene has baseMean zero and an NA adjusted p-value. This is a fixture regression, not a full rerun of the paper workflow or a reproduction of its biological results.

## Earlier validation results

- `tests/test_standalone_deseq2.py`: **7 passed** (177.03 s), including independent native concordance, API single-node execution, both Tximport connection modes, CSV/gzip TSV matrix lists, metadata-directory input and native extra arguments. `_runs/deseq2/standalone.log`.
- Existing covariate-design / failure-hint tests: **2 passed, 21 deselected**. `_runs/deseq2/batch.log`.
- API single-node results, normalized counts and scale factors match all three native repetitions exactly. Both connection requests have empty node_errors, successful history, all expected files, seven finite positive scale factors, preserved sample order/ids, and the expected summary path in PreviewAny's text output. Submission/history JSON files are under `_runs/deseq2/validation/`.
- The validation server on 8190 was stopped after validation.

## Reproduction

From the repository, set `COMFYBIO_TOOL_PATH` to the installed bulk_rna_seq bin and `PYTHONPATH=engine/src:.`. With ComfyUI running on 8190, run:

```bash
COMFYBIO_TOOL_PATH=/home/ydj/miniforge3/envs/bulk_rna_seq/bin \
DESEQ2_VALIDATION_DIR="$PWD/_runs/deseq2_revision/validation" \
COMFYBIO_TEST_API=http://127.0.0.1:8190 \
python -m pytest tests/test_standalone_deseq2.py -q --basetemp=_runs/deseq2_revision/reproduction_tmp
```

Without COMFYBIO_TEST_API, API execution is explicitly skipped. The numerical tests require Rscript with DESeq2. The API test expects the native-concordance test in the same suite to run first. Current logs are saved under `_runs/deseq2_revision/`.

## Counts-only revision validation (2026-10-18)

The installed executables were reused without installation or changes to Conda environments, `engine/envs/*.yaml`, or `data/`. Versions: R 4.5.3, DESeq2 1.50.2, tximport 1.38.2 (`_runs/deseq2_revision/versions.txt`).

New regression coverage:

- Fractional RSEM expected counts imported with Tximport `no`: results, normalized counts and coverage scales exactly match an independent `DESeqDataSetFromMatrix(round(counts), ...)` run (zero tolerance).
- Omitted `use_tximport` retains the original length-aware path; varying valid lengths produce different normalized counts from the counts-only path.
- Counts-only mode succeeds even with an unreadable adjacent RDS.
- Zero, negative, NA and infinite lengths produce gene/sample diagnostics in the length-aware path; counts-only mode succeeds on each without dropping genes.
- API connection tests cover both abundance modes and both values of `use_tximport`, plus the RSEM zero-length regression described above.
- API/UI paper workflows and their generator explicitly select counts-only mode; the optional widget is appended after all existing widgets. Regeneration also appends the default `True` to the airway workflow without changing its analysis mode.

Current logs and execution artifacts are under `_runs/deseq2_revision/`. Official pasilla files were copied from the existing in-workspace cache and checksum-verified by the test fixture; no new download was needed.

Completed checks:

- Focused regression suite: **7 passed, 6 deselected** (144.15 s); `_runs/deseq2_revision/regression.log`.
- Existing covariate-design and failure-hint tests: **2 passed, 21 deselected**; `_runs/deseq2_revision/batch.log`.
- Workflow generation consistency, published parameters and absolute-path checks: **3 passed**; `_runs/deseq2_revision/workflows.log`.
- Remaining DESeq2 tests (including five API cases) and RNA-seq node interface contracts: **65 passed, 7 deselected** (247.02 s); `_runs/deseq2_revision/full.log`.
- Total across the four completed test commands: **77 passed**. The focused and remaining DESeq2 runs together cover all **16** cases in `tests/test_standalone_deseq2.py`; no API cases were skipped.
- The paper-node RSEM fixture API history reports success; evidence: `_runs/deseq2_revision/full_pytest/test_comfyui_rsem_zero_length_0/paper_rsem_fixture_history.json`. Its generated Tximport lengths are zero for the first gene, and all 120 result rows are retained.
- The validation ComfyUI server on port 8190 was stopped after the API tests. The original full paper workflow remains unverified for the input-boundary reason above.
