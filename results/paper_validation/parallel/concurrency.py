#!/usr/bin/env python
"""E3: did samples actually run max_parallel at a time? Read per-sample run_manifest.json start/end times.

Layout: <timelines>/n{N}_rep{R}/<sample>.json  (copied from SalmonQuantReads/<sample>/run_manifest.json)
Writes concurrency.tsv: max_parallel, repeat, samples, peak_concurrent, expected (= min(N, samples)), pass.

Usage:
  python results/paper_validation/parallel/concurrency.py <timelines dir> <out.tsv>
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path


def peak_overlap(intervals):
    """Largest number of [start, end) intervals open at the same instant."""
    events = sorted([(s, 1) for s, _ in intervals] + [(e, -1) for _, e in intervals], key=lambda x: (x[0], x[1]))
    now = peak = 0
    for _, step in events:  # ends sort before starts at the same instant
        now += step
        peak = max(peak, now)
    return peak


def load_run(run_dir):
    spans = []
    for f in sorted(run_dir.glob("*.json")):
        m = json.loads(f.read_text())
        spans.append((datetime.fromisoformat(m["start_time"]), datetime.fromisoformat(m["end_time"])))
    return spans


def main():
    timelines, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows = ["max_parallel\trepeat\tsamples\tpeak_concurrent\texpected\tpass"]
    for run_dir in sorted(p for p in timelines.iterdir() if p.is_dir()):
        n, rep = map(int, re.fullmatch(r"n(\d+)_rep(\d+)", run_dir.name).groups())
        spans = load_run(run_dir)
        peak, expected = peak_overlap(spans), min(n, len(spans))
        rows.append(f"{n}\t{rep}\t{len(spans)}\t{peak}\t{expected}\t{peak == expected}")
    out.write_text("\n".join(rows) + "\n")
    print("\n".join(rows))


def _check():
    t = [datetime(2026, 1, 1, 0, 0, s) for s in range(10)]
    assert peak_overlap([(t[0], t[2]), (t[2], t[4])]) == 1  # back-to-back is not overlap
    assert peak_overlap([(t[0], t[3]), (t[1], t[4]), (t[2], t[5])]) == 3
    assert peak_overlap([(t[0], t[9]), (t[1], t[2]), (t[3], t[4])]) == 2


if __name__ == "__main__":
    _check()
    main()
