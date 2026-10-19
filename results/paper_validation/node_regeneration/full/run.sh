#!/usr/bin/env bash
# Regenerate the nodes one tool at a time, in modules.tsv order, with codex (gpt-6.1-sol, effort medium)
# and the Supp. File S2 prompt; each session's events, final message and file changes are kept.
# Usage (repo root): [CODEX=<codex binary>] bash results/paper_validation/node_regeneration/full/run.sh <workspace> [module ...]
# gpt-6.1-sol needs codex-cli >= 0.161 with a ChatGPT login (0.146 rejects the model).
# The server blocks user namespaces, so codex's sandbox cannot start and sessions run unsandboxed; the
# preamble forbids changes outside the workspace, and Conda envs and the repo state are recorded before
# and after (snapshot) so any change made outside the workspace can be found.
set -uo pipefail
REPO=$(cd "$(dirname "$0")/../../../.." && pwd)
KIT=$REPO/results/paper_validation/node_regeneration/full
WS=$(cd "$1" && pwd); shift
D=$WS/ComfyUI/custom_nodes/ComfyBioWMS
LOG=$WS/logs
mkdir -p "$LOG"
CONDA=$(conda info --base)
CODEX=${CODEX:-codex}
"$CODEX" --version > "$LOG/codex_version.txt"
snapshot() {  # snapshot <dir>: every Conda env's explicit package list and the original repo's state
  mkdir -p "$1"
  for e in "$CONDA"/envs/*/; do conda list -p "$e" --explicit > "$1/$(basename "$e").txt" 2>&1; done
  (cd "$REPO" && git rev-parse HEAD && git status --short) > "$1/repo_status.txt"
}
[ -d "$LOG/snapshot_before" ] || snapshot "$LOG/snapshot_before"
pre=$(sed -e "s#__WS__#$WS#g" -e "s#__VENV__#$REPO/_runs/comfy_venv#g" -e "s#__CONDA__#$CONDA#g" "$KIT/preamble.md")
body=$(sed '$d' "$REPO/supplementary_file_s2_node_generation_prompt.md")  # last line is the tool placeholder
while IFS=$'\t' read -r m tool; do
  [ $# -gt 0 ] && [[ " $* " != *" $m "* ]] && continue
  [ -f "$LOG/$m.done" ] && continue
  printf '%s\n\n%s\n만들 도구: %s\n' "$pre" "$body" "$tool" > "$LOG/$m.request.md"
  t0=$(date +%s)
  timeout 3h "$CODEX" exec --skip-git-repo-check -C "$D" -m gpt-6.1-sol -c model_reasoning_effort=medium \
    --dangerously-bypass-approvals-and-sandbox --json -o "$LOG/$m.last.txt" \
    "$(cat "$LOG/$m.request.md")" < /dev/null > "$LOG/$m.jsonl" 2> "$LOG/$m.stderr"
  rc=$?
  grep -q '"type":"turn.failed"' "$LOG/$m.jsonl" && rc=99  # codex exits 0 on a failed turn
  (cd "$D" && git add -A && git -c user.name=regen -c user.email=regen@localhost commit -qm "regen $m (codex exit $rc)") || true
  printf '%s\t%s\t%s\t%s\n' "$m" "$rc" "$(( $(date +%s) - t0 ))" "$(date -Iseconds)" >> "$LOG/generation_log.tsv"
  [ $rc -eq 0 ] && touch "$LOG/$m.done"
done < "$KIT/modules.tsv"
snapshot "$LOG/snapshot_after"
for f in "$LOG"/snapshot_before/*; do cmp -s "$f" "$LOG/snapshot_after/$(basename "$f")" || echo "CHANGED: $(basename "$f")"; done > "$LOG/snapshot_diff.txt"
