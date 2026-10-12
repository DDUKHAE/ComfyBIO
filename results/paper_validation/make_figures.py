#!/usr/bin/env python
"""Figures of manuscript_bioinformatics.md, from committed result files under results/paper_validation.

  figures/fig1_architecture      A system, B example workflow canvas (from figures/source/fig1d_canvas_en.png)
  figures/figS1_node_workflow    A node skeleton, B workflow JSON structure
  figures/fig2_reproducibility   E2 reruns vs the original run (n/N per metric) + positive control
  figures/fig3_parallel          Salmon 2.8.0: wall time, peak memory, outputs vs max_parallel = 1
  figures/figS3_gantt            per-sample Salmon intervals (Salmon 2.8.0, repeat 1)
  figures/figS4_salmon251        Salmon 2.5.1 run-to-run differences
Figure S2 is made by engine/scripts/generate_golden_workflow_tree.py.

Usage:
  python results/paper_validation/make_figures.py
"""

import json
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/paper_validation"
OUT = ROOT / "figures"
PREV_FILL = "#f0f0ee"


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


def _arrow(ax, x, y0, y1):
    ax.add_patch(FancyArrowPatch((x, y0), (x, y1), arrowstyle="-|>", mutation_scale=9, color=INK2, lw=0.8))


def _save(fig, stem, dpi=300, tight=True):
    stem.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(stem.with_suffix(".png"), dpi=dpi, bbox_inches="tight" if tight else None)
    fig.savefig(stem.with_suffix(".pdf"), bbox_inches="tight" if tight else None)
    plt.close(fig)
    print(f"[OK] {stem}.png / .pdf")


def _letter(fig, x, y, s):
    fig.text(x, y, s, fontsize=11, fontweight="bold", color=INK, va="top")


def _rbox(ax, x, y, w, h, fc, ec=INK2, lw=0.7):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", fc=fc, ec=ec, lw=lw))


def _arch(fig, rect):
    ax = fig.add_axes(rect)
    ax.set(xlim=(0, 10), ylim=(0, 2.75))
    ax.axis("off")
    _rbox(ax, 0.1, 2.0, 9.8, 0.65, PREV_FILL)
    ax.text(0.3, 2.44, "ComfyUI (unchanged)", fontsize=7.5, fontweight="bold", va="center")
    ax.text(0.3, 2.18, "browser graph editor · DAG executor · job queue · input-change cache", fontsize=6.5,
            color=INK2, va="center")
    _arrow(ax, 5, 2.0, 1.8)
    _rbox(ax, 0.1, 0.8, 9.8, 1.0, "#f7f9fc", ec=BLUE)
    ax.text(0.3, 1.6, "ComfyBIOWMS · 101 nodes", fontsize=7.5, fontweight="bold", color=BLUE, va="center")
    ax.text(0.3, 1.2, "Python node classes (inputs, outputs, run function) registered in ComfyUI\n"
            "external tools run as subprocesses in per-domain Conda envs: STAR · RSEM · cutadapt · SAMtools · "
            "BEDTools · Salmon · DESeq2\n"
            "argument lists only (no shell) · max_parallel per sample · executed commands logged to commands.jsonl",
            fontsize=6.3, color=INK2, va="center", linespacing=1.45)
    _arrow(ax, 5, 0.8, 0.6)
    _rbox(ax, 0.1, 0.1, 9.8, 0.5, PREV_FILL)
    ax.text(0.3, 0.35, "Disk: data stay on disk, nodes pass file paths  ·  outputs, commands.jsonl, ComfyUI history",
            fontsize=6.5, color=INK2, va="center")


NODE_PART = {"decl": ("#2a78d6", "ports and widgets (INPUT_TYPES, RETURN_TYPES)"),
             "tool": ("#1a9e77", "tool lookup and run (argument list, no shell)"),
             "path": ("#9c7a3c", "file paths in and out"),
             "log": ("#e07b39", "command record (commands.jsonl)"),
             "err": ("#d1495b", "error handling"),
             "par": ("#7b5cc4", "per-sample parallel (max_parallel)"),
             "reg": ("#52514e", "registration in ComfyUI")}
NODE_CODE = [  # skeleton shared by the command-line tool nodes (cf. Supplementary File S2)
    ("class <ToolNode>:", "decl"),
    ('    CATEGORY = "ComfyBIO/<module>"', "decl"),
    ('    FUNCTION = "run"', "decl"),
    ('    RETURN_TYPES = ("STRING", ...)          # output ports: file paths', "decl"),
    ('    RETURN_NAMES = ("<output>", ...)', "decl"),
    ("    @classmethod", "decl"),
    ("    def INPUT_TYPES(cls):", "decl"),
    ('        return {"required": {"<input>": ("STRING", ...)},     # input ports', "decl"),
    ('                "optional": {"<option>": (<type>, {"default": <tool default>}),', "decl"),
    ('                             "threads": ("INT", {"default": 1}),       # tool threads', "decl"),
    ('                             "extra_command": ("STRING", ...),', "decl"),
    ('                             "max_parallel": ("INT", {"default": 1})}}', "par"),
    ("", None),
    ('    def run(self, <input>, <option>, threads=1, extra_command="", max_parallel=1):', None),
    ("        samples = discover_samples(<input>)    # comma-separated paths", "path"),
    ('        executable = find_tool("<tool>")       # COMFYBIO_TOOL_PATH, Conda envs, PATH', "tool"),
    ("        out = <output directory of this node>", "path"),
    ("        def one(sample):", None),
    ("            argv = [executable, <options>, <threads flag>] + shlex.split(extra_command)", "tool"),
    ("            record_command(out, argv)          # commands.jsonl", "log"),
    ("            proc = run_tool(argv)              # subprocess, no shell", "tool"),
    ("            if proc.returncode != 0:", "err"),
    ("                raise RuntimeError(<tool, sample, stderr>)", "err"),
    ("            return <output paths of this sample>", "path"),
    ("        results = run_per_sample(one, samples, max_parallel)", "par"),
    ("        return <comma-joined output paths>", "path"),
    ("", None),
    ('NODE_CLASS_MAPPINGS = {"<ToolNode>": <ToolNode>}', "reg"),
]
JSON_PART = {"id": ("#52514e", "node id"), "cls": ("#2a78d6", "class_type: the Python class (A)"),
             "val": ("#1a9e77", "widget value: a parameter"),
             "link": ("#e07b39", '["1", 0]: output 0 of node "1" (an edge)')}
JSON_CODE = [
    ("{", None), ('  "1": {', "id"), ('    "class_type": "Cutadapt",', "cls"), ('    "inputs": {', None),
    ('      "read1": "data/nf_core_rnaseq/SRR6357070_1.fastq.gz,...",', "val"),
    ('      "quality_cutoff": 20, "minimum_length": 25, ...', "val"), ("  } },", None),
    ('  "4": {', "id"), ('    "class_type": "STARAlignReads",', "cls"), ('    "inputs": {', None),
    ('      "reads_fwd": ["1", 0], "reads_rev": ["1", 1],', "link"),
    ('      "star_index_dir": ["2", 0],', "link"),
    ('      "quant_mode": "TranscriptomeSAM", ...', "val"), ("  } },", None),
    ("  ...   17 nodes", None), ("}", None),
]


def _code_panel(ax, lines, parts, fs=5.1):
    n = len(lines)
    ax.axis("off")
    ax.set(xlim=(0, 1), ylim=(n, 0))
    ys = [i + 0.5 for i, (_, k) in enumerate(lines) if k]
    ax.scatter([0.035] * len(ys), ys, s=8, c=[parts[k][0] for _, k in lines if k], linewidths=0)
    for i, (txt, _) in enumerate(lines):
        ax.text(0.0, i + 0.5, f"{i + 1:>2}", fontsize=4.6, color=MUTED, va="center", family="monospace")
        ax.text(0.06, i + 0.5, txt, fontsize=fs, va="center", family="monospace", color=INK)


def _legend(fig, x, y, parts, dy=0.014):
    for i, (col, lab) in enumerate(parts.values()):
        fig.text(x, y - i * dy, "●", color=col, fontsize=6, va="center", family="DejaVu Sans")
        fig.text(x + 0.014, y - i * dy, lab, fontsize=5.6, color=INK2, va="center")


def fig1():
    """A system design, B the GSE110004 workflow in the ComfyUI canvas."""
    fig = plt.figure(figsize=(7.2, 4.6))
    _arch(fig, [0.03, 0.60, 0.94, 0.37])
    _letter(fig, 0.005, 0.985, "A")
    # English-locale, light-theme canvas of workflows/paper_gse110004_methods.json rendered headless in
    # ComfyUI 0.22.0 (columns re-stacked vertically so the larger current widgets do not overlap)
    img = plt.imread(ROOT / "figures/source/fig1d_canvas_en.png")
    _letter(fig, 0.005, 0.53, "B")
    fig.text(0.04, 0.53, "Example workflow in the ComfyUI canvas: GSE110004 published Methods, 17 nodes",
             fontsize=7.5, va="top")
    ax = fig.add_axes([0.03, 0.02, 0.94, 0.50])
    ax.imshow(img)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_color(INK2)
        sp.set_linewidth(0.6)
    _save(fig, OUT / "fig1_architecture", dpi=300, tight=False)


def figS1_node_workflow():
    """A node skeleton shared by the command-line tool nodes, B structure of the saved workflow file."""
    fig = plt.figure(figsize=(7.2, 6.0))
    _letter(fig, 0.005, 0.985, "A")
    fig.text(0.04, 0.985, "Node skeleton shared by the command-line tool nodes", fontsize=7.5, va="top")
    _code_panel(fig.add_axes([0.03, 0.47, 0.66, 0.48]), NODE_CODE, NODE_PART)
    _legend(fig, 0.71, 0.92, NODE_PART, dy=0.024)
    _letter(fig, 0.005, 0.42, "B")
    fig.text(0.04, 0.42, "Workflow file: workflows/paper_gse110004_methods.api.json (excerpt)", fontsize=7.5,
             va="top")
    _code_panel(fig.add_axes([0.03, 0.02, 0.62, 0.37]), JSON_CODE, JSON_PART, fs=5.3)
    _legend(fig, 0.68, 0.36, JSON_PART, dy=0.024)
    fig.text(0.68, 0.22, "The UI-format file adds node positions and sizes.\n"
             "Both are embedded in a PNG exported from the\ncanvas (Fig. 1B); dropping that PNG on ComfyUI\n"
             "restores the graph.", fontsize=5.6, color=INK2, va="top", linespacing=1.4)
    _save(fig, OUT / "figS1_node_workflow", dpi=300, tight=False)


def fig2(zero_text=True):
    """Reproducibility only (E2): metric x rerun heatmap, blank = identical to E1 path A.
    The positive-control column shows the comparison detects a real difference."""
    rows = METRICS + [("commands_argv", "Command argv (11 nodes)")]
    cols = [(f"Rerun {i}", BASE / f"reproducibility/round{i}/summary.json") for i in (1, 2, 3)] + \
           [("Positive\ncontrol", BASE / "stability/positive_control/summary.json")]
    pc = pd.read_csv(BASE / "stability/positive_control/concordance.tsv", sep="\t")
    cmap = plt.get_cmap("Reds")
    fig = plt.figure(figsize=(3.3, 3.5))
    ax = fig.add_axes([0.44, 0.12, 0.53, 0.76])
    for ci, (_, path) in enumerate(cols):
        m = json.loads(path.read_text())["metrics"]
        for ri, (k, _) in enumerate(rows):
            v = m[k]
            bad, n = v["items"] - v["passed"], v["items"]
            if ci == len(cols) - 1 and k.startswith("deseq2"):  # NA in both runs excluded
                s_ = pc[pc.metric == k]
                n = int((~(s_.a.isna() & s_.b.isna())).sum())
            fc, txt, tc = SURFACE, (f"0/{n}" if zero_text else ""), MUTED
            if bad:
                fc, txt = cmap(0.25 + 0.6 * bad / n), f"{bad}/{n}"
                tc = "white" if bad / n > 0.6 else INK
            ax.add_patch(Rectangle((ci + 0.04, ri + 0.05), 0.92, 0.9, fc=fc, ec=GRID, lw=0.6))
            ax.text(ci + 0.5, ri + 0.5, txt, ha="center", va="center", fontsize=5 if "\n" in txt else 6, color=tc)
    ax.axvline(len(cols) - 1, color=INK2, lw=0.8)
    ax.set(xlim=(0, len(cols)), ylim=(len(rows), 0))
    ax.set_xticks(np.arange(len(cols)) + 0.5, [c for c, _ in cols], fontsize=6)
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(len(rows)) + 0.5, [lab for _, lab in rows], fontsize=6)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    note = ("n/N = items beyond the pre-set tolerance / items compared\n0/N cells: all differences exactly 0"
            if zero_text else "blank = identical to the original run (E1 path A, max |Δ| = 0)\n"
            "n/N = items beyond the pre-set tolerance / items compared")
    fig.text(0.02, 0.05, note, fontsize=5.5, color=INK2, va="center")
    _save(fig, OUT / "fig2_reproducibility")


def figS3_gantt():
    """Supplementary: per-sample Salmon intervals inside one SalmonQuantReads node (E3b, repeat 1 of each setting)."""
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    ytick, ylab, yi = [], [], 0
    for n in [1, 2, 4, 8]:
        spans = []
        for f in sorted((BASE / f"parallel_deterministic/timelines/n{n}_rep1").glob("*.json")):
            m = json.loads(f.read_text())
            spans.append((datetime.fromisoformat(m["start_time"]), datetime.fromisoformat(m["end_time"])))
        t0 = min(a for a, _ in spans)
        for a, b in spans:
            ax.barh(yi, (b - a).total_seconds(), left=(a - t0).total_seconds(), height=0.72, color=AQUA,
                    edgecolor=SURFACE, lw=0.6)
            yi += 1
        end = max((b - t0).total_seconds() for _, b in spans)
        ax.text(end + 12, yi - len(spans) / 2 - 0.5, f"{end:.0f} s", va="center", fontsize=6.5, color=INK2)
        ytick.append(yi - len(spans) / 2 - 0.5)
        ylab.append(f"max_parallel = {n}")
        yi += 1.5
    ax.set_yticks(ytick, ylab)
    ax.set_ylim(yi - 1, -1)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("time since the first sample started (s); one bar per sample, 8 samples (Salmon 2.8.0, repeat 1)")
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    _save(fig, OUT / "figS3_gantt")


def fig3():
    """E3b only (Salmon 2.8.0, deterministic). A, B: Snakemake Fig 9-style lines; C: outputs vs max_parallel = 1
    in the n/N style of Fig 2. Concurrency timeline -> figS3_gantt; E3 (Salmon 2.5.1) -> text/supplement."""
    ns = [1, 2, 4, 8]
    sub = BASE / "parallel_deterministic"
    t = pd.read_csv(sub / "timing.tsv", sep="\t")
    fig = plt.figure(figsize=(7.2, 5.2))
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.05], hspace=0.6, wspace=0.32, left=0.09, right=0.98,
                          top=0.93, bottom=0.04)
    for gi, (col, scale, ylab, ymax, letter, title) in enumerate([
            ("wall_seconds", 1, "workflow wall time (s)", 1800, "A", "Salmon 2.8.0, 8 samples, 2 threads each"),
            ("peak_rss_mb", 1 / 1024, "peak memory (GiB)", 6, "B", "ComfyUI + tool processes")]):
        ax = fig.add_subplot(gs[0, gi])
        v = t[col] * scale
        g = v.groupby(t.max_parallel)
        ax.errorbar(ns, g.mean().loc[ns], yerr=g.std().loc[ns], color=AQUA, lw=1.4, marker="o", ms=3.5, capsize=2,
                    zorder=3, label="mean ± SD (3 runs)")
        ax.scatter(t.max_parallel, v, s=6, color=AQUA, alpha=0.5, linewidths=0, zorder=2)
        if col == "wall_seconds":
            t1 = g.mean().loc[1]
            ax.plot(ns, [t1 / n for n in ns], color=MUTED, lw=0.8, ls=(0, (4, 3)), label="ideal: T(1) / n")
            ax.legend(fontsize=6, frameon=False, loc="upper right")
        ax.set_xscale("log", base=2)
        ax.set_xticks(ns, [str(n) for n in ns])
        ax.minorticks_off()
        ax.set(ylim=(0, ymax))
        ax.set_xlabel("max_parallel (samples run at once)")
        ax.set_ylabel(ylab)
        ax.set_title(title, fontsize=7, color=INK2, loc="left")
        ax.grid(color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        ax.text(-0.2, 1.06, letter, transform=ax.transAxes, fontsize=11, fontweight="bold", va="bottom")

    # C: every output vs max_parallel = 1, repeat 1
    rows = [("salmon_quant_sf_identical", "quant.sf files differing in SHA-256 (samples)"),
            ("salmon_numreads", "Salmon NumReads (transcript x sample)"),
            ("salmon_tpm", "Salmon TPM (transcript x sample)"),
            ("gene_counts", "gene count matrix (gene x sample)"),
            ("deseq2_log2FoldChange", "DESeq2 log2FC (genes)"),
            ("deseq2_pvalue", "DESeq2 p-value (genes)"),
            ("deseq2_padj", "DESeq2 padj (genes)")]
    cols = [(1, (2, 3)), (2, (1, 2, 3)), (4, (1, 2, 3)), (8, (1, 2, 3))]
    ax = fig.add_subplot(gs[1, :])
    ax.set_position([0.36, 0.05, 0.62, 0.36])
    for ci, (n, reps) in enumerate(cols):
        ms = [json.loads((sub / f"n{n}_rep{r}/summary.json").read_text())["metrics"] for r in reps]
        for ri, (k, _) in enumerate(rows):
            bad = sum(m[k]["items"] - m[k]["passed"] for m in ms)
            items = ms[0][k]["items"]
            fc, tc = (SURFACE, MUTED) if bad == 0 else ("#fbd5c4", INK)
            ax.add_patch(Rectangle((ci + 0.04, ri + 0.07), 0.92, 0.86, fc=fc, ec=GRID, lw=0.6))
            ax.text(ci + 0.5, ri + 0.5, f"{bad}/{items:,}", ha="center", va="center", fontsize=6, color=tc)
    ax.set(xlim=(0, len(cols)), ylim=(len(rows), 0))
    ax.set_xticks(np.arange(len(cols)) + 0.5,
                  [f"max_parallel = {n}\n({len(r)} runs{', repeats 2-3' if n == 1 else ''})" for n, r in cols],
                  fontsize=6)
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(len(rows)) + 0.5, [lab for _, lab in rows], fontsize=6)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    fig.text(0.36, 0.015, "n/N per run = items beyond the pre-set tolerance / items compared, "
             "vs max_parallel = 1, repeat 1; all differences exactly 0", fontsize=5.5, color=INK2)
    fig.text(0.005, 0.47, "C", fontsize=11, fontweight="bold", va="bottom")
    _save(fig, OUT / "fig3_parallel")


def figS4_salmon251():
    """Supplementary: Salmon 2.5.1 differs between runs even without parallelism (grey band = sequential repeats)."""
    fig, ax = plt.subplots(figsize=(3.6, 2.8))
    pts = []
    for d in sorted((BASE / "parallel").glob("n*_rep*")):
        n, rep = map(int, d.name[1:].split("_rep"))
        v = json.loads((d / "summary.json").read_text())["metrics"]["salmon_numreads"]
        pts.append((n, rep, 100 * (v["items"] - v["passed"]) / v["items"]))
    seq = [y for n, _, y in pts if n == 1]
    ax.axhspan(min(seq), max(seq), color=GRID, zorder=0)
    ax.text(0.85, max(seq) + 0.2, "sequential repeats (max_parallel = 1)", fontsize=5.5, color=INK2, va="bottom")
    ax.scatter([n * (1 + (r - 2) * 0.06) for n, r, _ in pts], [y for *_, y in pts], s=14, zorder=2,
               color=[MUTED if n == 1 else BLUE for n, _, _ in pts], edgecolors=SURFACE, linewidths=0.4)
    ax.set_xscale("log", base=2)
    ax.set_xticks([1, 2, 4, 8], ["1", "2", "4", "8"])
    ax.minorticks_off()
    ax.set(xlim=(0.8, 10), ylim=(0, 8.5))
    ax.set_xlabel("max_parallel")
    ax.set_ylabel("NumReads beyond tolerance (%)")
    ax.set_title("Salmon 2.5.1, vs max_parallel = 1, repeat 1", fontsize=7, color=INK2, loc="left")
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    _save(fig, OUT / "figS4_salmon251")


if __name__ == "__main__":
    fig1()
    figS1_node_workflow()
    fig2()
    fig3()
    figS3_gantt()
    figS4_salmon251()
