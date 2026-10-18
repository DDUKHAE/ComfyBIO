# Trimmomatic validation

- Implementation: `nodes/trimmomatic.py`; registered as `Trimmomatic` in `nodes/registry.py`.
- Installed binary: `bulk_rna_seq/bin/trimmomatic`, version 0.41; same environment's OpenJDK 25.0.2. Bioconda's latest package was 0.41 at validation: https://anaconda.org/bioconda/trimmomatic/files . No installation, environment YAML or runtime mapping changes were needed.
- Trimmomatic does not implement `--help`: it treats it as an input in automatic mode. Explicit `PE`/`SE` without arguments prints usage. These invocations and version output are retained in `_runs/trimmomatic/`.
- Explicit SE/PE invocation requires a trimming step and has no default pipeline. The node therefore requires users to supply ordered `trimming_steps` or steps in `extra_command`. It never silently selects adapters. `threads=0` and `phred=auto` preserve explicit CLI defaults. Extra CLI flags and trailing steps retain their order; managed input/output overrides and help/version bypasses are rejected.

## Data and reference

Upstream Trimmomatic's tests at commit `ef98d6252abeae80cfee36acf9e0e1055097da0b` generate reads in Java and provide no FASTQ fixture files. The fallback fixture is nf-core/test-datasets, commit `24cdbea48c4415a29f668a724ce602fef8fed813`, files `testdata/dummy/normal/dummy_n_R{1,2}_xxx.fastq.gz`:
https://github.com/nf-core/test-datasets/tree/24cdbea48c4415a29f668a724ce602fef8fed813/testdata/dummy/normal

The existing `sarek_R1.fastq.gz` and `sarek_R2.fastq.gz` entries in `tests/official_data.json` already register the immutable URLs and SHA256 values. Tests reuse those entries through `fetch_official_data`; `data/` is untouched.

Reference: independently constructed CLI argv, repeated three times with two threads for each case. Cases cover SE, PE, adapter clipping, sliding windows, minimum length, head cropping, leading/trailing trimming, compression flags, and a final CROP step passed through `extra_command`. A separate test verifies detailed `-trimlog` output through `extra_command`.

## Results

`COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 python -m pytest tests/test_standalone_trimmomatic.py -q --basetemp=_runs/trimmomatic/final_validation` (with `COMFYBIO_TOOL_PATH` pointing at the installed bulk_rna_seq bin): **24 passed**.

Every decompressed FASTQ byte and complete summary file matched across all three native repeats and the API node. Maximum repeat difference, tolerance, and node/reference difference: **0**. No output text lines were excluded. Gzip container headers were excluded by comparing decompressed contents. Stderr is diagnostic evidence, not a result file; its command/path/progress lines are not compared. Commands matched after normalizing only output-directory paths.

Connection: `Fastp → Trimmomatic → Cutadapt`, executed through `/prompt` for mixed paired/single comma lists, a paired directory, and separate mate directories. Each graph retained two samples and sample IDs (`z,a` for the explicit list; `a,z` for directory inputs). Every node created every expected per-sample output; SE mate and unpaired ports retained empty placeholders. Tests also checked returned port ordering with parallel execution. All six API prompt submissions had `node_errors={}` and successful history. Evidence includes prompt JSON, submission, history, commands, reference stderr and comparison JSON under `_runs/trimmomatic/final_validation/`.

No existing `workflows/*.api.json` references Trimmomatic; there is no unchanged Trimmomatic workflow to execute.

The required `python -m pytest tests/test_comfyui_integration.py -q` reports **2 passed, 2 failed**. Existing registration/workflow assertions require 20 unrelated absent node classes (including SalmonIndex and STARAlignReads). The repository currently contains only fastp, cutadapt, trim_galore and the added trimmomatic tool modules. The assertions were preserved; full-suite acceptance remains unmet because those other implementations are absent. Output: `_runs/trimmomatic/integration.txt`.

The temporary ComfyUI server on port 8190 was stopped after validation.
