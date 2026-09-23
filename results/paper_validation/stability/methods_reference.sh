#!/usr/bin/env bash
# E1 path B (native): the GSE110004 published Methods (GEO GSM2879618) as plain commands.
# Same arguments, order and thread counts as workflows/paper_gse110004_methods.json, written
# to the same directory layout as the ComfyUI output dir so compare_outputs.py can pair them.
# Written from the Methods and the node code independently of the ComfyUI run.
# Usage (repo root as cwd, paper bin/ first on PATH, PAPER_MOUNTS set):
#   bash results/paper_validation/stability/methods_reference.sh <out_root>
set -euo pipefail
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
RNA=$(pwd)/data/nf_core_rnaseq
HERE=$(cd "$(dirname "$0")" && pwd)
RUNS=(SRR6357070 SRR6357072 SRR6357076 SRR6357077)
T=4             # STAR / RSEM node default threads
ADAPTER=AGATCGGAAGAGC
RSEM_STAR_PARAMS=(--outSAMunmapped Within --outFilterType BySJout --outSAMattributes NH HI AS NM MD
  --outFilterMultimapNmax 20 --outFilterMismatchNmax 999 --outFilterMismatchNoverLmax 0.04
  --alignIntronMin 20 --alignIntronMax 1000000 --alignMatesGapMax 1000000
  --alignSJoverhangMin 8 --alignSJDBoverhangMin 1 --sjdbScore 1 --genomeLoad NoSharedMemory)

mkdir -p "$OUT"/{Cutadapt,STARGenomeGenerate,RSEMPrepareReference,STARAlignReads,RSEMCalculateExpression,DESeq2,SamtoolsView,BedtoolsGenomeCoverage,BedGraphToBigWig}

# 1. cutadapt 1.9.1
for r in "${RUNS[@]}"; do
  cutadapt --minimum-length=25 --quality-cutoff=20 -a "$ADAPTER" -A "$ADAPTER" \
    -o "$OUT/Cutadapt/${r}_R1.fastq.gz" -p "$OUT/Cutadapt/${r}_R2.fastq.gz" \
    "$RNA/${r}_1.fastq.gz" "$RNA/${r}_2.fastq.gz" > "$OUT/Cutadapt/${r}_cutadapt.log"
done

# 2. references (STAR index + RSEM reference from the same FASTA/GTF)
(cd "$OUT/STARGenomeGenerate" && STAR --runMode genomeGenerate --genomeDir "$OUT/STARGenomeGenerate" \
  --genomeFastaFiles "$RNA/genome.fasta" --runThreadN $T --genomeSAindexNbases 8 \
  --sjdbGTFfile "$RNA/genes.gtf" --sjdbOverhang 100)
(cd "$OUT/RSEMPrepareReference" && rsem-prepare-reference --gtf "$RNA/genes.gtf" --num-threads $T \
  "$RNA/genome.fasta" "$OUT/RSEMPrepareReference/rsem_ref")

# 3. STAR with the parameters rsem-calculate-expression --star passes, then RSEM on the transcriptome BAM
for r in "${RUNS[@]}"; do
  d="$OUT/STARAlignReads/$r"; mkdir -p "$d"
  (cd "$d" && STAR --runMode alignReads --genomeDir "$OUT/STARGenomeGenerate" \
    --readFilesIn "$OUT/Cutadapt/${r}_R1.fastq.gz" "$OUT/Cutadapt/${r}_R2.fastq.gz" \
    --runThreadN $T --outFileNamePrefix "$d/" --outSAMtype BAM SortedByCoordinate \
    --readFilesCommand gzip -cd --quantMode TranscriptomeSAM "${RSEM_STAR_PARAMS[@]}")
  (cd "$OUT/RSEMCalculateExpression" && rsem-calculate-expression --bam --num-threads $T --paired-end \
    --strandedness reverse "$d/Aligned.toTranscriptome.out.bam" "$OUT/RSEMPrepareReference/rsem_ref" \
    "$OUT/RSEMCalculateExpression/${r}_rsem")
done

# 4. DESeq2 on RSEM expected_count (independent R script, not the node's)
(cd "$OUT/DESeq2" && Rscript "$HERE/deseq2_reference.R" "$OUT/RSEMCalculateExpression" \
  "$RNA/sample_metadata.csv" "$OUT/DESeq2")

# 5. BamTools-equivalent filter, strand coverage scaled by 1/sizeFactor, antisense negated, bigWig
for r in "${RUNS[@]}"; do
  bam="$OUT/SamtoolsView/$r.filtered.bam"
  samtools view -@ 1 -b -q 255 -f 3 -F 268 -o "$bam" "$OUT/STARAlignReads/$r/Aligned.sortedByCoord.out.bam"
  sf=$(awk -F, -v s="\"$r\"" '$1==s || $1==substr(s,2,length(s)-2) {print $2}' "$OUT/DESeq2/size_factors.csv")
  scale=$(python3 -c "print(repr(1.0 / float('$sf')))")
  for strand in + -; do
    name=$([ "$strand" = + ] && echo forward || echo reverse)
    bg="$OUT/BedtoolsGenomeCoverage/${r}_${name}.bedgraph"
    bedtools genomecov -ibam "$bam" -bg -split -scale "$scale" -du -strand "$strand" > "$bg"
    if [ "$strand" = + ]; then  # reverse-stranded library: '+' is antisense, drawn negative
      awk 'BEGIN{OFS="\t"} $4+0 != 0 {$4 = ($4 ~ /^-/) ? substr($4, 2) : "-" $4} {print}' "$bg" > "$bg.tmp"
      mv "$bg.tmp" "$bg"
    fi
    LC_ALL=C sort -k1,1 -k2,2n "$bg" > "$OUT/BedGraphToBigWig/sorted_${r}_${name}.bedgraph"
    bedGraphToBigWig "$OUT/BedGraphToBigWig/sorted_${r}_${name}.bedgraph" \
      "$OUT/STARGenomeGenerate/chrNameLength.txt" "$OUT/BedGraphToBigWig/${r}_${name}.bigWig"
  done
done
echo "[OK] native outputs in $OUT"
