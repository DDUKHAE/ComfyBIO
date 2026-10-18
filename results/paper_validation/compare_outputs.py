#!/usr/bin/env python
"""Compare two GSE110004 paper-path output roots against the pre-registered tolerances.

Both roots use the ComfyUI output layout (Cutadapt/, STARAlignReads/<run>/, RSEMCalculateExpression/,
DESeq2/, BedtoolsGenomeCoverage/, STARGenomeGenerate/). File names differ between the native reference,
the nodes before and the nodes after regeneration (Supp. File S2); _pick takes whichever exists.
E1: --a <ComfyUI output dir> --b <native output dir>
E2: --a <E1 ComfyUI output dir> --b <round-trip output dir>   (also diffs commands.jsonl argv)

Usage:
  python results/paper_validation/compare_outputs.py --a A --b B \
      --spec results/paper_validation/stability/eval_spec.json --out <report dir>
"""

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

RUNS = ["SRR6357070", "SRR6357072", "SRR6357076", "SRR6357077"]
BIN = 1000


def _pick(*paths):
    return next((f for f in paths if f.is_file()), paths[0])


def _cutadapt_pairs(root, run):
    log = _pick(root / "Cutadapt" / f"{run}_cutadapt.log", root / "Cutadapt" / f"{run}.cutadapt.txt").read_text()
    return int(re.search(r"Pairs written \(passing filters\):\s+([\d,]+)", log).group(1).replace(",", ""))


def _star_field(root, run, field):
    d = root / "STARAlignReads" / run
    for line in _pick(d / "Log.final.out", d / f"{run}.Log.final.out").read_text().splitlines():
        if line.strip().startswith(field):
            return int(line.split("|")[1])
    raise KeyError(field)


def _passes(rule, a, b):
    """Elementwise pass mask; NA in both is a match, NA in one only is not."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    both_na, one_na = np.isnan(a) & np.isnan(b), np.isnan(a) ^ np.isnan(b)
    if rule["rule"] == "exact":
        ok = a == b
    elif rule["rule"] == "abs":
        ok = np.abs(a - b) <= rule["atol"]
    else:  # allclose
        ok = np.isclose(a, b, rtol=rule["rtol"], atol=rule["atol"])
    return (ok | both_na) & ~one_na


def _bins(bedgraph, sizes):
    cov = {c: np.zeros(-(-n // BIN)) for c, n in sizes.items()}
    for line in bedgraph.read_text().splitlines():
        c, s, e, v = line.split("\t")[:4]
        s, e, v = int(s), int(e), float(v)
        for b in range(s // BIN, (e - 1) // BIN + 1):
            cov[c][b] += v * (min(e, (b + 1) * BIN) - max(s, b * BIN)) / BIN
    return np.concatenate([cov[c] for c in sorted(cov)])


def _commands(root):
    """{relative commands.jsonl path: [argv with the root replaced]}"""
    out = {}
    for f in sorted(root.rglob("commands.jsonl")):
        rows = [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
        out[str(f.relative_to(root))] = [[a.replace(str(root), "<ROOT>") for a in r["argv"]] for r in rows]
    return out


def compare(a, b, spec):
    tol = spec["tolerances"]
    rows = []

    def add(metric, item, va, vb, rule):
        ok = bool(_passes(rule, [va], [vb])[0])
        rows.append({"metric": metric, "item": item, "a": va, "b": vb, "abs_diff": abs(float(va) - float(vb))
                     if not (pd.isna(va) or pd.isna(vb)) else np.nan, "pass": ok})

    for run in RUNS:
        add("cutadapt_pairs_written", run, _cutadapt_pairs(a, run), _cutadapt_pairs(b, run),
            tol["cutadapt_pairs_written"])
        for metric, field in [("star_uniquely_mapped_reads", "Uniquely mapped reads number"),
                              ("star_multimapped_reads", "Number of reads mapped to multiple loci")]:
            add(metric, run, _star_field(a, run, field), _star_field(b, run, field), tol[metric])
        # node runs write <run>.genes.results; the CLI reference script writes <run>_rsem.genes.results
        ga, gb = (pd.read_csv(_pick(*(r / "RSEMCalculateExpression" / f"{run}{x}.genes.results" for x in ("", "_rsem"))),
                              sep="\t", index_col="gene_id") for r in (a, b))
        gb = gb.reindex(ga.index)
        for metric, col in [("rsem_expected_count", "expected_count"), ("rsem_tpm", "TPM")]:
            for gene, va, vb in zip(ga.index, ga[col], gb[col]):
                add(metric, f"{run}:{gene}", va, vb, tol[metric])

    da, db = (pd.read_csv(r / "DESeq2" / "deseq2_results.csv", index_col="gene_id") for r in (a, b))
    db = db.reindex(da.index)
    for col in ["log2FoldChange", "pvalue", "padj"]:
        for gene, va, vb in zip(da.index, da[col], db[col]):
            add(f"deseq2_{col}", gene, va, vb, tol[f"deseq2_{col}"])

    g = a / "STARGenomeGenerate"
    sizes = dict(line.split()[:2] for line in _pick(g / "chrNameLength.txt", g / "star_index" / "chrNameLength.txt").read_text().splitlines())
    sizes = {c: int(n) for c, n in sizes.items()}
    cov_rule = tol["coverage_1kb_bins"]
    for run in RUNS:
        for strand, short in (("forward", "fwd"), ("reverse", "rev")):
            name = f"{run}_{strand}.bedgraph"
            xa, xb = (_bins(_pick(r / "BedtoolsGenomeCoverage" / name, r / "BedtoolsGenomeCoverage" / f"{run}.{short}.bedgraph"), sizes)
                      for r in (a, b))
            r = 1.0 if np.array_equal(xa, xb) else float(np.corrcoef(xa, xb)[0, 1])
            maxabs = float(np.max(np.abs(xa - xb)))
            rows.append({"metric": "coverage_1kb_bins", "item": name, "a": r, "b": maxabs, "abs_diff": maxabs,
                         "pass": r >= cov_rule["min_pearson_r"] and maxabs <= cov_rule["max_abs_diff"]})

    ca, cb = _commands(a), _commands(b)
    if ca and cb:  # E2 only: native runs do not write commands.jsonl
        for key in sorted(set(ca) | set(cb)):
            same = ca.get(key) == cb.get(key)
            rows.append({"metric": "commands_argv", "item": key, "a": len(ca.get(key, [])),
                         "b": len(cb.get(key, [])), "abs_diff": np.nan, "pass": same})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", required=True, type=Path)
    ap.add_argument("--b", required=True, type=Path)
    ap.add_argument("--spec", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    df = compare(args.a.resolve(), args.b.resolve(), json.loads(args.spec.read_text()))
    args.out.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out / "concordance.tsv", sep="\t", index=False)
    summary = {
        "a": str(args.a), "b": str(args.b), "spec": str(args.spec),
        "metrics": {m: {"items": int(len(g)), "passed": int(g["pass"].sum()),
                        "max_abs_diff": None if g["abs_diff"].isna().all() else float(g["abs_diff"].max())}
                    for m, g in df.groupby("metric")},
        "all_passed": bool(df["pass"].all()),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
