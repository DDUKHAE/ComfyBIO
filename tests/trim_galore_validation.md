# Trim Galore validation

Implemented `nodes/trim_galore.py`, registered it in `nodes/registry.py`, selected
the working installed environment in `engine/src/bioflow/runtime/command_runner.py`,
expanded `tests/test_standalone_trim_galore.py`, and added upstream data to
`tests/official_data.json`. No Conda installation, environment changes, YAML edits,
or input-data edits were performed.

## Executable and scope

Bioconda package: [trim-galore 2.3.0](https://bioconda.github.io/recipes/trim-galore/README.html).
Installed working executable: `parallel_smoke/bin/trim_galore`, version 2.3.0.
The `comfybio` build fails on this server because it requires GLIBC 2.32–2.34;
the canonical mapping therefore selects the already installed `parallel_smoke`
environment. `find_tool` resolves it without an override in this server's Conda setup.

`TrimGalore` accepts `reads_fwd`, optional `reads_rev`, files, directories and
comma-separated lists. Outputs are `read1`, `read2`, `report`, in that order.
Missing mates retain their empty slots. FASTQ compression follows the tool's
input-dependent default; `--dont_gzip` works through `extra_command`.
The report concatenates the complete native R1/R2 text reports into one file per
sample. Raw text and JSON reports remain in the sample directory.

Quality, length, adapter sequences, overlap, error rate, RRBS and threads have
widgets; other normal trimming switches pass through `extra_command`. RRBS requires
an explicit directional/non-directional library choice. `--nextseq` supplies its
own cutoff; the native small-RNA length default (18) is preserved.
Specialty modes changing output layout (`hardtrim`, `clock`, `implicon`, `demux`,
`passthrough`), uBAM output, report suppression, and managed path overrides are
rejected with instructions. No retries or alternative settings are used.

## Data and numerical comparison

Source: [official TrimGalore test_files](https://github.com/FelixKrueger/TrimGalore/tree/c6528e54512e0e388a392d36475291bcbf0eb0dd/test_files),
commit `c6528e54512e0e388a392d36475291bcbf0eb0dd`,
`BS-seq_10K_R1.fastq.gz` and `BS-seq_10K_R2.fastq.gz` (10,000 read pairs).
Downloads use `fetch_official_data` and SHA256 validation:

- R1: `8b738c3b4a73c8dca3e6091c384930a9c1bddc47914bcbf645fe1bcb76480b8b`
- R2: `152722e740876def6672450322429551b77dd6fb557578524e40a7cbc07584ec`

The reference is an independently constructed native CLI command, repeated three
times at two threads for each condition: single-end, paired-end, paired-end plain
output, and paired-end non-directional RRBS. The same inputs and options execute
through a one-node ComfyUI `/prompt` workflow. Every decompressed FASTQ byte and
every native report line is identical across all native repetitions and API output.
Maximum repeat difference = tolerance = node difference = **0**.
No report lines were excluded. Only gzip container metadata is excluded by
comparing decompressed records. Recorded argv matches the independent CLI after
normalizing the output directory alone.

## API connection checks

`Fastp → TrimGalore → Cutadapt`, two samples with two threads per tool and
`max_parallel=2`, passes in all three modes:

- Explicit list in `z,a` order, with paired `z` and single-end `a`.
- Paired directory in `a,z` order.
- Separate forward/reverse directories in `a,z` order.

For each graph `/prompt.node_errors` is empty, history is successful, every node
creates all expected files, mate links point directly to previous outputs, and
sample count, ids, order, and empty mate positions are checked. No path values
are edited between nodes. No existing `workflows/*.api.json` references TrimGalore.

## Results and reproduction

Initial live TrimGalore suite: **23 passed**. Evidence is under
`_runs/trim_galore/verification/`: native argv and reports, API graphs, submission
responses, histories, `commands.jsonl`, and per-condition `comparison.json`.
Combined live TrimGalore/Fastp/Cutadapt regression: **63 passed, 1 skipped**
(the skip is an unchanged existing workflow requiring absent nodes).
Subsequent verification logs are `_runs/trim_galore/final_verification.log` and
`_runs/trim_galore/final_checks.log`.

`tests/test_comfyui_integration.py` has two **pre-existing failures**, reproduced
before implementation: registration requires 24 paper nodes while only Fastp and
Cutadapt existed, and existing workflows require absent nodes such as SalmonIndex.
After registering TrimGalore, the same two tests still fail because 21 unrelated
nodes remain absent. The other two integration tests pass. These assertions were
not weakened and unrelated tools were not replaced with placeholders. Thus the
TrimGalore implementation passes its functional criteria, but the requested full
repository integration gate remains unmet.

With a temporary ComfyUI server on port 8190 and workspace-local output directory:

```bash
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 python -m pytest \
  tests/test_standalone_trim_galore.py -q \
  --basetemp=_runs/trim_galore/recheck
python -m pytest tests/test_comfyui_integration.py -q
```

The supplied ComfyUI Python has no pytest; tests run with the existing shell Python.
The temporary API server on port 8190 was stopped after validation.
