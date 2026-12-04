"""Zero-dependency artifact discovery and pure-SVG preview generator for ComfyBIO nodes.

Tiers:
  - Tier 1A: Native PNG / JPG / WEBP / SVG images emitted by nodes (PCA, UMAP, deepTools, Qualimap, MultiQC).
  - Tier 1B: PNG plots extracted from FastQC ``*_fastqc.zip`` archives into ``*.comfybio_preview.png``.
  - Tier 1C: Interactive HTML reports (``multiqc_report.html``, ``*_fastqc.html``, ``*.fastp.html``, Qualimap HTML).
  - Tier 2 : Deterministic pure-SVG (``640x340``) charts parsed from JSON/TSV/CSV summary artifacts.
"""

from __future__ import annotations

import csv
import html
import json
import math
import re
import urllib.parse
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

SVG_WIDTH = 640
SVG_HEIGHT = 340
PREVIEW_SUFFIXES = (".comfybio_preview.svg", ".comfybio_preview.png")
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg"})
HTML_EXTENSIONS = frozenset({".html", ".htm"})
INTERACTIVE_RENDERERS = frozenset({"volcano", "heatmap", "ma", "pca", "dupradar", "preseq"})

FASTQC_PLOT_ENTRIES = (
    ("Images/per_base_quality.png", "Per-Base Quality"),
    ("Images/per_sequence_gc_content.png", "GC Content"),
    ("Images/adapter_content.png", "Adapter Content"),
)

_PRIORITY_IMAGE_KEYWORDS = (
    "scanpy_qc_metrics",
    "umap",
    "plddt",
    "pae",
    "coverage",
    "err_plot",
    "indel_size_distribution",
    "nucleotide_percentage_quilt",
    "alignment_barplot",
    "sample_pca",
    "heatmap",
    "profile",
    "coverage_across_reference",
    "reads_genomic_origin",
    "genome_fraction",
    "duplication",
    "junction",
    "insert_size",
)

_SKIP_WALK_DIRS = frozenset({
    "busco_sequences",
    "auto_lineage",
    "hmmer_output",
    "prodigal_output",
    "placement_files",
    "dataset",
})

_MAX_ARTIFACTS_WALK = 200
_MAX_PREVIEWS = 18
_MAX_HTML_REPORTS = 12


def _safe_sample_id(path: Path) -> str:
    stem = path.name
    for ext in (
        ".fastp.json",
        ".fastp.html",
        ".cutadapt.txt",
        ".Log.final.out",
        "Log.final.out",
        ".infer_experiment.txt",
        ".dupradar.tsv",
        ".lc_extrap.txt",
        ".stats.txt",
        "_fastqc.zip",
        "_fastqc.html",
        ".summary",
    ):
        if stem.lower().endswith(ext.lower()):
            stem = stem[: -len(ext)]
            break
    else:
        stem = path.stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")
    return cleaned or "sample"


def _clean_download_filename(path: Path) -> str:
    name = path.name
    for suf in PREVIEW_SUFFIXES:
        if name.endswith(suf):
            ext = Path(suf).suffix
            return name[: -len(suf)] + ext
    return name


def build_preview_url(path: Path, download: bool = False) -> str:
    """Build relative ComfyUI API URL for inline preview or file download."""
    url = f"/comfybio/preview?path={urllib.parse.quote(str(path), safe='')}"
    return f"{url}&download=1" if download else url


def _make_preview_item(
    title: str,
    kind: str,
    path: Path,
    interactive: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path
    item: dict[str, Any] = {
        "title": title,
        "kind": kind,
        "path": str(resolved),
        "url": build_preview_url(resolved, download=False),
        "download_url": build_preview_url(resolved, download=True),
        "filename": _clean_download_filename(resolved),
    }
    if interactive:
        item["interactive"] = interactive
    return item


def _make_html_item(title: str, path: Path) -> dict[str, str]:
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path
    return {
        "title": title,
        "path": str(resolved),
        "url": build_preview_url(resolved, download=False),
    }


def _is_preview_cache_file(path: Path) -> bool:
    return path.name.endswith(PREVIEW_SUFFIXES)


def _target_dir(source: Optional[Path], out_dir: Optional[Path]) -> Optional[Path]:
    if out_dir is not None and out_dir.is_dir():
        return out_dir
    if source is not None:
        parent = source.parent
        if parent.is_dir():
            return parent
    return None


def _write_svg(
    target_dir: Path,
    slug: str,
    title: str,
    svg_text: str,
    interactive: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    safe_slug = re.sub(r"[^A-Za-z0-9._-]+", "_", slug).strip("._-") or "chart"
    dest = target_dir / f"{safe_slug}.comfybio_preview.svg"
    try:
        dest.write_text(svg_text, encoding="utf-8")
    except OSError:
        return None
    return _make_preview_item(title, "svg", dest, interactive=interactive)


def _svg_escape(text: Any) -> str:
    return html.escape(str(text), quote=True)


def _trunc(text: str, max_len: int = 18) -> str:
    s = str(text)
    if len(s) <= max_len:
        return s
    return s[: max_len - 1] + "…"


def _svg_canvas(
    title: str,
    subtitle: str,
    body: list[str],
    legend: list[tuple[str, str]] | None = None,
) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" '
            f'width="{SVG_WIDTH}" height="{SVG_HEIGHT}" '
            'font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, sans-serif">'
        ),
        f'  <rect x="0" y="0" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" rx="8" fill="#ffffff"/>',
        '  <rect x="1" y="1" width="638" height="338" rx="7" fill="none" stroke="#e2e8f0" stroke-width="1"/>',
        f'  <text x="18" y="26" font-size="14" font-weight="700" fill="#0f172a">{_svg_escape(title)}</text>',
        f'  <text x="18" y="43" font-size="11" fill="#64748b">{_svg_escape(subtitle)}</text>',
    ]
    if legend:
        lx = 18.0
        ly = 56.0
        for label, color in legend:
            lines.append(
                f'  <rect x="{lx:.1f}" y="{ly - 8:.1f}" width="10" height="10" rx="2" fill="{_svg_escape(color)}"/>'
            )
            lines.append(
                f'  <text x="{lx + 14:.1f}" y="{ly:.1f}" font-size="10.5" fill="#334155">{_svg_escape(label)}</text>'
            )
            lx += max(56.0, 26.0 + len(label) * 6.2)
    lines.extend(body)
    lines.append("</svg>")
    return "\n".join(lines)


def _svg_horizontal_percent_bars(
    title: str,
    subtitle: str,
    rows: list[tuple[str, list[float], str]],
    categories: list[tuple[str, str]],
    *,
    stacked: bool = True,
) -> str:
    """Render shared 0-100% horizontal stacked or side-by-side metric bars."""
    plot_x = 148.0
    plot_y = 74.0
    plot_w = 352.0
    plot_h = 228.0
    shown_rows = rows[:10]
    n_rows = max(len(shown_rows), 1)
    n_series = max(len(categories), 1)

    body: list[str] = [
        f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>'
    ]

    for tick in (0, 25, 50, 75, 100):
        tx = plot_x + (tick / 100.0) * plot_w
        body.append(
            f'  <line x1="{tx:.1f}" y1="{plot_y:.1f}" x2="{tx:.1f}" y2="{plot_y + plot_h:.1f}" '
            'stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        body.append(
            f'  <text x="{tx:.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
            f'font-size="10" fill="#64748b">{tick}%</text>'
        )

    slot_h = plot_h / n_rows
    for r_idx, (label, vals, annot) in enumerate(shown_rows):
        cy = plot_y + r_idx * slot_h + slot_h / 2.0
        body.append(
            f'  <text x="{plot_x - 8:.1f}" y="{cy + 4:.1f}" text-anchor="end" '
            f'font-size="10.5" font-weight="600" fill="#1e293b">{_svg_escape(_trunc(label, 20))}</text>'
        )
        if stacked:
            bar_h = min(24.0, max(10.0, slot_h * 0.56))
            by = cy - bar_h / 2.0
            total = sum(max(0.0, v) for v in vals)
            if total > 0:
                cx = plot_x
                for idx, val in enumerate(vals):
                    frac = max(0.0, val) / total
                    seg_w = frac * plot_w
                    if seg_w <= 0.3:
                        continue
                    color = categories[idx % n_series][1]
                    body.append(
                        f'  <rect x="{cx:.2f}" y="{by:.2f}" width="{seg_w:.2f}" height="{bar_h:.2f}" '
                        f'fill="{_svg_escape(color)}"/>'
                    )
                    cx += seg_w
        else:
            group_h = min(34.0, max(12.0, slot_h * 0.72))
            sub_h = max(4.0, (group_h - (n_series - 1) * 2.0) / n_series)
            start_y = cy - group_h / 2.0
            for idx, val in enumerate(vals[:n_series]):
                pct = max(0.0, min(100.0, float(val)))
                bar_w = (pct / 100.0) * plot_w
                by = start_y + idx * (sub_h + 2.0)
                color = categories[idx][1]
                body.append(
                    f'  <rect x="{plot_x:.2f}" y="{by:.2f}" width="{bar_w:.2f}" height="{sub_h:.2f}" '
                    f'rx="2" fill="{_svg_escape(color)}"/>'
                )

        if annot:
            body.append(
                f'  <text x="{plot_x + plot_w + 8:.1f}" y="{cy + 4:.1f}" '
                f'font-size="10" fill="#334155">{_svg_escape(_trunc(annot, 22))}</text>'
            )

    return _svg_canvas(title, subtitle, body, legend=categories)


def _svg_volcano(
    title: str,
    subtitle: str,
    points: list[tuple[float, float, str, str]],
    *,
    p_thresh: float = 0.05,
    lfc_thresh: float = 1.0,
    top_labels: int = 5,
    dot_r: float = 2.7,
    label_font: float = 9.5,
    xlabel: str = "log2(Fold Change)",
    ylabel: str = "-log10(adj p-value)",
    ma_mode: bool = False,
) -> str:
    plot_x = 58.0
    plot_y = 72.0
    plot_w = 556.0
    plot_h = 224.0

    if ma_mode:
        min_x = min([p[0] for p in points] + [0.0])
        max_x = max([p[0] for p in points] + [2.0])
        if max_x <= min_x:
            max_x = min_x + 2.0
        max_abs_y = max([abs(p[1]) for p in points] + [2.0, lfc_thresh * 1.5])
        max_abs_y = min(max(max_abs_y, 2.0), 12.0)

        def sx(x_val: float) -> float:
            clamped = max(min_x, min(max_x, x_val))
            return plot_x + ((clamped - min_x) / max(max_x - min_x, 1e-9)) * plot_w

        def sy(y_val: float) -> float:
            clamped = max(-max_abs_y, min(max_abs_y, y_val))
            return plot_y + plot_h - ((clamped + max_abs_y) / (2.0 * max_abs_y)) * plot_h
    else:
        max_abs_x = max([abs(p[0]) for p in points] + [2.0, lfc_thresh * 1.5])
        max_abs_x = min(max(max_abs_x, 2.0), 12.0)
        max_y = max([p[1] for p in points] + [3.0])
        max_y = min(max(max_y * 1.08, 3.0), 60.0)

        def sx(x_val: float) -> float:
            clamped = max(-max_abs_x, min(max_abs_x, x_val))
            return plot_x + ((clamped + max_abs_x) / (2.0 * max_abs_x)) * plot_w

        def sy(y_val: float) -> float:
            clamped = max(0.0, min(max_y, y_val))
            return plot_y + plot_h - (clamped / max_y) * plot_h

    body: list[str] = [
        f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
    ]

    if ma_mode:
        zy = sy(0.0)
        body.append(
            f'  <line x1="{plot_x:.1f}" y1="{zy:.1f}" x2="{plot_x + plot_w:.1f}" y2="{zy:.1f}" '
            'stroke="#cbd5e1" stroke-width="1"/>'
        )
        for yv in (-lfc_thresh, lfc_thresh):
            ty = sy(yv)
            body.append(
                f'  <line x1="{plot_x:.1f}" y1="{ty:.1f}" x2="{plot_x + plot_w:.1f}" y2="{ty:.1f}" '
                'stroke="#94a3b8" stroke-width="1" stroke-dasharray="4,4"/>'
            )
    else:
        thresh_y = sy(-math.log10(max(p_thresh, 1e-12)))
        if plot_y <= thresh_y <= plot_y + plot_h:
            body.append(
                f'  <line x1="{plot_x:.1f}" y1="{thresh_y:.1f}" x2="{plot_x + plot_w:.1f}" y2="{thresh_y:.1f}" '
                'stroke="#94a3b8" stroke-width="1" stroke-dasharray="4,4"/>'
            )
        for xv in (-lfc_thresh, lfc_thresh):
            tx = sx(xv)
            body.append(
                f'  <line x1="{tx:.1f}" y1="{plot_y:.1f}" x2="{tx:.1f}" y2="{plot_y + plot_h:.1f}" '
                'stroke="#94a3b8" stroke-width="1" stroke-dasharray="4,4"/>'
            )
        zx = sx(0.0)
        body.append(
            f'  <line x1="{zx:.1f}" y1="{plot_y:.1f}" x2="{zx:.1f}" y2="{plot_y + plot_h:.1f}" '
            'stroke="#cbd5e1" stroke-width="1"/>'
        )

    r_sig = max(1.2, min(7.0, float(dot_r)))
    r_ns = max(0.9, round(r_sig * 0.7, 2))
    font_c = max(6.0, min(16.0, float(label_font)))
    color_map = {"up": "#ef4444", "down": "#2563eb", "ns": "#cbd5e1"}
    for status in ("ns", "down", "up"):
        r = f"{r_ns:.2g}" if status == "ns" else f"{r_sig:.2g}"
        op = "0.55" if status == "ns" else "0.85"
        col = color_map[status]
        for xv, yv, st, _ in points:
            if st != status:
                continue
            body.append(
                f'  <circle cx="{sx(xv):.1f}" cy="{sy(yv):.1f}" r="{r}" fill="{col}" opacity="{op}"/>'
            )

    if top_labels > 0:
        sig_pts = [p for p in points if p[2] in ("up", "down")]
        sig_pts.sort(key=lambda item: (abs(item[1]) if ma_mode else item[1]), reverse=True)
        for idx, (xv, yv, _, gene) in enumerate(sig_pts[:top_labels]):
            px = sx(xv)
            py = sy(yv)
            anchor = "start" if px < plot_x + plot_w - 75 else "end"
            dx = 5 if anchor == "start" else -5
            dy = -4 if idx % 2 == 0 else 10
            body.append(
                f'  <text x="{px + dx:.1f}" y="{max(plot_y + 11, min(plot_y + plot_h - 4, py + dy)):.1f}" '
                f'text-anchor="{anchor}" font-size="{font_c:.1f}" font-weight="600" fill="#0f172a">'
                f'{_svg_escape(_trunc(gene, 14))}</text>'
            )

    if ma_mode:
        for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
            xv = min_x + (max_x - min_x) * frac
            body.append(
                f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 14:.1f}" text-anchor="middle" '
                f'font-size="10" fill="#64748b">{xv:.1f}</text>'
            )
        for yv in (-max_abs_y, -max_abs_y / 2.0, 0.0, max_abs_y / 2.0, max_abs_y):
            body.append(
                f'  <text x="{plot_x - 6:.1f}" y="{sy(yv) + 3.5:.1f}" text-anchor="end" '
                f'font-size="10" fill="#64748b">{yv:.1f}</text>'
            )
    else:
        for xv in (-max_abs_x, -max_abs_x / 2.0, 0.0, max_abs_x / 2.0, max_abs_x):
            tx = sx(xv)
            body.append(
                f'  <text x="{tx:.1f}" y="{plot_y + plot_h + 14:.1f}" text-anchor="middle" '
                f'font-size="10" fill="#64748b">{xv:.1f}</text>'
            )
        for frac in (0.0, 0.5, 1.0):
            yv = max_y * frac
            ty = sy(yv)
            body.append(
                f'  <text x="{plot_x - 6:.1f}" y="{ty + 3.5:.1f}" text-anchor="end" '
                f'font-size="10" fill="#64748b">{yv:.0f}</text>'
            )

    body.append(
        f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
        f'font-size="11" font-weight="600" fill="#334155">{_svg_escape(xlabel)}</text>'
    )
    body.append(
        f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
        f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">{_svg_escape(ylabel)}</text>'
    )

    return _svg_canvas(
        title,
        subtitle,
        body,
        legend=[("Up", "#ef4444"), ("Down", "#2563eb"), ("NS", "#cbd5e1")],
    )


def _svg_dupradar_scatter(
    title: str,
    subtitle: str,
    points: list[tuple[float, float]],
    *,
    n_bins: int = 12,
    point_alpha: float = 0.45,
) -> str:
    plot_x = 58.0
    plot_y = 72.0
    plot_w = 556.0
    plot_h = 224.0

    max_x = max([p[0] for p in points] + [1.5])
    max_x = min(max(max_x * 1.05, 1.5), 8.0)

    def sx(x_val: float) -> float:
        clamped = max(0.0, min(max_x, x_val))
        return plot_x + (clamped / max_x) * plot_w

    def sy(y_val: float) -> float:
        clamped = max(0.0, min(100.0, y_val))
        return plot_y + plot_h - (clamped / 100.0) * plot_h

    body: list[str] = [
        f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
    ]
    for tick in (25, 50, 75, 100):
        ty = sy(tick)
        body.append(
            f'  <line x1="{plot_x:.1f}" y1="{ty:.1f}" x2="{plot_x + plot_w:.1f}" y2="{ty:.1f}" '
            'stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        body.append(
            f'  <text x="{plot_x - 6:.1f}" y="{ty + 3.5:.1f}" text-anchor="end" '
            f'font-size="10" fill="#64748b">{tick}%</text>'
        )
    body.append(
        f'  <text x="{plot_x - 6:.1f}" y="{sy(0) + 3.5:.1f}" text-anchor="end" font-size="10" fill="#64748b">0%</text>'
    )

    op = max(0.08, min(1.0, point_alpha))
    for xv, yv in points:
        body.append(
            f'  <circle cx="{sx(xv):.1f}" cy="{sy(yv):.1f}" r="2.0" fill="#2563eb" opacity="{op:.2f}"/>'
        )

    # Binned median curve across log10(RPKM + 1)
    bins_clamped = max(2, min(40, int(n_bins)))
    trend_pts: list[tuple[float, float]] = []
    for b in range(bins_clamped):
        lo = (b / bins_clamped) * max_x
        hi = ((b + 1) / bins_clamped) * max_x
        vals = sorted(y for x, y in points if (lo <= x < hi) or (b == bins_clamped - 1 and x == hi))
        if vals:
            med_y = vals[len(vals) // 2]
            trend_pts.append(((lo + hi) * 0.5, med_y))
    if len(trend_pts) >= 2:
        pts_attr = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in trend_pts)
        body.append(
            f'  <polyline fill="none" stroke="#ef4444" stroke-width="2.2" stroke-linecap="round" points="{pts_attr}"/>'
        )

    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        xv = max_x * frac
        body.append(
            f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 14:.1f}" text-anchor="middle" '
            f'font-size="10" fill="#64748b">{xv:.1f}</text>'
        )
    body.append(
        f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
        'font-size="11" font-weight="600" fill="#334155">log10(RPKM + 1)</text>'
    )
    body.append(
        f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
        f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">Duplication Rate (%)</text>'
    )
    return _svg_canvas(
        title,
        subtitle,
        body,
        legend=[("Genes", "#2563eb"), ("Binned Median", "#ef4444")],
    )


def _svg_line_curves(
    title: str,
    subtitle: str,
    curves: list[tuple[str, list[tuple[float, float]], str]],
    xlabel: str,
    ylabel: str,
    *,
    ci_bands: Optional[list[tuple[list[tuple[float, float, float]], str]]] = None,
) -> str:
    plot_x = 64.0
    plot_y = 72.0
    plot_w = 548.0
    plot_h = 224.0

    all_x = [pt[0] for _, pts, _ in curves for pt in pts]
    all_y = [pt[1] for _, pts, _ in curves for pt in pts]
    if ci_bands:
        all_y.extend(hi for band, _ in ci_bands for _, _, hi in band)
    max_x = max(all_x + [1.0])
    max_y = max(all_y + [1.0])

    def sx(v: float) -> float:
        return plot_x + (max(0.0, min(max_x * 1.05, v)) / max(max_x * 1.05, 1e-9)) * plot_w

    def sy(v: float) -> float:
        return plot_y + plot_h - (max(0.0, min(max_y * 1.05, v)) / max(max_y * 1.05, 1e-9)) * plot_h

    body: list[str] = [
        f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
    ]
    # y = x identity reference
    id_end = min(max_x * 1.05, max_y * 1.05)
    body.append(
        f'  <line x1="{sx(0):.1f}" y1="{sy(0):.1f}" x2="{sx(id_end):.1f}" y2="{sy(id_end):.1f}" '
        'stroke="#cbd5e1" stroke-width="1.2" stroke-dasharray="4,4"/>'
    )

    if ci_bands:
        for band, color in ci_bands:
            if len(band) < 2:
                continue
            upper = [(x, hi) for x, _, hi in band]
            lower = [(x, lo) for x, lo, _ in reversed(band)]
            poly_pts = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in (upper + lower))
            body.append(
                f'  <polygon fill="{_svg_escape(color)}" fill-opacity="0.16" points="{poly_pts}"/>'
            )

    for _, pts, color in curves:
        if len(pts) < 2:
            continue
        pts_attr = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in pts)
        body.append(
            f'  <polyline fill="none" stroke="{_svg_escape(color)}" stroke-width="2.2" '
            f'stroke-linecap="round" stroke-linejoin="round" points="{pts_attr}"/>'
        )

    def _fmt_m(v: float) -> str:
        if v >= 1e6:
            return f"{v / 1e6:.1f}M"
        if v >= 1e3:
            return f"{v / 1e3:.0f}K"
        return f"{v:.0f}"

    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        xv = (max_x * 1.05) * frac
        yv = (max_y * 1.05) * frac
        body.append(
            f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 14:.1f}" text-anchor="middle" '
            f'font-size="9.5" fill="#64748b">{_fmt_m(xv)}</text>'
        )
        body.append(
            f'  <text x="{plot_x - 6:.1f}" y="{sy(yv) + 3.5:.1f}" text-anchor="end" '
            f'font-size="9.5" fill="#64748b">{_fmt_m(yv)}</text>'
        )
    body.append(
        f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
        f'font-size="11" font-weight="600" fill="#334155">{_svg_escape(xlabel)}</text>'
    )
    body.append(
        f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
        f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">{_svg_escape(ylabel)}</text>'
    )
    legend = [(name, color) for name, _, color in curves[:5]]
    return _svg_canvas(title, subtitle, body, legend=legend)


def _collect_artifacts(
    outputs: tuple,
    first_out_dir: Optional[Path],
) -> tuple[list[Path], list[Path]]:
    """Collect explicit output files and scanned files inside output directories (depth <= 2)."""
    explicit_files: list[Path] = []
    scanned_files: list[Path] = []
    seen_exp: set[Path] = set()
    seen_scan: set[Path] = set()
    dirs: list[Path] = []
    seen_dirs: set[Path] = set()

    def _add_file(target_list: list[Path], seen: set[Path], p: Path) -> None:
        if _is_preview_cache_file(p) or not p.is_file():
            return
        try:
            rp = p.resolve()
        except OSError:
            rp = p
        if rp not in seen:
            seen.add(rp)
            target_list.append(p)

    def _add_dir(d: Path) -> None:
        if not d.is_dir():
            return
        try:
            rd = d.resolve()
        except OSError:
            rd = d
        if rd not in seen_dirs:
            seen_dirs.add(rd)
            dirs.append(d)

    for val in outputs:
        if not isinstance(val, str):
            continue
        for tok in val.split(","):
            raw = tok.strip()
            if not raw:
                continue
            p = Path(raw)
            if p.is_file():
                _add_file(explicit_files, seen_exp, p)
            elif p.is_dir():
                _add_dir(p)

    # Siblings closely tied to explicit file outputs
    for p in list(explicit_files):
        if p.name == "quant.sf":
            meta = p.parent / "aux_info" / "meta_info.json"
            _add_file(explicit_files, seen_exp, meta)
        elif p.suffix.lower() in (".tsv", ".txt"):
            _add_file(explicit_files, seen_exp, Path(f"{p}.summary"))
            _add_file(explicit_files, seen_exp, p.parent / "summary.json")

    if not dirs and first_out_dir is not None and first_out_dir.is_dir():
        _add_dir(first_out_dir)

    walked = 0
    for d in dirs:
        queue: list[tuple[Path, int]] = [(d, 0)]
        while queue and walked < _MAX_ARTIFACTS_WALK:
            cur, depth = queue.pop(0)
            try:
                children = sorted(cur.iterdir())
            except OSError:
                continue
            for child in children:
                if walked >= _MAX_ARTIFACTS_WALK:
                    break
                if (
                    child.is_dir()
                    and depth < 2
                    and not child.name.startswith(".")
                    and child.name not in _SKIP_WALK_DIRS
                    and not child.name.endswith("_humann_temp")
                ):
                    queue.append((child, depth + 1))
                elif child.is_file():
                    walked += 1
                    _add_file(scanned_files, seen_scan, child)

    all_files = explicit_files + [f for f in scanned_files if f not in explicit_files]
    return explicit_files, all_files


def _priority_sort_key(path: Path) -> tuple[int, str]:
    name_l = path.name.lower()
    for idx, kw in enumerate(_PRIORITY_IMAGE_KEYWORDS):
        if kw in name_l:
            return (idx, name_l)
    return (len(_PRIORITY_IMAGE_KEYWORDS), name_l)


def _extract_fastqc_zip_previews(
    fqc_zips: list[Path],
    out_dir: Optional[Path],
) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for zp in fqc_zips[:6]:
        sid = _safe_sample_id(zp)
        tdir = _target_dir(zp, out_dir)
        if tdir is None:
            continue
        try:
            zp_mtime = zp.stat().st_mtime
        except OSError:
            zp_mtime = 0.0
        try:
            with zipfile.ZipFile(zp, "r") as zf:
                names = zf.namelist()
                for entry_suffix, label in FASTQC_PLOT_ENTRIES:
                    match = next((n for n in names if n.endswith(entry_suffix)), None)
                    if not match:
                        continue
                    plot_key = Path(entry_suffix).stem
                    dest = tdir / f"{sid}_{plot_key}.comfybio_preview.png"
                    need_write = True
                    try:
                        if dest.is_file() and dest.stat().st_mtime >= zp_mtime and dest.stat().st_size > 0:
                            need_write = False
                    except OSError:
                        need_write = True
                    if need_write:
                        payload = zf.read(match)
                        if not payload:
                            continue
                        dest.write_bytes(payload)
                    items.append(_make_preview_item(f"{sid}: {label}", "zip_image", dest))
        except Exception:
            continue
    return items


_ANNOTATION_MAT_COLS = frozenset(
    {"chr", "start", "end", "strand", "length", "gene_name", "symbol", "biotype", "description"}
)
_DEG_FORBID_COLS = frozenset({"log2foldchange", "logfc", "padj", "fdr", "pvalue", "adj.p.val", "lfcse", "stat"})
_MAX_PARSE_BYTES = 30 * 1024 * 1024


def _clamp_float(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        v = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v):
        return default
    return max(lo, min(hi, v))


def _clamp_int(val: Any, lo: int, hi: int, default: int) -> int:
    try:
        v = int(float(val))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def _stat_key(path: Path) -> tuple[str, int, int]:
    rp = path.resolve()
    st = rp.stat()
    if st.st_size > _MAX_PARSE_BYTES:
        raise ValueError(f"Table too large for inline rendering: {rp.name}")
    return (str(rp), st.st_mtime_ns, st.st_size)


def _detect_delim(path: Path, header_line: str) -> str:
    if path.suffix.lower() == ".csv":
        return ","
    if path.suffix.lower() in (".tsv", ".tab"):
        return "\t"
    return "\t" if header_line.count("\t") >= header_line.count(",") else ","


def _clean_matrix_sample_name(raw_header: str) -> str:
    h = raw_header.strip().strip('"').strip()
    if not h:
        return "sample"
    low = h.lower()
    if "/" in h or "\\" in h or low.endswith((".bam", ".cram", ".sam")):
        name = Path(h.replace("\\", "/")).name
        for suf in (
            ".picard.markdup.bam",
            ".markdup.bam",
            ".sorted.bam",
            ".filtered.bam",
            ".Aligned.sortedByCoord.out.bam",
            ".bam",
            ".cram",
        ):
            if name.lower().endswith(suf.lower()):
                name = name[: -len(suf)]
                break
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
        return cleaned or "sample"
    return h


@lru_cache(maxsize=32)
def _load_deg_table_cached(
    path_str: str,
    mtime_ns: int,
    size: int,
) -> tuple[str, str, Optional[str], tuple[tuple[str, float, float, Optional[float]], ...]]:
    del mtime_ns, size
    p = Path(path_str)
    with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        sample = fh.readline()
        fh.seek(0)
        delim = _detect_delim(p, sample)
        reader = csv.DictReader(fh, delimiter=delim)
        fields = [f.strip() for f in (reader.fieldnames or [])]
        reader.fieldnames = fields
        p_col = next((c for c in ("padj", "FDR", "adj.P.Val") if c in fields), None)
        l_col = next((c for c in ("log2FoldChange", "logFC") if c in fields), None)
        m_col = next((c for c in ("baseMean", "logCPM", "AveExpr") if c in fields), None)
        g_col = fields[0] if fields else None
        if not (p_col and l_col and g_col):
            return ("", "", None, ())
        rows: list[tuple[str, float, float, Optional[float]]] = []
        for i, row in enumerate(reader):
            if i >= 60000:
                break
            try:
                padj_v = float(row[p_col])
                lfc_v = float(row[l_col])
            except (TypeError, ValueError, KeyError):
                continue
            if not (math.isfinite(padj_v) and math.isfinite(lfc_v)) or padj_v < 0:
                continue
            m_val: Optional[float] = None
            if m_col:
                try:
                    mv = float(row[m_col])
                    if math.isfinite(mv):
                        m_val = mv
                except (TypeError, ValueError, KeyError):
                    m_val = None
            gene = str(row.get(g_col) or f"g{i}").strip()
            rows.append((gene, lfc_v, padj_v, m_val))
    return (p_col, l_col, m_col, tuple(rows))


@lru_cache(maxsize=32)
def _load_count_matrix_cached(
    path_str: str,
    mtime_ns: int,
    size: int,
) -> tuple[tuple[str, ...], tuple[tuple[str, tuple[float, ...], float], ...]]:
    del mtime_ns, size
    p = Path(path_str)
    with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        header_line = ""
        for line in fh:
            if line.strip() and not line.lstrip().startswith("#"):
                header_line = line
                break
        if not header_line:
            return ((), ())
        delim = _detect_delim(p, header_line)
        cols = [c.strip().strip('"') for c in next(csv.reader([header_line], delimiter=delim))]
        if len(cols) < 3:
            return ((), ())
        low_cols = {c.lower() for c in cols[1:]}
        if low_cols & _DEG_FORBID_COLS:
            return ((), ())

        sample_indices: list[int] = []
        sample_names: list[str] = []
        for idx in range(1, len(cols)):
            cname = cols[idx]
            if cname.lower() in _ANNOTATION_MAT_COLS:
                continue
            sample_indices.append(idx)
            sample_names.append(_clean_matrix_sample_name(cname))
            if len(sample_indices) >= 24:
                break
        if len(sample_indices) < 2:
            return ((), ())

        rows: list[tuple[str, tuple[float, ...], float]] = []
        reader = csv.reader(fh, delimiter=delim)
        max_idx = max(sample_indices)
        n_samp = len(sample_indices)
        for row_num, parts in enumerate(reader):
            if row_num >= 50000:
                break
            if not parts or parts[0].lstrip().startswith("#") or len(parts) <= max_idx:
                continue
            gene = parts[0].strip().strip('"')
            if not gene:
                continue
            vals: list[float] = []
            valid_n = 0
            for idx in sample_indices:
                try:
                    raw = float(parts[idx])
                    if math.isfinite(raw):
                        vals.append(math.log2(max(raw, 0.0) + 1.0))
                        valid_n += 1
                    else:
                        vals.append(0.0)
                except (TypeError, ValueError):
                    vals.append(0.0)
            if valid_n < max(2, n_samp // 2):
                continue
            mean_v = sum(vals) / n_samp
            var_v = sum((v - mean_v) ** 2 for v in vals) / n_samp
            rows.append((gene, tuple(vals), var_v))

    return (tuple(sample_names), tuple(rows))


@lru_cache(maxsize=32)
def _load_pca_table_cached(
    path_str: str,
    mtime_ns: int,
    size: int,
) -> tuple[str, str, Optional[float], Optional[float], tuple[tuple[str, float, float, str], ...]]:
    del mtime_ns, size
    p = Path(path_str)
    with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        first = fh.readline()
        fh.seek(0)
        delim = _detect_delim(p, first)
        reader = csv.reader(fh, delimiter=delim)
        header = next(reader, None)
        if not header or len(header) < 2:
            return ("PC1", "PC2", None, None, ())
        cols = [c.strip().strip('"') for c in header]
        low = [c.lower() for c in cols]
        pc1_i = next((i for i, c in enumerate(low) if c.startswith("pc1") and "pct" not in c), None)
        pc2_i = next((i for i, c in enumerate(low) if c.startswith("pc2") and "pct" not in c), None)
        sid_i = next((i for i, c in enumerate(low) if c in ("sample", "sample_id", "id", "name")), None)
        grp_i = next((i for i, c in enumerate(low) if c in ("group", "condition", "treatment", "phenotype")), None)
        pct1_i = next((i for i, c in enumerate(low) if c in ("pc1_pct", "pc1_var", "pc1_variance")), None)
        pct2_i = next((i for i, c in enumerate(low) if c in ("pc2_pct", "pc2_var", "pc2_variance")), None)

        raw_rows = list(reader)[:500]
        if not raw_rows:
            return ("PC1", "PC2", None, None, ())
        if pc1_i is None or pc2_i is None:
            num_cols = []
            for ci in range(len(cols)):
                try:
                    float(raw_rows[0][ci])
                    num_cols.append(ci)
                except Exception:
                    pass
            if len(num_cols) < 2:
                return ("PC1", "PC2", None, None, ())
            pc1_i, pc2_i = num_cols[0], num_cols[1]
        if sid_i is None:
            sid_i = next((i for i in range(len(cols)) if i not in (pc1_i, pc2_i, grp_i, pct1_i, pct2_i)), -1)

        pc1_pct: Optional[float] = None
        pc2_pct: Optional[float] = None
        out_rows: list[tuple[str, float, float, str]] = []
        for idx, parts in enumerate(raw_rows):
            if len(parts) <= max(pc1_i, pc2_i):
                continue
            try:
                x_v = float(parts[pc1_i])
                y_v = float(parts[pc2_i])
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(x_v) and math.isfinite(y_v)):
                continue
            sid = parts[sid_i].strip().strip('"') if (0 <= sid_i < len(parts) and parts[sid_i].strip()) else f"S{idx + 1}"
            grp = parts[grp_i].strip().strip('"') if (grp_i is not None and grp_i < len(parts)) else ""
            if grp.upper() == "NA":
                grp = ""
            if pc1_pct is None and pct1_i is not None and pct1_i < len(parts):
                try:
                    v1 = float(parts[pct1_i])
                    if math.isfinite(v1) and v1 > 0:
                        pc1_pct = v1
                except ValueError:
                    pass
            if pc2_pct is None and pct2_i is not None and pct2_i < len(parts):
                try:
                    v2 = float(parts[pct2_i])
                    if math.isfinite(v2) and v2 > 0:
                        pc2_pct = v2
                except ValueError:
                    pass
            out_rows.append((sid, x_v, y_v, grp))
    return (cols[pc1_i] or "PC1", cols[pc2_i] or "PC2", pc1_pct, pc2_pct, tuple(out_rows))


@lru_cache(maxsize=32)
def _load_dupradar_cached(
    path_str: str,
    mtime_ns: int,
    size: int,
) -> tuple[tuple[float, float], ...]:
    del mtime_ns, size
    p = Path(path_str)
    pts: list[tuple[float, float]] = []
    with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        fields = reader.fieldnames or []
        x_col = next((c for c in ("RPKM", "RPK", "rpkm") if c in fields), None)
        y_col = next((c for c in ("dupRate", "duprate") if c in fields), None)
        if not (x_col and y_col):
            return ()
        for i, row in enumerate(reader):
            if i >= 50000:
                break
            try:
                rpkm = float(row[x_col])
                dr = float(row[y_col])
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(rpkm) and math.isfinite(dr)) or rpkm < 0:
                continue
            dup_pct = dr * 100.0 if dr <= 1.0 else dr
            pts.append((rpkm, dup_pct))
    return tuple(pts)


@lru_cache(maxsize=32)
def _load_preseq_cached(
    path_str: str,
    mtime_ns: int,
    size: int,
) -> tuple[tuple[float, float, Optional[float], Optional[float]], ...]:
    del mtime_ns, size
    p = Path(path_str)
    pts: list[tuple[float, float, Optional[float], Optional[float]]] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
        cols = line.split("\t")
        if len(cols) < 2:
            continue
        try:
            tot = float(cols[0])
            exp_d = float(cols[1])
        except ValueError:
            continue
        if not (math.isfinite(tot) and math.isfinite(exp_d)):
            continue
        lo_v: Optional[float] = None
        hi_v: Optional[float] = None
        if len(cols) >= 4:
            try:
                lv = float(cols[2])
                hv = float(cols[3])
                if math.isfinite(lv) and math.isfinite(hv):
                    lo_v, hi_v = lv, hv
            except ValueError:
                pass
        pts.append((tot, exp_d, lo_v, hi_v))
    return tuple(pts)


def _read_deg_meta(source: Path, aux_source: Optional[Path] = None) -> tuple[float, str]:
    alpha = 0.05
    subtitle_extra = ""
    candidates: list[Path] = []
    if aux_source is not None and aux_source.is_file() and aux_source.suffix.lower() == ".json":
        candidates.append(aux_source)
    for name in ("summary.json", "deg_summary.json"):
        cand = source.parent / name
        if cand.is_file():
            candidates.append(cand)
    for sp in candidates:
        try:
            if sp.stat().st_size <= 2 * 1024 * 1024:
                meta = json.loads(sp.read_text(encoding="utf-8", errors="replace"))
                if isinstance(meta, dict):
                    if isinstance(meta.get("alpha"), (int, float)):
                        alpha = float(meta["alpha"])
                    tgt = meta.get("contrast_target")
                    ref = meta.get("contrast_reference")
                    if tgt and ref:
                        subtitle_extra = f"{tgt} vs {ref} | "
                    break
        except Exception:
            continue
    return alpha, subtitle_extra


def _prepare_deg_points(
    rows: tuple[tuple[str, float, float, Optional[float]], ...],
    *,
    lfc_thresh: float,
    padj_thresh: float,
    ma_mode: bool,
    m_col: Optional[str],
) -> tuple[int, int, int, list[tuple[float, float, str, str]]]:
    sig_pts: list[tuple[float, float, str, str]] = []
    ns_pts: list[tuple[float, float, str, str]] = []
    up_n = down_n = total_n = 0
    use_log_mean = bool(m_col and "cpm" not in m_col.lower())

    for gene, lv, pv, mv in rows:
        if ma_mode:
            if mv is None:
                continue
            xv = math.log10(max(mv, 0.0) + 1.0) if use_log_mean else mv
            yv = lv
        else:
            xv = lv
            yv = -math.log10(max(pv, 1e-50))
        total_n += 1
        if pv <= padj_thresh and abs(lv) >= lfc_thresh:
            if lv > 0:
                up_n += 1
                sig_pts.append((xv, yv, "up", gene))
            else:
                down_n += 1
                sig_pts.append((xv, yv, "down", gene))
        else:
            ns_pts.append((xv, yv, "ns", gene))

    sig_pts.sort(key=lambda item: (abs(item[1]) if ma_mode else item[1]), reverse=True)
    kept_sig = sig_pts[:600]
    ns_budget = max(200, 1200 - len(kept_sig))
    step = max(1, len(ns_pts) // ns_budget)
    kept_ns = ns_pts[::step][:ns_budget]
    return total_n, up_n, down_n, kept_ns + kept_sig


def render_volcano_svg(
    source: Path,
    aux_source: Optional[Path] = None,
    *,
    lfc: float = 1.0,
    padj: float = 0.05,
    top_n: int = 5,
    dot_r: float = 2.7,
    font: float = 9.5,
) -> str:
    lfc_c = _clamp_float(lfc, 0.0, 10.0, 1.0)
    padj_c = _clamp_float(padj, 1e-10, 1.0, 0.05)
    top_c = _clamp_int(top_n, 0, 25, 5)
    dot_c = _clamp_float(dot_r, 1.5, 6.0, 2.7)
    font_c = _clamp_float(font, 7.0, 14.0, 9.5)
    p_col, l_col, _, rows = _load_deg_table_cached(*_stat_key(source))
    if not rows or not p_col or not l_col:
        raise ValueError(f"Unsupported or empty DEG table: {source.name}")
    _, subtitle_extra = _read_deg_meta(source, aux_source)
    total_n, up_n, down_n, pts = _prepare_deg_points(
        rows, lfc_thresh=lfc_c, padj_thresh=padj_c, ma_mode=False, m_col=None
    )
    if total_n == 0:
        raise ValueError(f"No finite DEG rows in {source.name}")
    return _svg_volcano(
        "Differential Expression Volcano Plot",
        f"{subtitle_extra}{total_n:,} tested | Up={up_n:,}, Down={down_n:,} (|log2FC|>={lfc_c:.1f}, {p_col}<={padj_c:g})",
        pts,
        p_thresh=padj_c,
        lfc_thresh=lfc_c,
        top_labels=top_c,
        dot_r=dot_c,
        label_font=font_c,
    )


def render_ma_svg(
    source: Path,
    aux_source: Optional[Path] = None,
    *,
    lfc: float = 1.0,
    padj: float = 0.05,
    top_n: int = 5,
    dot_r: float = 2.7,
    font: float = 9.5,
) -> str:
    lfc_c = _clamp_float(lfc, 0.0, 10.0, 1.0)
    padj_c = _clamp_float(padj, 1e-10, 1.0, 0.05)
    top_c = _clamp_int(top_n, 0, 25, 5)
    dot_c = _clamp_float(dot_r, 1.5, 6.0, 2.7)
    font_c = _clamp_float(font, 7.0, 14.0, 9.5)
    p_col, l_col, m_col, rows = _load_deg_table_cached(*_stat_key(source))
    if not rows or not p_col or not l_col or not m_col:
        raise ValueError(f"Expression mean column unavailable in {source.name}")
    _, subtitle_extra = _read_deg_meta(source, aux_source)
    total_n, up_n, down_n, pts = _prepare_deg_points(
        rows, lfc_thresh=lfc_c, padj_thresh=padj_c, ma_mode=True, m_col=m_col
    )
    if total_n == 0:
        raise ValueError(f"No finite MA rows in {source.name}")
    xlabel = f"log10({m_col} + 1)" if "cpm" not in m_col.lower() else m_col
    return _svg_volcano(
        "Differential Expression MA Plot",
        f"{subtitle_extra}{total_n:,} tested | Up={up_n:,}, Down={down_n:,} (|log2FC|>={lfc_c:.1f}, {p_col}<={padj_c:g})",
        pts,
        p_thresh=padj_c,
        lfc_thresh=lfc_c,
        top_labels=top_c,
        dot_r=dot_c,
        label_font=font_c,
        xlabel=xlabel,
        ylabel=f"log2(Fold Change) ({l_col})",
        ma_mode=True,
    )


_HEATMAP_PALETTES: dict[str, tuple[tuple[int, int, int], ...]] = {
    "RdBu": ((37, 99, 235), (248, 250, 252), (220, 38, 38)),
    "Warm": ((254, 249, 195), (249, 115, 22), (153, 27, 27)),
    "Viridis": ((68, 1, 84), (49, 104, 142), (53, 183, 121), (253, 231, 37)),
}


def _interp_palette(t_norm: float, palette: str) -> str:
    stops = _HEATMAP_PALETTES.get(palette, _HEATMAP_PALETTES["RdBu"])
    u = max(0.0, min(1.0, (t_norm + 1.0) * 0.5))
    pos = u * (len(stops) - 1)
    idx = min(len(stops) - 2, max(0, int(math.floor(pos))))
    frac = pos - idx
    c0, c1 = stops[idx], stops[idx + 1]
    r = int(round(c0[0] + (c1[0] - c0[0]) * frac))
    g = int(round(c0[1] + (c1[1] - c0[1]) * frac))
    b = int(round(c0[2] + (c1[2] - c0[2]) * frac))
    return f"#{r:02x}{g:02x}{b:02x}"


def render_heatmap_svg(
    source: Path,
    aux_source: Optional[Path] = None,
    *,
    top_n: int = 20,
    zclip: float = 2.0,
    palette: str = "RdBu",
) -> str:
    top_c = _clamp_int(top_n, 5, 50, 20)
    zclip_c = _clamp_float(zclip, 0.5, 5.0, 2.0)
    pal = palette if palette in _HEATMAP_PALETTES else "RdBu"
    samples, rows = _load_count_matrix_cached(*_stat_key(source))
    if len(samples) < 2 or len(rows) < 2:
        raise ValueError(f"Insufficient count matrix dimensions in {source.name}")

    shown_samples = samples[:16]
    n_cols = len(shown_samples)
    deg_ranked: list[tuple[float, float, str, tuple[float, ...]]] = []

    if aux_source is not None and aux_source.is_file():
        try:
            _, _, _, deg_rows = _load_deg_table_cached(*_stat_key(aux_source))
            if deg_rows:
                row_map = {gene: (vals[:n_cols], var) for gene, vals, var in rows}
                seen_g: set[str] = set()
                for gene, lfc_v, padj_v, _ in sorted(deg_rows, key=lambda r: (r[2], -abs(r[1]))):
                    if gene in row_map and gene not in seen_g and row_map[gene][1] > 0:
                        seen_g.add(gene)
                        deg_ranked.append((padj_v, lfc_v, gene, row_map[gene][0]))
                        if len(deg_ranked) >= top_c:
                            break
        except Exception:
            deg_ranked = []

    selected: list[tuple[str, tuple[float, ...]]] = []
    used_genes: set[str] = set()
    if deg_ranked:
        deg_ranked.sort(key=lambda item: item[1], reverse=True)
        for _, _, gene, vals in deg_ranked:
            selected.append((gene, vals))
            used_genes.add(gene)

    if len(selected) < top_c:
        var_sorted = sorted((r for r in rows if r[0] not in used_genes), key=lambda r: r[2], reverse=True)
        for gene, vals, var_v in var_sorted[: top_c - len(selected)]:
            if var_v <= 0 and len(selected) >= 2:
                break
            selected.append((gene, vals[:n_cols]))

    if len(selected) < 2:
        raise ValueError(f"Fewer than 2 variable genes in {source.name}")

    z_rows: list[tuple[str, list[float], int, float]] = []
    for gene, vals in selected:
        mean_v = sum(vals) / n_cols
        std_v = math.sqrt(sum((v - mean_v) ** 2 for v in vals) / n_cols)
        zvals = [(v - mean_v) / std_v if std_v > 1e-9 else 0.0 for v in vals]
        peak_idx = max(range(n_cols), key=lambda idx: zvals[idx])
        z_rows.append((gene, zvals, peak_idx, zvals[peak_idx]))

    if not deg_ranked:
        z_rows.sort(key=lambda item: (item[2], -item[3]))

    n_rows = len(z_rows)
    hm_x = 128.0
    hm_y = 66.0
    hm_w = 424.0
    hm_h = 224.0
    cell_w = hm_w / n_cols
    cell_h = hm_h / n_rows

    stops = _HEATMAP_PALETTES[pal]
    grad_stops = "\n".join(
        f'      <stop offset="{int(round(100 * idx / (len(stops) - 1)))}%" stop-color="rgb({c[0]},{c[1]},{c[2]})"/>'
        for idx, c in enumerate(stops)
    )
    body: list[str] = [
        f'  <defs>\n    <linearGradient id="comfybio_hm_grad" x1="0" y1="1" x2="0" y2="0">\n{grad_stops}\n    </linearGradient>\n  </defs>',
        f'  <rect x="{hm_x:.1f}" y="{hm_y:.1f}" width="{hm_w:.1f}" height="{hm_h:.1f}" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>',
    ]

    border_w = "0.4" if n_rows <= 30 else "0.2"
    g_font = min(9.5, max(5.2, cell_h * 0.78))
    label_step = 1 if n_rows <= 42 else 2

    for r_idx, (gene, zvals, _, _) in enumerate(z_rows):
        ry = hm_y + r_idx * cell_h
        for c_idx, zv in enumerate(zvals):
            cx = hm_x + c_idx * cell_w
            t_norm = max(-1.0, min(1.0, zv / zclip_c))
            fill = _interp_palette(t_norm, pal)
            body.append(
                f'  <rect x="{cx:.2f}" y="{ry:.2f}" width="{cell_w:.2f}" height="{cell_h:.2f}" '
                f'fill="{fill}" stroke="#ffffff" stroke-width="{border_w}"/>'
            )
        if r_idx % label_step == 0:
            body.append(
                f'  <text x="{hm_x - 6:.1f}" y="{ry + cell_h * 0.5 + g_font * 0.35:.1f}" '
                f'text-anchor="end" font-size="{g_font:.1f}" fill="#1e293b">{_svg_escape(_trunc(gene, 16))}</text>'
            )

    for c_idx, sid in enumerate(shown_samples):
        cx = hm_x + (c_idx + 0.5) * cell_w
        if n_cols <= 6:
            body.append(
                f'  <text x="{cx:.1f}" y="{hm_y + hm_h + 15:.1f}" text-anchor="middle" '
                f'font-size="9.5" font-weight="600" fill="#334155">{_svg_escape(_trunc(sid, 12))}</text>'
            )
        else:
            ly = hm_y + hm_h + 12
            body.append(
                f'  <text x="{cx:.1f}" y="{ly:.1f}" text-anchor="end" font-size="8.5" font-weight="600" '
                f'fill="#334155" transform="rotate(-24 {cx:.1f} {ly:.1f})">{_svg_escape(_trunc(sid, 11))}</text>'
            )

    cb_x = 568.0
    cb_w = 14.0
    body.append(
        f'  <rect x="{cb_x:.1f}" y="{hm_y:.1f}" width="{cb_w:.1f}" height="{hm_h:.1f}" rx="2" '
        'fill="url(#comfybio_hm_grad)" stroke="#cbd5e1" stroke-width="1"/>'
    )
    body.append(f'  <text x="{cb_x + cb_w + 5:.1f}" y="{hm_y + 9:.1f}" font-size="9.5" fill="#475569">+{zclip_c:.1f}</text>')
    body.append(f'  <text x="{cb_x + cb_w + 5:.1f}" y="{hm_y + hm_h / 2 + 3:.1f}" font-size="9.5" fill="#475569">0</text>')
    body.append(f'  <text x="{cb_x + cb_w + 5:.1f}" y="{hm_y + hm_h:.1f}" font-size="9.5" fill="#475569">-{zclip_c:.1f}</text>')
    body.append(f'  <text x="{cb_x + cb_w / 2:.1f}" y="{hm_y - 6:.1f}" text-anchor="middle" font-size="9" fill="#64748b">Z</text>')

    mode_lbl = "Top DEGs (log2FC order)" if deg_ranked else "Top high-variance genes"
    return _svg_canvas(
        "Gene Expression Z-Score Heatmap",
        f"{mode_lbl}: {n_rows} genes × {n_cols} samples | {pal}, Z-clip=±{zclip_c:.1f}",
        body,
    )


def render_pca_svg(
    source: Path,
    *,
    dot_r: float = 6.0,
    font: float = 10.0,
    pad: float = 0.18,
    title: str = "Sample PCA Clustering",
) -> str:
    r_c = _clamp_float(dot_r, 2.0, 14.0, 6.0)
    font_c = _clamp_float(font, 0.0, 16.0, 10.0)
    pad_c = _clamp_float(pad, 0.05, 0.5, 0.18)
    x_lbl, y_lbl, pc1_pct, pc2_pct, pts = _load_pca_table_cached(*_stat_key(source))
    if not pts:
        raise ValueError(f"No PCA coordinates found in {source.name}")

    palette = ("#2563eb", "#dc2626", "#10b981", "#f59e0b", "#8b5cf6", "#06b6d4", "#ec4899", "#64748b")
    grp_order: list[str] = []
    for _, _, _, grp in pts:
        if grp and grp not in grp_order:
            grp_order.append(grp)
    use_groups = len(grp_order) >= 2
    grp_colors = {g: palette[i % len(palette)] for i, g in enumerate(grp_order)}
    legend = [(g, grp_colors[g]) for g in grp_order[:6]] if use_groups else None

    plot_x = 64.0
    plot_y = 74.0 if legend else 66.0
    plot_w = 548.0
    plot_h = 222.0 if legend else 230.0

    xs = [p[1] for p in pts]
    ys = [p[2] for p in pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = (max_x - min_x) or 2.0
    span_y = (max_y - min_y) or 2.0
    lo_x, hi_x = min_x - span_x * pad_c, max_x + span_x * pad_c
    lo_y, hi_y = min_y - span_y * pad_c, max_y + span_y * pad_c

    def sx(v: float) -> float:
        return plot_x + ((v - lo_x) / max(hi_x - lo_x, 1e-9)) * plot_w

    def sy(v: float) -> float:
        return plot_y + plot_h - ((v - lo_y) / max(hi_y - lo_y, 1e-9)) * plot_h

    body: list[str] = [
        f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
    ]
    if lo_x <= 0.0 <= hi_x:
        zx = sx(0.0)
        body.append(
            f'  <line x1="{zx:.1f}" y1="{plot_y:.1f}" x2="{zx:.1f}" y2="{plot_y + plot_h:.1f}" '
            'stroke="#cbd5e1" stroke-width="1" stroke-dasharray="4,4"/>'
        )
    if lo_y <= 0.0 <= hi_y:
        zy = sy(0.0)
        body.append(
            f'  <line x1="{plot_x:.1f}" y1="{zy:.1f}" x2="{plot_x + plot_w:.1f}" y2="{zy:.1f}" '
            'stroke="#cbd5e1" stroke-width="1" stroke-dasharray="4,4"/>'
        )

    for idx, (sid, xv, yv, grp) in enumerate(pts):
        px = sx(xv)
        py = sy(yv)
        col = grp_colors[grp] if (use_groups and grp in grp_colors) else palette[idx % len(palette)]
        body.append(
            f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="{r_c:.1f}" fill="{col}" stroke="#ffffff" stroke-width="1.2"/>'
        )
        if font_c >= 1.0:
            anchor = "start" if px < plot_x + plot_w - 70 else "end"
            dx = r_c + 4 if anchor == "start" else -(r_c + 4)
            body.append(
                f'  <text x="{px + dx:.1f}" y="{max(plot_y + font_c, min(plot_y + plot_h - 4, py + font_c * 0.35)):.1f}" '
                f'text-anchor="{anchor}" font-size="{font_c:.1f}" font-weight="600" fill="#0f172a">{_svg_escape(_trunc(sid, 18))}</text>'
            )

    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        xv = lo_x + (hi_x - lo_x) * frac
        yv = lo_y + (hi_y - lo_y) * frac
        body.append(
            f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 14:.1f}" text-anchor="middle" '
            f'font-size="10" fill="#64748b">{xv:.1f}</text>'
        )
        body.append(
            f'  <text x="{plot_x - 6:.1f}" y="{sy(yv) + 3.5:.1f}" text-anchor="end" '
            f'font-size="10" fill="#64748b">{yv:.1f}</text>'
        )
    x_axis = f"{x_lbl} ({pc1_pct:.1f}%)" if pc1_pct else x_lbl
    y_axis = f"{y_lbl} ({pc2_pct:.1f}%)" if pc2_pct else y_lbl
    body.append(
        f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
        f'font-size="11" font-weight="600" fill="#334155">{_svg_escape(x_axis)}</text>'
    )
    body.append(
        f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
        f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">{_svg_escape(y_axis)}</text>'
    )
    return _svg_canvas(
        title,
        f"{len(pts)} samples" + (f" ({len(grp_order)} groups)" if use_groups else "") + f" | Dot={r_c:.0f}px, Margin={pad_c:.2f}",
        body,
        legend=legend,
    )


def render_dupradar_svg(
    source: Path,
    *,
    bins: int = 12,
    min_rpkm: float = 0.0,
    alpha: float = 0.45,
) -> str:
    bins_c = _clamp_int(bins, 4, 30, 12)
    min_r = _clamp_float(min_rpkm, 0.0, 10000.0, 0.0)
    alpha_c = _clamp_float(alpha, 0.1, 1.0, 0.45)
    raw = _load_dupradar_cached(*_stat_key(source))
    filtered = [(math.log10(rpkm + 1.0), dr) for rpkm, dr in raw if rpkm >= min_r]
    if not filtered:
        raise ValueError(f"No DupRadar points matching RPKM >= {min_r} in {source.name}")
    step = max(1, len(filtered) // 1200)
    sampled = filtered[::step][:1200]
    sid = _safe_sample_id(source)
    return _svg_dupradar_scatter(
        f"DupRadar Complexity ({sid})",
        f"{len(filtered):,} genes (RPKM>={min_r:g}) | Bins={bins_c}, Alpha={alpha_c:.2f}",
        sampled,
        n_bins=bins_c,
        point_alpha=alpha_c,
    )


def render_preseq_svg(
    sources: list[Path],
    *,
    x_pct: float = 100.0,
    ci: str = "on",
) -> str:
    pct_c = _clamp_float(x_pct, 5.0, 100.0, 100.0)
    show_ci = str(ci).lower() != "off"
    palette = ("#2563eb", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4")
    loaded: list[tuple[str, tuple[tuple[float, float, Optional[float], Optional[float]], ...], str]] = []
    global_max_x = 0.0
    for idx, p in enumerate(sources[:6]):
        pts = _load_preseq_cached(*_stat_key(p))
        if len(pts) >= 2:
            loaded.append((_safe_sample_id(p), pts, palette[idx % len(palette)]))
            global_max_x = max(global_max_x, pts[-1][0], max(pt[0] for pt in pts))
    if not loaded or global_max_x <= 0:
        raise ValueError("No valid Preseq complexity curves found")

    cutoff_x = global_max_x * (pct_c / 100.0)
    curves: list[tuple[str, list[tuple[float, float]], str]] = []
    ci_bands: list[tuple[list[tuple[float, float, float]], str]] = []
    for sid, pts, color in loaded:
        kept = [pt for pt in pts if pt[0] <= cutoff_x]
        if len(kept) < 2:
            kept = list(pts[:2])
        curves.append((sid, [(pt[0], pt[1]) for pt in kept], color))
        if show_ci:
            band = [(pt[0], pt[2], pt[3]) for pt in kept if pt[2] is not None and pt[3] is not None]
            if len(band) >= 2:
                ci_bands.append((band, color))

    return _svg_line_curves(
        "Preseq Library Complexity Extrapolation",
        f"{len(curves)} sample(s) | Depth={pct_c:.0f}%, 95% CI={'On' if show_ci else 'Off'}",
        curves,
        "Total Sequenced Reads",
        "Expected Distinct Reads",
        ci_bands=ci_bands if show_ci else None,
    )


def render_interactive_preview(
    renderer: str,
    sources: list[Path],
    aux_source: Optional[Path] = None,
    params: Optional[dict[str, Any]] = None,
) -> tuple[str, str]:
    """Render an interactive SVG plot from persisted table outputs and URL parameters."""
    r = renderer.strip().lower()
    if r not in INTERACTIVE_RENDERERS:
        raise ValueError(f"Unsupported interactive renderer: {renderer!r}")
    if not sources:
        raise ValueError("Missing source table path")
    q = params or {}
    primary = sources[0]
    stem = _safe_sample_id(primary)

    if r == "volcano":
        lfc = _clamp_float(q.get("lfc"), 0.0, 10.0, 1.0)
        padj = _clamp_float(q.get("padj"), 1e-10, 1.0, 0.05)
        top_n = _clamp_int(q.get("top_n"), 0, 25, 5)
        dot_r = _clamp_float(q.get("dot_r"), 1.5, 6.0, 2.7)
        font = _clamp_float(q.get("font"), 7.0, 14.0, 9.5)
        svg = render_volcano_svg(primary, aux_source, lfc=lfc, padj=padj, top_n=top_n, dot_r=dot_r, font=font)
        return svg, f"{stem}_volcano_lfc{lfc:.1f}_padj{padj:g}.svg"

    if r == "ma":
        lfc = _clamp_float(q.get("lfc"), 0.0, 10.0, 1.0)
        padj = _clamp_float(q.get("padj"), 1e-10, 1.0, 0.05)
        top_n = _clamp_int(q.get("top_n"), 0, 25, 5)
        dot_r = _clamp_float(q.get("dot_r"), 1.5, 6.0, 2.7)
        font = _clamp_float(q.get("font"), 7.0, 14.0, 9.5)
        svg = render_ma_svg(primary, aux_source, lfc=lfc, padj=padj, top_n=top_n, dot_r=dot_r, font=font)
        return svg, f"{stem}_ma_lfc{lfc:.1f}_padj{padj:g}.svg"

    if r == "heatmap":
        top_n = _clamp_int(q.get("top_n"), 5, 50, 20)
        zclip = _clamp_float(q.get("zclip"), 0.5, 5.0, 2.0)
        palette = str(q.get("palette") or "RdBu")
        if palette not in _HEATMAP_PALETTES:
            palette = "RdBu"
        svg = render_heatmap_svg(primary, aux_source, top_n=top_n, zclip=zclip, palette=palette)
        return svg, f"{stem}_heatmap_top{top_n}_z{zclip:.1f}_{palette}.svg"

    if r == "pca":
        dot_r = _clamp_float(q.get("dot_r"), 2.0, 14.0, 6.0)
        font = _clamp_float(q.get("font"), 0.0, 16.0, 10.0)
        pad = _clamp_float(q.get("pad"), 0.05, 0.5, 0.18)
        svg = render_pca_svg(primary, dot_r=dot_r, font=font, pad=pad)
        return svg, f"{stem}_pca_dot{dot_r:.0f}.svg"

    if r == "dupradar":
        bins = _clamp_int(q.get("bins"), 4, 30, 12)
        min_rpkm = _clamp_float(q.get("min_rpkm"), 0.0, 10000.0, 0.0)
        alpha = _clamp_float(q.get("alpha"), 0.1, 1.0, 0.45)
        svg = render_dupradar_svg(primary, bins=bins, min_rpkm=min_rpkm, alpha=alpha)
        return svg, f"{stem}_dupradar_bins{bins}_rpkm{min_rpkm:g}.svg"

    x_pct = _clamp_float(q.get("x_pct"), 5.0, 100.0, 100.0)
    ci = "off" if str(q.get("ci") or "on").lower() == "off" else "on"
    svg = render_preseq_svg(sources, x_pct=x_pct, ci=ci)
    return svg, f"preseq_complexity_{x_pct:.0f}pct_ci_{ci}.svg"


def _find_deg_files(all_files: list[Path]) -> list[Path]:
    return [
        x
        for x in all_files
        if "results" in x.name.lower()
        and x.suffix.lower() in (".csv", ".tsv")
        and x.stat().st_size <= _MAX_PARSE_BYTES
    ]


def _find_count_matrices(all_files: list[Path]) -> list[Path]:
    cands: list[tuple[int, Path]] = []
    for x in all_files:
        name_l = x.name.lower()
        if x.suffix.lower() not in (".csv", ".tsv", ".txt"):
            continue
        if any(bad in name_l for bad in ("results", "sample_pca", "scale_factors", "statistics", ".summary", ".dupradar", ".lc_extrap", ".stats", ".infer_experiment")):
            continue
        try:
            if x.stat().st_size > _MAX_PARSE_BYTES or x.stat().st_size == 0:
                continue
        except OSError:
            continue
        if "normalized_counts" in name_l:
            prio = 0
        elif "gene_counts" in name_l:
            prio = 1
        elif "gene_abundance" in name_l:
            prio = 2
        elif "featurecounts" in name_l or "counts" in name_l or "tpm" in name_l or "matrix" in name_l:
            prio = 3
        else:
            continue
        cands.append((prio, x))
    cands.sort(key=lambda item: (item[0], item[1].name.lower()))
    return [item[1] for item in cands]


def _generate_volcano_preview(
    all_files: list[Path],
    out_dir: Optional[Path],
) -> Optional[dict[str, Any]]:
    for p in _find_deg_files(all_files)[:1]:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        alpha, _ = _read_deg_meta(p)
        try:
            svg = render_volcano_svg(p, lfc=1.0, padj=alpha, top_n=5)
        except Exception:
            continue
        interactive = {
            "renderer": "volcano",
            "source": str(p.resolve()),
            "aux_source": "",
            "controls": [
                {"key": "lfc", "label": "|log2FC|", "type": "range", "min": 0.0, "max": 5.0, "step": 0.1, "default": 1.0, "advanced": False},
                {"key": "padj", "label": "adj p", "type": "range", "min": 0.001, "max": 0.2, "step": 0.001, "default": round(alpha, 4), "advanced": False},
                {"key": "top_n", "label": "Labels", "type": "range", "min": 0, "max": 15, "step": 1, "default": 5, "advanced": True},
                {"key": "dot_r", "label": "Dot", "type": "range", "min": 1.5, "max": 6.0, "step": 0.5, "default": 2.7, "advanced": True},
                {"key": "font", "label": "Label px", "type": "range", "min": 7, "max": 14, "step": 1, "default": 9.5, "advanced": True},
            ],
        }
        return _write_svg(tdir, f"{_safe_sample_id(p)}_volcano", "DEG Volcano Plot", svg, interactive=interactive)
    return None


def _generate_ma_preview(
    all_files: list[Path],
    out_dir: Optional[Path],
) -> Optional[dict[str, Any]]:
    for p in _find_deg_files(all_files)[:1]:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        alpha, _ = _read_deg_meta(p)
        try:
            svg = render_ma_svg(p, lfc=1.0, padj=alpha, top_n=5)
        except Exception:
            continue
        interactive = {
            "renderer": "ma",
            "source": str(p.resolve()),
            "aux_source": "",
            "controls": [
                {"key": "lfc", "label": "|log2FC|", "type": "range", "min": 0.0, "max": 5.0, "step": 0.1, "default": 1.0, "advanced": False},
                {"key": "padj", "label": "adj p", "type": "range", "min": 0.001, "max": 0.2, "step": 0.001, "default": round(alpha, 4), "advanced": False},
                {"key": "top_n", "label": "Labels", "type": "range", "min": 0, "max": 15, "step": 1, "default": 5, "advanced": True},
                {"key": "dot_r", "label": "Dot", "type": "range", "min": 1.5, "max": 6.0, "step": 0.5, "default": 2.7, "advanced": True},
                {"key": "font", "label": "Label px", "type": "range", "min": 7, "max": 14, "step": 1, "default": 9.5, "advanced": True},
            ],
        }
        return _write_svg(tdir, f"{_safe_sample_id(p)}_ma", "DEG MA Plot", svg, interactive=interactive)
    return None


def _generate_heatmap_preview(
    all_files: list[Path],
    out_dir: Optional[Path],
) -> Optional[dict[str, Any]]:
    deg_files = _find_deg_files(all_files)
    aux_deg = deg_files[0] if deg_files else None
    for p in _find_count_matrices(all_files)[:2]:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            svg = render_heatmap_svg(p, aux_deg, top_n=20, zclip=2.0, palette="RdBu")
        except Exception:
            continue
        interactive = {
            "renderer": "heatmap",
            "source": str(p.resolve()),
            "aux_source": str(aux_deg.resolve()) if aux_deg is not None else "",
            "controls": [
                {"key": "top_n", "label": "Genes", "type": "range", "min": 5, "max": 40, "step": 5, "default": 20, "advanced": False},
                {"key": "palette", "label": "Palette", "type": "select", "options": ["RdBu", "Viridis", "Warm"], "default": "RdBu", "advanced": False},
                {"key": "zclip", "label": "Z-clip", "type": "range", "min": 1.0, "max": 4.0, "step": 0.2, "default": 2.0, "advanced": True},
            ],
        }
        return _write_svg(
            tdir,
            f"{_safe_sample_id(p)}_heatmap",
            "Normalized DEG Heatmap" if aux_deg is not None else "Abundance Heatmap",
            svg,
            interactive=interactive,
        )
    return None


def _generate_pca_preview(
    all_files: list[Path],
    out_dir: Optional[Path],
) -> Optional[dict[str, Any]]:
    pca_files = [
        x for x in all_files if x.name.lower() == "sample_pca.tsv" and x.stat().st_size <= 5 * 1024 * 1024
    ][:1]
    pcoa_files = [
        x for x in all_files if x.name.lower() == "pcoa.tsv" and x.stat().st_size <= 5 * 1024 * 1024
    ][:1]
    candidates: list[tuple[Path, str, int]] = [(p, "Sample PCA", 1) for p in pca_files] + [
        (p, "Beta-Diversity PCoA", 2) for p in pcoa_files
    ]
    for p, title, min_pts in candidates:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            _, _, _, _, pts = _load_pca_table_cached(*_stat_key(p))
            if len(pts) < min_pts:
                continue
            svg = render_pca_svg(p, dot_r=6.0, font=10.0, pad=0.18, title=title)
        except Exception:
            continue
        interactive = {
            "renderer": "pca",
            "source": str(p.resolve()),
            "aux_source": "",
            "controls": [
                {"key": "dot_r", "label": "Dot", "type": "range", "min": 3, "max": 12, "step": 1, "default": 6, "advanced": False},
                {"key": "font", "label": "Label px", "type": "range", "min": 0, "max": 15, "step": 1, "default": 10, "advanced": True},
                {"key": "pad", "label": "Margin", "type": "range", "min": 0.05, "max": 0.45, "step": 0.05, "default": 0.18, "advanced": True},
            ],
        }
        return _write_svg(tdir, f"{_safe_sample_id(p)}_pca", title, svg, interactive=interactive)
    return None


def _generate_fastp_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, str]]:
    jsons = [
        x for x in all_files if x.name.lower().endswith("fastp.json") and x.stat().st_size <= 10 * 1024 * 1024
    ][:10]
    rows: list[tuple[str, list[float], str]] = []
    tdir: Optional[Path] = None
    for p in jsons:
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            summ = data.get("summary", {})
            before = summ.get("before_filtering", {})
            after = summ.get("after_filtering", {})
            b_reads = before.get("total_reads")
            a_reads = after.get("total_reads")
            q30 = after.get("q30_rate")
            gc = after.get("gc_content")
            if a_reads is None:
                continue
            ret_pct = (100.0 * float(a_reads) / float(b_reads)) if b_reads else 100.0
            q30_pct = float(q30) * 100.0 if isinstance(q30, (int, float)) else 0.0
            gc_pct = float(gc) * 100.0 if isinstance(gc, (int, float)) else 0.0
            annot = f"{int(a_reads) / 1e6:.2f}M ({ret_pct:.1f}%)" if a_reads >= 1e5 else f"{int(a_reads):,} ({ret_pct:.1f}%)"
            rows.append((_safe_sample_id(p), [ret_pct, q30_pct, gc_pct], annot))
            tdir = tdir or _target_dir(p, out_dir)
        except Exception:
            continue
    if not rows or tdir is None:
        return None
    svg = _svg_horizontal_percent_bars(
        "Fastp Filtering & Quality Summary",
        f"{len(rows)} sample(s) | Read retention, post-filter Q30, and GC %",
        rows,
        [("Retention %", "#10b981"), ("After Q30 %", "#2563eb"), ("GC %", "#f59e0b")],
        stacked=False,
    )
    return _write_svg(tdir, "fastp_summary", "Fastp QC Summary", svg)


def _generate_cutadapt_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, str]]:
    reports = [
        x for x in all_files if x.name.lower().endswith(".cutadapt.txt") and x.stat().st_size <= 5 * 1024 * 1024
    ][:10]
    is_trimgalore = False
    if not reports:
        reports = [
            x
            for x in all_files
            if x.name.lower().endswith("_trimming_report.txt") and x.stat().st_size <= 5 * 1024 * 1024
        ][:10]
        is_trimgalore = bool(reports)
    rows: list[tuple[str, list[float], str]] = []
    tdir: Optional[Path] = None
    for p in reports:
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m_tot = re.search(r"Total (?:read pairs|reads) processed:\s+([\d,]+)", txt)
            m_wrt = re.search(r"(?:Pairs|Reads) written \(passing filters\):\s+([\d,]+)\s+\(([\d.]+)%", txt)
            if not (m_tot and m_wrt):
                continue
            tot = int(m_tot.group(1).replace(",", ""))
            wrt = int(m_wrt.group(1).replace(",", ""))
            kept_pct = float(m_wrt.group(2))
            filtered_pct = max(0.0, 100.0 - kept_pct)
            annot = f"{wrt:,} / {tot:,} ({kept_pct:.1f}%)"
            rows.append((_safe_sample_id(p).removesuffix("_trimming_report"), [kept_pct, filtered_pct], annot))
            tdir = tdir or _target_dir(p, out_dir)
        except Exception:
            continue
    if not rows or tdir is None:
        return None
    title_hdr = "TrimGalore Adapter Trimming Retention" if is_trimgalore else "Cutadapt Adapter Trimming Retention"
    item_title = "TrimGalore Retention" if is_trimgalore else "Cutadapt Retention"
    svg = _svg_horizontal_percent_bars(
        title_hdr,
        f"{len(rows)} sample(s) | Reads passing filters vs discarded",
        rows,
        [("Written (Kept)", "#10b981"), ("Filtered Out", "#cbd5e1")],
        stacked=True,
    )
    return _write_svg(tdir, "cutadapt_retention", item_title, svg)


def _generate_star_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, str]]:
    logs = [
        x for x in all_files if x.name.lower().endswith("log.final.out") and x.stat().st_size <= 2 * 1024 * 1024
    ][:10]
    rows: list[tuple[str, list[float], str]] = []
    tdir: Optional[Path] = None
    for p in logs:
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m_in = re.search(r"Number of input reads\s*\|\s*(\d+)", txt)
            m_up = re.search(r"Uniquely mapped reads %\s*\|\s*([0-9.]+)%?", txt)
            m_mp = re.search(r"% of reads mapped to multiple loci\s*\|\s*([0-9.]+)%?", txt)
            m_tm = re.search(r"% of reads mapped to too many loci\s*\|\s*([0-9.]+)%?", txt)
            if not (m_in and m_up):
                continue
            uniq = float(m_up.group(1))
            multi = float(m_mp.group(1)) if m_mp else 0.0
            too_many = float(m_tm.group(1)) if m_tm else 0.0
            unmapped = max(0.0, 100.0 - (uniq + multi + too_many))
            n_in = int(m_in.group(1))
            annot = f"uniq={uniq:.1f}% ({n_in:,} in)"
            rows.append((_safe_sample_id(p), [uniq, multi + too_many, unmapped], annot))
            tdir = tdir or _target_dir(p, out_dir)
        except Exception:
            continue
    if not rows or tdir is None:
        return None
    svg = _svg_horizontal_percent_bars(
        "STAR Alignment Breakdown",
        f"{len(rows)} sample(s) | Uniquely mapped, multi-mapped, and unmapped reads",
        rows,
        [("Unique", "#2563eb"), ("Multi-mapped", "#f59e0b"), ("Unmapped", "#cbd5e1")],
        stacked=True,
    )
    return _write_svg(tdir, "star_alignment", "STAR Alignment Breakdown", svg)


def _generate_salmon_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, str]]:
    metas = [
        x for x in all_files if x.name == "meta_info.json" and x.stat().st_size <= 5 * 1024 * 1024
    ][:10]
    rows: list[tuple[str, list[float], str]] = []
    tdir: Optional[Path] = None
    for p in metas:
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            num_proc = data.get("num_processed")
            num_map = data.get("num_mapped")
            pct_map = data.get("percent_mapped")
            if num_proc is None or num_map is None:
                continue
            mapped_pct = float(pct_map) if isinstance(pct_map, (int, float)) else (100.0 * float(num_map) / max(float(num_proc), 1.0))
            unmapped_pct = max(0.0, 100.0 - mapped_pct)
            sid = p.parent.parent.name if p.parent.name == "aux_info" else _safe_sample_id(p)
            rows.append((sid, [mapped_pct, unmapped_pct], f"{mapped_pct:.1f}% ({int(num_map):,})"))
            tdir = tdir or _target_dir(p, out_dir)
        except Exception:
            continue
    if not rows or tdir is None:
        return None
    svg = _svg_horizontal_percent_bars(
        "Salmon Transcript Mapping Rate",
        f"{len(rows)} sample(s) | Quasi-mapped vs unmapped fragments",
        rows,
        [("Mapped", "#10b981"), ("Unmapped", "#cbd5e1")],
        stacked=True,
    )
    return _write_svg(tdir, "salmon_mapping", "Salmon Mapping Rate", svg)


def _generate_featurecounts_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, str]]:
    sums = [
        x for x in all_files if x.name.lower().endswith(".summary") and x.stat().st_size <= 5 * 1024 * 1024
    ][:2]
    for p in sums:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            if len(lines) < 2:
                continue
            header = lines[0].split("\t")
            sample_cols = [Path(h).stem or f"S{i}" for i, h in enumerate(header[1:], 1)]
            n_samples = len(sample_cols)
            if n_samples == 0:
                continue
            assigned = [0.0] * n_samples
            unassigned_ambig = [0.0] * n_samples
            unassigned_nofeat = [0.0] * n_samples
            unassigned_other = [0.0] * n_samples
            for line in lines[1:]:
                cols = line.split("\t")
                if len(cols) < 2:
                    continue
                status = cols[0].strip()
                for idx in range(min(n_samples, len(cols) - 1)):
                    try:
                        val = float(cols[idx + 1])
                    except ValueError:
                        continue
                    if status == "Assigned":
                        assigned[idx] += val
                    elif "Ambiguity" in status:
                        unassigned_ambig[idx] += val
                    elif "NoFeatures" in status:
                        unassigned_nofeat[idx] += val
                    else:
                        unassigned_other[idx] += val

            rows: list[tuple[str, list[float], str]] = []
            for idx, sid in enumerate(sample_cols[:10]):
                tot = assigned[idx] + unassigned_ambig[idx] + unassigned_nofeat[idx] + unassigned_other[idx]
                if tot <= 0:
                    continue
                pct = 100.0 * assigned[idx] / tot
                rows.append(
                    (
                        sid,
                        [assigned[idx], unassigned_ambig[idx], unassigned_nofeat[idx], unassigned_other[idx]],
                        f"{pct:.1f}% ({int(assigned[idx]):,})",
                    )
                )
            if not rows:
                continue
            svg = _svg_horizontal_percent_bars(
                "featureCounts Read Assignment",
                f"{len(rows)} sample(s) | Assigned exons vs ambiguity / no features",
                rows,
                [
                    ("Assigned", "#10b981"),
                    ("Ambiguous", "#f59e0b"),
                    ("NoFeatures", "#64748b"),
                    ("Other", "#cbd5e1"),
                ],
                stacked=True,
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_featurecounts", "featureCounts Assignment", svg)
        except Exception:
            continue
    return None


def _generate_samtools_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, str]]:
    stats = [
        x for x in all_files if x.name.lower().endswith(".stats.txt") and x.stat().st_size <= 10 * 1024 * 1024
    ][:10]
    rows: list[tuple[str, list[float], str]] = []
    tdir: Optional[Path] = None
    for p in stats:
        try:
            sn: dict[str, float] = {}
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.startswith("SN\t"):
                    continue
                cols = line.split("\t")
                if len(cols) >= 3:
                    key = cols[1].rstrip(":").strip()
                    try:
                        sn[key] = float(cols[2])
                    except ValueError:
                        pass
            raw_tot = sn.get("raw total sequences")
            mapped = sn.get("reads mapped")
            if not raw_tot or raw_tot <= 0 or mapped is None:
                continue
            mapped_pct = 100.0 * mapped / raw_tot
            proper = sn.get("reads properly paired")
            proper_pct = (100.0 * proper / raw_tot) if (proper is not None and sn.get("reads paired", 0) > 0) else 0.0
            dup = sn.get("reads duplicated", 0.0)
            dup_pct = 100.0 * dup / raw_tot
            annot = f"{mapped_pct:.1f}% ({int(raw_tot):,} reads)"
            rows.append((_safe_sample_id(p), [mapped_pct, proper_pct, dup_pct], annot))
            tdir = tdir or _target_dir(p, out_dir)
        except Exception:
            continue
    if not rows or tdir is None:
        return None
    svg = _svg_horizontal_percent_bars(
        "Samtools Alignment Statistics",
        f"{len(rows)} sample(s) | Mapped %, Proper-pair %, Duplicated %",
        rows,
        [("Mapped %", "#2563eb"), ("Proper Pair %", "#10b981"), ("Duplicated %", "#f59e0b")],
        stacked=False,
    )
    return _write_svg(tdir, "samtools_stats", "Samtools Alignment Stats", svg)


def _generate_rseqc_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, str]]:
    files = [
        x for x in all_files if x.name.lower().endswith(".infer_experiment.txt") and x.stat().st_size <= 2 * 1024 * 1024
    ][:10]
    rows: list[tuple[str, list[float], str]] = []
    tdir: Optional[Path] = None
    lbl1 = "Sense (1++,1--,2+-,2-+)"
    lbl2 = "Antisense (1+-,1-+,2++,2--)"
    for p in files:
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
            matches = list(
                re.finditer(r'Fraction of reads (failed to determine|explained by "[^"]+"):\s*([0-9.]+)', txt)
            )
            failed = f_a = f_b = 0.0
            explained: list[tuple[str, float]] = []
            for m in matches:
                tag = m.group(1)
                val = float(m.group(2)) * 100.0
                if tag.startswith("failed"):
                    failed = val
                else:
                    pat = tag.split('"')[1]
                    explained.append((pat, val))
            if not explained:
                continue
            f_a = explained[0][1]
            lbl1 = f'"{explained[0][0]}"'
            if len(explained) > 1:
                f_b = explained[1][1]
                lbl2 = f'"{explained[1][0]}"'
            dom = max(f_a, f_b)
            rows.append((_safe_sample_id(p), [f_a, f_b, failed], f"dominant={dom:.1f}%"))
            tdir = tdir or _target_dir(p, out_dir)
        except Exception:
            continue
    if not rows or tdir is None:
        return None
    svg = _svg_horizontal_percent_bars(
        "RSeQC Strandedness Inference",
        f"{len(rows)} sample(s) | Fraction explained by strand orientation",
        rows,
        [(lbl1, "#2563eb"), (lbl2, "#10b981"), ("Failed", "#cbd5e1")],
        stacked=True,
    )
    return _write_svg(tdir, "rseqc_strand", "RSeQC Strandedness", svg)


def _generate_dupradar_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x for x in all_files if x.name.lower().endswith(".dupradar.tsv") and x.stat().st_size <= _MAX_PARSE_BYTES
    ][:2]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            svg = render_dupradar_svg(p, bins=12, min_rpkm=0.0, alpha=0.45)
        except Exception:
            continue
        sid = _safe_sample_id(p)
        interactive = {
            "renderer": "dupradar",
            "source": str(p.resolve()),
            "aux_source": "",
            "controls": [
                {"key": "min_rpkm", "label": "Min RPKM", "type": "range", "min": 0, "max": 100, "step": 2, "default": 0, "advanced": False},
                {"key": "bins", "label": "Bins", "type": "range", "min": 4, "max": 24, "step": 2, "default": 12, "advanced": True},
                {"key": "alpha", "label": "Opacity", "type": "range", "min": 0.1, "max": 1.0, "step": 0.1, "default": 0.45, "advanced": True},
            ],
        }
        return _write_svg(tdir, f"{sid}_dupradar", f"{sid}: DupRadar", svg, interactive=interactive)
    return None


def _generate_preseq_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x for x in all_files if x.name.lower().endswith(".lc_extrap.txt") and x.stat().st_size <= _MAX_PARSE_BYTES
    ][:6]
    if not files:
        return None
    tdir = _target_dir(files[0], out_dir)
    if tdir is None:
        return None
    try:
        svg = render_preseq_svg(files, x_pct=100.0, ci="on")
    except Exception:
        return None
    interactive = {
        "renderer": "preseq",
        "source": ",".join(str(p.resolve()) for p in files),
        "aux_source": "",
        "controls": [
            {"key": "x_pct", "label": "Depth %", "type": "range", "min": 10, "max": 100, "step": 5, "default": 100, "advanced": False},
            {"key": "ci", "label": "95% CI", "type": "select", "options": ["on", "off"], "default": "on", "advanced": True},
        ],
    }
    return _write_svg(tdir, "preseq_complexity", "Preseq Complexity Curve", svg, interactive=interactive)


def collect_node_previews(
    node_name: str,
    outputs: tuple,
    out_dir: Optional[Path],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Discover native images/HTML reports and generate Tier 1B + Tier 2 visual previews."""
    del node_name
    explicit_files, all_files = _collect_artifacts(outputs, out_dir)
    previews: list[dict[str, Any]] = []
    html_reports: list[dict[str, str]] = []
    seen_paths: set[str] = set()

    def _add_preview(item: Optional[dict[str, Any]], *, prepend: bool = False) -> None:
        if item and item["path"] not in seen_paths and len(previews) < _MAX_PREVIEWS:
            seen_paths.add(item["path"])
            if prepend:
                previews.insert(0, item)
            else:
                previews.append(item)

    # Interactive PCA goes first (suppressing static sample_pca.png duplicate when sample_pca.tsv is present)
    pca_preview = _generate_pca_preview(all_files, out_dir)
    _add_preview(pca_preview, prepend=True)

    # Tier 1A: Native images (prefer explicit outputs first, then sorted scanned images)
    exp_imgs = [p for p in explicit_files if p.suffix.lower() in IMAGE_EXTENSIONS]
    scan_imgs = sorted(
        [p for p in all_files if p.suffix.lower() in IMAGE_EXTENSIONS and p not in exp_imgs],
        key=_priority_sort_key,
    )
    for img in (exp_imgs + scan_imgs)[:12]:
        stem_l = img.stem.lower()
        if pca_preview is not None and stem_l == "sample_pca":
            continue
        if stem_l == "sample_pca":
            label = "Sample PCA"
        elif stem_l == "scanpy_qc_metrics":
            label = "Scanpy QC Metrics"
        elif stem_l.endswith(".umap"):
            label = "Scanpy UMAP Clusters"
        elif stem_l == "err_plot_f":
            label = "DADA2 Error Model (FW)"
        elif stem_l == "err_plot_r":
            label = "DADA2 Error Model (RV)"
        elif stem_l.endswith("__plddt"):
            label = "ColabFold pLDDT"
        elif stem_l.endswith("__pae"):
            label = "ColabFold PAE"
        elif stem_l.endswith("__coverage"):
            label = "ColabFold MSA Coverage"
        elif re.match(r"^\d+[a-z]\.", img.stem):
            label = re.sub(r"^\d+[a-z]\.", "", img.stem).replace("_", " ")
        elif stem_l in ("profile", "heatmap"):
            label = img.parent.name
        else:
            label = img.stem
        _add_preview(_make_preview_item(label, "image", img))

    # Tier 1B: FastQC ZIP extracted PNGs
    fqc_zips = [p for p in all_files if p.name.lower().endswith("_fastqc.zip")]
    if fqc_zips:
        for item in _extract_fastqc_zip_previews(fqc_zips, out_dir):
            _add_preview(item)

    # Tier 1C: Interactive HTML reports
    exp_htmls = [p for p in explicit_files if p.suffix.lower() in HTML_EXTENSIONS]
    scan_htmls = [p for p in all_files if p.suffix.lower() in HTML_EXTENSIONS and p not in exp_htmls]
    seen_html: set[str] = set()
    for hp in (exp_htmls + scan_htmls)[:_MAX_HTML_REPORTS]:
        item = _make_html_item(hp.name, hp)
        if item["path"] not in seen_html:
            seen_html.add(item["path"])
            html_reports.append(item)

    # Tier 2: Pure-SVG statistical charts (interactive-enabled first where applicable)
    for gen in (
        _generate_volcano_preview,
        _generate_heatmap_preview,
        _generate_ma_preview,
        _generate_fastp_preview,
        _generate_cutadapt_preview,
        _generate_star_preview,
        _generate_salmon_preview,
        _generate_featurecounts_preview,
        _generate_samtools_preview,
        _generate_rseqc_preview,
        _generate_dupradar_preview,
        _generate_preseq_preview,
    ):
        _add_preview(gen(all_files, out_dir))

    try:
        from .domain_preview_plots import collect_domain_previews
    except (ImportError, ValueError):
        from nodes.domain_preview_plots import collect_domain_previews

    for item in collect_domain_previews(all_files, out_dir, existing_previews=previews):
        _add_preview(item)

    return previews, html_reports
