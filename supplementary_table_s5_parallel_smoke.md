# Supplementary Table S5: Smoke test of the 15 parallel nodes, `max_parallel` 1 versus 4

Each node was run on the four GSE110004 runs with `max_parallel` = 1 and 4. Peak concurrency is the largest number of samples running at the same moment. Wall times are indicative. Main outputs were compared after removing headers and sorting records (BAM). Criteria were not fixed before execution (smoke test). Source: `results/paper_validation/regen_rerun/parallel_nodes/summary.tsv`.

| Node | Peak concurrency (1 / 4) | Wall time, s (1 / 4) | Main outputs equal |
| :--- | :---: | ---: | :---: |
| `Cutadapt` | 1 / 4 | 2.6 / 0.86 | Yes |
| `Fastp` | 1 / 4 | 6.05 / 1.74 | Yes |
| `TrimGalore` | 1 / 4 | 2.35 / 0.77 | Yes |
| `Trimmomatic` | 1 / 4 | 10.62 / 3.44 | Yes |
| `STARAlignReads` | 1 / 4 | 194.81 / 53.75 | No¹ |
| `HISAT2Align` | 1 / 4 | 6.34 / 1.93 | Yes |
| `Bowtie2Align` | 1 / 4 | 21.83 / 7.29 | Yes |
| `BwaMem2Align` | 1 / 4 | 13.51 / 3.93 | Yes |
| `KallistoQuant` | 1 / 4 | 4.16 / 1.4 | Yes |
| `RSEMCalculateExpression` | 1 / 4 | 8.5 / 2.62 | Yes |
| `StringTie` | 1 / 4 | 0.95 / 0.29 | Yes |
| `SamtoolsSort` | 1 / 4 | 1.59 / 0.51 | Yes |
| `SamtoolsView` | 1 / 4 | 0.99 / 0.34 | Yes |
| `BedtoolsGenomeCoverage` | 1 / 4 | 2.26 / 0.73 | Yes |
| `BedGraphToBigWig` | 1 / 4 | 0.33 / 0.13 | Yes |

¹ The genome BAM was identical; in the transcriptome BAM the representative alignment of some multi-mapped reads differed. With one thread per sample, outputs were identical in both modes and in two repeats (`star_threads1/`).
