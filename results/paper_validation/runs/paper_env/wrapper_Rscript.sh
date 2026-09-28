#!/usr/bin/env bash
# Local stand-in for the BioContainers bioconductor-deseq2:1.12.4--r3.3.1 image: R 3.3.1 built from source, DESeq2 1.12.4 from Bioc 3.3.
unset R_LIBS R_LIBS_USER R_LIBS_SITE
export LC_ALL=C HOME=/tmp
exec "/home/ydj/main/ComfyUI/custom_nodes/ComfyBioWMS/_runs/opt/R-3.3.1/bin/Rscript" "$@"
