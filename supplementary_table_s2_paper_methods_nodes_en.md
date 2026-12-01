# Supplementary Table S2. Steps of the published GSE110004 Methods and the corresponding ComfyBIO nodes

| Published step | Published command and parameters | ComfyBIO node | Value set in the workflow |
| :--- | :--- | :--- | :--- |
| Adapter and quality trimming | cutadapt 1.9.1 `--minimum-length=25 --quality-cutoff=20 -a/-A AGATCGGAAGAGC` | `Cutadapt` | Same as the published values |
| Reference preparation | `rsem-prepare-reference` (including the STAR index) | `STARGenomeGenerate`, `RSEMPrepareReference` | Same FASTA and GTF, `sjdbOverhang 100` |
| Alignment | STAR 2.5.2a called by RSEM 1.3.0 | `STARAlignReads` | All parameters that RSEM `--star` passes to STAR, no two-pass mode, `TranscriptomeSAM` |
| Quantification | RSEM 1.3.0 `--forward-prob 0` | `RSEMCalculateExpression` | `strandedness=reverse` |
| Gene count matrix | RSEM gene-level results | `Tximport` (Soneson et al., 2015) | RSEM `expected_count`, `countsFromAbundance=no` |
| Differential expression | DESeq2 1.12.3, padj ≤ 0.01 | `DESeq2` | Reference `WT`, comparison `RAP1_IAA_30M`, `alpha=0.01` |
| BAM filtering | BamTools filter (MAPQ 255, properly paired, primary alignments) | `SamtoolsView` | `-q 255 -f 3 -F 268` |
| Strand-specific coverage | genomeCoverageBed `-bg -split -du -strand -scale` | `BedtoolsGenomeCoverage` | Strands separated, antisense (`+`) negated, reciprocal of the DESeq2 size factors linked by sample name |
| bigWig conversion | wigToBigWig `-clip` | `BedGraphToBigWig` | Chromosome sizes from `chrNameLength.txt` of the STAR index |

The graph differs from the published Methods as follows. In the paper, RSEM called STAR directly; in this graph, the STAR parameters defined in the RSEM 1.3.0 source were set unchanged on the STAR node, and its transcriptome BAM was passed to the RSEM node. The STAR genome BAM was sorted by coordinate. `genomeSAindexNbases` was set to 8 for the reduced reference (230 kb). The paper's "DESeq2 normalisation factors" were interpreted as the reciprocal of the size factors. bedGraphToBigWig was used instead of wigToBigWig for bigWig conversion. DESeq2 1.12.3, used in the paper, is not available from bioconda, so the closest release, 1.12.4, was used. These six differences are recorded in `extra.benchmark.deviations` of the workflow file.
