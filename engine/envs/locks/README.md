# Conda lock files of the paper environments (linux-64)

Exported with `conda list -n <env> --explicit --md5` (conda 26.1.1) on the experiment server
(Ubuntu 20.04) on 2026-10-19, after the rerun with the regenerated nodes. Recreate an environment
with `conda create -n <name> --file <file>`. These files are for reproducing the paper; normal
installation uses `engine/envs/*.yaml` (see the main README).

| File | Server env | Used for |
| :--- | :--- | :--- |
| `bulk_rna_seq_linux-64.txt` | `bulk_rna_seq` | E3b (Salmon 2.8.0), E1 positive control (latest tools), smoke checks |
| `salmon_2.5.1_linux-64.txt` | `salmon_2.5.1` | Salmon 2.5.1 of E3. E3 ran in `bulk_rna_seq` before Salmon was upgraded to 2.8.0 (only Salmon changed; Supplementary File S1 §8) |
| `parallel_smoke_linux-64.txt` | `parallel_smoke` | Parallel smoke check of the 15 nodes; source of `rnaseq_aligners.yaml` |
| `preseq_linux-64.txt` | `preseq` | Preseq node |
| `gse110004_paper_linux-64.txt` | `gse110004_paper` | STAR 2.5.2a and cutadapt 1.9.1 for E1/E2 |
| `rsem_1.3.0_linux-64.txt` | `rsem_1.3.0` | RSEM 1.3.0 for E1/E2 |
| `r331_build_linux-64.txt` | `r331_build` | Build toolchain for R 3.3.1; DESeq2 1.12.4 was installed from Bioconductor 3.3 sources (`results/paper_validation/runs/paper_env/`) |
