#!/usr/bin/env python
"""Apply the registered criteria (eval_spec.json) to the compare_outputs.py summaries of each perturbation.

Usage (repo root): python results/paper_validation/perturbation/judge.py
Reads results/paper_validation/perturbation/<id>/summary.json, writes verdict.tsv next to eval_spec.json.
Exit code 1 if any perturbation fails.
"""
import csv, json
from pathlib import Path

D = Path("results/paper_validation/perturbation")
spec = json.load(open(D / "eval_spec.json"))
rows = []
for p in spec["perturbations"]:
    m = json.load(open(D / p["id"] / "summary.json"))["metrics"]
    off = {k: v["items"] - v["passed"] for k, v in m.items() if k != "commands_argv"}
    detected = any(off[k] > 0 for k in p["target"])
    clean = all(off[k] == 0 for k in p["not_downstream"])
    rows.append({"id": p["id"], "node": p["cls"], "input": p["input"],
                 "target": ";".join(f"{k}={off[k]}/{m[k]['items']}" for k in p["target"]),
                 "not_downstream_outside": sum(off[k] for k in p["not_downstream"]),
                 "reported": ";".join(f"{k}={v}/{m[k]['items']}" for k, v in off.items()
                                      if k not in p["target"] and k not in p["not_downstream"]),
                 "detected": detected, "no_false_difference": clean, "pass": detected and clean})
with open(D / "verdict.tsv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0], delimiter="\t")
    w.writeheader(); w.writerows(rows)
for r in rows:
    print("\t".join(str(v) for v in r.values()))
ok = all(r["pass"] for r in rows)
print("ALL PASS" if ok else "FAIL")
raise SystemExit(0 if ok else 1)
