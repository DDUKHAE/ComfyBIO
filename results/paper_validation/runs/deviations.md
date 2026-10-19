# Deviations from docs/linux-handoff.md (E1/E2/smoke run, 2026-09-23)

Host: Linux 5.4.0-144-generic x86_64, 64 cores, 1.5 TB RAM, itself a Docker container (see host.txt).
Repo commit 7212227; ComfyUI commit b5cc883.

## 1. RSEM 1.3.0 and DESeq2 1.12.4 ran from local installs, not BioContainers images

The host has no docker, apptainer or singularity, no sudo, and unprivileged user namespaces are
blocked (`unshare -U -r true` -> Operation not permitted), so `container_exec.sh` cannot run.
Tool versions are the paper versions; builds differ from the pinned images.

- RSEM 1.3.0: conda env `rsem_1.3.0`, bioconda build `pl526r341h4f16992_4` (boost 1.67, samtools 1.3.1),
  solved with `--override-channels -c bioconda -c conda-forge -c defaults`. Image build was `boost1.64_3`.
  Full package list: `paper_env/rsem_1.3.0.explicit.txt`.
- DESeq2 1.12.4: no conda solve exists (every r3.3.1 build fails: r-base 3.3.1 needs icu 54 and r-getopt
  has no R 3.3.1 build, even with the Anaconda `free` channel). R 3.3.1 was built from the CRAN source
  tarball (`paper_env/build.sh`) with a conda toolchain env `r331_build` (gcc/gfortran 9.5, libcurl 7.88,
  libxml2 2.9.14, icu 70; `paper_env/r331_build.explicit.txt`). DESeq2 1.12.4 and its Bioconductor
  dependencies come from the Bioc 3.3 repository; CRAN dependencies are the newest release on or before
  2016-10-18 (Bioc 3.4 release day) from the CRAN archive, since no public 2016 CRAN snapshot exists
  (`paper_env/resolve_deps.py`, `paper_env/r331_package_sources.tsv`, installed list
  `paper_env/r331_installed_packages.tsv`).
  - stringi 1.1.2 was built against its bundled ICU 5.5 (build-env include path dropped for that one
    package); its ICU data file icudt55l.zip came from the stringi v1.1.2 git tag
    (sha256 d1af753e92502794dda493bd2ae0067823a35aa81c6901b17f2c9d7bd3f7eba0) because the 2016 download
    mirrors are gone.
- `$WORK/paper_bin` was built with `setup_paper_bin.sh` unchanged; only its three container wrappers
  (rsem-prepare-reference, rsem-calculate-expression, Rscript) were replaced by local wrappers
  (`paper_env/wrapper_*.sh`). They mirror `container_exec.sh`: `LC_ALL=C`, `HOME=/tmp`, R library env vars
  unset, and the RSEM env's bin/ first on PATH as inside the image. No repo file under `engine/` was changed.
- `versions.tsv` image rows say NOT USED instead of a digest.

## 2. ComfyUI server launch (`start_comfy`)

- `--cpu` added: the torch wheel pulled by ComfyUI requirements needs a newer NVIDIA driver than the host's
  (12.3) and the server exits at start without it. ComfyBIOWMS nodes do not use the GPU.
- Server started with `$WORK/comfy_venv/bin/python` instead of `python`. In handoff §4 (and §5) the
  subshell puts `$UTILS_ENV/bin` first on PATH, so `python` resolves to the bulk_rna_seq interpreter,
  which lacks ComfyUI dependencies (`ModuleNotFoundError: filelock`). **The handoff needs this fix.**
- A 300 s start timeout was added. The helper used is `paper_env/session_env.sh`.

## 3. Aborted attempts (kept under `_runs/aborted/`, not used in any comparison)

- e1_comfy attempts 1-3: server crash without `--cpu`; then a stray waiting job from attempt 1 and a
  return-code bug in the added timeout stopped the server mid-run. The reported e1_comfy is a clean
  fresh-process, fresh-directory run.
- e2_round1 attempt 1: the controlling shell ended with the agent session; the rerun of all three rounds
  used fresh processes and directories.
- smoke_latest attempt 1: failed to start (python resolution, section 2).

## 4. Files force-added past .gitignore

`.gitignore` ignores `results/paper_validation/runs/` and `*.txt` under `reproducibility/`, although §6
lists them. `runs/*` and `reproducibility/workflow_sha256.txt` were added with `git add -f`;
`.gitignore` was not changed.

## 5. E3 not started: download produced truncated inputs (reported, not fixed)

`python data/download_case_study_data.py e3` stopped on 2026-09-23 18:49 with
`ConnectionResetError: [Errno 104] Connection reset by peer` after 13 of 16 FASTQ files. Of those 13,
9 hold fewer than the intended 1,000,000 reads and the two mates of a run disagree:

| file | reads | file | reads |
|---|---|---|---|
| SRR1039508_1 | 1,000,000 | SRR1039508_2 | 155,108 |
| SRR1039509_1 | 359,049 | SRR1039509_2 | 1,000,000 |
| SRR1039512_1 | 1,000,000 | SRR1039512_2 | 1,000,000 |
| SRR1039513_1 | 496,898 | SRR1039513_2 | 160,705 |
| SRR1039516_1 | 304,787 | SRR1039516_2 | 998,662 |
| SRR1039517_1 | 770,820 | SRR1039517_2 | 111,299 |
| SRR1039520_1 | 326,948 | SRR1039520_2 | (not finished) |

Likely cause: `_fetch` (urllib + `shutil.copyfileobj`) does not check the received length against
Content-Length, so a connection closed early leaves a truncated `.full` file without an error; `seqtk
sample` then samples the readable part and exits 0. Suggested fix (not applied, rule 3): verify
Content-Length (or the ENA-listed md5) before sampling, retry/resume on short reads, and check that both
mates have E3_PAIRS reads. Reproduce: `PATH="$UTILS_ENV/bin:$PATH" python data/download_case_study_data.py e3`
on a slow or unstable link, then count reads per file. `data/manifest.lock.json` was not changed.

Update 2026-09-28: fixed upstream in cb5cea8 (Content-Length check, ENA read count, record-by-record
pair check). The truncated files were moved to `_runs/aborted/e3_truncated/` and E3 inputs are being
re-downloaded with the fixed script.

## 6. E3 inputs from the AWS NCBI SRA mirror (2026-09-29)

ENA FTP kept truncating downloads and returned HTTP 403 (five tries of the fixed script on 2026-09-28,
logs in `_runs/aborted/e3_ena_attempt/`). With the user's approval the same eight GSE52778 runs were taken
from `https://sra-pub-run-odp.s3.amazonaws.com/sra/<run>/<run>` (resumable, ~8 MB/s) by
`runs/e3/run_e3_mirror.sh`, which reproduces `_seqtk_pair` outside the repo script:
size == Content-Length and `vdb-validate` pass -> `fasterq-dump --split-3` (sra-tools 3.4.1) ->
count check -> `seqtk sample -s100` 1,000,000 per mate -> gzip -> record-by-record pair check.
`data/manifest.lock.json` records the mirror URL. FASTQ headers differ from ENA's
(`@SRR1039508.1 1 length=63`), so sha256 values are not comparable to an ENA-derived set.

**Defect in the fixed script (cb5cea8), reported not fixed:** `_seqtk_pair` requires each full mate to
hold ENA `read_count` reads. SRR1039513, SRR1039516, SRR1039520 and SRR1039521 contain spots with one mate
only (ENA serves a third, unpaired FASTQ), so paired reads < read_count and the check always fails for
them. Counts (pairs + single = ENA spots), all exact: SRR1039513 16,823,088 + 26,533,376 = 43,356,464;
SRR1039516 27,298,970 + 2,744,054 = 30,043,024; SRR1039520 21,275,888 + 13,299,398 = 34,575,286;
SRR1039521 23,487,860 + 17,664,215 = 41,152,075; the other four have no single-mate spots
(`runs/e3/mirror_read_counts.txt`). The mirror script checks R1 == R2 and pairs + single == read_count.

## 7. E3 run (2026-09-29)

- Handoff §5 runs `python results/paper_validation/submit_prompt.py` inside the subshell that puts
  `$UTILS_ENV/bin` first, so `python` is the bulk_rna_seq interpreter, which lacks psutil
  (`ModuleNotFoundError: No module named 'psutil'`). A first pass failed this way on all 12 runs before any
  prompt was queued (archived in `_runs/aborted/e3_run_psutil/`, not used). The reported pass names
  `$WORK/comfy_venv/bin/python` for submit_prompt.py. **The handoff needs this fix too.**
- Host load: this container ran only E3 during measurement; other containers on the same host kept the
  1-min load average at about 9-18 on 64 cores (`runs/e3/loadavg.tsv`, before/after each run).
- All 11 comparisons against N = 1 repeat 1 fail the registered tolerances, including N = 1 repeats 2 and 3
  (no parallelism), so run-to-run variation of Salmon itself (2 threads per sample) already exceeds rtol 1e-5.
  Kept as is (rule 1). Row-level `mismatches.tsv` (about 250 MB) are not committed at the user's request;
  `summary.json` per comparison is. Full tables stay on the server in `_runs/e3_mismatches/`.

## 8. E3b (salmon 2.8.0, handoff §5b, 2026-09-29)

- `conda install -n bulk_rna_seq -c conda-forge -c bioconda salmon=2.8.0 -y`: only salmon changed
  (2.5.1 -> 2.8.0, dry-run checked); `salmon --version` = `salmon 2.8.0`.
- `stop_comfy` and `--monitor-pid` were narrowed to the port-8188 server (`pkill -f "... main.py --listen
  127.0.0.1 --port 8188"`, same pattern for pgrep). As written in §5b they would have killed the E2 UI
  server on 8189 after every run, and `pgrep ... | head -1` would have picked the 8189 server (lower PID)
  as the monitored process. The monitored PID was checked to be the 8188 server. Driver: `runs/e3b/run_e3b.sh`.
- **Overlap with the user's UI run:** the 8189 server executed the UI-format workflow from 16:20:22 to
  16:24:15 (`runs/e3b/ui_queue_8189.tsv`, 10 s polling). This overlaps E3b run **max_parallel=2, repeat 1**
  (16:16:09-16:30:21) only. Its wall time / CPU % / RSS include that load; outputs are unaffected
  (all comparisons pass). No other E3b run overlapped.
- Host load from other containers varied (1-min load average up to about 61 on 64 cores during repeat 3;
  `runs/e3b/run_windows.tsv`), so timing is descriptive only, as registered.
- `mismatches.tsv` are not committed (handoff §5b); all 11 were empty of failures and stay in `_runs/e3b_mismatches/`.

## 9. E2 UI-format step (2026-09-29)

- Server: port 8189, fresh process, output `_runs/e2_ui`, paper-version tools, `--cpu`
  (`_runs/run_ui_server_8189.sh`). The user loaded `workflows/paper_gse110004_methods.json` in the browser
  over SSH port forwarding and queued it (247.6 s). ComfyUI-Custom-Scripts is not installed in the
  experiment ComfyUI (`_runs/ComfyUI/custom_nodes/`); it exists only in the host's main ComfyUI.
- A UI-queued run writes no `history.json` (that comes from `submit_prompt.py`), so none is in `runs/`.
- Result vs E1 path A (`reproducibility/ui/`): all numeric metrics pass with zero difference; `commands_argv`
  10/11. The failing item is `BedGraphToBigWig/commands.jsonl`: the same 8 commands, in a different order
  (API run: forward x4 then reverse x4; UI run: reverse x4 then forward x4). Independent graph branches
  were scheduled in a different order for the UI-submitted graph. Kept as is (rule 1).
- The exported PNG was kept on the user's PC and committed upstream as `workflows/paper_gse110004_methods.png`
  (b1d7e03); it was not pushed from this server.

## 10. Node smoke check for the four L1 nodes (handoff §5c, 2026-09-30)

- Run exactly as written in §5c; no deviation in the commands. `conda install ... rseqc=5.0.5` added 81 new
  packages to bulk_rna_seq and changed none (dry-run checked; salmon stays 2.8.0, samtools 1.24).
  `infer_experiment.py --version` prints `5.05`; preseq env: preseq 3.2.0.
- Result kept as is: SamtoolsSort 4/4, SamtoolsMarkdup 4/4, RSeQCInferExperiment 4/4 (all `reverse`),
  **Preseq 0/4**. Every Preseq run fails with `preseq failed (1): ERROR: reads unsorted in: .../Aligned.sortedByCoord.out.bam
  ... Increase seg_len if in paired end mode`.
- Likely cause (reported, not fixed; rule 3): `nodes/class_2/preseq.py` passes `-pe` but no `-seg_len`, and the
  E1 STAR alignments allow introns and mate gaps up to 1,000,000 bp (`--alignIntronMax`, `--alignMatesGapMax`),
  so merged fragments exceed preseq's default segment length and break its sort-order check.
  Reproduce: the §5c command above; single sample (node argv without -e/-s, checked to give the same error): `preseq lc_extrap -bam -o /tmp/x.txt -pe
  _runs/e1_comfy/STARAlignReads/SRR6357070/Aligned.sortedByCoord.out.bam`.
- samtools markdup warned `number of failed attempts to get coordinates from read names = 17912` (optical-duplicate
  coordinates cannot be parsed from SRA-style read names); duplicates were still flagged and the check passed.
- **Re-run after the fix (2026-09-30, commit 1c9dbb1):** the node now takes `seg_len` and passes options before
  the input BAM; the smoke script uses `seg_len=100_000_000` as nf-core/rnaseq does. The §5c command was run
  again unchanged, with a fresh `--work` directory (first run's work dir kept in `_runs/aborted/node_smoke_run1/`).
  Result: SamtoolsSort 4/4, SamtoolsMarkdup 4/4, RSeQCInferExperiment 4/4, **Preseq 4/4** (all_passed true).
  Each lc_extrap table has the expected header and 100 estimate rows (up to TOTAL_READS 99,000,000;
  EXPECTED_DISTINCT there 571,784 / 709,127 / 679,275 / 705,809 for SRR6357070/72/76/77).
  `summary.json` now holds this re-run; the first run's result is recorded above.

## 11. Parallel node smoke, max_parallel 1 vs 4 on 15 batch nodes (main e1a5833, 2026-09-30)

- Branch: `main` fast-forwarded from 2882b62 to e1a5833 (results-e1-e2 is merged into it).
- Tools: new env `parallel_smoke` (hisat2 2.2.3, bowtie2 2.5.5, bwa-mem2 2.3, kallisto 0.52.0, stringtie 3.0.3,
  trim-galore 2.3.0); existing envs untouched. trimmomatic and fastp were not added there because
  bulk_rna_seq already has them (0.41, 1.3.6). Versions: `parallel_nodes/tool_versions.tsv` (conda package and
  what each tool prints; RSEM 1.3.3 prints v1.3.1, bwa-mem2 2.3 prints 2.2.1; trimmomatic needs bulk_rna_seq's
  java on PATH, otherwise a JNI error). bowtie2/bwa-mem2 warn "Failed to launch x86-64-v3 version" and run
  their default build.
- Command as given (PATH bulk_rna_seq/bin, parallel_smoke/bin first; `$WORK/comfy_venv/bin/python`). No node
  skipped, none errored. 15/15 ran, 13/15 pass; concurrency 1/4 as expected on all 15.
- **Rerun deviation:** `--only` rewrites `<report>/summary.json` with the selected nodes only, so the 1-vs-1
  rerun (`--only STARAlignReads,StringTie`) used `--report _runs/parallel_nodes_rerun`; its summary is committed
  as `parallel_nodes/rerun_summary.json`. `summary.json`/`summary.tsv` are the first full run, unchanged.
  First-run outputs of the two nodes were kept in `_runs/parallel_nodes_run1/` before the rerun overwrote them.
- **STARAlignReads (fail, not caused by parallelism):** genome BAM equal in all cases; transcriptome BAM
  (`Aligned.toTranscriptome.out.bam`) differs for 2/4 samples between modes. Same record count (e.g. 73,482 for
  SRR6357076); the differences are which alignment of a multimapping read is primary vs secondary (flag 147 vs
  339/419). A sequential repeat (max_parallel=1 vs 1) also differs for SRR6357076, and each variant occurs under
  both max_parallel=1 and 4 (`parallel_nodes/repeat_check.tsv`), so this is STAR's run-to-run variation with
  2 threads, not the node's parallel execution.
- **StringTie (fail, node output-path collision; reported, not fixed):** `nodes/class_2/stringtie.py` names the
  per-sample output dir and files from the BAM stem (`bam_path.stem`). The four STAR BAMs are all named
  `Aligned.sortedByCoord.out.bam`, so all samples write to one path `StringTie/.../Aligned.sortedByCoord.out/`
  and overwrite each other. Sequential runs keep the last sample (SRR6357077, both runs); parallel runs keep
  whichever finishes last (SRR6357076, both runs). The comparison therefore compares different samples.
  Reproduce: the smoke command above, then `head -1 _runs/parallel_nodes/StringTie/max_parallel_{1,4}/Aligned.sortedByCoord.out/*_transcripts.gtf`.
- **Re-run after the StringTie fix (2026-09-30, main 11e4f5c + efb8e9f):** 11e4f5c names StringTie outputs by
  sample_name; the smoke script gained `--threads`, which first failed to compile
  (`SyntaxError: name 'THREADS' is used prior to global declaration`, line 141; nothing ran, nothing changed)
  and was fixed upstream in efb8e9f. Full 15-node run with defaults (2 threads per sample): 15/15 ran,
  **14/15 pass**, concurrency 1/4 on all. StringTie now passes (4 per-sample output dirs, both outputs 4/4
  equal). STARAlignReads still fails: genome BAM 4/4 equal, transcriptome BAM 3/4 (SRR6357077 differs this
  time; SRR6357076 in the first run), consistent with STAR run-to-run variation at 2 threads.
  `summary.json`/`summary.tsv` now hold this run; `rerun_summary.json` and `repeat_check.tsv` are from the
  first run's 1-vs-1 check (2 threads) and are kept as that evidence.
- **STAR with 1 thread (`--only STARAlignReads --threads 1 --work _runs/parallel_nodes_t1 --report
  _runs/parallel_nodes_star_t1`, run twice):** `runThreadN 1` confirmed in every `Log.out`. Both runs pass;
  genome and transcriptome BAMs (normalised records) are identical for all 4 samples across max_parallel 1
  and 4 and across the two runs (`star_threads1_check.tsv`; summaries `star_threads1_run{1,2}_summary.json`).
  So with one thread STAR is deterministic and max_parallel does not change its output. Between the two runs
  the shared report/work dirs were copied aside (`_runs/parallel_nodes_t1_run{1,2}/`) because the second
  run overwrites them. Wall time at 1 thread (197 s sequential) was about the same as at 2 threads on this
  small input.

## 12. Table S1 tier update from parallel_nodes (main 73c48b8, 2026-09-30)

- `engine/scripts/generate_table_s1.py`: Trimmomatic and HISAT2Align move L1 -> L1+S; notes added for TrimGalore,
  Bowtie2Align, BwaMem2Align, KallistoQuant, StringTie; "; parallel_nodes 1 vs 4 출력 동일" appended for SamtoolsSort,
  SamtoolsView, BedGraphToBigWig. L2 nodes unchanged. The six identical notes share one constant (`PARALLEL_NODES`).
  Generator output: `101 nodes: L2 11, L1+S 56, L1 34`. manuscript §3.1 and claim-evidence SYS-03 updated to match.
- pytest was run with `<CONDA>/bin/python` (pytest 9.1.1; the ComfyUI venv has no pytest; nothing
  installed). Without `RSCRIPT_PATH`, three DESeq2 tests fail because the node looks for Rscript under
  `~/miniconda3/envs/bulk_rna_seq`, while this host's envs are under `~/miniforge3/envs/`. With
  `RSCRIPT_PATH=<CONDA>/envs/bulk_rna_seq/bin/Rscript`: **81 passed, 1 failed**.
- **Pre-existing failure, committed anyway at the user's instruction:**
  `tests/test_comfyui_graph_execution.py::test_execution_04_upstream_option_change`
  (`AssertionError: Downstream node 2 must re-execute`, `'cached' == 'executed'`). It fails identically on clean
  main 73c48b8 without these edits. Likely cause: the test's mock `SimpleComfyExecutor` keys each node's cache on
  that node's own resolved inputs only; changing upstream `threads` leaves the upstream output path string
  unchanged, so the downstream node is reported cached (no invalidation propagated from a re-executed ancestor).
  Not fixed here.
- **Cause and fix (2026-09-30, on d475a05):** investigation confirmed (a) the mock Fastp output has the same size
  for threads 2 and 8 (32 bytes), (b) this host's overlay filesystem records mtime in 4 ms steps (986/1000
  back-to-back same-size writes kept the same `st_mtime_ns`; 0/1000 with a 10 ms pause), so the downstream
  IS_CHANGED key was identical across the two runs, and (c) the mock executor, unlike ComfyUI
  (`comfy_execution/caching.py` `get_node_signature`, ancestors' signatures appended), did not include
  ancestors in the key. The fix makes each node's key `(own key, final keys of linked parents in sorted input
  order)` inside `SimpleComfyExecutor` only (5 lines + docstring); tests, mock nodes and asserts unchanged.
  Verified with `RSCRIPT_PATH=<CONDA>/envs/bulk_rna_seq/bin/Rscript`: full `pytest -q`
  **82 passed**; `tests/test_comfyui_graph_execution.py` repeated **20/20** passed (8 tests each).
  manuscript limitation 7 rewritten to state the filesystem-resolution case.

## 13. Manuscript number audit (2026-09-30)

- Every number cited in manuscript.md Results/Methods was re-derived from the committed result files
  (`results/paper_validation/audit_manuscript_numbers.py`). Corrections:
  - Peak memory: `peak_rss_mb` is RSS summed over the ComfyUI process tree in MiB (`submit_prompt.py`,
    `/ 2**20`). The manuscript had divided by 1000 and written GB; now GiB: E3 3.3–4.5 GiB, E3/E3b max 5.2 GiB.
  - Host load in §8 ("up to about 61") is not in any committed file; `runs/e3b/run_windows.tsv` records
    1-min load average before/after each run, max 42.97. The manuscript now cites 43.0 from that file.

## 14. Absolute paths removed from tracked files (main e91973b, 2026-09-30)

- **Placeholders in results and records** (json, tsv, csv, md; 257 files under `results/paper_validation/`):
  `<REPO>` = the repository root (on the Linux server `/home/…/ComfyUI/custom_nodes/ComfyBioWMS`, on the author's
  Mac a OneDrive folder); `<COMFYUI>` = the host ComfyUI checkout that contains the repo as a custom node;
  `<CONDA>` = the conda base (`conda info --base`, envs under `<CONDA>/envs/`); `<HOME>` = the user's home
  directory. Longest prefix replaced first. `rnaseq/execution_cases.csv` held the macOS path in NFD Unicode
  (decomposed Hangul), so it was matched in that form as well. Every changed .json still loads.
- **Scripts take paths from environment variables** (defaults derived at run time, no absolute path in the repo):
  - `REPO`: repo root; default is four levels up from the script's own location (`BASH_SOURCE` for the sourced
    `session_env.sh`). Used by all seven scripts.
  - `CONDA_BASE`: default `$(conda info --base)` (build.sh, run_e3_mirror.sh, rsem wrappers).
  - `R331_HOME`: R 3.3.1 prefix, default `$REPO/_runs/opt/R-3.3.1` (wrapper_Rscript.sh, build.sh).
  - `R331_SRC`: default `$REPO/_runs/rbuild/R-3.3.1`; `R_BUILD_ENV`: default `$CONDA_BASE/envs/r331_build` (build.sh).
  - `RSEM_ENV`: default `$CONDA_BASE/envs/rsem_1.3.0` (rsem wrappers).
  - `SRA`: default `$CONDA_BASE/envs/sratools/bin`; `UTILS`: default `$CONDA_BASE/envs/bulk_rna_seq/bin` (run_e3_mirror.sh).
- **Installed wrapper copies:** `$WORK/paper_bin/{Rscript,rsem-calculate-expression,rsem-prepare-reference}` live
  outside the repo tree, so a location-based `REPO` would be wrong there, and `conda` may not be on PATH inside a
  node. They were regenerated from the new repo wrappers with the `REPO`/`CONDA_BASE` defaults filled in
  (previous copies kept in `_runs/paper_bin_backup_pre_param/`).
- **Verification:** all 7 scripts pass `bash -n`. The 3 repo wrappers and the 3 installed copies give byte-identical
  `--version` output before and after (rsem-prepare-reference has no `--version` and prints its usage with exit
  code 2, identical as well); the installed copies also do so with `PATH=/usr/bin:/bin` and no conda. Sourcing
  `session_env.sh` gives the same REPO, WORK, PWD, PAPER_MOUNTS and PATH as before. build.sh and run_e3*.sh
  were not re-run; their variable expansions (PATH, CC/CXX/F77/FC, CPPFLAGS, LDFLAGS, PKG_CONFIG_PATH, source
  dir, prefix; REPO, WORK, D, T, SRA, UTILS, P; the env.sh path) match the old literal values.
- **Guard:** `tests/test_no_absolute_paths.py` fails if a tracked text file matches `/home/[A-Za-z]|/Users/[A-Za-z]`
  (allowed: `docs/review-remediation-guideline.md`, `tests/`; skipped outside a git checkout). It was added to
  `python_files` in `pyproject.toml` — not in the instruction, but that list names test files explicitly and
  the new test would otherwise not be collected.
- **History:** git history still contains the old absolute paths; it was not rewritten.

## 15. Rerun with the regenerated nodes (2026-10-19)

- **Driver:** `runs/regen_rerun.sh` (E1, E2 x3, smoke + positive control, node smoke, parallel smoke, E3b, E3,
  STAR 1-thread check); reports in `regen_rerun/`, run log `regen_rerun/progress.log`. E1 path B (`_runs/e1_native`)
  runs no node and was reused.
- **Parallel smoke tools:** the first run stopped at setup (base `kallisto` lacks `libhdf5.so.10`). The tools come from
  the `parallel_smoke` env as in §11, and `COMFYBIO_TOOL_PATH` is set to the same dirs as `PATH`: `find_tool`
  otherwise scans other envs before `PATH` and picked `comfybio`'s `trim_galore`, built for glibc >= 2.32 (host 2.31).
- **E3 timelines:** the regenerated Salmon node writes no `run_manifest.json`; per-sample start/end are the
  `start:`/`end:` lines of salmon's own log (1 s resolution).
- **STAR at 1 thread:** rerun with the regenerated node (`regen_rerun/parallel_nodes/star_threads1/check.tsv`);
  the sequential-repeat comparison at 2 threads (§11) was not rerun.
- **Widget order:** a third follow-up session (`widget_order.feedback1`) moved `extra_command` to the last widget of
  every node after the experiments had run. The workflows were regenerated: both API JSONs have the same inputs
  as the ones the experiments ran (key order and SHA-256 differ: 74ec51ef -> 5f919ad2); the UI JSON changed
  663e2bc7 -> 72323a25 (widget order). `regen_rerun/workflow_sha256.txt` keeps the hashes of the files the API runs used.
- **E2 UI step:** the regenerated UI JSON (72323a25) was loaded and queued in the browser on the experiment server
  (port 8188, paper versions, output `_runs/regen/e2_ui`, 257.2 s). A first attempt went to the host's main ComfyUI
  (port 8888, latest tools, input paths edited to absolute) and was discarded.
- **PNG:** the experiment ComfyUI has no ComfyUI-Custom-Scripts, so the PNG was exported from the host's main
  ComfyUI after loading the same UI JSON unchanged and without running it. The check compares only the embedded
  workflow with the JSON (`regen_rerun/reproducibility/png_restore.json`).
