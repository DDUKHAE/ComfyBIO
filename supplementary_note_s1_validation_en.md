# Supplementary Note S1: Detailed methods and results of the validation experiments

Detailed methods and results for Section 3 (Validation) of the main text. Section numbers are independent of the main text; Fig. 1 refers to Fig. 1 of the main text.

## S1.1 Data

**GSE110004.** We used four paired-end RNA-seq runs from a *Saccharomyces cerevisiae* Rap1 depletion experiment (Wu *et al.*, 2018): wild type SRR6357070 and SRR6357072, and 30 min Rap1-AID induction SRR6357076 and SRR6357077. The input was the reduced dataset of nf-core/test-datasets (Ewels *et al.*, 2020), branch `rnaseq`, commit `e07c1b1`, with 50,000 read pairs per run and a chromosome I reference (124 genes).

**GSE52778.** For the parallel-execution evaluation we used eight runs of four airway smooth muscle cell lines, untreated and dexamethasone-treated (Himes *et al.*, 2014; SRR1039508, 509, 512, 513, 516, 517, 520, 521). Paired-end reads were obtained from NCBI SRA and only reads with a mate were kept. 1,000,000 read pairs per run were then sampled by applying `seqtk sample -s 100` with the same seed to both mate files (seqtk 1.5, https://github.com/lh3/seqtk). Read names were checked to match across the two mate files. The reference was the GENCODE v19 protein-coding transcriptome (Harrow *et al.*, 2012). SHA-256 checksums of all input files are recorded in `data/manifest.lock.json` in the repository.

## S1.2 Translating the published Methods into a graph

We translated the processing steps recorded in the GEO entry of GSE110004 (GSM2879618) into a ComfyBIO graph (Fig. 1A, Supplementary Table S2): cutadapt 1.9.1 trimming, STAR 2.5.2a alignment, RSEM 1.3.0 quantification (`--forward-prob 0`), DESeq2 differential expression (padj ≤ 0.01), BAM filtering (MAPQ 255, properly paired, primary alignments) and strand-specific coverage with bigWig conversion. The graph was generated from the input and output declarations in the node registry, and missing required inputs, broken links and port-type mismatches were checked at generation time. The graph was produced by `engine/scripts/generate_case_study_workflows.py` rather than drawn by hand in the editor; that it can be loaded and run from the editor was checked by the UI-format run of E2 (Section S1.8).

The graph differs from the paper in four main ways. STAR, which RSEM called directly in the paper, is a separate node with the STAR parameters defined in the RSEM source. `genomeSAindexNbases` of the STAR index was set to 8 for the reduced reference. The paper's "DESeq2 normalisation factors" were interpreted as the reciprocal of the size factors. bedGraphToBigWig replaced wigToBigWig. The workflow file records these four together with coordinate sorting of the STAR genome BAM and the DESeq2 version (Section S1.3), six items in all.

## S1.3 Execution equivalence (E1)

The same input was run in two ways. Path A ran the graph through the ComfyUI job queue; path B ran the same commands directly from shell and R scripts written from the processing steps recorded in GEO. These scripts were not copied from path A's command logs; they were written separately from the node code and matched only its output-directory layout and thread counts. The DESeq2 analysis was likewise run from an R script separate from the node's R code. Both paths called the same executables from a directory containing only the original tool versions (cutadapt 1.9.1, STAR 2.5.2a, RSEM 1.3.0, DESeq2 1.12.4); DESeq2 1.12.3, used in the paper, has no installable build, so 1.12.4 was used. In path A, the command and executable path of every node run were recorded in `commands.jsonl` , and we confirmed that every node called the executables in this directory.

Comparison items and tolerances were fixed before execution (Table S1.1). A DESeq2 missing value (NA) counted as a match only when both paths gave NA. BAM, bigWig and gzip files can differ byte-wise for identical content because of headers and compression, so file hashes were not used as criteria. To check that the comparison detects real differences, we ran the same graph with the latest tools of the distributed environment (cutadapt 5.2, STAR 2.7.11b, RSEM 1.3.3, DESeq2 1.50.2) and compared it with path A in the same way, as a positive control. The criteria were committed to the repository before each experiment was run (E1 and E2, `f2107f9`; E3, `7212227` and `4da5d55`; Salmon 2.8.0 repeat, `b385f22`).

To check the sensitivity of the comparison step by step, we added a single-parameter perturbation experiment after seeing the positive control. Under the conditions of E1 path A (original tool versions, a new ComfyUI process and an empty output directory per run), we ran seven workflows that each changed one input of one node, and compared each with E1 path A using the tolerances of Table S1.1 (Table S1.2). A perturbation passed if at least one item of a metric of the changed step exceeded the tolerance (detection) and every item of every metric independent of the changed node stayed within the tolerance (no false difference). These criteria were committed to the repository before the runs (`5e7a56d`). In addition, the bigWig files, which were not among the E1 comparison items, were converted back to bedGraph with UCSC bigWigToBedGraph 482 and compared interval by interval between the two paths.

## S1.4 Workflow reproducibility (E2)

The graph was saved as ComfyUI API-format (Supplementary Fig. S1B) and UI-format JSON, and their SHA-256 checksums were recorded. The API-format JSON was run three times, each time in a new ComfyUI process with an empty output directory; the UI-format JSON was loaded in the browser of a new process and run once. The outputs of each run were compared with E1 path A using the tolerances in Table S1.1, and the per-node command arguments were compared after replacing output paths with a common placeholder. In a supplementary test, the graph was restored from a PNG exported from the canvas with the workflow embedded and compared with the original JSON node by node, link by link and widget value by widget value; links were compared by source node, output name, target node and input name rather than by slot index.

## S1.5 Parallel execution (E3)

A workflow quantifying the eight GSE52778 samples with Salmon (Patro *et al.*, 2017) (Salmon index → `SalmonQuantReads`, two threads per sample, `--gcBias --seqBias` → tximport 1.38.2 (Soneson *et al.*, 2015) → DESeq2 1.50.2 with `~ cell + dex`) was run three times each with `max_parallel` = 1, 2, 4 and 8, each run in a new ComfyUI process with an empty output directory. Concurrency was judged from the start and end times in the per-sample run records: the maximum number of samples running at the same moment had to equal min(`max_parallel`, 8). Salmon read counts and TPM per transcript (relative tolerance 1e-5, absolute 5e-5), the gene count matrix (relative 1e-5, absolute 1e-4) and the DESeq2 results (relative and absolute 1e-4) were compared with repeat 1 at `max_parallel` = 1. Repeats 2 and 3 at `max_parallel` = 1 served as a baseline of run-to-run variation without parallelism. Criteria were fixed before execution; wall time and memory were recorded for reference. This experiment used Salmon 2.5.1 from the environment distributed at the time (the distributed environment now pins 2.8.0; the 2.5.1 environment can be rebuilt from `engine/envs/locks/salmon_2.5.1_linux-64.txt`).

After seeing the Salmon 2.5.1 results, we repeated the same design with only Salmon changed to 2.8.0. The Salmon 2.6.0 release notes state that `quant.sf` is byte-identical across runs and thread counts (https://github.com/COMBINE-lab/salmon/releases). For this repeat, byte identity of each sample's `quant.sf` (SHA-256) was added as a criterion, fixed before the repeat was run.

The other 15 parallel nodes were run on the four GSE110004 runs with `max_parallel` = 1 and 4, and their concurrency and main outputs were compared; BAM files were compared after removing headers and sorting records. This was a smoke test without criteria fixed in advance.

## S1.6 Computing environment

All experiments ran on one Ubuntu 20.04 server (two Intel Xeon Silver 4216 sockets, 32 cores and 64 threads, 1.5 TB memory). ComfyBIO nodes do not use the GPU, so ComfyUI (version 0.37.0, commit `b5cc883`) ran in CPU mode. STAR 2.5.2a and cutadapt 1.9.1 were installed from Bioconda (Grüning *et al.*, 2018), and RSEM 1.3.0 from its Bioconda build in a separate environment. DESeq2 1.12.4 is no longer installable from conda channels, so R 3.3.1 was built from source and DESeq2 installed from the Bioconductor 3.3 repository. SAMtools 1.24, BEDTools 2.31.1 and bedGraphToBigWig (UCSC 482), whose versions the paper does not state, were taken from the distributed environment and shared by both paths. The distributed environment files specify the latest tool versions. Node registration, input validation and error reporting were tested with `pytest` unit tests.

---

## S1.7 Execution equivalence (E1)

The graph ran to completion with the original tool versions (268.0 s). Across the nine metrics and 1,384 comparison items fixed before execution, all differences between the two paths were zero (Table S1.1). Both paths found four genes with padj ≤ 0.01, all decreased on Rap1 depletion.

**Table S1.1. Execution equivalence: comparison items, tolerances fixed before execution, and results (E1)**

| Output | Metric | Tolerance | Items | Max. difference | Value in path A |
| :--- | :--- | :--- | ---: | ---: | :--- |
| cutadapt | read pairs written | exact | 4 | 0 | 49,740–49,785 (99.48–99.57% of input) |
| STAR | uniquely mapped reads | exact | 4 | 0 | 41,555–43,104 (83.54–86.60% of trimmed) |
| STAR | multi-mapped reads | exact | 4 | 0 | 635–720 (1.28–1.45%) |
| RSEM | expected_count per gene | absolute 1e-2 | 496 | 0 | 124 genes × 4 runs; 152 items are 0 |
| RSEM | TPM per gene | relative 1e-5, absolute 5e-5 | 496 | 0 | |
| DESeq2 | log2 fold change | relative and absolute 1e-4 | 124 | 0 | 96 genes tested, 28 NA |
| DESeq2 | p-value | relative and absolute 1e-4 | 124 | 0 | |
| DESeq2 | padj | relative and absolute 1e-4 | 124 | 0 | 4 genes with padj ≤ 0.01 |
| coverage | strand-specific 1 kb bins | Pearson r ≥ 0.9999, max. difference ≤ 1e-6 | 8 | 0 | r = 1.0 per file |

In the positive control, 96 of 124 DESeq2 log2 fold changes (maximum difference 3.46), 60 p-values (0.052) and 2 padj values (0.014) exceeded the tolerances, and all 10 per-node command records differed (Fig. S1.1, positive control). cutadapt, STAR, RSEM and coverage values were unchanged across tool versions, and the latest tools also found four genes with padj ≤ 0.01.

All seven perturbations passed (Table S1.2). Every changed step showed items outside the tolerance, and every metric independent of the changed node differed by zero in all seven runs. The eight bigWig files had the same intervals (8,595–13,268 per file) and identical values in every interval in the two paths.

**Table S1.2. Sensitivity of the comparison to single-parameter perturbations**

| Perturbation | Node | Changed input (E1 → perturbed) | Items outside tolerance (metrics of the changed step) | Items outside tolerance (independent metrics) |
| :--- | :--- | :--- | :--- | ---: |
| P1 | Cutadapt | `minimum_length` 25 → 30 | read pairs written 4/4 | 0 |
| P2 | STARAlignReads | `--outFilterMultimapNmax` 20 → 1 | multi-mapped reads 4/4 | 0 |
| P2b | STARAlignReads | `--outFilterMismatchNoverLmax` 0.04 → 0.01 | uniquely mapped reads 4/4 | 0 |
| P3 | RSEMCalculateExpression | `strandedness` reverse → none | expected_count 144/496, TPM 383/496 | 0 |
| P4 | BedtoolsGenomeCoverage | `split_blocks` True → False | coverage 8/8 | 0 |
| P5 | DESeq2 | `fit_type` parametric → mean | log2 fold change 95/124, p-value 96/124, padj 96/124 | 0 |
| P6 | SamtoolsView | `min_mapq` 255 → 0 | coverage 8/8 | 0 |

## S1.8 Workflow reproducibility (E2)

All three runs of the API-format JSON completed (268.1–280.1 s), and each matched E1 path A on all 1,384 items with zero difference (Fig. S1.1). There were 10 per-node command records (the two bigWig nodes, for the forward and reverse strands, write to the same record file). Runs 2 and 3 matched the original run in all 10, and run 1 in 9 of 10. In the remaining one (`BedGraphToBigWig`), the two independent bigWig nodes ran in the opposite order to the original run, so the same eight commands were recorded in a different order; ignoring line order, the record matched. The run of the UI-format JSON loaded in the browser (257.2 s) also matched on all 1,384 items, and all 10 command records matched the original run. The graph restored from the PNG matched the original JSON in all 17 nodes, 20 links and the widget values of the 11 analysis nodes; the only differences were display values of the six preview nodes, which do not take part in computation.

![Fig. S1.1. Rerunning the saved workflow](figures/fig2_reproducibility.png)
*Fig. S1.1. Rerunning the saved workflow (E2). The saved API-format workflow JSON was run three times, each in a new ComfyUI process with an empty output directory, and compared with the original run (E1 path A) per metric fixed before execution. Each cell gives items within tolerance / items compared; in N/N cells every difference was exactly zero. The 9/10 command records in rerun 1 differ only in the execution order of the two bigWig nodes. The positive control is the same graph run with the latest tool versions and shows that the comparison detects real differences. For the positive control, DESeq2 metrics exclude the 28 genes that were NA in both runs.*

## S1.9 Parallel execution (E3)

In all 24 runs with both Salmon versions, the maximum number of samples running at once equalled the setting (1, 2, 4 or 8; Supplementary Fig. S2 shows repeat 1 with Salmon 2.8.0).

![Fig. S1.2. Concurrent sample execution within one node](figures/fig3_parallel.png)
*Fig. S1.2. Concurrent sample execution within one node (E3, Salmon 2.8.0). The eight GSE52778 samples were quantified by the SalmonQuantReads node (two threads per sample) three times each at `max_parallel` = 1, 2, 4 and 8. (A) Wall time of the whole workflow (mean ± SD of three runs; light dots, individual runs). The dashed line is ideal scaling (time at `max_parallel` = 1 divided by n). (B) Peak memory of ComfyUI and its subprocesses. The Salmon index is small because the reference holds only protein-coding transcripts; memory is larger with full references or STAR. (C) Outputs compared with repeat 1 at `max_parallel` = 1. Each cell gives items within tolerance / items compared (lowest of the runs); every difference was exactly zero. The first row counts `quant.sf` files with identical SHA-256.*

The Salmon 2.5.1 outputs did not meet the criteria fixed before execution. In the nine parallel runs, 6.8–7.9% of transcript read counts (754,920 items) exceeded the tolerance, but so did 6.7–7.2% in the two sequential repeats without parallelism (Supplementary Fig. S3). The maximum per-transcript differences were of similar size (107.7–123.1 reads for sequential repeats, 59.3–153.7 reads for parallel runs). Because sequential runs already differed this much, equality of parallel and sequential execution could not be judged with Salmon 2.5.1.

With Salmon 2.8.0, all 11 comparisons met the criteria. Differences in transcript read counts and TPM (754,920 items each), the gene count matrix (165,144 items) and the DESeq2 results (20,643 genes) were all zero, and `quant.sf` was byte-identical in all 88 sample comparisons (Fig. S1.2C). Wall time was 1,698.4 ± 18.9 s, 884.8 ± 1.6 s, 506.6 ± 3.4 s and 325.5 ± 4.8 s at `max_parallel` = 1, 2, 4 and 8, a 5.2-fold reduction at 8 (an indicative value measured on a shared server; `max_parallel` = 1 used 2 threads in total and 8 used 16, so this is not a comparison at equal total threads); peak memory of ComfyUI and its subprocesses was 5.0 GiB (Fig. S1.2A, B).

In the `~ cell + dex` analysis of repeat 1 at `max_parallel` = 1 with Salmon 2.5.1, 533 genes had padj < 0.05 (345 increased), and the known dexamethasone-responsive genes DUSP1, FKBP5, KLF15, TSC22D3, PER1 and ZBTB16 were all increased (Supplementary Table S4).

All 15 other parallel nodes ran the configured number of samples concurrently (1 or 4), and 14 produced identical main outputs (Supplementary Table S5). For STAR, the genome BAM was identical, but the representative alignment of some multi-mapping reads in the transcriptome BAM differed. With one thread per sample the outputs were identical in both modes and both repeats, so the difference comes from multithreaded STAR execution.

## S1.10 Limitations

This study has limitations. First, E1 and E2 used 50,000 read pairs per run and a chromosome I reference, so they show a rerun of the published procedure rather than a reproduction of the genome-wide results. Second, the Salmon 2.8.0 repeat was added after the Salmon 2.5.1 results were seen, and the other 15 parallel nodes underwent only a smoke test on reduced input. Peak memory rose at `max_parallel` = 8 (Fig. S1.2B), so `max_parallel` should be set according to server memory. Third, task-level parallelism across different nodes and integration with distributed schedulers such as SLURM are not supported. Fourth, workflows are described in ComfyUI-specific JSON, and conversion to CWL or WDL is not supported. Fifth, the cache checks only file modification time and size, so an input whose content changes while both stay the same is not detected. Sixth, the nodes are LLM-generated code, and their verification is limited to the parameters used by the workflows in this study and to reduced input; behaviour under other parameter combinations must be checked with the same kind of comparison. Seventh, all experiments ran on one Linux server; other operating systems and CPU architectures were not evaluated. Because ComfyBIO only wraps the tools, the report that the same tool can give different numerical results on different operating systems (Di Tommaso *et al.*, 2017) applies unchanged.

---

Cited works are listed in the References of the main text.
