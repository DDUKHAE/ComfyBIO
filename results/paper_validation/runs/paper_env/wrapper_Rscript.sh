#!/usr/bin/env bash
# Local stand-in for the BioContainers bioconductor-deseq2:1.12.4--r3.3.1 image: R 3.3.1 built from source, DESeq2 1.12.4 from Bioc 3.3.
# Env: REPO (repo root; default: four levels up from this file), R331_HOME (default $REPO/_runs/opt/R-3.3.1).
# The copy installed in $WORK/paper_bin has these defaults filled in, because it does not live in the repo tree.
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
R331_HOME="${R331_HOME:-$REPO/_runs/opt/R-3.3.1}"
unset R_LIBS R_LIBS_USER R_LIBS_SITE
export LC_ALL=C HOME=/tmp
# Rscript has the build-time R_HOME compiled in; RHOME points it at this tree wherever it now lives.
export RHOME="$R331_HOME/lib64/R"
exec "$R331_HOME/bin/Rscript" "$@"
