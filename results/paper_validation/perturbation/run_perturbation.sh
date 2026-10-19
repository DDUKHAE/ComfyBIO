#!/usr/bin/env bash
# Sensitivity of the E1 comparison (eval_spec.json in this directory): run the seven single-parameter
# perturbations of the GSE110004 graph under the E1 path A conditions, compare each with E1 path A,
# judge them, then compare the E1 bigWig files of path A and path B (additional check).
# Usage (repo root, server): bash results/paper_validation/perturbation/run_perturbation.sh [id ...]
set -uo pipefail
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
. "$REPO/results/paper_validation/runs/paper_env/session_env.sh"   # WORK, start/stop_comfy; cd REPO
export COMFYBIO_TOOL_PATH="$WORK/paper_bin"   # paper tool versions, as in E1 path A
D=results/paper_validation/perturbation; P=$WORK/perturb; mkdir -p "$P"
PG=$P/progress.log
say() { echo "$(date '+%F %T') PROGRESS $*" | tee -a "$PG"; }
PY=$WORK/comfy_venv/bin/python
SPEC=results/paper_validation/stability/eval_spec.json
submit() {  # same as runs/regen_rerun.sh: one fresh server and an empty output directory per run
  local wf=$1 out=$2; shift 2
  rm -rf "$out" "$out.server.log" "$out.submit.log"
  start_comfy "$out" || { say "STOP: server start failed for $out"; return 1; }
  "$PY" results/paper_validation/submit_prompt.py --workflow "$wf" "$@" \
    --monitor-pid "$(pgrep -f "$WORK/ComfyUI/main.py" | head -1)" --save "$out/history.json" > "$out.submit.log" 2>&1
  stop_comfy
  say "$(basename "$out"): $(tail -n 1 "$out.submit.log")"
  [ -s "$out/history.json" ] || { say "STOP: $out produced no history.json"; return 1; }
}

ids=("$@"); [ ${#ids[@]} -gt 0 ] || ids=(P1 P2 P2b P3 P4 P5 P6)
for id in "${ids[@]}"; do
  submit "$D/workflows/$id.api.json" "$P/$id" || exit 1
  python results/paper_validation/compare_outputs.py --a "$WORK/regen/e1_comfy" --b "$P/$id" --spec $SPEC \
    --out "$D/$id" > "$P/$id.compare.log" 2>&1; say "$id compare exit=$? (fail expected for target metrics)"
done
python $D/judge.py | tee "$P/judge.log"; say "judge exit=${PIPESTATUS[0]}"

# Additional check: bigWig of E1 path A vs path B. bigWigToBedGraph from its own env (UCSC 482, as bedGraphToBigWig).
BW=$HOME/miniforge3/envs/ucsc_bw/bin/bigWigToBedGraph
[ -x "$BW" ] || conda create -y -q -n ucsc_bw -c conda-forge -c bioconda ucsc-bigwigtobedgraph=482 > "$P/ucsc_bw.log" 2>&1
python $D/bigwig_check.py "$WORK/regen/e1_comfy" "$WORK/e1_native" "$BW" | tee "$P/bigwig.log"; say "bigwig exit=${PIPESTATUS[0]}"
say PERTURB_DONE
