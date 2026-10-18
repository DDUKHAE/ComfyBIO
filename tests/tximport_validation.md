# tximport validation

## Implementation and environment

- Added `nodes/tximport.py`; registered `Tximport` in `nodes/registry.py`.
- Preserved workflow keys `quant_files`, `tx2gene_tsv`, `sample_names`, `counts_from_abundance` and output order `gene_counts_tsv`, `gene_tpm_tsv`, `summary_json`.
- All data ports carry paths. Optional `sample_names` is a file with one inferred sample id per line; renaming samples is rejected to preserve upstream ids. `tx2gene_tsv` has two columns without a header. Missing mapping requires selecting transcript output explicitly.
- Calls the actual Bioconductor R package, not a Python reimplementation. Default `countsFromAbundance="no"`, `txOut=FALSE`, `ignoreTxVersion=FALSE`, `ignoreAfterBar=FALSE`. RSEM gene estimates use `txIn=FALSE`. Format auto-detection is provided for repository quantifier outputs.
- Retains length matrix and the complete tximport RDS (including inferential information if present), referenced from the JSON summary. Counts with `countsFromAbundance="no"` need the length information when used in downstream models requiring offsets.
- `extra_command` accepts native R named arguments, e.g. `dropInfReps=TRUE, readLength=100`; it rejects managed arguments, sparse output (incompatible matrix contract), unknown arguments, and duplicate arguments. No shell is used.
- Installed executable: `bulk_rna_seq/bin/Rscript`, R 4.5.3; tximport **1.38.2**. Bioconda package `bioconductor-tximport`, latest **1.38.2** at verification, queried via https://api.anaconda.org/package/bioconda/bioconductor-tximport .
- Existing `Rscript -> bulk_rna_seq` mapping and YAML pin already match. No installations or environment/YAML edits.
- `Rscript --help`, `args(tximport::tximport)` and package help captured in `_runs/tximport/`. The package has no standalone tximport CLI or subcommands.

## Data and comparison

- Official package tests use tximportData: https://github.com/thelovelab/tximport/blob/2c532670e2f58139a7ebc3a57fd2ccf22d5b8cdf/tests/testthat/test_salmon.R .
- Dataset: https://github.com/mikelove/tximportData/tree/59766ff72a3c545424a085049458f15a0df4fd2c/inst/extdata . Two samples ERR188088, ERR188021, deliberately in reverse name order. Salmon quantifications, GENCODE v27 transcript-to-gene map, and RSEM gene estimates registered with pinned URLs/SHA256 in `tests/official_data.json`, fetched by `fetch_official_data`.
- The official CSV mapping is converted to a two-column headerless TSV without changing records. Salmon test archive already in the manifest is used for real quantifier connection validation.
- Five modes: Salmon gene-level no/scaledTPM/lengthScaledTPM; Salmon transcript-level with `dropInfReps=TRUE`; RSEM gene-level raw counts.
- For each mode, three independent Rscript executions call `tximport()` directly with the same data and scientific options. Single-node `/prompt` runs compare every numeric cell in count, abundance, and length matrices, as well as all row/column identities and ordering. The recorded command is checked against scientific parameters. No thread option exists in tximport.
- Per-cell tolerance is the maximum minus minimum across three direct runs. Compare the API value against the first run within that tolerance. Matrix metadata exclusions: **none**. Execution logs, command records, JSON path metadata and binary RDS are not numeric matrix comparison inputs; existence of RDS and summary sample order are checked separately.
- Evidence includes `/prompt` responses with empty `node_errors`, successful history, all expected files, native argv, node argv, and per-mode `comparison.json` summaries under `_runs/tximport/final_tests/`.

## Integration limits

- A real `SalmonIndex -> SalmonQuantReads -> Tximport -> PreviewAny` API graph verifies two samples in order `z,a`, fixed-name `quant.sf` parent ids, matrix headers, output existence at every file-producing node, and previewed output path. `PreviewAny` is a ComfyUI core display, not a repository analysis consumer.
- There is **no implemented repository node consuming these count matrices**. The requested repository predecessor/Tximport/successor analysis chain cannot be completed: DESeq2 is absent. No replacement or mock consumer was added.
- Both existing `.api.json` workflows were submitted **unchanged**. Both rejected with HTTP 400 `missing_node_type: DESeq2`, at node 4 (airway) / node 7 (paper). This is not counted as successful execution.
- Unmodified `tests/test_comfyui_integration.py`: **2 passed, 2 failed**. Missing classes: BedGraphToBigWig, BedtoolsGenomeCoverage, DESeq2, Preseq, RSeQCInferExperiment, StringTie. Assertions were not weakened.
- Logs: `_runs/tximport/integration.log`, `_runs/tximport/connections.log`; original workflow responses under `_runs/tximport/connections/`.

The overall requested success criteria remain incomplete due to these missing repository nodes, even when Tximport's numerical comparison passes.

## Final numerical result

`CONDA_PREFIX=<bulk_rna_seq environment> COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 python -m pytest tests/test_standalone_tximport.py -q -k 'not repository_workflows' --basetemp=_runs/tximport/final_tests`: **14 passed, 2 deselected** (the two unchanged workflow rejection tests were executed separately and failed as documented above).

All five numerical modes passed with **maximum per-cell tolerance 0 and maximum API/reference difference 0**. No matrix lines were excluded. Summary evidence: `_runs/tximport/numerical_results.json`. Validation ComfyUI server on port 8190 was stopped after testing.
