Cutadapt validation
===================

Implemented files: nodes/cutadapt.py, nodes/registry.py,
tests/test_standalone_cutadapt.py, tests/official_data.json, this report.

Tool: cutadapt 5.2, installed in bulk_rna_seq. Bioconda currently lists 5.2:
https://anaconda.org/channels/bioconda/packages/cutadapt/overview
The existing YAML pin and DEFAULT_TOOL_ENV_MAPPINGS entry already match.
No environment, YAML, data/ input, or existing workflow was modified.

The node preserves the existing Cutadapt input names (including cores) and
read1/read2/report output order. Widgets use upstream defaults: no adapters,
quality cutoff 0, minimum length 0, cores 1, error rate 0.1, overlap 3.
FASTQ files, directories and comma-separated paths use the existing Fastp
sample discovery helper, including empty mate slots and duplicate-ID checks.
Additional CLI arguments pass through shlex; options replacing the managed
output paths, interleaving, FASTA output, help and version are rejected.

Official data and expected outputs come from marcelm/cutadapt commit
 ef852629f667637439f28761499bb56126e390a1 (v5.2):
 tests/data/paired.1.fastq and paired.2.fastq;
 tests/cut/paired.m14.1.fastq and paired.m14.2.fastq.
The upstream test_paired_end_no_legacy defines the expected-output parameters:
-a TTAGACATAT -m 14 -q 10. Our validation uses two cores for every native/API run.
URLs and SHA256 checksums are in tests/official_data.json and fetched with
fetch_official_data.

ComfyUI 0.37.0 ran on CPU at 127.0.0.1:8190. Single-node API tests cover
single-end, paired-end with two adapters, and the official expected-output case.
Three independent CLI repeats establish tolerance 0; all FASTQ records and all
retained report lines match exactly. commands.jsonl matches independently built
CLI argv after replacing only output locations. Full evidence is under
_runs/cutadapt_validation/final_pytest/ (comparison.json, argv.json,
commands.jsonl, prompt.json, submission.json and history.json).

Excluded lines: Command line parameters: ... (absolute input/output locations).
Finished in... and Time:... are also recognized as timing metadata, but neither
occurred in these reports. Actual excluded lines are saved in comparison.json.
Gzip headers are excluded by comparing decompressed FASTQ bytes.

Fastp -> Cutadapt -> Fastp passed for mixed paired/single comma lists,
paired directories, and separate forward/reverse directories. All submissions
have empty node_errors and successful histories; every node's expected outputs
exist, with matching sample count, IDs and directly linked predecessor paths.
The mixed batch preserves z,a order and the empty second-mate slot; directories
preserve a,z order. Direct node tests additionally check output-port ordering.

Validation command (set COMFYBIO_TOOL_PATH to the installed environment bin and
COMFYBIO_TEST_API_URL to the temporary server before running):
python -m pytest tests/test_standalone_cutadapt.py tests/test_cache_and_tool_env.py tests/test_standalone_fastp.py tests/test_no_absolute_paths.py tests/test_official_data.py -q
Result: 44 passed, 1 skipped. The skipped test submitted the existing paper
workflow unchanged and recorded missing_node_type for STARGenomeGenerate.
Nine classes required by that workflow are absent; see workflow_blockers.json.

Required integration suite was run separately with the new Cutadapt tests:
python -m pytest tests/test_standalone_cutadapt.py tests/test_comfyui_integration.py -q
At that stage: 21 passed, 1 skipped, 2 failed. Both integration failures are
repository-wide missing-node checks: 22 other paper node classes are absent,
and another workflow refers to absent SalmonIndex. Assertions were preserved.
Cutadapt implementation/concordance/connection checks pass; the full requested
success criteria remain unmet because the existing repository lacks those
unrelated nodes. The temporary ComfyUI server was stopped after validation.
