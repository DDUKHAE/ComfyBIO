#!/usr/bin/env python
"""Figures 3 (E1 analysis stability) and 4 (E2 workflow reproducibility) from the result tables.

Reads only committed result files under <root>/results/paper_validation:
  stability/report/concordance.tsv, stability/report/summary.json,
  reproducibility/round{1,2,3}/summary.json, reproducibility/workflow_sha256.txt,
  runs/{e1_comfy,e2_round1,e2_round2,e2_round3,smoke_latest}.history.json

Usage:
  python results/paper_validation/make_figures_e1_e2.py [--root .] [--out figures]
"""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

# Reference palette (dataviz skill, light mode); pair validated all-pairs.
BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8983", "#e4e3df", "#fcfcfb"
PASS_FILL = "#dbe8f8"  # light step of the blue ramp

METRICS = [  # (key, label) in pipeline order
    ("cutadapt_pairs_written", "cutadapt pairs written"),
    ("star_uniquely_mapped_reads", "STAR uniquely mapped"),
    ("star_multimapped_reads", "STAR multi-mapped"),
    ("rsem_expected_count", "RSEM expected_count"),
    ("rsem_tpm", "RSEM TPM"),
    ("deseq2_log2FoldChange", "DESeq2 log2FC"),
    ("deseq2_pvalue", "DESeq2 p-value"),
    ("deseq2_padj", "DESeq2 padj"),
    ("coverage_1kb_bins", "Strand coverage (1 kb bins)"),
]

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
})


def _panel(ax, letter):
    ax.text(-0.16, 1.06, letter, transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")


def _identity(ax, lo, hi):
    ax.plot([lo, hi], [lo, hi], color=MUTED, lw=0.8, ls=(0, (4, 3)), zorder=1)
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_aspect("equal")
    ax.grid(color=GRID, lw=0.5)
    ax.set_axisbelow(True)


def figure3(base, out):
    c = pd.read_csv(base / "stability/report/concordance.tsv", sep="\t")
    fig = plt.figure(figsize=(7.2, 5.6))
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 0.85], hspace=0.55, wspace=0.45)
    axes = [fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, :])]

    # A: RSEM expected_count, 124 genes x 4 runs
    ax = axes[0]
    r = c[c.metric == "rsem_expected_count"]
    xa, xb = np.log10(r.a + 1), np.log10(r.b + 1)
    hi = float(np.ceil(max(xa.max(), xb.max()) * 2) / 2)
    _identity(ax, -0.1, hi)
    ax.scatter(xa, xb, s=14, color=BLUE, edgecolors=SURFACE, linewidths=0.4, zorder=2)
    ax.set_xlabel("ComfyBIOWMS  log10(count + 1)")
    ax.set_ylabel("Native CLI  log10(count + 1)")
    ax.set_title("RSEM expected_count", color=INK, loc="left")
    ax.text(0.04, 0.96, f"{len(r)} gene x run values\nmax abs. difference = {r.abs_diff.max():g}",
            transform=ax.transAxes, va="top", fontsize=7, color=INK2)
    _panel(ax, "A")

    # B: DESeq2 log2 fold change, genes with a test result; padj <= 0.01 highlighted and labelled
    ax = axes[1]
    lfc = c[c.metric == "deseq2_log2FoldChange"].set_index("item")
    padj = c[c.metric == "deseq2_padj"].set_index("item")["a"]
    lfc = lfc[lfc.a.notna()]
    sig = padj.reindex(lfc.index) <= 0.01
    lim = float(np.ceil(np.abs(lfc[["a", "b"]].values).max()))
    _identity(ax, -lim, lim)
    ax.scatter(lfc.a[~sig], lfc.b[~sig], s=14, color=BLUE, edgecolors=SURFACE, linewidths=0.4, zorder=2,
               label=f"padj > 0.01 (n = {int((~sig).sum())})")
    ax.scatter(lfc.a[sig], lfc.b[sig], s=22, color=ORANGE, edgecolors=SURFACE, linewidths=0.4, zorder=3,
               label=f"padj <= 0.01 (n = {int(sig.sum())})")
    # the four genes sit within 0.1 log2FC of each other, so they are listed instead of labelled
    ax.text(0.97, 0.04, "padj <= 0.01:\n" + "\n".join(sorted(lfc[sig].index)), transform=ax.transAxes,
            ha="right", va="bottom", fontsize=6.5, color=INK2)
    ax.set_xlabel("ComfyBIOWMS  log2FC")
    ax.set_ylabel("Native CLI  log2FC")
    ax.set_title("DESeq2, RAP1_IAA_30M vs WT", color=INK, loc="left")
    ax.legend(loc="upper left", fontsize=6.5, frameon=False, handletextpad=0.2, borderaxespad=0.2)
    _panel(ax, "B")

    # C: every pre-registered metric: items compared, all passed, max difference
    ax = axes[2]
    s = json.loads((base / "stability/report/summary.json").read_text())["metrics"]
    labels = [lab for _, lab in METRICS][::-1]
    items = [s[k]["items"] for k, _ in METRICS][::-1]
    passed = [s[k]["passed"] for k, _ in METRICS][::-1]
    y = np.arange(len(labels))
    ax.barh(y, items, height=0.62, color=PASS_FILL, zorder=1)
    ax.barh(y, passed, height=0.62, color=BLUE, zorder=2)
    ax.set_xscale("log")
    ax.set_xlim(1, 3000)
    ax.set_yticks(y, labels)
    ax.tick_params(axis="y", length=0)
    for yi, (k, _) in zip(y, METRICS[::-1]):
        ax.text(s[k]["items"] * 1.25, yi, f"{s[k]['passed']}/{s[k]['items']}", va="center", fontsize=6.5, color=INK2)
    ax.set_xlabel("Items compared (log scale), filled = passed")
    ax.set_title(f"Pre-registered metrics: all {sum(items):,} items passed, max abs. difference = 0",
                 color=INK, loc="left")
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.text(-0.22, 1.06, "C", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    _save(fig, out / "fig3_e1_stability")


def figure4(base, out):
    fig = plt.figure(figsize=(7.2, 4.4))
    gs = fig.add_gridspec(2, 2, height_ratios=[0.45, 2.2], width_ratios=[1.9, 1], hspace=0.55, wspace=0.75)

    # A: procedure
    ax = fig.add_axes([-0.13, 0.83, 1.11, 0.15])  # full figure width, independent of B's label margin
    ax.set_axis_off()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 1)
    sha = dict(line.split()[::-1] for line in (base / "reproducibility/workflow_sha256.txt").read_text().splitlines())
    api_sha = sha["workflows/paper_gse110004_methods.api.json"][:8]
    boxes = [
        (0.1, "Saved workflow\npaper_gse110004_methods.api.json\nsha256 " + api_sha),
        (3.55, "Fresh ComfyUI process\nempty output directory\nqueued via /prompt, x3"),
        (7.0, "Compare with E1 path A\n9 pre-registered metrics\n+ commands.jsonl argv"),
    ]
    for x, text in boxes:
        ax.add_patch(FancyBboxPatch((x, 0.08), 2.9, 0.84, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc=PASS_FILL, ec=BLUE, lw=0.8))
        ax.text(x + 1.45, 0.5, text, ha="center", va="center", fontsize=7, color=INK)
    for x0, x1 in [(3.02, 3.53), (6.47, 6.98)]:
        ax.add_patch(FancyArrowPatch((x0, 0.5), (x1, 0.5), arrowstyle="-|>", mutation_scale=9, color=INK2, lw=0.8))
    ax.text(0.0, 1.05, "A", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    # B: metric x round grid
    ax = fig.add_subplot(gs[1, 0])
    rounds = [json.loads((base / f"reproducibility/round{i}/summary.json").read_text())["metrics"] for i in (1, 2, 3)]
    rows = METRICS + [("commands_argv", "Command argv (commands.jsonl)")]
    for ri, (k, label) in enumerate(rows):
        for ci, m in enumerate(rounds):
            v = m[k]
            ok = v["passed"] == v["items"]
            ax.add_patch(plt.Rectangle((ci + 0.04, ri + 0.06), 0.92, 0.88, fc=PASS_FILL if ok else "#f7d9cc",
                                       ec=SURFACE, lw=1.5))
            ax.text(ci + 0.5, ri + 0.5, f"{v['passed']}/{v['items']}", ha="center", va="center", fontsize=6.5,
                    color=INK)
    ax.set_xlim(0, 3)
    ax.set_ylim(len(rows), 0)
    ax.set_xticks([0.5, 1.5, 2.5], ["Rerun 1", "Rerun 2", "Rerun 3"])
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(len(rows)) + 0.5, [lab for _, lab in rows])
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("Items equal to E1 path A (passed/compared)", color=INK, loc="left", pad=16)
    ax.text(-0.62, 1.07, "B", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    # C: wall time of each end-to-end run
    ax = fig.add_subplot(gs[1, 1])
    runs = [("e1_comfy", "E1 path A"), ("e2_round1", "Rerun 1"), ("e2_round2", "Rerun 2"),
            ("e2_round3", "Rerun 3"), ("smoke_latest", "Latest tools\n(smoke)")]
    secs = [json.loads((base / f"runs/{n}.history.json").read_text())["wall_seconds"] for n, _ in runs]
    y = np.arange(len(runs))[::-1]
    ax.barh(y, secs, height=0.62, color=[BLUE] * 4 + [MUTED], zorder=2)
    for yi, v in zip(y, secs):
        ax.text(v + 4, yi, f"{v:.0f} s", va="center", fontsize=6.5, color=INK2)
    ax.set_yticks(y, [lab.replace("\n", " ") for _, lab in runs])
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Wall time (s)")
    ax.set_xlim(0, max(secs) * 1.25)
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.set_title("End-to-end run time", color=INK, loc="left")
    ax.text(-0.62, 1.07, "C", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    _save(fig, out / "fig4_e2_reproducibility")


def _save(fig, stem):
    stem.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(stem.with_suffix(".png"), dpi=300, bbox_inches="tight")
    fig.savefig(stem.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] {stem}.png / .pdf")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root holding results/paper_validation")
    ap.add_argument("--out", type=Path, default=Path("figures"))
    args = ap.parse_args()
    base = args.root / "results/paper_validation"
    figure3(base, args.out)
    figure4(base, args.out)


if __name__ == "__main__":
    main()
