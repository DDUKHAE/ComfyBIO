#!/usr/bin/env bash
# Run one command inside a pinned image with host dirs mounted at the same paths, so the
# absolute paths ComfyBIOWMS nodes pass resolve unchanged inside the container.
# Usage: container_exec.sh IMAGE COMMAND [ARGS...]
# Env:   PAPER_MOUNTS      colon-separated absolute host dirs the tools read/write
#                          (repo root, ComfyUI output dir, native output dir)
#        CONTAINER_ENGINE  docker | apptainer | singularity (default: first one found)
set -euo pipefail
image="$1"; shift
: "${PAPER_MOUNTS:?set PAPER_MOUNTS to the colon-separated dirs the tools read and write}"
engine="${CONTAINER_ENGINE:-}"
if [ -z "$engine" ]; then
  for e in docker apptainer singularity; do
    if command -v "$e" >/dev/null 2>&1; then engine=$e; break; fi
  done
fi
IFS=: read -r -a dirs <<< "$PAPER_MOUNTS"
case "$engine" in
  docker)
    mounts=()
    for d in "${dirs[@]}"; do mounts+=(-v "$d:$d"); done
    exec docker run --rm -i -u "$(id -u):$(id -g)" -e LC_ALL=C -e HOME=/tmp \
      -w "$PWD" "${mounts[@]}" "$image" "$@" ;;
  apptainer|singularity)
    binds=$(IFS=,; echo "${dirs[*]}")
    exec "$engine" exec --cleanenv --env LC_ALL=C --pwd "$PWD" -B "$binds" "docker://$image" "$@" ;;
  *)
    echo "container_exec.sh: docker, apptainer or singularity is required" >&2
    exit 127 ;;
esac
