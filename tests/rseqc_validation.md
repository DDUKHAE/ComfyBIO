# RSeQC infer_experiment validation

Implemented `RSeQCInferExperiment` in `nodes/rseqc.py` and registered `rseqc` in `nodes/registry.py`. Added the pinned BAM to `tests/official_data.json` and replaced the obsolete geneBody-only test with `tests/test_standalone_rseqc.py` for the requested command.

- Binary: `bulk_rna_seq/bin/infer_experiment.py`, RSeQC package 5.0.5 (script reports 5.05). [Bioconda package](https://anaconda.org/channels/bioconda/packages/rseqc/files) lists 5.0.5. Existing YAML pin and runtime mapping already match; no environment, YAML, or mapping edits were needed.
- Command: single command without subcommands, single threaded. Widgets use native defaults: sample size 200000 and MAPQ 30. Other options pass through `shlex.split(extra_command)`; managed input paths and help/version cannot bypass execution. This command infers strandedness and does not require a user-supplied strandedness setting.
- Ports: `input_bam`, `refgene_bed` -> `report`, all STRING paths. Files, recursively sorted folders, and comma lists work. A shared BED or one BED per sample is supported. Duplicate sample ids and empty/missing paths fail explicitly. Per-sample reports and stderr logs are separate; failed executions cannot return stale reports.

## Data

The [upstream tree](https://github.com/liguowang/RSeQC/tree/59a24c5a0c4b0c86b7ac3f5babf92e4eb69c2f24) has no test dataset. Validation uses nf-core/test-datasets, rnaseq commit `cad884e7fbe5617dcd55bdd07d9ddf65b54febe4`:

- [WT_REP1.sorted.bam](https://github.com/nf-core/test-datasets/blob/cad884e7fbe5617dcd55bdd07d9ddf65b54febe4/testdata/GSE110004/WT_REP1.sorted.bam), manifest key `rseqc_WT_REP1.bam`, SHA256 `9d17fefdd5e1b4e3af57636941cfe198037d6b26db7756efa285522e8810e25f`.
- [genes.gtf](https://github.com/nf-core/test-datasets/blob/cad884e7fbe5617dcd55bdd07d9ddf65b54febe4/reference/genes.gtf), existing manifest key `star_genes.gtf`, SHA256 `8d9e66311d90f14517cdb8683066d4b376547ea7c2153b05b510fb9ba7988835`.

Both are fetched with `fetch_official_data`. The test converts GTF exon groups to transcript BED12, converting 1-based closed coordinates to 0-based half-open coordinates. Identical generated BED files are used for CLI and node runs; input data are never modified.

## Results and limitations

Live validation on ComfyUI port 8190: **18 passed**. Tests cover one-node `/prompt` execution with native defaults and with sample size 5000/MAPQ 10 plus `--sample-size 3000 --mapq 20` to verify CLI override forwarding. Each output is compared with three independently constructed native CLI invocations. All three fractions have maximum repeat difference **0**, library layout agrees, and the complete stdout text matches. **Excluded stdout lines: none.** Stderr is retained as diagnostic evidence and is not the report output; it contains reference paths and progress. The default report has fractions 0.1277, 0.0075 and 0.8648, with 163179 usable paired-end reads sampled.

Connection: `SamtoolsSort -> RSeQCInferExperiment -> PreviewAny`, using two input copies named `z.bam,a.bam`. `/prompt` node_errors is empty and history succeeds. Both sorted BAMs and both reports exist. The preview receives the exact returned report path list in `z,a` order, and each recorded RSeQC argv matches the native CLI argv. PreviewAny is a ComfyUI core path viewer and produces UI text, not a report file. There is no repository node that consumes infer_experiment reports, so the requested three-repository-node analysis chain cannot be certified. No existing `workflows/*.api.json` uses RSeQCInferExperiment; there is no applicable unchanged workflow to run.

Unmodified `pytest tests/test_comfyui_integration.py -q`: **3 passed, 1 failed**, solely because the unrelated `Preseq` class is absent. Assertions were not weakened and placeholder nodes were not added. Thus RSeQC validation passes, while the overall requested success criteria remain incomplete due to the missing Preseq registration and missing downstream report consumer.

Evidence: `_runs/rseqc/live_final/` (prompts, submissions, histories, native stdout/stderr, commands and comparison JSON), `_runs/rseqc/live_final.log`, `_runs/rseqc/integration.log`, `_runs/rseqc/help.txt`, `_runs/rseqc/version.txt`, and `_runs/rseqc/server.log`. The temporary server is stopped after verification.

Reproduction: run `pytest tests/test_standalone_rseqc.py -q` with `CONDA_PREFIX` pointing to the installed Conda base and `COMFYBIO_TEST_API_URL=http://127.0.0.1:8190`; use `--basetemp` inside the workspace. Optional `COMFYBIO_TEST_DATA_CACHE` selects a workspace cache. Without the API URL, the three live tests are skipped.
