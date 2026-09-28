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
