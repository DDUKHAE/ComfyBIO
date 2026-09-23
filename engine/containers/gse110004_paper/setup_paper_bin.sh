#!/usr/bin/env bash
# Build a bin/ dir holding exactly the paper-version tools, to put first on PATH.
# ComfyBIOWMS paper-path nodes find tools on PATH; the DESeq2 node uses RSCRIPT_PATH.
# Usage: setup_paper_bin.sh <gse110004_paper env prefix> <bulk_rna_seq env prefix> <out bin dir>
set -euo pipefail
paper_env=$1 utils_env=$2 bin=$3
here=$(cd "$(dirname "$0")" && pwd)
RSEM_IMAGE=quay.io/biocontainers/rsem:1.3.0--boost1.64_3
DESEQ2_IMAGE=quay.io/biocontainers/bioconductor-deseq2:1.12.4--r3.3.1_5

mkdir -p "$bin"
ln -sf "$paper_env/bin/STAR" "$bin/STAR"
ln -sf "$paper_env/bin/cutadapt" "$bin/cutadapt"
for t in samtools bedtools bedGraphToBigWig; do ln -sf "$utils_env/bin/$t" "$bin/$t"; done

wrap() {  # wrap IMAGE TOOL
  printf '#!/usr/bin/env bash\nexec "%s/container_exec.sh" %s %s "$@"\n' "$here" "$1" "$2" > "$bin/$2"
  chmod +x "$bin/$2"
}
wrap "$RSEM_IMAGE" rsem-prepare-reference
wrap "$RSEM_IMAGE" rsem-calculate-expression
wrap "$DESEQ2_IMAGE" Rscript

echo "export PATH=\"$bin:\$PATH\" RSCRIPT_PATH=\"$bin/Rscript\""
