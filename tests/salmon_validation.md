# Salmon validation

- Added `nodes/salmon.py`: `SalmonIndex`, `SalmonQuantReads`.
- Updated `nodes/registry.py`, `tests/test_standalone_salmon.py`, `tests/official_data.json`; added this report.
- Installed executable: `/home/ydj/miniforge3/envs/bulk_rna_seq/bin/salmon`, version **2.8.0**. Bioconda package `salmon` latest version was also 2.8.0 at verification (2026-10-18, https://api.anaconda.org/package/bioconda/salmon). Existing runtime mapping already points to `bulk_rna_seq`; no environment, YAML or mapping changes were necessary.
- Inspected top-level, index, quant, quantmerge and debug-map help. Only the two requested classes are registered. Default `kmer_len=31`, `threads=0` (all cores), bias correction off. Library type requires an explicit choice, including explicit `auto`. The existing `validate_mappings` widget directly controls the compatibility CLI flag `--validateMappings` (no effect in Salmon 2.8); sketch mapping uses `extra_command="--sketch"`.
- Existing workflow input keys and output slots are preserved: `salmon_index_dir`; `quant_sf,salmon_out_dir`. Every batch output has one entry per sample, in input order. Salmon-fixed `quant.sf` lives under the sample ID directory. Index input supports one shared index or an ordered index per sample, including discovery below a containing directory. The index completeness check targets the installed Salmon 2 index format.

## Data and reference

Official upstream `sample_data.tgz`, pinned to commit `ed926b8f6120c592ba13e696fe24732004ee0132`:
https://github.com/COMBINE-lab/salmon/blob/ed926b8f6120c592ba13e696fe24732004ee0132/sample_data.tgz

The manifest records the SHA256 and immutable raw URL. Tests download via `fetch_official_data`, then extract with the standard library data filter. Inputs are its transcript FASTA and 10,000 paired FASTQ fragments; no expected quantification table is supplied, so the reference is direct CLI execution.

## Results

Command:

```bash
CONDA_PREFIX=/home/ydj/miniforge3/envs/bulk_rna_seq \
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 \
python -m pytest tests/test_standalone_salmon.py -q --basetemp=_runs/salmon/pytest_final
```

**16 passed**. Each of SalmonIndex and SalmonQuantReads was executed as a single-node `/prompt` graph. Submission `node_errors` was empty, history was successful, and expected output files were checked. Indexes and four quantification configurations (paired, single-end, paired with GC/sequence bias, paired sketch) each have three independent direct CLI references with exactly one thread. Commands were recorded and compared after normalizing only managed output/index paths.

All itemwise native max-minus-min tolerances were **0**, and every API difference was **0**. Comparisons cover every produced file: structured numeric/text items for JSON/tables and exact hashes for binary data (gzip decoded before hashing). Index comparison includes 43 items; quant comparisons include 1193–1203 items each. Evidence is in `_runs/salmon/pytest_final/`, including native commands/logs, API submissions/history, and `*_comparison.json`.

Comparison exclusions:

- `aux_info/meta_info.json`: fields `start_time`, `end_time`, `total_time_seconds`, `peak_rss_kb`.
- `cmd_info.json`: `output` and `index` path fields; all remaining fields are compared.
- All lines in `logs/salmon_quant.log` (timestamps, runtime, memory and path diagnostics). Biological counts and configuration are compared in the structured files.
- No index output fields/lines are excluded. Gzip container metadata is ignored by decoding the payload.

## Connections and remaining acceptance conditions

The API graph connected `SalmonIndex → SalmonQuantReads` and `Fastp → SalmonQuantReads` for two samples (`z,a`, two parallel quantifications), with core `PreviewAny` nodes observing both returned quantification ports. Every tool node produced its files. The quant command inputs exactly reference Fastp's emitted paths, and both API preview values preserve sample count, IDs and order. Direct batch execution additionally checks returned path lists. `PreviewAny` is a core display node, not a repository bioinformatics consumer.

There is no implemented repository node that consumes `quant.sf`: `Tximport` is referenced by workflows/tests but absent. Thus the requested repository predecessor/tool/successor analysis chain remains unfulfilled.

`workflows/e3_airway_parallel.api.json` was submitted unchanged. It was rejected with HTTP 400, `missing_node_type: Tximport` at node 3; the workflow was not executed. Request and response are in `_runs/salmon/existing_workflow/`. An empty `node_errors` on this rejected response is not counted as success.

The unchanged required `pytest tests/test_comfyui_integration.py -q` reports **2 passed, 2 failed**. Missing unrelated classes: BedGraphToBigWig, BedtoolsGenomeCoverage, DESeq2, KallistoQuant, Preseq, RSEMCalculateExpression, RSEMPrepareReference, RSeQCInferExperiment, StringTie, Tximport. Log: `_runs/salmon/integration.txt`. Assertions were not weakened and unrelated tools were not added.

**Verdict:** Salmon-specific execution, concordance and available input connections pass. Full acceptance remains unmet because the downstream consumer and other existing workflow nodes are absent. Conda environments, YAML files and `data/` were unchanged. The temporary ComfyUI server on port 8190 was stopped after validation.
