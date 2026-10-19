#!/usr/bin/env python3
"""Follow the codex sessions live: commands, file edits and messages from the newest <logs>/*.jsonl.

Switches to a newer session log when one appears. Ctrl-C to stop.
Usage: python3 results/paper_validation/node_regeneration/full/watch.py [~/cbw_regen/logs]
"""
import json
import sys
import time
from pathlib import Path

logs = Path(sys.argv[1] if len(sys.argv) > 1 else "~/cbw_regen/logs").expanduser()


def show(line):
    try:
        e = json.loads(line)
    except ValueError:
        return
    it, t = e.get("item") or {}, time.strftime("%H:%M:%S")
    kind = it.get("type")
    if e.get("type") == "item.started" and kind == "command_execution":
        print(f"{t} $ {it.get('command', '')[:300]}")
    elif e.get("type") != "item.completed":
        if e.get("type") in ("turn.failed", "error"):
            print(f"{t} !! {json.dumps(e, ensure_ascii=False)[:300]}")
    elif kind == "command_execution":
        print(f"{t}   -> exit {it.get('exit_code')}")
    elif kind == "file_change":
        print(f"{t} ✎ " + ", ".join(f"{c.get('kind')} {c.get('path')}" for c in it.get("changes", [])))
    elif kind == "agent_message":
        print(f"{t} 💬 {it.get('text', '')}")
    elif kind == "web_search":
        print(f"{t} 🔎 {it.get('query', '')}")
    sys.stdout.flush()


cur, f = None, None
while True:
    newest = max(logs.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, default=None)
    if newest and newest != cur:
        cur, f = newest, open(newest, encoding="utf-8")
        print(f"\n===== {cur.name} =====")
    line = f.readline() if f else ""
    if line:
        show(line)
    else:
        time.sleep(1)
