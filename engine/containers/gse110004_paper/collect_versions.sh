#!/usr/bin/env bash
# Write tool, image and host details as TSV. Run with the paper bin/ first on PATH.
# Usage: collect_versions.sh > versions.tsv
set -uo pipefail
row() { printf '%s\t%s\t%s\n' "$1" "$(command -v "$2" 2>/dev/null)" "$3"; }
printf 'tool\tpath\tversion\n'
row STAR STAR "$(STAR --version 2>&1 | head -1)"
row cutadapt cutadapt "$(cutadapt --version 2>&1 | head -1)"
row rsem rsem-calculate-expression "$(rsem-calculate-expression --version 2>&1 | head -1)"
row DESeq2 Rscript "$(Rscript -e 'cat(R.version.string, "DESeq2", as.character(packageVersion("DESeq2")))' 2>&1 | tail -1)"
row samtools samtools "$(samtools --version 2>&1 | head -1)"
row bedtools bedtools "$(bedtools --version 2>&1 | head -1)"
row bedGraphToBigWig bedGraphToBigWig "$(bedGraphToBigWig 2>&1 | head -1)"
for img in quay.io/biocontainers/rsem:1.3.0--boost1.64_3 quay.io/biocontainers/bioconductor-deseq2:1.12.4--r3.3.1_5; do
  printf 'image\t%s\t%s\n' "$img" "$(docker image inspect --format '{{index .RepoDigests 0}}' "$img" 2>/dev/null || echo 'digest: record manually for apptainer')"
done
printf 'host\t%s\t%s\n' "$(uname -srm)" "$(nproc 2>/dev/null) cores, $(free -g 2>/dev/null | awk '/Mem:/{print $2" GB"}')"
