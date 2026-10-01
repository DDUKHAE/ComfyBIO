#!/usr/bin/env python
"""Main figures of manuscript_bioinformatics.md: 1 (system + canvas), 2 (E1), 3 (E2), 4 (E3).

Figure 1 panel B is the workflow-embedded canvas export workflows/paper_gse110004_methods.png.
Figures 2-4 read only committed result files under <root>/results/paper_validation:
  stability/report/concordance.tsv, stability/report/summary.json, stability/positive_control/summary.json,
  parallel/concurrency.tsv, parallel/timelines/n*_rep*/*.json, parallel/n*_rep*/summary.json,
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
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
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


def _box(ax, x, y, w, h, title, lines=(), fc=SURFACE, ec=INK2, step=0.33):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.1", fc=fc, ec=ec, lw=0.8))
    ax.text(x + 0.18, y + h - 0.16, title, ha="left", va="top", fontsize=7.5, fontweight="bold", color=INK)
    for i, line in enumerate(lines):
        ax.text(x + 0.18, y + h - 0.52 - step * i, line, ha="left", va="top", fontsize=6.5, color=INK2)


def _arrow(ax, x, y0, y1):
    ax.add_patch(FancyArrowPatch((x, y0), (x, y1), arrowstyle="-|>", mutation_scale=9, color=INK2, lw=0.8))


def figure1(base, out):
    img = plt.imread(base.parents[1] / "workflows/paper_gse110004_methods.png")
    h = img.shape[0]
    img = img[int(0.03 * h):int(0.875 * h)]  # graph area only: drop the empty canvas and the FPS overlay below it
    fig = plt.figure(figsize=(7.2, 6.3))

    ax = fig.add_axes([0.0, 0.37, 1.0, 0.61])
    ax.set_axis_off()
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.08, 7.3)
    _box(ax, 0.2, 6.35, 9.6, 0.85, "Inputs", ["FASTQ, BAM, FASTA/GTF, sample sheet CSV; tool parameters are node widgets"])
    _arrow(ax, 5.0, 6.33, 6.0)
    _box(ax, 0.2, 4.82, 9.6, 1.16, "ComfyUI (used as is)",
         ["Browser graph editor, DAG execution, job queue",
          "Cache key per node: its inputs and parameters (IS_CHANGED: file modification time, size) plus all upstream nodes"])
    _arrow(ax, 5.0, 4.8, 4.5)
    ax.add_patch(FancyBboxPatch((0.2, 1.1), 9.6, 3.36, boxstyle="round,pad=0.02,rounding_size=0.1", fc=SURFACE,
                                ec=BLUE, lw=1.0, ls=(0, (4, 2))))
    ax.text(0.38, 4.32, "ComfyBIOWMS: 101 nodes in 10 modules", ha="left", va="top", fontsize=8, fontweight="bold",
            color=BLUE)
    ax.text(0.38, 3.98, "Files stay on disk; nodes pass file paths as strings (a batch is a comma-separated list)",
            ha="left", va="top", fontsize=6.5, color=INK2)
    _box(ax, 0.45, 1.25, 4.35, 2.4, "In-process nodes (Python)",
         ["Biopython, Scanpy, tximport", "Input checks and format conversion",
          "Plots returned as IMAGE for on-canvas preview"], fc=PASS_FILL, ec=BLUE)
    _box(ax, 5.2, 1.25, 4.35, 2.4, "Command-line tool nodes",
         ["BioCommandRunner runs each tool in its domain Conda env", "Arguments as a list (shlex.split), no shell",
          "Non-zero exit stops downstream nodes", "max_parallel: samples of a batch run concurrently",
          "Writes run_manifest.sh/.json and commands.jsonl"], fc=PASS_FILL, ec=BLUE)
    _arrow(ax, 5.0, 1.08, 0.8)
    _box(ax, 0.2, 0.0, 9.6, 0.78, "Outputs and provenance",
         ["Result files, run_manifest.sh/.json, commands.jsonl, ComfyUI history.json"])
    ax.text(0.0, 7.22, "A", fontsize=11, fontweight="bold", color=INK, va="bottom")

    ax = fig.add_axes([0.0, 0.0, 1.0, 0.31])
    ax.imshow(img)
    ax.set_axis_off()
    ax.text(0.0, 1.03, "B", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")
    ax.text(0.035, 1.035, "GSE110004 Methods as a ComfyBIOWMS graph in the ComfyUI editor (17 nodes)",
            transform=ax.transAxes, fontsize=9, color=INK, va="bottom")
    _save(fig, out / "fig1_system_canvas")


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

    # C: share of items within the pre-registered tolerance: native CLI (the test) vs latest tools (positive control)
    ax = axes[2]
    native = json.loads((base / "stability/report/summary.json").read_text())["metrics"]
    latest = json.loads((base / "stability/positive_control/summary.json").read_text())["metrics"]
    rows = METRICS + [("commands_argv", "Command argv (commands.jsonl)")]
    y = np.arange(len(rows))[::-1]
    for yi, (k, _) in zip(y, rows):
        ax.plot([0, 100], [yi, yi], color=GRID, lw=0.6, zorder=1)
        if k in native:
            v = native[k]
            ax.scatter(100 * v["passed"] / v["items"], yi + 0.14, s=34, color=BLUE, edgecolors=SURFACE,
                       linewidths=0.5, zorder=3)
        else:  # the native script does not write commands.jsonl
            ax.text(101, yi + 0.14, "n/a (native run keeps no command log)", va="center", ha="right",
                    fontsize=6.5, color=MUTED)
        v = latest[k]
        pct = 100 * v["passed"] / v["items"]
        ax.scatter(pct, yi - 0.14, s=34, color=AQUA, edgecolors=SURFACE, linewidths=0.5, zorder=3)
        if pct < 100:
            ax.text(pct + 2.5 if pct < 80 else pct - 2.5, yi - 0.14, f"{v['passed']}/{v['items']}",
                    va="center", ha="left" if pct < 80 else "right", fontsize=6.5, color=INK2)
    ax.set_yticks(y, [lab for _, lab in rows])
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(-4, 104)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.set_xlabel("Items within the pre-registered tolerance (%)")
    ax.set_title("Same comparison: native CLI (test) and latest tool versions (positive control)",
                 color=INK, loc="left")
    ax.scatter([], [], s=34, color=BLUE, label="ComfyBIOWMS vs native CLI, paper versions")
    ax.scatter([], [], s=34, color=AQUA, label="ComfyBIOWMS paper versions vs latest versions")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.2), ncol=2, fontsize=6.5, frameon=False)
    for sp in ("left",):
        ax.spines[sp].set_visible(False)
    ax.text(-0.22, 1.06, "C", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    _save(fig, out / "fig2_e1_stability")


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
    rounds = [json.loads((base / f"reproducibility/{d}/summary.json").read_text())["metrics"]
              for d in ("round1", "round2", "round3", "ui")]
    rows = METRICS + [("commands_argv", "Command argv (commands.jsonl)")]
    for ri, (k, label) in enumerate(rows):
        for ci, m in enumerate(rounds):
            v = m[k]
            ok = v["passed"] == v["items"]
            ax.add_patch(plt.Rectangle((ci + 0.04, ri + 0.06), 0.92, 0.88, fc=PASS_FILL if ok else "#fbe1d6",
                                       ec=SURFACE, lw=1.5))
            note = "\n(order only)" if k == "commands_argv" and not ok else ""  # same argv, other order
            ax.text(ci + 0.5, ri + 0.5, f"{v['passed']}/{v['items']}{note}", ha="center", va="center",
                    fontsize=6.5 if not note else 5.5, color=INK)
    ax.set_xlim(0, 4)
    ax.set_ylim(len(rows), 0)
    ax.set_xticks([0.5, 1.5, 2.5, 3.5], ["API\nrerun 1", "API\nrerun 2", "API\nrerun 3", "UI\nload + run"])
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

    _save(fig, out / "fig3_e2_reproducibility")


def figure5(base, out):
    from datetime import datetime
    fig = plt.figure(figsize=(7.2, 5.0))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.35, 1], hspace=0.6, wspace=0.45)
    ns = [1, 2, 4, 8]
    jitter = {1: -0.18, 2: 0.0, 3: 0.18}

    # A: per-sample Salmon intervals, E3b (salmon 2.8.0) repeat 1 of each max_parallel
    ax = fig.add_subplot(gs[0, :])
    tl = base / "parallel_deterministic/timelines"
    ytick, ylab, yi = [], [], 0
    for n in ns:
        spans = []
        for f in sorted((tl / f"n{n}_rep1").glob("*.json")):
            m = json.loads(f.read_text())
            spans.append((datetime.fromisoformat(m["start_time"]), datetime.fromisoformat(m["end_time"])))
        t0 = min(s0 for s0, _ in spans)
        for s0, s1 in spans:
            ax.barh(yi, (s1 - s0).total_seconds(), left=(s0 - t0).total_seconds(), height=0.72, color=AQUA,
                    edgecolor=SURFACE, lw=0.6)
            yi += 1
        end = max((s1 - t0).total_seconds() for _, s1 in spans)
        ax.text(end + 12, yi - len(spans) / 2 - 0.5, f"{end:.0f} s", va="center", fontsize=6.5, color=INK2)
        ytick.append(yi - len(spans) / 2 - 0.5)
        ylab.append(f"max_parallel = {n}")
        yi += 1.5
    ax.set_yticks(ytick, ylab)
    ax.set_ylim(yi - 1, -1)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Time since the first sample started (s); one bar per sample, 8 samples per run")
    ax.set_title("Salmon runs inside one SalmonQuantReads node (E3b, salmon 2.8.0, repeat 1)", color=INK, loc="left")
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.text(-0.1, 1.04, "A", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    # B: peak concurrency vs setting, E3 and E3b
    ax = fig.add_subplot(gs[1, 0])
    ax.plot([0.5, 8.5], [0.5, 8.5], color=MUTED, lw=0.8, ls=(0, (4, 3)), zorder=1)
    total = passed = 0
    # E3 left of the tick, E3b right of it, repeats side by side, so all 24 points are visible
    for sub_, dx in (("parallel", -0.3), ("parallel_deterministic", 0.3)):
        cc = pd.read_csv(base / sub_ / "concurrency.tsv", sep="\t")
        total, passed = total + len(cc), passed + int(cc["pass"].sum())
        colors = [AQUA if sub_ == "parallel_deterministic" else (MUTED if n == 1 else BLUE) for n in cc.max_parallel]
        ax.scatter(cc.max_parallel + dx + (cc.repeat - 2) * 0.12, cc.peak_concurrent, s=18, c=colors,
                   edgecolors=SURFACE, linewidths=0.4, zorder=2)
    for color, label in ((MUTED, "E3 sequential (max_parallel = 1)"), (BLUE, "E3 parallel (salmon 2.5.1)"),
                         (AQUA, "E3b (salmon 2.8.0)")):
        ax.scatter([], [], s=18, color=color, label=label)
    ax.set_xticks(ns)
    ax.set_yticks(ns)
    ax.set_xlim(0.2, 8.8)
    ax.set_ylim(0.3, 8.7)
    ax.set_xlabel("max_parallel (setting)")
    ax.set_ylabel("Peak samples running at once")
    ax.set_title(f"{passed}/{total} runs match the setting", color=INK, loc="left")
    ax.legend(loc="upper left", fontsize=6.5, frameon=False, borderaxespad=0.2)
    ax.grid(color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.text(-0.3, 1.06, "B", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    # C: share of Salmon NumReads beyond tolerance vs max_parallel = 1 repeat 1
    ax = fig.add_subplot(gs[1, 1])
    pts = {}
    for sub_ in ("parallel", "parallel_deterministic"):
        for d in sorted((base / sub_).glob("n*_rep*")):
            n, rep = map(int, d.name[1:].split("_rep"))
            v = json.loads((d / "summary.json").read_text())["metrics"]["salmon_numreads"]
            pts.setdefault(sub_, []).append((n, rep, 100 * (v["items"] - v["passed"]) / v["items"]))
    e3 = pts["parallel"]
    seq = [y for n, _, y in e3 if n == 1]
    ax.axhspan(min(seq), max(seq), color=GRID, zorder=0)
    ax.scatter([n + jitter[r] for n, r, _ in e3], [y for *_, y in e3], s=22, zorder=2, edgecolors=SURFACE,
               linewidths=0.5, c=[MUTED if n == 1 else BLUE for n, _, _ in e3])
    e3b = pts["parallel_deterministic"]
    ax.scatter([n + jitter[r] for n, r, _ in e3b], [y for *_, y in e3b], s=22, zorder=3, color=AQUA,
               edgecolors=SURFACE, linewidths=0.5)
    ax.text(0.45, max(y for *_, y in e3) + 0.8, "E3, salmon 2.5.1 (grey band: sequential repeats)", ha="left", va="bottom",
            fontsize=6.5, color=INK2)
    ax.text(8.6, 0.5, "E3b, salmon 2.8.0: 0% (quant.sf byte-identical)", ha="right", va="bottom", fontsize=6.5,
            color=INK2)
    ax.set_xticks(ns)
    ax.set_xlim(0.3, 8.7)
    ax.set_ylim(-0.4, max(y for *_, y in e3) * 1.45)
    ax.set_xlabel("max_parallel")
    ax.set_ylabel("Salmon NumReads beyond tolerance (%)")
    ax.set_title("vs max_parallel = 1, repeat 1", color=INK, loc="left")
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.text(-0.3, 1.06, "C", transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")

    _save(fig, out / "fig4_e3_parallel")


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
    figure1(base, args.out)
    figure3(base, args.out)
    figure4(base, args.out)
    figure5(base, args.out)


if __name__ == "__main__":
    main()
