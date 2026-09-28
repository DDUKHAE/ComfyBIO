#!/usr/bin/env bash
# Local stand-in for the BioContainers rsem:1.3.0 image (no container runtime on this host).
export PATH="/home/ydj/miniforge3/envs/rsem_1.3.0/bin:$PATH" LC_ALL=C HOME=/tmp
exec "/home/ydj/miniforge3/envs/rsem_1.3.0/bin/rsem-calculate-expression" "$@"
