# Supplementary Table S2. Complete catalog of all 215 ComfyBIO nodes across 14 functional modules

| Functional Module | Node Class | Display Name | Wrapped Tool / Runtime | Default Conda Environment | Used in Workflows (of 62) |
| --- | --- | --- | --- | --- | ---: |
| Inputs & Workspace | `ProjectWorkspace` | Project Workspace & Resource Guard | `Python (stdlib)` | None (host Python) | 0 |
| Inputs & Workspace | `ReferenceBundle` | Reference Bundle & tx2gene Provider | `Python (stdlib)` | None (host Python) | 24 |
| Inputs & Workspace | `SampleSheet` | SampleSheet: Validate Sheet & Sample Pairs | `Python (stdlib)` | None (host Python) | 2 |
| Read Preprocessing | `AdapterRemoval` | AdapterRemoval: Trim & Collapse Reads | `AdapterRemoval, adapterremoval` | `nfcore_eager` | 2 |
| Read Preprocessing | `BBDuk` | BBTools BBDuk: Adapter & Quality Trim | `bbduk.sh` | `nfcore_fastqrepair` | 0 |
| Read Preprocessing | `BBRepair` | BBTools Repair: Fix Paired FASTQ | `repair.sh` | `nfcore_fastqrepair` | 1 |
| Read Preprocessing | `BBSplit` | BBTools BBSplit: Contaminant Split | `bbsplit.sh` | `nfcore_detaxizer` | 1 |
| Read Preprocessing | `CatFastq` | CatFastq: Concatenate Lane FASTQs | `Python (stdlib)` | None (host Python) | 0 |
| Read Preprocessing | `Cutadapt` | cutadapt: Trim Adapters and Quality | `cutadapt` | `bulk_rna_seq` | 7 |
| Read Preprocessing | `Fastp` | fastp: Trim and QC Reads | `fastp` | `bulk_rna_seq` | 24 |
| Read Preprocessing | `InSilicoSeqSimulate` | InSilicoSeq: Simulate Metagenomic Reads | `iss` | `nfcore_readsimulator` | 1 |
| Read Preprocessing | `Porechop` | Porechop: Trim Nanopore Adapters | `porechop` | `nfcore_nanoseq` | 8 |
| Read Preprocessing | `SeqKitFilter` | SeqKit: Filter Sequences by Length/Quality | `seqkit` | `nfcore_genomeqc` | 0 |
| Read Preprocessing | `SeqKitStats` | SeqKit: Sequence Statistics | `seqkit` | `nfcore_genomeqc` | 11 |
| Read Preprocessing | `SortMeRNA` | SortMeRNA: Filter Ribosomal RNA | `sortmerna` | `nfcore_rnaseq` | 2 |
| Read Preprocessing | `TrimGalore` | Trim Galore: Trim Adapters and Quality | `trim_galore` | `rnaseq_aligners` | 8 |
| Read Preprocessing | `Trimmomatic` | Trimmomatic: Trim Reads (SE/PE) | `trimmomatic` | `bulk_rna_seq` | 0 |
| Read Preprocessing | `UmiToolsDedup` | UMI-tools: Deduplicate BAM | `umi_tools` | `nfcore_clipseq` | 1 |
| Read Preprocessing | `UmiToolsExtract` | UMI-tools: Extract UMI Barcodes | `umi_tools` | `nfcore_clipseq` | 2 |
| Read Preprocessing | `WgsimSimulate` | wgsim: Simulate WGS Reads | `wgsim` | `nfcore_readsimulator` | 0 |
| Quality Control | `DupRadar` | dupRadar: Duplication Rate QC | `Rscript (bioconductor-dupradar)` | `nfcore_rnaseq` | 0 |
| Quality Control | `FastQC` | FastQC: Sequence Quality Control | `fastqc` | `nfcore_seqinspector` | 7 |
| Quality Control | `InferStrandedness` | InferStrandedness: Detect Library Strandedness | `infer_experiment.py` | `bulk_rna_seq` | 0 |
| Quality Control | `MiRTraceQC` | miRTrace: Small RNA QC | `mirtrace` | `nfcore_smrnaseq` | 1 |
| Quality Control | `Mosdepth` | mosdepth: Sequencing Depth QC | `mosdepth` | `nfcore_sarek` | 5 |
| Quality Control | `MultiQC` | MultiQC: Aggregate QC Reports | `multiqc` | `nfcore_seqinspector` | 4 |
| Quality Control | `Preseq` | preseq: Extrapolate library complexity | `preseq` | `preseq` | 1 |
| Quality Control | `QualimapBamQC` | Qualimap: BAM QC | `qualimap` | `nfcore_rnaseq` | 0 |
| Quality Control | `QualimapRNASeq` | Qualimap: RNA-seq QC | `qualimap, samtools` | `nfcore_rnaseq, bulk_rna_seq` | 0 |
| Quality Control | `RSeQCInferExperiment` | RSeQC: Infer experiment | `infer_experiment.py` | `bulk_rna_seq` | 0 |
| Sequence Alignment | `Bowtie2Align` | Bowtie2: Align Reads | `bowtie2` | `rnaseq_aligners` | 6 |
| Sequence Alignment | `Bowtie2Build` | Bowtie2: Build Reference Index | `bowtie2-build` | `rnaseq_aligners` | 6 |
| Sequence Alignment | `BowtieAlign` | Bowtie: Align Short Reads | `bowtie` | `nfcore_smrnaseq` | 1 |
| Sequence Alignment | `BowtieBuild` | Bowtie: Build Genome Index | `bowtie-build` | `nfcore_smrnaseq` | 1 |
| Sequence Alignment | `BwaIndex` | BWA: Build Reference Index | `bwa` | `nfcore_sarek` | 3 |
| Sequence Alignment | `BwaMem` | BWA-MEM: Align Reads | `bwa` | `nfcore_sarek` | 3 |
| Sequence Alignment | `BwaMem2Align` | BWA-MEM2: Align Reads | `samtools, bwa-mem2` | `bulk_rna_seq, rnaseq_aligners` | 7 |
| Sequence Alignment | `BwaMem2Index` | BWA-MEM2: Build Reference Index | `bwa-mem2` | `rnaseq_aligners` | 7 |
| Sequence Alignment | `ClustalOmegaAlign` | Clustal Omega: Multiple Sequence Alignment | `clustalo` | `nfcore_multiplesequencealign` | 0 |
| Sequence Alignment | `ConcatenateMultiFasta` | Concatenate Multi-Sample FASTA | `Python (stdlib)` | None (host Python) | 1 |
| Sequence Alignment | `HISAT2Align` | HISAT2: Align RNA-seq Reads | `hisat2` | `rnaseq_aligners` | 1 |
| Sequence Alignment | `HISAT2Build` | HISAT2: Build Genome Index | `hisat2-build` | `rnaseq_aligners` | 1 |
| Sequence Alignment | `LastAl` | LAST: Pairwise Genome Alignment | `lastal` | `nfcore_pairgenomealign` | 1 |
| Sequence Alignment | `LastDb` | LAST: Build Genome Index | `lastdb` | `nfcore_pairgenomealign` | 1 |
| Sequence Alignment | `MafftAlign` | MAFFT: Multiple Sequence Alignment | `mafft` | `nfcore_multiplesequencealign` | 5 |
| Sequence Alignment | `Minimap2Align` | minimap2: Align Long/Short Reads | `minimap2` | `nfcore_nanoseq` | 8 |
| Sequence Alignment | `Minimap2Index` | minimap2: Build Index | `minimap2` | `nfcore_nanoseq` | 0 |
| Sequence Alignment | `STARAlignReads` | STAR: Align RNA-seq Reads | `STAR` | `bulk_rna_seq` | 5 |
| Sequence Alignment | `STARGenomeGenerate` | STAR: Generate Genome Index | `STAR` | `bulk_rna_seq` | 5 |
| Alignment Processing | `BamtoolsFilter` | BamTools: Filter Alignments | `bamtools` | `nfcore_chipseq` | 0 |
| Alignment Processing | `BamtoolsStats` | BamTools: Alignment Statistics | `bamtools` | `nfcore_chipseq` | 0 |
| Alignment Processing | `BedGraphToBigWig` | bedGraphToBigWig: Indexed Coverage Tracks | `bedGraphToBigWig` | `bulk_rna_seq` | 0 |
| Alignment Processing | `BedtoolsGenomeCoverage` | bedtools genomecov: Genome Coverage | `bedtools` | `bulk_rna_seq` | 4 |
| Alignment Processing | `DeepToolsBamCoverage` | deepTools: BAM to BigWig Coverage | `bamCoverage` | `nfcore_atacseq` | 4 |
| Alignment Processing | `DeepToolsComputeMatrix` | deepTools: Compute Signal Matrix | `computeMatrix` | `nfcore_atacseq` | 0 |
| Alignment Processing | `PicardCollectMultipleMetrics` | Picard: Collect Multiple Metrics | `picard` | `nfcore_sarek` | 1 |
| Alignment Processing | `PicardMarkDuplicates` | Picard: Mark Duplicates | `samtools, picard` | `bulk_rna_seq, nfcore_sarek` | 9 |
| Alignment Processing | `SamtoolsConsensus` | samtools: Call Consensus FASTA | `samtools` | `bulk_rna_seq` | 0 |
| Alignment Processing | `SamtoolsFastq` | samtools: Extract FASTQ from BAM | `samtools` | `bulk_rna_seq` | 1 |
| Alignment Processing | `SamtoolsIndex` | samtools: Index BAM/CRAM | `samtools` | `bulk_rna_seq` | 28 |
| Alignment Processing | `SamtoolsMarkdup` | samtools: Mark Duplicates | `samtools` | `bulk_rna_seq` | 0 |
| Alignment Processing | `SamtoolsSort` | samtools: Sort Alignments | `samtools` | `bulk_rna_seq` | 23 |
| Alignment Processing | `SamtoolsStats` | samtools: Alignment Stats & Flagstat | `samtools` | `bulk_rna_seq` | 30 |
| Alignment Processing | `SamtoolsView` | samtools: Filter and Convert Alignments | `samtools` | `bulk_rna_seq` | 2 |
| Quantification | `ArribaFusion` | Arriba: Detect Gene Fusions | `arriba` | `nfcore_rnafusion` | 1 |
| Quantification | `BedgraphToCtss` | BedGraph to Paraclu CTSS Table | `Python (stdlib)` | None (host Python) | 1 |
| Quantification | `FeatureCounts` | featureCounts: Count Mapped Reads | `featureCounts` | `nfcore_rnaseq` | 2 |
| Quantification | `FusionReport` | fusion-report: Summarize RNA Fusions | `fusion_report` | `nfcore_rnafusion` | 1 |
| Quantification | `GtfToTx2Gene` | GTF to tx2gene & Gene Annotation Table | `Python (stdlib)` | None (host Python) | 1 |
| Quantification | `KallistoH5Dump` | kallisto: Convert HDF5 to TSV | `kallisto` | `rnaseq_aligners` | 0 |
| Quantification | `KallistoIndex` | kallisto: Build Transcriptome Index | `kallisto` | `rnaseq_aligners` | 0 |
| Quantification | `KallistoQuant` | kallisto: Quantify Reads | `kallisto` | `rnaseq_aligners` | 0 |
| Quantification | `MiRDeep2` | miRDeep2: Discover & Quantify miRNAs | `miRDeep2.pl` | `nfcore_smrnaseq` | 0 |
| Quantification | `MirtopQuant` | mirtop: Standardized miRNA/isomiR GFF | `mirtop` | `nfcore_smrnaseq` | 1 |
| Quantification | `ParacluCluster` | Paraclu: CAGE Tag Clustering | `paraclu` | `nfcore_cageseq` | 1 |
| Quantification | `PureClipPeak` | PureCLIP: CLIP-seq Crosslink Peak Calling | `pureclip` | `nfcore_clipseq` | 1 |
| Quantification | `RSEMCalculateExpression` | RSEM: Calculate Expression | `rsem-calculate-expression` | `bulk_rna_seq` | 0 |
| Quantification | `RSEMPrepareReference` | RSEM: Prepare Reference | `rsem-prepare-reference` | `bulk_rna_seq` | 0 |
| Quantification | `RiboTishPredict` | Ribo-TISH: Predict Ribo-seq ORFs | `ribotish` | `nfcore_riboseq` | 1 |
| Quantification | `SalmonIndex` | Salmon: Build Transcriptome Index | `salmon` | `bulk_rna_seq` | 4 |
| Quantification | `SalmonQuantReads` | Salmon: Quantify Reads | `salmon` | `bulk_rna_seq` | 4 |
| Quantification | `SeqCluster` | seqcluster: Small RNA Cluster Analysis | `seqcluster` | `nfcore_smrnaseq` | 0 |
| Quantification | `SlamdunkAll` | SLAM-DUNK: Nascent RNA 4sU Quantification | `slamdunk` | `nfcore_slamseq` | 1 |
| Quantification | `StringTie` | StringTie: Assemble and Quantify Transcripts | `stringtie` | `rnaseq_aligners` | 1 |
| Quantification | `StringTieMerge` | StringTie: Merge Transcript Annotations | `stringtie` | `rnaseq_aligners` | 0 |
| Quantification | `Suppa2Events` | SUPPA2: Alternative Splicing PSI | `suppa.py` | `nfcore_rnasplice` | 1 |
| Quantification | `Tximport` | tximport: Import Count and TPM Matrices | `Rscript (bioconductor-tximport)` | `bulk_rna_seq` | 3 |
| Differential Expression | `DESeq2` | DESeq2: Differential Expression | `Rscript (bioconductor-deseq2)` | `bulk_rna_seq` | 3 |
| Differential Expression | `DEXSeqExonUsage` | DEXSeq: Differential Exon Usage | `Rscript (bioconductor-dexseq)` | `nfcore_rnasplice` | 0 |
| Differential Expression | `EdgeRDifferential` | edgeR: Differential Expression | `Rscript (bioconductor-edger)` | `nfcore_differentialabundance` | 0 |
| Differential Expression | `GSEAPathway` | GSEApy: Pathway Enrichment | `gseapy` | `nfcore_differentialabundance` | 1 |
| Differential Expression | `GeneIdMapper` | Gene ID Mapper (Ensembl -> Symbol) | `Python (stdlib)` | None (host Python) | 1 |
| Variant Calling | `BcftoolsCall` | BCFtools: Call Variants | `bcftools` | `nfcore_sarek` | 5 |
| Variant Calling | `BcftoolsConsensus` | BCFtools: Generate Consensus FASTA | `bcftools` | `nfcore_sarek` | 3 |
| Variant Calling | `BcftoolsFilter` | BCFtools: Filter Variants | `bcftools` | `nfcore_sarek` | 0 |
| Variant Calling | `BcftoolsMpileup` | BCFtools: Pileup Alignments | `bcftools` | `nfcore_sarek` | 5 |
| Variant Calling | `BcftoolsNorm` | BCFtools: Normalize VCF | `bcftools` | `nfcore_sarek` | 4 |
| Variant Calling | `BcftoolsStats` | BCFtools: VCF Statistics | `bcftools` | `nfcore_sarek` | 8 |
| Variant Calling | `CuteSV` | cuteSV: Long-Read SV Calling | `cuteSV` | `nfcore_nanoseq` | 0 |
| Variant Calling | `GatkApplyBQSR` | GATK4: ApplyBQSR | `gatk` | `nfcore_sarek` | 0 |
| Variant Calling | `GatkBaseRecalibrator` | GATK4: BaseRecalibrator | `gatk` | `nfcore_sarek` | 0 |
| Variant Calling | `GatkFilterMutectCalls` | GATK4: FilterMutectCalls | `gatk` | `nfcore_sarek` | 1 |
| Variant Calling | `GatkHaplotypeCaller` | GATK4: HaplotypeCaller | `gatk` | `nfcore_sarek` | 2 |
| Variant Calling | `GatkMarkDuplicates` | GATK4: MarkDuplicates | `gatk, samtools` | `nfcore_sarek, bulk_rna_seq` | 3 |
| Variant Calling | `GatkMutect2` | GATK4: Mutect2 Somatic Calling | `gatk, samtools` | `nfcore_sarek, bulk_rna_seq` | 1 |
| Variant Calling | `GatkSplitNCigarReads` | GATK4: SplitNCigarReads | `gatk` | `nfcore_sarek` | 1 |
| Variant Calling | `GatkVariantFiltration` | GATK4: VariantFiltration | `gatk` | `nfcore_sarek` | 2 |
| Variant Calling | `IvarConsensus` | iVar: Generate Consensus FASTA | `ivar, samtools` | `nfcore_viralrecon, bulk_rna_seq` | 1 |
| Variant Calling | `IvarTrim` | iVar: Trim Amplicon Primers | `ivar` | `nfcore_viralrecon` | 1 |
| Variant Calling | `IvarVariants` | iVar: Call Intrahost Variants | `ivar, samtools` | `nfcore_viralrecon, bulk_rna_seq` | 1 |
| Variant Calling | `MapDamage2` | mapDamage2: Ancient DNA Damage Profiling | `mapDamage` | `nfcore_eager` | 2 |
| Variant Calling | `Sniffles2SV` | Sniffles2: Long-Read SV Calling | `sniffles` | `nfcore_nanoseq` | 1 |
| Variant Calling | `SnpEffAnnotate` | SnpEff: Annotate Variants | `snpEff` | `nfcore_sarek` | 0 |
| Variant Calling | `SnpSiftFilter` | SnpSift: Filter Annotated Variants | `SnpSift` | `nfcore_sarek` | 0 |
| Variant Calling | `StrelkaGermline` | Strelka2: Germline Variant Calling | `configureStrelkaGermlineWorkflow.py` | `strelka` | 0 |
| Variant Calling | `StrelkaSomatic` | Strelka2: Somatic Variant Calling | `configureStrelkaSomaticWorkflow.py` | `strelka` | 0 |
| Epigenomics | `BismarkAlign` | Bismark: Align Bisulfite Reads | `bismark` | `nfcore_methylseq` | 2 |
| Epigenomics | `BismarkDeduplicate` | Bismark: Deduplicate Alignments | `deduplicate_bismark` | `nfcore_methylseq` | 1 |
| Epigenomics | `BismarkGenomePreparation` | Bismark: Prepare Bisulfite Genome | `bismark_genome_preparation` | `nfcore_methylseq` | 2 |
| Epigenomics | `BismarkMethylationExtractor` | Bismark: Extract Methylation Calls | `bismark_methylation_extractor` | `nfcore_methylseq` | 2 |
| Epigenomics | `CRISPresso2` | CRISPResso2: Genome Editing Quantification | `CRISPResso` | `nfcore_crisprseq` | 1 |
| Epigenomics | `ChromosightDetect` | Chromosight: Detect Chromatin Loops | `chromosight` | `nfcore_hic` | 1 |
| Epigenomics | `CoolerBalance` | cooler: ICE Matrix Balancing | `cooler` | `nfcore_hic` | 2 |
| Epigenomics | `CoolerCload` | cooler: Build Contact Matrix | `cooler` | `nfcore_hic` | 2 |
| Epigenomics | `CooltoolsInsulation` | cooltools: TAD Insulation Scores | `cooltools` | `nfcore_hic` | 1 |
| Epigenomics | `DanposDpos` | DANPOS: Nucleosome Positioning | `danpos.py` | `nfcore_mnaseseq` | 1 |
| Epigenomics | `HomerAnnotatePeaks` | HOMER: Annotate Peaks | `annotatePeaks.pl` | `nfcore_atacseq` | 3 |
| Epigenomics | `HomerFindMotifsGenome` | HOMER: Motif Discovery | `findMotifsGenome.pl` | `nfcore_atacseq` | 0 |
| Epigenomics | `HomerFindPeaks` | HOMER: Find Peaks | `findPeaks` | `nfcore_atacseq` | 1 |
| Epigenomics | `HomerMakeTagDirectory` | HOMER: Make Tag Directory | `makeTagDirectory` | `nfcore_atacseq` | 1 |
| Epigenomics | `MACS3Callpeak` | MACS3: Call Chromatin Peaks | `macs3` | `nfcore_atacseq` | 3 |
| Epigenomics | `MageckCount` | MAGeCK: Count sgRNAs from FASTQ | `mageck` | `nfcore_crisprseq` | 1 |
| Epigenomics | `MageckTest` | MAGeCK: CRISPR Pooled Screen Analysis | `mageck` | `nfcore_crisprseq` | 1 |
| Epigenomics | `MethylDackelExtract` | MethylDackel: Extract Methylation | `MethylDackel` | `nfcore_methylseq` | 0 |
| Epigenomics | `PairtoolsParseSort` | pairtools: Parse & Sort Hi-C Pairs | `pairtools` | `nfcore_hic` | 2 |
| Epigenomics | `SEACRCallpeak` | SEACR: CUT&RUN / CUT&Tag Peak Calling | `SEACR_1.3.sh` | `nfcore_cutandrun` | 1 |
| Genome Assembly | `AbacasOrder` | ABACAS: Order Contigs Against Reference | `abacas.pl` | `nfcore_viralrecon` | 0 |
| Genome Assembly | `BaktaAnnotate` | Bakta: Annotate Bacterial Genome | `bakta` | `nfcore_funcscan` | 0 |
| Genome Assembly | `BuscoAssess` | BUSCO: Assembly Completeness | `busco` | `nfcore_genomeqc` | 6 |
| Genome Assembly | `FlyeAssemble` | Flye: Long-Read Genome Assembly | `flye` | `nfcore_genomeassembler` | 3 |
| Genome Assembly | `HifiasmAssemble` | Hifiasm: HiFi/ONT Assembly | `hifiasm` | `nfcore_genomeassembler` | 1 |
| Genome Assembly | `MedakaConsensus` | Medaka: ONT Consensus Polishing | `medaka_consensus` | `nfcore_genomeassembler` | 0 |
| Genome Assembly | `MegahitAssemble` | MEGAHIT: Metagenome Assembly | `megahit` | `nfcore_mag` | 2 |
| Genome Assembly | `MetaSpadesAssemble` | metaSPAdes: Metagenome Assembly | `metaspades.py` | `nfcore_mag` | 0 |
| Genome Assembly | `OdgiStats` | odgi: Pangenome Graph Statistics | `odgi` | `nfcore_pangenome` | 1 |
| Genome Assembly | `ProdigalPredict` | Prodigal: Predict Prokaryotic Genes | `prodigal` | `nfcore_mag` | 2 |
| Genome Assembly | `ProkkaAnnotate` | Prokka: Annotate Bacterial Genome | `prokka` | `nfcore_bacass` | 5 |
| Genome Assembly | `QuastQC` | QUAST: Assembly Quality Assessment | `quast.py` | `nfcore_genomeqc` | 11 |
| Genome Assembly | `RaconPolish` | Racon: Polish Long-Read Assembly | `racon` | `nfcore_genomeassembler` | 3 |
| Genome Assembly | `RnaSpadesAssemble` | rnaSPAdes: De Novo Transcriptome Assembly | `rnaspades.py` | `nfcore_denovotranscript` | 1 |
| Genome Assembly | `SeqwishInduce` | seqwish: Induce Pangenome Graph | `seqwish` | `nfcore_pangenome` | 1 |
| Genome Assembly | `ShovillAssemble` | Shovill: Bacterial Isolate Assembly | `shovill` | `nfcore_bacass` | 0 |
| Genome Assembly | `SmoothxgPolish` | smoothxg: Polish Pangenome Graph | `smoothxg` | `nfcore_pangenome` | 1 |
| Genome Assembly | `SpadesAssemble` | SPAdes: Genome Assembly | `spades.py` | `nfcore_bacass` | 0 |
| Genome Assembly | `TrinityAssemble` | Trinity: De Novo Transcriptome Assembly | `Trinity` | `nfcore_denovotranscript` | 0 |
| Genome Assembly | `UnicyclerAssemble` | Unicycler: Hybrid Bacterial Assembly | `unicycler` | `nfcore_bacass` | 1 |
| Genome Assembly | `WfmashAlign` | wfmash: All-to-All Pangenome Alignment | `wfmash` | `nfcore_pangenome` | 1 |
| Metagenomics | `AbricateScreen` | ABRicate: Resistance & Virulence Screen | `abricate` | `nfcore_funcscan` | 0 |
| Metagenomics | `AmpliseqDiversity` | Diversity: Alpha, Bray-Curtis Beta & PCoA | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `AmpliseqSummaryReport` | nf-core/ampliseq: HTML Summary Report | `Python (stdlib)` | None (host Python) | 4 |
| Metagenomics | `AmrFinderPlus` | AMRFinderPlus: AMR Gene Screening | `amrfinder` | `nfcore_funcscan` | 1 |
| Metagenomics | `BarrnaprRNA` | Barrnap: Predict Ribosomal RNA Genes | `barrnap` | `nfcore_ampliseq` | 3 |
| Metagenomics | `BrackenAbundance` | Bracken: Species Abundance Estimation | `bracken` | `nfcore_taxprofiler` | 2 |
| Metagenomics | `ChopperFilter` | Chopper: Long-Read Quality & Length Filter | `Python (stdlib)` | None (host Python) | 3 |
| Metagenomics | `Dada2AddSpecies` | DADA2: Add Exact Species & Annotations | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2Denoise` | DADA2: Denoise Amplicon ASVs (Legacy) | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 0 |
| Metagenomics | `Dada2Denoising` | DADA2: Denoise & Merge Pairs | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2Err` | DADA2: Learn Error Rates | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2FiltNTrim` | DADA2: Filter & Trim Reads | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2Merge` | DADA2: Merge ASVs & Long Counts | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2Quality` | DADA2: Quality Profile & Truncation | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2RmChimera` | DADA2: Remove Chimeras | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2Stats` | DADA2: Read Tracking Stats | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `Dada2Taxonomy` | DADA2: Assign Taxonomy | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `FastTreePhylogeny` | FastTree: Fast Approximate ML Tree | `FastTreeMP, FastTree` | `nfcore_multiplesequencealign` | 4 |
| Metagenomics | `FilterLenASV` | FilterLen: ASV Sequence Length Filter | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `FilterSSU` | Barrnap: Summarize & Filter SSU rRNA | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 3 |
| Metagenomics | `FreyjaDemix` | Freyja: Viral Variant Demixing | `freyja` | `nfcore_viralrecon` | 0 |
| Metagenomics | `HumannPathway` | HUMAnN: Functional Pathway Profiling | `humann` | `nfcore_funcprofiler` | 1 |
| Metagenomics | `IqTreePhylogeny` | IQ-TREE: Maximum-Likelihood Phylogeny | `iqtree2, iqtree` | `nfcore_bactmap` | 2 |
| Metagenomics | `ItsxCutASV` | ITSx: Extract Fungal ITS Subregions | `ITSx, Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 1 |
| Metagenomics | `Kraken2Classify` | Kraken2: Taxonomic Read Classification | `kraken2` | `nfcore_taxprofiler` | 3 |
| Metagenomics | `MashDist` | Mash: Pairwise MinHash Distance | `mash` | `nfcore_kmermaid` | 0 |
| Metagenomics | `MetaBat2Binning` | MetaBAT2: Metagenome Binning | `jgi_summarize_bam_contig_depths, metabat2` | `nfcore_mag` | 1 |
| Metagenomics | `MetaPhlAnProfile` | MetaPhlAn: Marker-Gene Microbiome Profiling | `metaphlan` | `nfcore_taxprofiler` | 1 |
| Metagenomics | `NextcladeClassify` | Nextclade: Viral Clade & Mutation Typing | `nextclade` | `nfcore_viralrecon` | 3 |
| Metagenomics | `PangolinLineage` | Pangolin: SARS-CoV-2 Lineage Typing | `pangolin` | `nfcore_viralrecon` | 0 |
| Metagenomics | `PhyloseqAnalyze` | phyloseq: Build Phyloseq Object & Summary | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics | `SourmashCompare` | sourmash: Compare Signatures | `sourmash` | `nfcore_kmermaid` | 1 |
| Metagenomics | `SourmashSketch` | sourmash: Sketch K-mer Signatures | `sourmash` | `nfcore_kmermaid` | 1 |
| Metagenomics | `SylphProfile` | sylph: Fast Metagenomic Taxonomic Profiling | `sylph` | `nfcore_taxprofiler` | 0 |
| Metagenomics | `TreeSummarizedExperimentBuild` | TreeSummarizedExperiment: Build R Object | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 0 |
| Single-Cell | `AlevinFryToH5ad` | alevin-fry: Convert Quant to H5AD | `python (anndata)` | `nfcore_scrnaseq` | 1 |
| Single-Cell | `AnnDataInspect` | AnnData: Inspect H5AD Dataset | `python (anndata)` | `nfcore_scrnaseq` | 1 |
| Single-Cell | `CellBenderRemoveBackground` | CellBender: Remove Ambient RNA | `cellbender` | `nfcore_scrnaseq` | 0 |
| Single-Cell | `CountsMatrixToH5ad` | Counts Matrix / IsoQuant: Convert to H5AD | `python (anndata)` | `nfcore_scrnaseq` | 1 |
| Single-Cell | `IsoQuantLongRead` | IsoQuant: Long-Read Isoform Quantification | `isoquant.py, isoquant` | `nfcore_isoseq, nfcore_scnanoseq` | 2 |
| Single-Cell | `ScanpyCluster` | Scanpy: PCA, UMAP & Leiden Clustering | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell | `ScanpyDoubletDetect` | Scanpy: Doublet Detection (Scrublet) | `python (scanpy)` | `nfcore_scrnaseq` | 0 |
| Single-Cell | `ScanpyIntegrate` | Scanpy: Batch Integration (Harmony/BBKNN) | `python (scanpy)` | `nfcore_scrnaseq` | 0 |
| Single-Cell | `ScanpyNormalize` | Scanpy: Normalize & HVGs | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell | `ScanpyQC` | Scanpy: Single-Cell QC & Filter | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell | `ScanpyRankGenes` | Scanpy: Rank Cluster Marker Genes | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell | `SimpleafIndex` | simpleaf: Build scRNA-seq Reference Index | `simpleaf` | `nfcore_scrnaseq` | 1 |
| Single-Cell | `SimpleafQuant` | simpleaf: Quantify Single-Cell RNA-seq | `simpleaf` | `nfcore_scrnaseq` | 1 |
| Structural & Comparative | `AutoDockVinaDock` | AutoDock Vina: Molecular Docking | `vina` | `vina` | 0 |
| Structural & Comparative | `BiopythonGCContent` | Biopython: GC Content | `python (biopython)` | `nfcore_multiplesequencealign` | 0 |
| Structural & Comparative | `BiopythonSeqFilter` | Biopython: Filter Sequences | `python (biopython)` | `nfcore_multiplesequencealign` | 0 |
| Structural & Comparative | `BiopythonSeqIOStats` | Biopython: Sequence Statistics | `python (biopython)` | `nfcore_multiplesequencealign` | 2 |
| Structural & Comparative | `BiopythonSeqTransform` | Biopython: Transform Sequences | `python (biopython)` | `nfcore_multiplesequencealign` | 0 |
| Structural & Comparative | `ColabFoldPredict` | ColabFold: AlphaFold2 Structure Prediction | `colabfold_batch` | `nfcore_proteinfold` | 1 |
| Structural & Comparative | `ESMFoldPredict` | ESMFold: Language-Model Structure Prediction | `esm-fold, python (fair-esm)` | `nfcore_proteinfold` | 0 |
| Visualization (Standby) | `DeepToolsPlotHeatmap` | deepTools: Plot Signal Heatmap | `plotHeatmap` | `nfcore_atacseq` | 0 |
| Visualization (Standby) | `DeepToolsPlotProfile` | deepTools: Plot Signal Profile | `plotProfile` | `nfcore_atacseq` | 0 |
| Visualization (Standby) | `SamplePCA` | Sample PCA & Distance QC | `Rscript (bioconductor-deseq2)` | `bulk_rna_seq` | 0 |

> **Footnote:** During workflow execution, ComfyBIO first resolves tools within the active workflow's Conda environment and falls back to the node's default Conda environment specification (`engine/envs/<env>.yaml`) when executed standalone or outside a workflow-bound environment. Nodes implemented purely in Python (`CatFastq`, `ChopperFilter`, `AmpliseqSummaryReport`) run directly in ComfyUI's host Python runtime without external binaries.
