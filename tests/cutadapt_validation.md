# Cutadapt validation

## Paper-tool compatibility validation (2026-10-18)

Cutadapt probes the selected executable's `--help` once per node invocation.
It passes `-j cores` only when `--cores` is advertised. Cutadapt 1.9.1 runs
serially without `-j`; Cutadapt 5.2 retains the previous command. Adapter,
quality, length, error-rate and overlap values are passed unchanged. Public
inputs, outputs and widgets are unchanged. A help-probe failure stops before
trimming, and a trimming failure is never retried.

Regression tests cover both help formats, preserved trimming arguments and
probe failure. Existing failure/no-retry tests now account for the help probe.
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
