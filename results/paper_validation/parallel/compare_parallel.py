#!/usr/bin/env python
"""E3: compare one airway run (e.g. max_parallel=4) against the max_parallel=1 baseline.

Both roots use the ComfyUI output layout: SalmonQuantReads/<run>/quant.sf, Tximport/gene_counts.tsv,
DESeq2/deseq2_results.csv.

Usage:
  python results/paper_validation/parallel/compare_parallel.py --a <N=1 output> --b <N=k output> \
      --spec results/paper_validation/parallel/eval_spec.json --out <report dir>
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

RUNS = ["SRR1039508", "SRR1039509", "SRR1039512", "SRR1039513",
        "SRR1039516", "SRR1039517", "SRR1039520", "SRR1039521"]


def _passes(rule, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    both_na, one_na = np.isnan(a) & np.isnan(b), np.isnan(a) ^ np.isnan(b)
    return (np.isclose(a, b, rtol=rule["rtol"], atol=rule["atol"]) | both_na) & ~one_na


def _block(metric, index, a, b, rule):
    ok = _passes(rule, a, b)
    diff = np.abs(np.asarray(a, float) - np.asarray(b, float))
    return pd.DataFrame({"metric": metric, "item": index, "a": a, "b": b, "abs_diff": diff, "pass": ok})


def compare(a, b, spec):
    tol = spec["tolerances"]
    parts = []
    for run in RUNS:
        qa, qb = (pd.read_csv(r / "SalmonQuantReads" / run / "quant.sf", sep="\t", index_col="Name")
                  for r in (a, b))
        qb = qb.reindex(qa.index)
        ids = [f"{run}:{t}" for t in qa.index]
        parts.append(_block("salmon_numreads", ids, qa["NumReads"].values, qb["NumReads"].values,
                            tol["salmon_numreads"]))
        parts.append(_block("salmon_tpm", ids, qa["TPM"].values, qb["TPM"].values, tol["salmon_tpm"]))

    # byte identity of quant.sf: what salmon >= 2.6.0 promises across runs and thread counts
    same = [hashlib.sha256((a / "SalmonQuantReads" / run / "quant.sf").read_bytes()).hexdigest()
            == hashlib.sha256((b / "SalmonQuantReads" / run / "quant.sf").read_bytes()).hexdigest() for run in RUNS]
    parts.append(pd.DataFrame({"metric": "salmon_quant_sf_identical", "item": RUNS, "a": np.nan, "b": np.nan,
                               "abs_diff": np.nan, "pass": same}))

    ca, cb = (pd.read_csv(r / "Tximport" / "gene_counts.tsv", sep="\t", index_col=0) for r in (a, b))
    cb = cb.reindex(index=ca.index, columns=ca.columns)
    stacked_a, stacked_b = ca.stack(future_stack=True), cb.stack(future_stack=True)
    parts.append(_block("gene_counts", [f"{s}:{g}" for g, s in stacked_a.index], stacked_a.values,
                        stacked_b.values, tol["gene_counts"]))

    da, db = (pd.read_csv(r / "DESeq2" / "deseq2_results.csv", index_col="gene_id") for r in (a, b))
    db = db.reindex(da.index)
    for col in ["log2FoldChange", "pvalue", "padj"]:
        parts.append(_block(f"deseq2_{col}", da.index, da[col].values, db[col].values, tol[f"deseq2_{col}"]))
    return pd.concat(parts, ignore_index=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", required=True, type=Path)
    ap.add_argument("--b", required=True, type=Path)
    ap.add_argument("--spec", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    df = compare(args.a.resolve(), args.b.resolve(), json.loads(args.spec.read_text()))
    args.out.mkdir(parents=True, exist_ok=True)
    df[~df["pass"]].to_csv(args.out / "mismatches.tsv", sep="\t", index=False)
    summary = {
        "a": str(args.a), "b": str(args.b),
        "metrics": {m: {"items": int(len(g)), "passed": int(g["pass"].sum()),
                        "max_abs_diff": float(np.nanmax(g["abs_diff"])) if g["abs_diff"].notna().any() else None}
                    for m, g in df.groupby("metric")},
        "all_passed": bool(df["pass"].all()),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
