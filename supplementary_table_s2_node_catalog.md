# 보충표 S2. 14개 기능 모듈별 ComfyBIO 215개 노드 전체 카탈로그

| 기능 모듈 | 노드 클래스 | 표시 이름 | 래핑 도구 / 런타임 | 기본 Conda 환경 | 사용 워크플로우 수 (62종 중) |
| --- | --- | --- | --- | --- | ---: |
| Inputs & Workspace (입력·워크스페이스) | `ProjectWorkspace` | Project Workspace & Resource Guard | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 0 |
| Inputs & Workspace (입력·워크스페이스) | `ReferenceBundle` | Reference Bundle & tx2gene Provider | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 24 |
| Inputs & Workspace (입력·워크스페이스) | `SampleSheet` | SampleSheet: Validate Sheet & Sample Pairs | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 2 |
| Read Preprocessing (리드 전처리) | `AdapterRemoval` | AdapterRemoval: Trim & Collapse Reads | `AdapterRemoval, adapterremoval` | `nfcore_eager` | 2 |
| Read Preprocessing (리드 전처리) | `BBDuk` | BBTools BBDuk: Adapter & Quality Trim | `bbduk.sh` | `nfcore_fastqrepair` | 0 |
| Read Preprocessing (리드 전처리) | `BBRepair` | BBTools Repair: Fix Paired FASTQ | `repair.sh` | `nfcore_fastqrepair` | 1 |
| Read Preprocessing (리드 전처리) | `BBSplit` | BBTools BBSplit: Contaminant Split | `bbsplit.sh` | `nfcore_detaxizer` | 1 |
| Read Preprocessing (리드 전처리) | `CatFastq` | CatFastq: Concatenate Lane FASTQs | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 0 |
| Read Preprocessing (리드 전처리) | `Cutadapt` | cutadapt: Trim Adapters and Quality | `cutadapt` | `bulk_rna_seq` | 7 |
| Read Preprocessing (리드 전처리) | `Fastp` | fastp: Trim and QC Reads | `fastp` | `bulk_rna_seq` | 24 |
| Read Preprocessing (리드 전처리) | `InSilicoSeqSimulate` | InSilicoSeq: Simulate Metagenomic Reads | `iss` | `nfcore_readsimulator` | 1 |
| Read Preprocessing (리드 전처리) | `Porechop` | Porechop: Trim Nanopore Adapters | `porechop` | `nfcore_nanoseq` | 8 |
| Read Preprocessing (리드 전처리) | `SeqKitFilter` | SeqKit: Filter Sequences by Length/Quality | `seqkit` | `nfcore_genomeqc` | 0 |
| Read Preprocessing (리드 전처리) | `SeqKitStats` | SeqKit: Sequence Statistics | `seqkit` | `nfcore_genomeqc` | 11 |
| Read Preprocessing (리드 전처리) | `SortMeRNA` | SortMeRNA: Filter Ribosomal RNA | `sortmerna` | `nfcore_rnaseq` | 2 |
| Read Preprocessing (리드 전처리) | `TrimGalore` | Trim Galore: Trim Adapters and Quality | `trim_galore` | `rnaseq_aligners` | 8 |
| Read Preprocessing (리드 전처리) | `Trimmomatic` | Trimmomatic: Trim Reads (SE/PE) | `trimmomatic` | `bulk_rna_seq` | 0 |
| Read Preprocessing (리드 전처리) | `UmiToolsDedup` | UMI-tools: Deduplicate BAM | `umi_tools` | `nfcore_clipseq` | 1 |
| Read Preprocessing (리드 전처리) | `UmiToolsExtract` | UMI-tools: Extract UMI Barcodes | `umi_tools` | `nfcore_clipseq` | 2 |
| Read Preprocessing (리드 전처리) | `WgsimSimulate` | wgsim: Simulate WGS Reads | `wgsim` | `nfcore_readsimulator` | 0 |
| Quality Control (품질 관리) | `DupRadar` | dupRadar: Duplication Rate QC | `Rscript (bioconductor-dupradar)` | `nfcore_rnaseq` | 0 |
| Quality Control (품질 관리) | `FastQC` | FastQC: Sequence Quality Control | `fastqc` | `nfcore_seqinspector` | 7 |
| Quality Control (품질 관리) | `InferStrandedness` | InferStrandedness: Detect Library Strandedness | `infer_experiment.py` | `bulk_rna_seq` | 0 |
| Quality Control (품질 관리) | `MiRTraceQC` | miRTrace: Small RNA QC | `mirtrace` | `nfcore_smrnaseq` | 1 |
| Quality Control (품질 관리) | `Mosdepth` | mosdepth: Sequencing Depth QC | `mosdepth` | `nfcore_sarek` | 5 |
| Quality Control (품질 관리) | `MultiQC` | MultiQC: Aggregate QC Reports | `multiqc` | `nfcore_seqinspector` | 4 |
| Quality Control (품질 관리) | `Preseq` | preseq: Extrapolate library complexity | `preseq` | `preseq` | 1 |
| Quality Control (품질 관리) | `QualimapBamQC` | Qualimap: BAM QC | `qualimap` | `nfcore_rnaseq` | 0 |
| Quality Control (품질 관리) | `QualimapRNASeq` | Qualimap: RNA-seq QC | `qualimap, samtools` | `nfcore_rnaseq, bulk_rna_seq` | 0 |
| Quality Control (품질 관리) | `RSeQCInferExperiment` | RSeQC: Infer experiment | `infer_experiment.py` | `bulk_rna_seq` | 0 |
| Sequence Alignment (서열 정렬) | `Bowtie2Align` | Bowtie2: Align Reads | `bowtie2` | `rnaseq_aligners` | 6 |
| Sequence Alignment (서열 정렬) | `Bowtie2Build` | Bowtie2: Build Reference Index | `bowtie2-build` | `rnaseq_aligners` | 6 |
| Sequence Alignment (서열 정렬) | `BowtieAlign` | Bowtie: Align Short Reads | `bowtie` | `nfcore_smrnaseq` | 1 |
| Sequence Alignment (서열 정렬) | `BowtieBuild` | Bowtie: Build Genome Index | `bowtie-build` | `nfcore_smrnaseq` | 1 |
| Sequence Alignment (서열 정렬) | `BwaIndex` | BWA: Build Reference Index | `bwa` | `nfcore_sarek` | 3 |
| Sequence Alignment (서열 정렬) | `BwaMem` | BWA-MEM: Align Reads | `bwa` | `nfcore_sarek` | 3 |
| Sequence Alignment (서열 정렬) | `BwaMem2Align` | BWA-MEM2: Align Reads | `samtools, bwa-mem2` | `bulk_rna_seq, rnaseq_aligners` | 7 |
| Sequence Alignment (서열 정렬) | `BwaMem2Index` | BWA-MEM2: Build Reference Index | `bwa-mem2` | `rnaseq_aligners` | 7 |
| Sequence Alignment (서열 정렬) | `ClustalOmegaAlign` | Clustal Omega: Multiple Sequence Alignment | `clustalo` | `nfcore_multiplesequencealign` | 0 |
| Sequence Alignment (서열 정렬) | `ConcatenateMultiFasta` | Concatenate Multi-Sample FASTA | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 1 |
| Sequence Alignment (서열 정렬) | `HISAT2Align` | HISAT2: Align RNA-seq Reads | `hisat2` | `rnaseq_aligners` | 1 |
| Sequence Alignment (서열 정렬) | `HISAT2Build` | HISAT2: Build Genome Index | `hisat2-build` | `rnaseq_aligners` | 1 |
| Sequence Alignment (서열 정렬) | `LastAl` | LAST: Pairwise Genome Alignment | `lastal` | `nfcore_pairgenomealign` | 1 |
| Sequence Alignment (서열 정렬) | `LastDb` | LAST: Build Genome Index | `lastdb` | `nfcore_pairgenomealign` | 1 |
| Sequence Alignment (서열 정렬) | `MafftAlign` | MAFFT: Multiple Sequence Alignment | `mafft` | `nfcore_multiplesequencealign` | 5 |
| Sequence Alignment (서열 정렬) | `Minimap2Align` | minimap2: Align Long/Short Reads | `minimap2` | `nfcore_nanoseq` | 8 |
| Sequence Alignment (서열 정렬) | `Minimap2Index` | minimap2: Build Index | `minimap2` | `nfcore_nanoseq` | 0 |
| Sequence Alignment (서열 정렬) | `STARAlignReads` | STAR: Align RNA-seq Reads | `STAR` | `bulk_rna_seq` | 5 |
| Sequence Alignment (서열 정렬) | `STARGenomeGenerate` | STAR: Generate Genome Index | `STAR` | `bulk_rna_seq` | 5 |
| Alignment Processing (정렬 후처리) | `BamtoolsFilter` | BamTools: Filter Alignments | `bamtools` | `nfcore_chipseq` | 0 |
| Alignment Processing (정렬 후처리) | `BamtoolsStats` | BamTools: Alignment Statistics | `bamtools` | `nfcore_chipseq` | 0 |
| Alignment Processing (정렬 후처리) | `BedGraphToBigWig` | bedGraphToBigWig: Indexed Coverage Tracks | `bedGraphToBigWig` | `bulk_rna_seq` | 0 |
| Alignment Processing (정렬 후처리) | `BedtoolsGenomeCoverage` | bedtools genomecov: Genome Coverage | `bedtools` | `bulk_rna_seq` | 4 |
| Alignment Processing (정렬 후처리) | `DeepToolsBamCoverage` | deepTools: BAM to BigWig Coverage | `bamCoverage` | `nfcore_atacseq` | 4 |
| Alignment Processing (정렬 후처리) | `DeepToolsComputeMatrix` | deepTools: Compute Signal Matrix | `computeMatrix` | `nfcore_atacseq` | 0 |
| Alignment Processing (정렬 후처리) | `PicardCollectMultipleMetrics` | Picard: Collect Multiple Metrics | `picard` | `nfcore_sarek` | 1 |
| Alignment Processing (정렬 후처리) | `PicardMarkDuplicates` | Picard: Mark Duplicates | `samtools, picard` | `bulk_rna_seq, nfcore_sarek` | 9 |
| Alignment Processing (정렬 후처리) | `SamtoolsConsensus` | samtools: Call Consensus FASTA | `samtools` | `bulk_rna_seq` | 0 |
| Alignment Processing (정렬 후처리) | `SamtoolsFastq` | samtools: Extract FASTQ from BAM | `samtools` | `bulk_rna_seq` | 1 |
| Alignment Processing (정렬 후처리) | `SamtoolsIndex` | samtools: Index BAM/CRAM | `samtools` | `bulk_rna_seq` | 28 |
| Alignment Processing (정렬 후처리) | `SamtoolsMarkdup` | samtools: Mark Duplicates | `samtools` | `bulk_rna_seq` | 0 |
| Alignment Processing (정렬 후처리) | `SamtoolsSort` | samtools: Sort Alignments | `samtools` | `bulk_rna_seq` | 23 |
| Alignment Processing (정렬 후처리) | `SamtoolsStats` | samtools: Alignment Stats & Flagstat | `samtools` | `bulk_rna_seq` | 30 |
| Alignment Processing (정렬 후처리) | `SamtoolsView` | samtools: Filter and Convert Alignments | `samtools` | `bulk_rna_seq` | 2 |
| Quantification (정량 분석) | `ArribaFusion` | Arriba: Detect Gene Fusions | `arriba` | `nfcore_rnafusion` | 1 |
| Quantification (정량 분석) | `BedgraphToCtss` | BedGraph to Paraclu CTSS Table | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 1 |
| Quantification (정량 분석) | `FeatureCounts` | featureCounts: Count Mapped Reads | `featureCounts` | `nfcore_rnaseq` | 2 |
| Quantification (정량 분석) | `FusionReport` | fusion-report: Summarize RNA Fusions | `fusion_report` | `nfcore_rnafusion` | 1 |
| Quantification (정량 분석) | `GtfToTx2Gene` | GTF to tx2gene & Gene Annotation Table | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 1 |
| Quantification (정량 분석) | `KallistoH5Dump` | kallisto: Convert HDF5 to TSV | `kallisto` | `rnaseq_aligners` | 0 |
| Quantification (정량 분석) | `KallistoIndex` | kallisto: Build Transcriptome Index | `kallisto` | `rnaseq_aligners` | 0 |
| Quantification (정량 분석) | `KallistoQuant` | kallisto: Quantify Reads | `kallisto` | `rnaseq_aligners` | 0 |
| Quantification (정량 분석) | `MiRDeep2` | miRDeep2: Discover & Quantify miRNAs | `miRDeep2.pl` | `nfcore_smrnaseq` | 0 |
| Quantification (정량 분석) | `MirtopQuant` | mirtop: Standardized miRNA/isomiR GFF | `mirtop` | `nfcore_smrnaseq` | 1 |
| Quantification (정량 분석) | `ParacluCluster` | Paraclu: CAGE Tag Clustering | `paraclu` | `nfcore_cageseq` | 1 |
| Quantification (정량 분석) | `PureClipPeak` | PureCLIP: CLIP-seq Crosslink Peak Calling | `pureclip` | `nfcore_clipseq` | 1 |
| Quantification (정량 분석) | `RSEMCalculateExpression` | RSEM: Calculate Expression | `rsem-calculate-expression` | `bulk_rna_seq` | 0 |
| Quantification (정량 분석) | `RSEMPrepareReference` | RSEM: Prepare Reference | `rsem-prepare-reference` | `bulk_rna_seq` | 0 |
| Quantification (정량 분석) | `RiboTishPredict` | Ribo-TISH: Predict Ribo-seq ORFs | `ribotish` | `nfcore_riboseq` | 1 |
| Quantification (정량 분석) | `SalmonIndex` | Salmon: Build Transcriptome Index | `salmon` | `bulk_rna_seq` | 4 |
| Quantification (정량 분석) | `SalmonQuantReads` | Salmon: Quantify Reads | `salmon` | `bulk_rna_seq` | 4 |
| Quantification (정량 분석) | `SeqCluster` | seqcluster: Small RNA Cluster Analysis | `seqcluster` | `nfcore_smrnaseq` | 0 |
| Quantification (정량 분석) | `SlamdunkAll` | SLAM-DUNK: Nascent RNA 4sU Quantification | `slamdunk` | `nfcore_slamseq` | 1 |
| Quantification (정량 분석) | `StringTie` | StringTie: Assemble and Quantify Transcripts | `stringtie` | `rnaseq_aligners` | 1 |
| Quantification (정량 분석) | `StringTieMerge` | StringTie: Merge Transcript Annotations | `stringtie` | `rnaseq_aligners` | 0 |
| Quantification (정량 분석) | `Suppa2Events` | SUPPA2: Alternative Splicing PSI | `suppa.py` | `nfcore_rnasplice` | 1 |
| Quantification (정량 분석) | `Tximport` | tximport: Import Count and TPM Matrices | `Rscript (bioconductor-tximport)` | `bulk_rna_seq` | 3 |
| Differential Expression (차등 발현) | `DESeq2` | DESeq2: Differential Expression | `Rscript (bioconductor-deseq2)` | `bulk_rna_seq` | 3 |
| Differential Expression (차등 발현) | `DEXSeqExonUsage` | DEXSeq: Differential Exon Usage | `Rscript (bioconductor-dexseq)` | `nfcore_rnasplice` | 0 |
| Differential Expression (차등 발현) | `EdgeRDifferential` | edgeR: Differential Expression | `Rscript (bioconductor-edger)` | `nfcore_differentialabundance` | 0 |
| Differential Expression (차등 발현) | `GSEAPathway` | GSEApy: Pathway Enrichment | `gseapy` | `nfcore_differentialabundance` | 1 |
| Differential Expression (차등 발현) | `GeneIdMapper` | Gene ID Mapper (Ensembl -> Symbol) | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 1 |
| Variant Calling (변이 검출) | `BcftoolsCall` | BCFtools: Call Variants | `bcftools` | `nfcore_sarek` | 5 |
| Variant Calling (변이 검출) | `BcftoolsConsensus` | BCFtools: Generate Consensus FASTA | `bcftools` | `nfcore_sarek` | 3 |
| Variant Calling (변이 검출) | `BcftoolsFilter` | BCFtools: Filter Variants | `bcftools` | `nfcore_sarek` | 0 |
| Variant Calling (변이 검출) | `BcftoolsMpileup` | BCFtools: Pileup Alignments | `bcftools` | `nfcore_sarek` | 5 |
| Variant Calling (변이 검출) | `BcftoolsNorm` | BCFtools: Normalize VCF | `bcftools` | `nfcore_sarek` | 4 |
| Variant Calling (변이 검출) | `BcftoolsStats` | BCFtools: VCF Statistics | `bcftools` | `nfcore_sarek` | 8 |
| Variant Calling (변이 검출) | `CuteSV` | cuteSV: Long-Read SV Calling | `cuteSV` | `nfcore_nanoseq` | 0 |
| Variant Calling (변이 검출) | `GatkApplyBQSR` | GATK4: ApplyBQSR | `gatk` | `nfcore_sarek` | 0 |
| Variant Calling (변이 검출) | `GatkBaseRecalibrator` | GATK4: BaseRecalibrator | `gatk` | `nfcore_sarek` | 0 |
| Variant Calling (변이 검출) | `GatkFilterMutectCalls` | GATK4: FilterMutectCalls | `gatk` | `nfcore_sarek` | 1 |
| Variant Calling (변이 검출) | `GatkHaplotypeCaller` | GATK4: HaplotypeCaller | `gatk` | `nfcore_sarek` | 2 |
| Variant Calling (변이 검출) | `GatkMarkDuplicates` | GATK4: MarkDuplicates | `gatk, samtools` | `nfcore_sarek, bulk_rna_seq` | 3 |
| Variant Calling (변이 검출) | `GatkMutect2` | GATK4: Mutect2 Somatic Calling | `gatk, samtools` | `nfcore_sarek, bulk_rna_seq` | 1 |
| Variant Calling (변이 검출) | `GatkSplitNCigarReads` | GATK4: SplitNCigarReads | `gatk` | `nfcore_sarek` | 1 |
| Variant Calling (변이 검출) | `GatkVariantFiltration` | GATK4: VariantFiltration | `gatk` | `nfcore_sarek` | 2 |
| Variant Calling (변이 검출) | `IvarConsensus` | iVar: Generate Consensus FASTA | `ivar, samtools` | `nfcore_viralrecon, bulk_rna_seq` | 1 |
| Variant Calling (변이 검출) | `IvarTrim` | iVar: Trim Amplicon Primers | `ivar` | `nfcore_viralrecon` | 1 |
| Variant Calling (변이 검출) | `IvarVariants` | iVar: Call Intrahost Variants | `ivar, samtools` | `nfcore_viralrecon, bulk_rna_seq` | 1 |
| Variant Calling (변이 검출) | `MapDamage2` | mapDamage2: Ancient DNA Damage Profiling | `mapDamage` | `nfcore_eager` | 2 |
| Variant Calling (변이 검출) | `Sniffles2SV` | Sniffles2: Long-Read SV Calling | `sniffles` | `nfcore_nanoseq` | 1 |
| Variant Calling (변이 검출) | `SnpEffAnnotate` | SnpEff: Annotate Variants | `snpEff` | `nfcore_sarek` | 0 |
| Variant Calling (변이 검출) | `SnpSiftFilter` | SnpSift: Filter Annotated Variants | `SnpSift` | `nfcore_sarek` | 0 |
| Variant Calling (변이 검출) | `StrelkaGermline` | Strelka2: Germline Variant Calling | `configureStrelkaGermlineWorkflow.py` | `strelka` | 0 |
| Variant Calling (변이 검출) | `StrelkaSomatic` | Strelka2: Somatic Variant Calling | `configureStrelkaSomaticWorkflow.py` | `strelka` | 0 |
| Epigenomics (후성유전체) | `BismarkAlign` | Bismark: Align Bisulfite Reads | `bismark` | `nfcore_methylseq` | 2 |
| Epigenomics (후성유전체) | `BismarkDeduplicate` | Bismark: Deduplicate Alignments | `deduplicate_bismark` | `nfcore_methylseq` | 1 |
| Epigenomics (후성유전체) | `BismarkGenomePreparation` | Bismark: Prepare Bisulfite Genome | `bismark_genome_preparation` | `nfcore_methylseq` | 2 |
| Epigenomics (후성유전체) | `BismarkMethylationExtractor` | Bismark: Extract Methylation Calls | `bismark_methylation_extractor` | `nfcore_methylseq` | 2 |
| Epigenomics (후성유전체) | `CRISPresso2` | CRISPResso2: Genome Editing Quantification | `CRISPResso` | `nfcore_crisprseq` | 1 |
| Epigenomics (후성유전체) | `ChromosightDetect` | Chromosight: Detect Chromatin Loops | `chromosight` | `nfcore_hic` | 1 |
| Epigenomics (후성유전체) | `CoolerBalance` | cooler: ICE Matrix Balancing | `cooler` | `nfcore_hic` | 2 |
| Epigenomics (후성유전체) | `CoolerCload` | cooler: Build Contact Matrix | `cooler` | `nfcore_hic` | 2 |
| Epigenomics (후성유전체) | `CooltoolsInsulation` | cooltools: TAD Insulation Scores | `cooltools` | `nfcore_hic` | 1 |
| Epigenomics (후성유전체) | `DanposDpos` | DANPOS: Nucleosome Positioning | `danpos.py` | `nfcore_mnaseseq` | 1 |
| Epigenomics (후성유전체) | `HomerAnnotatePeaks` | HOMER: Annotate Peaks | `annotatePeaks.pl` | `nfcore_atacseq` | 3 |
| Epigenomics (후성유전체) | `HomerFindMotifsGenome` | HOMER: Motif Discovery | `findMotifsGenome.pl` | `nfcore_atacseq` | 0 |
| Epigenomics (후성유전체) | `HomerFindPeaks` | HOMER: Find Peaks | `findPeaks` | `nfcore_atacseq` | 1 |
| Epigenomics (후성유전체) | `HomerMakeTagDirectory` | HOMER: Make Tag Directory | `makeTagDirectory` | `nfcore_atacseq` | 1 |
| Epigenomics (후성유전체) | `MACS3Callpeak` | MACS3: Call Chromatin Peaks | `macs3` | `nfcore_atacseq` | 3 |
| Epigenomics (후성유전체) | `MageckCount` | MAGeCK: Count sgRNAs from FASTQ | `mageck` | `nfcore_crisprseq` | 1 |
| Epigenomics (후성유전체) | `MageckTest` | MAGeCK: CRISPR Pooled Screen Analysis | `mageck` | `nfcore_crisprseq` | 1 |
| Epigenomics (후성유전체) | `MethylDackelExtract` | MethylDackel: Extract Methylation | `MethylDackel` | `nfcore_methylseq` | 0 |
| Epigenomics (후성유전체) | `PairtoolsParseSort` | pairtools: Parse & Sort Hi-C Pairs | `pairtools` | `nfcore_hic` | 2 |
| Epigenomics (후성유전체) | `SEACRCallpeak` | SEACR: CUT&RUN / CUT&Tag Peak Calling | `SEACR_1.3.sh` | `nfcore_cutandrun` | 1 |
| Genome Assembly (유전체 조립) | `AbacasOrder` | ABACAS: Order Contigs Against Reference | `abacas.pl` | `nfcore_viralrecon` | 0 |
| Genome Assembly (유전체 조립) | `BaktaAnnotate` | Bakta: Annotate Bacterial Genome | `bakta` | `nfcore_funcscan` | 0 |
| Genome Assembly (유전체 조립) | `BuscoAssess` | BUSCO: Assembly Completeness | `busco` | `nfcore_genomeqc` | 6 |
| Genome Assembly (유전체 조립) | `FlyeAssemble` | Flye: Long-Read Genome Assembly | `flye` | `nfcore_genomeassembler` | 3 |
| Genome Assembly (유전체 조립) | `HifiasmAssemble` | Hifiasm: HiFi/ONT Assembly | `hifiasm` | `nfcore_genomeassembler` | 1 |
| Genome Assembly (유전체 조립) | `MedakaConsensus` | Medaka: ONT Consensus Polishing | `medaka_consensus` | `nfcore_genomeassembler` | 0 |
| Genome Assembly (유전체 조립) | `MegahitAssemble` | MEGAHIT: Metagenome Assembly | `megahit` | `nfcore_mag` | 2 |
| Genome Assembly (유전체 조립) | `MetaSpadesAssemble` | metaSPAdes: Metagenome Assembly | `metaspades.py` | `nfcore_mag` | 0 |
| Genome Assembly (유전체 조립) | `OdgiStats` | odgi: Pangenome Graph Statistics | `odgi` | `nfcore_pangenome` | 1 |
| Genome Assembly (유전체 조립) | `ProdigalPredict` | Prodigal: Predict Prokaryotic Genes | `prodigal` | `nfcore_mag` | 2 |
| Genome Assembly (유전체 조립) | `ProkkaAnnotate` | Prokka: Annotate Bacterial Genome | `prokka` | `nfcore_bacass` | 5 |
| Genome Assembly (유전체 조립) | `QuastQC` | QUAST: Assembly Quality Assessment | `quast.py` | `nfcore_genomeqc` | 11 |
| Genome Assembly (유전체 조립) | `RaconPolish` | Racon: Polish Long-Read Assembly | `racon` | `nfcore_genomeassembler` | 3 |
| Genome Assembly (유전체 조립) | `RnaSpadesAssemble` | rnaSPAdes: De Novo Transcriptome Assembly | `rnaspades.py` | `nfcore_denovotranscript` | 1 |
| Genome Assembly (유전체 조립) | `SeqwishInduce` | seqwish: Induce Pangenome Graph | `seqwish` | `nfcore_pangenome` | 1 |
| Genome Assembly (유전체 조립) | `ShovillAssemble` | Shovill: Bacterial Isolate Assembly | `shovill` | `nfcore_bacass` | 0 |
| Genome Assembly (유전체 조립) | `SmoothxgPolish` | smoothxg: Polish Pangenome Graph | `smoothxg` | `nfcore_pangenome` | 1 |
| Genome Assembly (유전체 조립) | `SpadesAssemble` | SPAdes: Genome Assembly | `spades.py` | `nfcore_bacass` | 0 |
| Genome Assembly (유전체 조립) | `TrinityAssemble` | Trinity: De Novo Transcriptome Assembly | `Trinity` | `nfcore_denovotranscript` | 0 |
| Genome Assembly (유전체 조립) | `UnicyclerAssemble` | Unicycler: Hybrid Bacterial Assembly | `unicycler` | `nfcore_bacass` | 1 |
| Genome Assembly (유전체 조립) | `WfmashAlign` | wfmash: All-to-All Pangenome Alignment | `wfmash` | `nfcore_pangenome` | 1 |
| Metagenomics (메타게놈) | `AbricateScreen` | ABRicate: Resistance & Virulence Screen | `abricate` | `nfcore_funcscan` | 0 |
| Metagenomics (메타게놈) | `AmpliseqDiversity` | Diversity: Alpha, Bray-Curtis Beta & PCoA | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `AmpliseqSummaryReport` | nf-core/ampliseq: HTML Summary Report | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 4 |
| Metagenomics (메타게놈) | `AmrFinderPlus` | AMRFinderPlus: AMR Gene Screening | `amrfinder` | `nfcore_funcscan` | 1 |
| Metagenomics (메타게놈) | `BarrnaprRNA` | Barrnap: Predict Ribosomal RNA Genes | `barrnap` | `nfcore_ampliseq` | 3 |
| Metagenomics (메타게놈) | `BrackenAbundance` | Bracken: Species Abundance Estimation | `bracken` | `nfcore_taxprofiler` | 2 |
| Metagenomics (메타게놈) | `ChopperFilter` | Chopper: Long-Read Quality & Length Filter | `Python (표준 라이브러리)` | 없음 (호스트 Python) | 3 |
| Metagenomics (메타게놈) | `Dada2AddSpecies` | DADA2: Add Exact Species & Annotations | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2Denoise` | DADA2: Denoise Amplicon ASVs (Legacy) | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 0 |
| Metagenomics (메타게놈) | `Dada2Denoising` | DADA2: Denoise & Merge Pairs | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2Err` | DADA2: Learn Error Rates | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2FiltNTrim` | DADA2: Filter & Trim Reads | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2Merge` | DADA2: Merge ASVs & Long Counts | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2Quality` | DADA2: Quality Profile & Truncation | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2RmChimera` | DADA2: Remove Chimeras | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2Stats` | DADA2: Read Tracking Stats | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `Dada2Taxonomy` | DADA2: Assign Taxonomy | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `FastTreePhylogeny` | FastTree: Fast Approximate ML Tree | `FastTreeMP, FastTree` | `nfcore_multiplesequencealign` | 4 |
| Metagenomics (메타게놈) | `FilterLenASV` | FilterLen: ASV Sequence Length Filter | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `FilterSSU` | Barrnap: Summarize & Filter SSU rRNA | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 3 |
| Metagenomics (메타게놈) | `FreyjaDemix` | Freyja: Viral Variant Demixing | `freyja` | `nfcore_viralrecon` | 0 |
| Metagenomics (메타게놈) | `HumannPathway` | HUMAnN: Functional Pathway Profiling | `humann` | `nfcore_funcprofiler` | 1 |
| Metagenomics (메타게놈) | `IqTreePhylogeny` | IQ-TREE: Maximum-Likelihood Phylogeny | `iqtree2, iqtree` | `nfcore_bactmap` | 2 |
| Metagenomics (메타게놈) | `ItsxCutASV` | ITSx: Extract Fungal ITS Subregions | `ITSx, Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 1 |
| Metagenomics (메타게놈) | `Kraken2Classify` | Kraken2: Taxonomic Read Classification | `kraken2` | `nfcore_taxprofiler` | 3 |
| Metagenomics (메타게놈) | `MashDist` | Mash: Pairwise MinHash Distance | `mash` | `nfcore_kmermaid` | 0 |
| Metagenomics (메타게놈) | `MetaBat2Binning` | MetaBAT2: Metagenome Binning | `jgi_summarize_bam_contig_depths, metabat2` | `nfcore_mag` | 1 |
| Metagenomics (메타게놈) | `MetaPhlAnProfile` | MetaPhlAn: Marker-Gene Microbiome Profiling | `metaphlan` | `nfcore_taxprofiler` | 1 |
| Metagenomics (메타게놈) | `NextcladeClassify` | Nextclade: Viral Clade & Mutation Typing | `nextclade` | `nfcore_viralrecon` | 3 |
| Metagenomics (메타게놈) | `PangolinLineage` | Pangolin: SARS-CoV-2 Lineage Typing | `pangolin` | `nfcore_viralrecon` | 0 |
| Metagenomics (메타게놈) | `PhyloseqAnalyze` | phyloseq: Build Phyloseq Object & Summary | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 4 |
| Metagenomics (메타게놈) | `SourmashCompare` | sourmash: Compare Signatures | `sourmash` | `nfcore_kmermaid` | 1 |
| Metagenomics (메타게놈) | `SourmashSketch` | sourmash: Sketch K-mer Signatures | `sourmash` | `nfcore_kmermaid` | 1 |
| Metagenomics (메타게놈) | `SylphProfile` | sylph: Fast Metagenomic Taxonomic Profiling | `sylph` | `nfcore_taxprofiler` | 0 |
| Metagenomics (메타게놈) | `TreeSummarizedExperimentBuild` | TreeSummarizedExperiment: Build R Object | `Rscript (bioconductor-dada2)` | `nfcore_ampliseq` | 0 |
| Single-Cell (단일세포) | `AlevinFryToH5ad` | alevin-fry: Convert Quant to H5AD | `python (anndata)` | `nfcore_scrnaseq` | 1 |
| Single-Cell (단일세포) | `AnnDataInspect` | AnnData: Inspect H5AD Dataset | `python (anndata)` | `nfcore_scrnaseq` | 1 |
| Single-Cell (단일세포) | `CellBenderRemoveBackground` | CellBender: Remove Ambient RNA | `cellbender` | `nfcore_scrnaseq` | 0 |
| Single-Cell (단일세포) | `CountsMatrixToH5ad` | Counts Matrix / IsoQuant: Convert to H5AD | `python (anndata)` | `nfcore_scrnaseq` | 1 |
| Single-Cell (단일세포) | `IsoQuantLongRead` | IsoQuant: Long-Read Isoform Quantification | `isoquant.py, isoquant` | `nfcore_isoseq, nfcore_scnanoseq` | 2 |
| Single-Cell (단일세포) | `ScanpyCluster` | Scanpy: PCA, UMAP & Leiden Clustering | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell (단일세포) | `ScanpyDoubletDetect` | Scanpy: Doublet Detection (Scrublet) | `python (scanpy)` | `nfcore_scrnaseq` | 0 |
| Single-Cell (단일세포) | `ScanpyIntegrate` | Scanpy: Batch Integration (Harmony/BBKNN) | `python (scanpy)` | `nfcore_scrnaseq` | 0 |
| Single-Cell (단일세포) | `ScanpyNormalize` | Scanpy: Normalize & HVGs | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell (단일세포) | `ScanpyQC` | Scanpy: Single-Cell QC & Filter | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell (단일세포) | `ScanpyRankGenes` | Scanpy: Rank Cluster Marker Genes | `python (scanpy)` | `nfcore_scrnaseq` | 2 |
| Single-Cell (단일세포) | `SimpleafIndex` | simpleaf: Build scRNA-seq Reference Index | `simpleaf` | `nfcore_scrnaseq` | 1 |
| Single-Cell (단일세포) | `SimpleafQuant` | simpleaf: Quantify Single-Cell RNA-seq | `simpleaf` | `nfcore_scrnaseq` | 1 |
| Structural & Comparative (구조·비교유전체) | `AutoDockVinaDock` | AutoDock Vina: Molecular Docking | `vina` | `vina` | 0 |
| Structural & Comparative (구조·비교유전체) | `BiopythonGCContent` | Biopython: GC Content | `python (biopython)` | `nfcore_multiplesequencealign` | 0 |
| Structural & Comparative (구조·비교유전체) | `BiopythonSeqFilter` | Biopython: Filter Sequences | `python (biopython)` | `nfcore_multiplesequencealign` | 0 |
| Structural & Comparative (구조·비교유전체) | `BiopythonSeqIOStats` | Biopython: Sequence Statistics | `python (biopython)` | `nfcore_multiplesequencealign` | 2 |
| Structural & Comparative (구조·비교유전체) | `BiopythonSeqTransform` | Biopython: Transform Sequences | `python (biopython)` | `nfcore_multiplesequencealign` | 0 |
| Structural & Comparative (구조·비교유전체) | `ColabFoldPredict` | ColabFold: AlphaFold2 Structure Prediction | `colabfold_batch` | `nfcore_proteinfold` | 1 |
| Structural & Comparative (구조·비교유전체) | `ESMFoldPredict` | ESMFold: Language-Model Structure Prediction | `esm-fold, python (fair-esm)` | `nfcore_proteinfold` | 0 |
| Visualization (시각화 예비) | `DeepToolsPlotHeatmap` | deepTools: Plot Signal Heatmap | `plotHeatmap` | `nfcore_atacseq` | 0 |
| Visualization (시각화 예비) | `DeepToolsPlotProfile` | deepTools: Plot Signal Profile | `plotProfile` | `nfcore_atacseq` | 0 |
| Visualization (시각화 예비) | `SamplePCA` | Sample PCA & Distance QC | `Rscript (bioconductor-deseq2)` | `bulk_rna_seq` | 0 |

> **각주:** 워크플로우 실행 시 ComfyBIO는 활성 워크플로우에 지정된 Conda 환경에서 도구를 우선 탐색하며, 단독 실행이거나 해당 환경이 없을 경우 표에 기재된 노드 기본 Conda 환경 명세(`engine/envs/<env>.yaml`)를 사용합니다. 외부 바이너리 없이 표준 Python으로 동작하는 노드(`CatFastq`, `ChopperFilter`, `AmpliseqSummaryReport`)는 호스트 Python 런타임에서 직접 실행됩니다.
