# Session helper: variables and functions from docs/linux-handoff.md §1 (source from repo root).
# Env: REPO (repo root; default: four levels up from this file, via BASH_SOURCE since it is sourced).
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
WORK=$REPO/_runs
PAPER_ENV=$(conda env list | awk '$1=="gse110004_paper"{print $NF}')
UTILS_ENV=$(conda env list | awk '$1=="bulk_rna_seq"{print $NF}')
. "$WORK/comfy_venv/bin/activate"
eval "$(cat "$WORK/paper_bin.env")"
export PAPER_MOUNTS="$REPO:$WORK"
# Deviation: venv python named explicitly (handoff §4/§5 put bulk_rna_seq/bin first, whose python lacks ComfyUI deps).
# Deviation: --cpu added (torch CUDA build is newer than this host driver 12.3; nodes do not use the GPU).
start_comfy() {  # start_comfy <output_dir>
  mkdir -p "$1"
  (cd "$REPO" && "$WORK/comfy_venv/bin/python" "$WORK/ComfyUI/main.py" --listen 127.0.0.1 --port 8188 --cpu \
     --output-directory "$1" > "$1.server.log" 2>&1 &)
  local t=0; until curl -s http://127.0.0.1:8188/system_stats > /dev/null; do sleep 2; t=$((t+2)); [ $t -ge 300 ] && { echo "server did not start: $1.server.log" >&2; return 1; }; done; return 0
}
stop_comfy() { pkill -f "$WORK/ComfyUI/main.py"; sleep 3; }
cd "$REPO"
