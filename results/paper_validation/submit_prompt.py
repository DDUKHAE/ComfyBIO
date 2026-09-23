#!/usr/bin/env python
"""Queue an API-format workflow on a running ComfyUI server and wait for it to finish.

Saves the server's history record (inputs, outputs, status, timing) next to --save.
Exits non-zero when ComfyUI reports an execution error.

--set NODE.INPUT=VALUE overrides one widget (repeatable; VALUE parsed as JSON when it can be),
e.g. --set 2.max_parallel=4. --monitor-pid samples CPU and memory of that process and all its
children every second (needs psutil) and writes <save>.resources.tsv plus a summary.

Usage:
  python results/paper_validation/submit_prompt.py --workflow workflows/paper_gse110004_methods.api.json \
      --server http://127.0.0.1:8188 --save <dir>/history.json
"""

import argparse
import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path


def _call(url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def _sample(proc, t, seen):
    """(seconds, CPU % summed over the process tree, RSS MB summed, process count).

    cpu_percent is measured since the previous call on the same Process object, so objects are
    kept in `seen` across samples; a process's first sample counts as 0.
    """
    import psutil
    try:
        tree = [proc] + proc.children(recursive=True)
    except psutil.NoSuchProcess:
        tree = [proc]
    procs = [seen.setdefault(p.pid, p) for p in tree]
    cpu = rss = 0.0
    for p in procs:
        try:
            cpu += p.cpu_percent(interval=None)  # since this process's previous sample
            rss += p.memory_info().rss / 2**20
        except psutil.NoSuchProcess:
            pass
    return t, cpu, rss, len(procs)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workflow", required=True, type=Path)
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    ap.add_argument("--save", required=True, type=Path)
    ap.add_argument("--poll", type=float, default=1.0)
    ap.add_argument("--set", action="append", default=[], metavar="NODE.INPUT=VALUE")
    ap.add_argument("--monitor-pid", type=int)
    args = ap.parse_args()

    prompt = json.loads(args.workflow.read_text())
    for item in args.set:
        key, value = item.split("=", 1)
        node, name = key.split(".", 1)
        if name not in prompt[node]["inputs"]:
            sys.exit(f"--set {item}: node {node} has no input {name}")
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            pass
        prompt[node]["inputs"][name] = value
    proc = None
    samples, seen = [], {}
    if args.monitor_pid:
        import psutil
        proc = psutil.Process(args.monitor_pid)
    started = time.time()
    queued = _call(f"{args.server}/prompt", {"prompt": prompt, "client_id": str(uuid.uuid4())})
    if queued.get("node_errors"):
        print(json.dumps(queued["node_errors"], indent=2), file=sys.stderr)
        sys.exit(2)
    pid = queued["prompt_id"]
    print(f"queued {pid}")

    while True:
        if proc is not None:
            samples.append(_sample(proc, time.time() - started, seen))
        hist = _call(f"{args.server}/history/{pid}")
        if pid in hist and hist[pid].get("status", {}).get("completed") is not None:
            break
        time.sleep(args.poll)

    record = hist[pid]
    record["wall_seconds"] = round(time.time() - started, 2)
    record["overrides"] = args.set
    if samples:
        tsv = args.save.with_name(args.save.stem + ".resources.tsv")
        tsv.parent.mkdir(parents=True, exist_ok=True)
        tsv.write_text("seconds\tcpu_percent\trss_mb\tprocesses\n"
                       + "".join(f"{t:.1f}\t{c:.1f}\t{m:.1f}\t{n}\n" for t, c, m, n in samples))
        record["resources"] = {
            "mean_cpu_percent": round(sum(c for _, c, _, _ in samples) / len(samples), 1),
            "peak_rss_mb": round(max(m for _, _, m, _ in samples), 1),
            "peak_processes": max(n for _, _, _, n in samples),
            "samples": len(samples),
        }
    args.save.parent.mkdir(parents=True, exist_ok=True)
    args.save.write_text(json.dumps(record, indent=2) + "\n")
    status = record["status"]
    print(f"status={status.get('status_str')} wall={record['wall_seconds']}s -> {args.save}")
    sys.exit(0 if status.get("status_str") == "success" else 1)


if __name__ == "__main__":
    main()
