#!/usr/bin/env python
"""Queue an API-format workflow on a running ComfyUI server and wait for it to finish.

Saves the server's history record (inputs, outputs, status, timing) next to --save.
Exits non-zero when ComfyUI reports an execution error.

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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workflow", required=True, type=Path)
    ap.add_argument("--server", default="http://127.0.0.1:8188")
    ap.add_argument("--save", required=True, type=Path)
    ap.add_argument("--poll", type=float, default=5.0)
    args = ap.parse_args()

    prompt = json.loads(args.workflow.read_text())
    started = time.time()
    queued = _call(f"{args.server}/prompt", {"prompt": prompt, "client_id": str(uuid.uuid4())})
    if queued.get("node_errors"):
        print(json.dumps(queued["node_errors"], indent=2), file=sys.stderr)
        sys.exit(2)
    pid = queued["prompt_id"]
    print(f"queued {pid}")

    while True:
        hist = _call(f"{args.server}/history/{pid}")
        if pid in hist and hist[pid].get("status", {}).get("completed") is not None:
            break
        time.sleep(args.poll)

    record = hist[pid]
    record["wall_seconds"] = round(time.time() - started, 2)
    args.save.parent.mkdir(parents=True, exist_ok=True)
    args.save.write_text(json.dumps(record, indent=2) + "\n")
    status = record["status"]
    print(f"status={status.get('status_str')} wall={record['wall_seconds']}s -> {args.save}")
    sys.exit(0 if status.get("status_str") == "success" else 1)


if __name__ == "__main__":
    main()
