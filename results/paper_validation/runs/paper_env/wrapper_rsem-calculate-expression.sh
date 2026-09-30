#!/usr/bin/env bash
# Local stand-in for the BioContainers rsem:1.3.0 image (no container runtime on this host).
# Env: CONDA_BASE (default: conda info --base), RSEM_ENV (default $CONDA_BASE/envs/rsem_1.3.0).
# The copy installed in $WORK/paper_bin has these defaults filled in (conda may not be on PATH inside a node).
CONDA_BASE="${CONDA_BASE:-$(conda info --base)}"
RSEM_ENV="${RSEM_ENV:-$CONDA_BASE/envs/rsem_1.3.0}"
export PATH="$RSEM_ENV/bin:$PATH" LC_ALL=C HOME=/tmp
exec "$RSEM_ENV/bin/rsem-calculate-expression" "$@"
