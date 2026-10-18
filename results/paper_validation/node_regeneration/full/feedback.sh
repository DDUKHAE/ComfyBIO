#!/usr/bin/env bash
# One follow-up codex session on a generated node, given a user feedback file (a failure seen when the
# experiments ran the node). Same model, effort, preamble and logging as run.sh; changes are committed in
# the workspace as "feedback <module> <n>".
# Usage (repo root): [CODEX=<codex binary>] bash results/paper_validation/node_regeneration/full/feedback.sh <workspace> <module>
# The feedback text is feedback/<module>.md (__PAPER_BIN__ -> the experiment repo's _runs/paper_bin).
set -uo pipefail
REPO=$(cd "$(dirname "$0")/../../../.." && pwd)
KIT=$REPO/results/paper_validation/node_regeneration/full
WS=$(cd "$1" && pwd); m=$2
D=$WS/ComfyUI/custom_nodes/ComfyBioWMS
LOG=$WS/logs
CONDA=$(conda info --base)
CODEX=${CODEX:-codex}
n=1; while [ -e "$LOG/$m.feedback$n.jsonl" ]; do n=$((n+1)); done
L=$LOG/$m.feedback$n
pre=$(sed -e "s#__WS__#$WS#g" -e "s#__VENV__#$REPO/_runs/comfy_venv#g" -e "s#__CONDA__#$CONDA#g" "$KIT/preamble.md")
printf '%s\n\n%s\n' "$pre" "$(sed "s#__PAPER_BIN__#$REPO/_runs/paper_bin#g" "$KIT/feedback/$m.md")" > "$L.request.md"
t0=$(date +%s)
timeout 3h "$CODEX" exec --skip-git-repo-check -C "$D" -m gpt-6.1-sol -c model_reasoning_effort=medium \
  --dangerously-bypass-approvals-and-sandbox --json -o "$L.last.txt" \
  "$(cat "$L.request.md")" < /dev/null > "$L.jsonl" 2> "$L.stderr"
rc=$?
grep -q '"type":"turn.failed"' "$L.jsonl" && rc=99
(cd "$D" && git add -A && git -c user.name=regen -c user.email=regen@localhost commit -qm "feedback $m $n (codex exit $rc)") || true
printf '%s\t%s\t%s\t%s\n' "$m.feedback$n" "$rc" "$(( $(date +%s) - t0 ))" "$(date -Iseconds)" >> "$LOG/generation_log.tsv"
