#!/usr/bin/env bash
# Rerun the experiments with the regenerated nodes (Supp. File S2 prompt, gpt-6.1-sol), following
# docs/linux-handoff.md §2-§5c: E1 path A, E2 x3, latest-version smoke + positive control, node smoke,
# parallel smoke, E3 (salmon 2.5.1) and E3b (salmon 2.8.0), 3 repeats x max_parallel 1/2/4/8 each.
# E1 path B (_runs/e1_native) runs no node and is reused. Outputs go to _runs/regen/, reports to
# results/paper_validation/regen_rerun/; the earlier results are left as they are for comparison.
# Salmon 2.5.1 comes from its own env (salmon_2.5.1, same build as E3) put first via COMFYBIO_TOOL_PATH.
# Usage (repo root, server): bash results/paper_validation/runs/regen_rerun.sh [step ...]
# Steps: e1 e2 smoke node_smoke parallel_smoke e3b e3 (default: all, in that order);
# e3b_summary / e3_summary_e3 redo only the timelines, concurrency and timing of a finished series.
set -uo pipefail
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
. "$REPO/results/paper_validation/runs/paper_env/session_env.sh"   # WORK, UTILS_ENV, paper_bin, start/stop_comfy; cd REPO
export COMFYBIO_TOOL_PATH="$WORK/paper_bin"   # handoff §1.2: paper versions first (E1/E2); latest() unsets it
R=$WORK/regen; O=results/paper_validation/regen_rerun; mkdir -p "$R" "$O"
PG=$R/progress.log
say() { echo "$(date '+%F %T') PROGRESS $*" | tee -a "$PG"; }
PY=$WORK/comfy_venv/bin/python
SPEC=results/paper_validation/stability/eval_spec.json
submit() {  # submit <workflow> <out> [submit_prompt args]: one fresh server per run
  local wf=$1 out=$2; shift 2
  rm -rf "$out" "$out.server.log" "$out.submit.log"  # several regenerated nodes refuse a non-empty output_dir
  start_comfy "$out" || { say "STOP: server start failed for $out"; return 1; }
  "$PY" results/paper_validation/submit_prompt.py --workflow "$wf" "$@" \
    --monitor-pid "$(pgrep -f "$WORK/ComfyUI/main.py" | head -1)" --save "$out/history.json" > "$out.submit.log" 2>&1
  stop_comfy
  say "$(basename "$out"): $(tail -n 1 "$out.submit.log") load $(cut -d' ' -f1-3 /proc/loadavg)"
  [ -s "$out/history.json" ] || { say "STOP: $out produced no history.json"; return 1; }
}
latest() {  # run in the latest-version env: paper bin/ off PATH (handoff §4)
  export PATH="$UTILS_ENV/bin:${PATH//$WORK\/paper_bin:/}" RSCRIPT_PATH="$UTILS_ENV/bin/Rscript"; unset COMFYBIO_TOOL_PATH
}

e1() {
  submit workflows/paper_gse110004_methods.api.json "$R/e1_comfy" || return 1
  python results/paper_validation/compare_outputs.py --a "$R/e1_comfy" --b "$WORK/e1_native" --spec $SPEC \
    --out $O/stability_report > "$R/e1_compare.log" 2>&1; say "E1 compare exit=$?"
}
e2() {
  sha256sum workflows/paper_gse110004_methods.json workflows/paper_gse110004_methods.api.json > $O/workflow_sha256.txt
  for i in 1 2 3; do
    submit workflows/paper_gse110004_methods.api.json "$R/e2_round$i" || return 1
    python results/paper_validation/compare_outputs.py --a "$R/e1_comfy" --b "$R/e2_round$i" --spec $SPEC \
      --out $O/reproducibility/round$i > "$R/e2_round${i}_compare.log" 2>&1; say "E2 round $i compare exit=$?"
  done
}
smoke() {
  ( latest; submit workflows/paper_gse110004_methods.api.json "$R/smoke_latest" ) || return 1
  python results/paper_validation/compare_outputs.py --a "$R/e1_comfy" --b "$R/smoke_latest" --spec $SPEC \
    --out $O/positive_control > "$R/positive_control.log" 2>&1; say "positive control compare exit=$? (fail expected)"
}
node_smoke() {
  PRESEQ_ENV=$(conda env list | awk '$1=="preseq"{print $NF}')
  PATH="$UTILS_ENV/bin:$PRESEQ_ENV/bin:$PATH" "$PY" results/paper_validation/node_smoke/run_node_smoke.py \
    --e1 "$R/e1_comfy" --gtf data/nf_core_rnaseq/genes.gtf --work "$R/node_smoke" --report $O/node_smoke \
    > "$R/node_smoke.log" 2>&1; say "node smoke exit=$?"
}
parallel_smoke() {  # hisat2, bowtie2, bwa-mem2, kallisto, stringtie, trim_galore come from the parallel_smoke env
  local P=$(conda env list | awk '$1=="parallel_smoke"{print $NF}')
  [ -n "$P" ] || { say "STOP: no parallel_smoke env"; return 1; }
  # COMFYBIO_TOOL_PATH = the same dirs as PATH: find_tool would otherwise scan other envs first and pick
  # comfybio's trim_galore, which needs glibc >= 2.32 (host has 2.31).
  ( latest; export PATH="$UTILS_ENV/bin:$P/bin:$PATH" COMFYBIO_TOOL_PATH="$UTILS_ENV/bin:$P/bin"; "$PY" results/paper_validation/parallel_nodes/run_parallel_smoke.py --data data/nf_core_rnaseq \
      --work "$R/parallel_nodes" --report $O/parallel_nodes > "$R/parallel_smoke.log" 2>&1 ); say "parallel smoke exit=$?"
}
star_threads1() {  # STAR at 1 thread per sample, twice: max_parallel 1 vs 4 and run 1 vs run 2 (old: star_threads1_check.tsv)
  local P=$(conda env list | awk '$1=="parallel_smoke"{print $NF}') D=$O/parallel_nodes/star_threads1
  ( latest; export PATH="$UTILS_ENV/bin:$P/bin:$PATH" COMFYBIO_TOOL_PATH="$UTILS_ENV/bin:$P/bin"
    for i in 1 2; do
      "$PY" results/paper_validation/parallel_nodes/run_parallel_smoke.py --data data/nf_core_rnaseq --only STARAlignReads \
        --threads 1 --work "$R/star_threads1_run$i" --report "$D/run$i" > "$R/star_threads1_run$i.log" 2>&1 || return 1
    done
    "$PY" - "$R" "$D/check.tsv" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "results/paper_validation/parallel_nodes")
from run_parallel_smoke import digest
R, out = Path(sys.argv[1]), sys.argv[2]
cols = [(i, mp) for i in (1, 2) for mp in (1, 4)]
dirs = {c: R / f"star_threads1_run{c[0]}/STARAlignReads/max_parallel_{c[1]}" for c in cols}
rows = ["sample\tfile\t" + "\t".join(f"run{i}_mp{mp}" for i, mp in cols) + "\tall_equal"]
for bam in sorted(dirs[cols[0]].rglob("*.bam")):
    rel = bam.relative_to(dirs[cols[0]])
    h = [digest(dirs[c] / rel, dirs[c])[:12] for c in cols]
    rows.append(f"{rel.parts[0]}\t{bam.name}\t" + "\t".join(h) + f"\t{len(set(h)) == 1}")
open(out, "w").write("\n".join(rows) + "\n")
print("\n".join(rows))
PY
  ); say "star threads1 exit=$?"
}
e3_series() {  # e3_series <tag> <eval_spec>: 12 runs, compare with n1 rep1, timelines, concurrency, timing
  local tag=$1 spec=$2 P=$O/$1
  for rep in 1 2 3; do for n in 1 2 4 8; do
    submit workflows/e3_airway_parallel.api.json "$R/${tag}_n${n}_rep${rep}" --set 2.max_parallel=$n || return 1
  done; done
  for rep in 1 2 3; do for n in 1 2 4 8; do
    [ "$n$rep" = 11 ] && continue
    "$PY" results/paper_validation/parallel/compare_parallel.py --a "$R/${tag}_n1_rep1" --b "$R/${tag}_n${n}_rep${rep}" \
      --spec "$spec" --out "$P/n${n}_rep${rep}" > "$R/${tag}_compare_n${n}_rep${rep}.log" 2>&1
    say "$tag compare n=$n rep=$rep exit=$?"
  done; done
  e3_summary "$tag"
}
e3_summary() {  # e3_summary <tag>: timelines, concurrency.tsv, timing.tsv from the finished runs
  local tag=$1 P=$O/$1
  # The regenerated Salmon node writes no run_manifest.json; per-sample start/end come from the
  # "start:"/"end:" lines salmon writes to logs/salmon_quant.log (1 s resolution).
  rm -rf "$P/timelines"
  "$PY" - "$R" "$tag" "$P/timelines" <<'PY'
import json, re, sys
from datetime import datetime
from pathlib import Path
R, tag, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
for d in sorted(R.glob(f"{tag}_n*_rep*")):
    if not d.is_dir():
        continue
    t = out / d.name[len(tag) + 1:]; t.mkdir(parents=True, exist_ok=True)
    for log in sorted(d.glob("SalmonQuantReads/*/logs/salmon_quant.log")):
        text = log.read_text()
        start, end = (datetime.strptime(re.search(rf"^{k}:\s+(.+)$", text, re.M).group(1).strip(),
                                        "%a %b %d %H:%M:%S %Y").isoformat() for k in ("start", "end"))
        (t / f"{log.parents[1].name}.json").write_text(json.dumps({"start_time": start, "end_time": end,
                                                                   "source": str(log.relative_to(R))}) + "\n")
PY
  "$PY" results/paper_validation/parallel/concurrency.py "$P/timelines" "$P/concurrency.tsv" > "$R/${tag}_concurrency.log" 2>&1
  "$PY" - "$R" "$tag" "$P/timing.tsv" <<'PY'
import json, glob, re, sys
R, tag, out = sys.argv[1:]
rows = []
for f in sorted(glob.glob(f"{R}/{tag}_n*_rep*/history.json")):
    n, rep = map(int, re.search(rf"{tag}_n(\d+)_rep(\d+)", f).groups())
    h = json.load(open(f)); r = h.get("resources", {})
    rows.append(f"{n}\t{rep}\t{h['wall_seconds']}\t{r.get('mean_cpu_percent')}\t{r.get('peak_rss_mb')}\t{h['status']['status_str']}")
open(out, "w").write("max_parallel\trepeat\twall_seconds\tmean_cpu_percent\tpeak_rss_mb\tstatus\n" + "\n".join(rows) + "\n")
PY
  say "$tag concurrency.tsv and timing.tsv written"
}
e3b_summary() { e3_summary e3b; }
e3_summary_e3() { e3_summary e3; }
e3b() { ( latest; say "salmon: $(salmon --version 2>&1)"
          e3_series e3b results/paper_validation/parallel_deterministic/eval_spec.json ); }
e3() {
  local S=$(conda env list | awk '$1=="salmon_2.5.1"{print $NF}')
  [ -n "$S" ] || { say "STOP: no salmon_2.5.1 env"; return 1; }
  ( latest; export COMFYBIO_TOOL_PATH="$S/bin"; say "salmon: $("$S/bin/salmon" --version 2>&1)"
    e3_series e3 results/paper_validation/parallel/eval_spec.json )
}

{ echo "repo $(git rev-parse HEAD)"; echo "comfyui $(git -C "$WORK/ComfyUI" rev-parse HEAD 2>/dev/null)"; nproc; } > "$R/commit.txt"
steps=("$@"); [ ${#steps[@]} -gt 0 ] || steps=(e1 e2 smoke node_smoke parallel_smoke e3b e3)
for s in "${steps[@]}"; do
  say "== $s start"
  $s || { say "STOP at $s"; exit 1; }
done
say "REGEN_RERUN_DONE"
