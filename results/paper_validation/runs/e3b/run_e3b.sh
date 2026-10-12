#!/usr/bin/env bash
# docs/linux-handoff.md §5b E3b (salmon 2.8.0). Deviations: stop_comfy and --monitor-pid target only the
# port-8188 server, because the E2 UI server on 8189 must stay up; per-run start/end times are logged for
# overlap with UI runs; the driver stops at the first run without history.json.
# Env: REPO (repo root; default: four levels up from this file); sources $REPO/_runs/env.sh.
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
. "$REPO/_runs/env.sh"
P8188="$WORK/ComfyUI/main.py --listen 127.0.0.1 --port 8188"
stop_comfy() { pkill -f "$P8188"; sleep 3; }
PG="$WORK/logs/e3b_progress.log"; WIN="$WORK/logs/e3b_run_windows.tsv"
say() { echo "$(date '+%F %T') PROGRESS $*" | tee -a "$PG"; }
P=results/paper_validation/parallel_deterministic
say "salmon: $("$UTILS_ENV/bin/salmon" --version)"
printf 'max_parallel\trepeat\tstart\tend\tloadavg_before\tloadavg_after\n' > "$WIN"
(
export PATH="$UTILS_ENV/bin:${PATH//$WORK\/paper_bin:/}" RSCRIPT_PATH="$UTILS_ENV/bin/Rscript"; unset COMFYBIO_TOOL_PATH
for rep in 1 2 3; do
  for n in 1 2 4 8; do
    out="$WORK/e3b_n${n}_rep${rep}"
    l0=$(cut -d' ' -f1-3 /proc/loadavg); t0=$(date '+%F %T')
    start_comfy "$out" || { say "STOP: server start failed n=$n rep=$rep"; exit 1; }
    "$WORK/comfy_venv/bin/python" results/paper_validation/submit_prompt.py --workflow workflows/e3_airway_parallel.api.json \
      --set 2.max_parallel=$n --monitor-pid "$(pgrep -f "$P8188" | head -1)" --save "$out/history.json" > "$out.submit.log" 2>&1
    stop_comfy
    echo -e "$n\t$rep\t$t0\t$(date '+%F %T')\t$l0\t$(cut -d' ' -f1-3 /proc/loadavg)" >> "$WIN"
    say "run n=$n rep=$rep: $(tail -n 1 "$out.submit.log")"
    [ -s "$out/history.json" ] || { say "STOP: run n=$n rep=$rep produced no history.json"; exit 1; }
  done
done
) || exit 1

mkdir -p "$WORK/e3b_mismatches"
for rep in 1 2 3; do for n in 1 2 4 8; do
  [ "$n$rep" = 11 ] && continue
  "$WORK/comfy_venv/bin/python" results/paper_validation/parallel/compare_parallel.py --a "$WORK/e3b_n1_rep1" \
    --b "$WORK/e3b_n${n}_rep${rep}" --spec $P/eval_spec.json --out "$P/n${n}_rep${rep}" > "$WORK/logs/e3b_compare_n${n}_rep${rep}.log" 2>&1
  say "compare n=$n rep=$rep exit=$?"
  [ -f "$P/n${n}_rep${rep}/mismatches.tsv" ] && mv "$P/n${n}_rep${rep}/mismatches.tsv" "$WORK/e3b_mismatches/n${n}_rep${rep}.mismatches.tsv"
done; done
for d in "$WORK"/e3b_n*_rep*; do
  [ -d "$d" ] || continue
  t="$P/timelines/$(basename "$d" | sed 's/^e3b_//')"; mkdir -p "$t"
  for m in "$d"/SalmonQuantReads/*/run_manifest.json; do cp "$m" "$t/$(basename "$(dirname "$m")").json"; done
done
"$WORK/comfy_venv/bin/python" results/paper_validation/parallel/concurrency.py $P/timelines $P/concurrency.tsv > "$WORK/logs/e3b_concurrency.log" 2>&1
say "concurrency.tsv written (exit=$?)"
"$WORK/comfy_venv/bin/python" - <<'PY'
import json, glob, re
rows = []
for f in sorted(glob.glob("_runs/e3b_n*_rep*/history.json")):
    n, rep = map(int, re.search(r"e3b_n(\d+)_rep(\d+)", f).groups())
    h = json.load(open(f)); r = h.get("resources", {})
    rows.append(f"{n}\t{rep}\t{h['wall_seconds']}\t{r.get('mean_cpu_percent')}\t{r.get('peak_rss_mb')}\t{h['status']['status_str']}")
open("results/paper_validation/parallel_deterministic/timing.tsv", "w").write(
    "max_parallel\trepeat\twall_seconds\tmean_cpu_percent\tpeak_rss_mb\tstatus\n" + "\n".join(rows) + "\n")
PY
say "timing.tsv written; E3B_DONE"
