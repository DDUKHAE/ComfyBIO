#!/usr/bin/env python
"""Compare the E1 bigWig files of path A and path B (additional check, not a registered E1 metric).

Each bigWig is converted back with UCSC bigWigToBedGraph and compared interval by interval.
Usage (repo root): python results/paper_validation/perturbation/bigwig_check.py <path A dir> <path B dir> <bigWigToBedGraph>
Writes results/paper_validation/perturbation/bigwig_check.tsv.
"""
import csv, subprocess, sys, tempfile
from pathlib import Path

a_dir, b_dir, tool = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
RUNS = ["SRR6357070", "SRR6357072", "SRR6357076", "SRR6357077"]


def intervals(bw):
    with tempfile.NamedTemporaryFile(suffix=".bedGraph") as t:
        subprocess.run([tool, str(bw), t.name], check=True)
        return [(c, int(s), int(e), float(v)) for c, s, e, v in (l.split() for l in open(t.name))]


rows = []
for run in RUNS:
    for short, long in (("fwd", "forward"), ("rev", "reverse")):
        a = intervals(a_dir / "BedGraphToBigWig" / f"{run}.{short}.bw")
        b = intervals(b_dir / "BedGraphToBigWig" / f"{run}_{long}.bigWig")
        same_iv = [x[:3] for x in a] == [x[:3] for x in b]
        maxd = max((abs(x[3] - y[3]) for x, y in zip(a, b)), default=0.0) if same_iv else None
        rows.append({"run": run, "strand": long, "intervals_a": len(a), "intervals_b": len(b),
                     "same_intervals": same_iv, "max_abs_diff": maxd})
out = Path("results/paper_validation/perturbation/bigwig_check.tsv")
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0], delimiter="\t")
    w.writeheader(); w.writerows(rows)
for r in rows:
    print("\t".join(str(v) for v in r.values()))
