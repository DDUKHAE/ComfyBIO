"""Zero-dependency Pure-SVG publication-standard plot generators across all 11 ComfyBIO domains."""

from __future__ import annotations

import csv
import gzip
import json
import math
import re
from pathlib import Path
from typing import Any, Optional

try:
    from .preview_plots import (
        SVG_HEIGHT,
        SVG_WIDTH,
        _detect_delim,
        _safe_sample_id,
        _svg_canvas,
        _svg_escape,
        _svg_horizontal_percent_bars,
        _svg_line_curves,
        _target_dir,
        _trunc,
        _write_svg,
    )
except (ImportError, ValueError):
    from nodes.preview_plots import (
        SVG_HEIGHT,
        SVG_WIDTH,
        _detect_delim,
        _safe_sample_id,
        _svg_canvas,
        _svg_escape,
        _svg_horizontal_percent_bars,
        _svg_line_curves,
        _target_dir,
        _trunc,
        _write_svg,
    )

_MAX_DOMAIN_PARSE_BYTES = 15 * 1024 * 1024
_PALETTE = (
    "#2563eb",
    "#10b981",
    "#f59e0b",
    "#ef4444",
    "#8b5cf6",
    "#06b6d4",
    "#ec4899",
    "#84cc16",
    "#f97316",
    "#64748b",
)


def _fmt_num(val: float) -> str:
    av = abs(val)
    if av >= 1e9:
        return f"{val / 1e9:.2f}G"
    if av >= 1e6:
        return f"{val / 1e6:.2f}M"
    if av >= 1e4:
        return f"{val / 1e3:.1f}k"
    if av >= 100:
        return f"{val:.0f}"
    if av >= 1 or av == 0:
        return f"{val:.2f}".rstrip("0").rstrip(".")
    return f"{val:.3g}"


def _is_readable(path: Path, max_bytes: int = _MAX_DOMAIN_PARSE_BYTES) -> bool:
    name_l = path.name.lower()
    if name_l.endswith((".summary.txt", ".summary.json")) or name_l == "commands.jsonl":
        return False
    try:
        st = path.stat()
        return path.is_file() and 0 < st.st_size <= max_bytes
    except OSError:
        return False


def _svg_horizontal_value_bars(
    title: str,
    subtitle: str,
    rows: list[tuple[str, float, str, str]],
    *,
    max_val: Optional[float] = None,
    unit_suffix: str = "",
) -> str:
    """Render horizontal value bars: (label, value, color, annot)."""
    shown = rows[:12]
    plot_x = 166.0
    plot_y = 66.0
    plot_w = 340.0
    plot_h = 236.0
    hi = max_val if (max_val is not None and max_val > 0) else max([r[1] for r in shown] + [1.0]) * 1.1
    n = max(len(shown), 1)
    slot_h = plot_h / n
    bar_h = min(22.0, max(8.0, slot_h * 0.62))

    body: list[str] = [
        f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>'
    ]
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tx = plot_x + frac * plot_w
        body.append(
            f'  <line x1="{tx:.1f}" y1="{plot_y:.1f}" x2="{tx:.1f}" y2="{plot_y + plot_h:.1f}" '
            'stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        body.append(
            f'  <text x="{tx:.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
            f'font-size="9.5" fill="#64748b">{_fmt_num(hi * frac)}{_svg_escape(unit_suffix)}</text>'
        )

    for idx, (lbl, val, color, annot) in enumerate(shown):
        cy = plot_y + idx * slot_h + slot_h / 2.0
        by = cy - bar_h / 2.0
        bw = max(1.5 if val > 0 else 0.0, min(plot_w, (max(0.0, val) / max(hi, 1e-9)) * plot_w))
        body.append(
            f'  <text x="{plot_x - 8:.1f}" y="{cy + 3.5:.1f}" text-anchor="end" '
            f'font-size="10" font-weight="600" fill="#1e293b">{_svg_escape(_trunc(lbl, 24))}</text>'
        )
        body.append(
            f'  <rect x="{plot_x:.2f}" y="{by:.2f}" width="{bw:.2f}" height="{bar_h:.2f}" '
            f'rx="3" fill="{_svg_escape(color)}"/>'
        )
        if annot:
            body.append(
                f'  <text x="{plot_x + plot_w + 8:.1f}" y="{cy + 3.5:.1f}" '
                f'font-size="9.5" fill="#334155">{_svg_escape(_trunc(annot, 20))}</text>'
            )
    return _svg_canvas(title, subtitle, body)


def _svg_vertical_bars(
    title: str,
    subtitle: str,
    bars: list[tuple[str, float, str]],
    ylabel: str,
    *,
    ymax: Optional[float] = None,
    legend: list[tuple[str, str]] | None = None,
) -> str:
    shown = bars[:16]
    plot_x = 64.0
    plot_y = 74.0 if legend else 66.0
    plot_w = 548.0
    plot_h = 222.0 if legend else 230.0
    hi = ymax if (ymax is not None and ymax > 0) else max([b[1] for b in shown] + [1.0]) * 1.15

    body: list[str] = [
        f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
    ]
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        yv = hi * frac
        py = plot_y + plot_h - frac * plot_h
        body.append(
            f'  <line x1="{plot_x:.1f}" y1="{py:.1f}" x2="{plot_x + plot_w:.1f}" y2="{py:.1f}" '
            'stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        body.append(
            f'  <text x="{plot_x - 6:.1f}" y="{py + 3.5:.1f}" text-anchor="end" '
            f'font-size="9.5" fill="#64748b">{_fmt_num(yv)}</text>'
        )

    n = max(len(shown), 1)
    slot_w = plot_w / n
    bw = max(6.0, min(48.0, slot_w * 0.65))
    for i, (lbl, val, color) in enumerate(shown):
        cx = plot_x + i * slot_w + slot_w / 2.0
        bx = cx - bw / 2.0
        bh = max(0.0, min(plot_h, (max(0.0, val) / max(hi, 1e-9)) * plot_h))
        by = plot_y + plot_h - bh
        body.append(
            f'  <rect x="{bx:.2f}" y="{by:.2f}" width="{bw:.2f}" height="{bh:.2f}" '
            f'rx="2.5" fill="{_svg_escape(color)}"/>'
        )
        if val > 0:
            body.append(
                f'  <text x="{cx:.1f}" y="{max(plot_y + 11, by - 4):.1f}" text-anchor="middle" '
                f'font-size="9" font-weight="600" fill="#1e293b">{_fmt_num(val)}</text>'
            )
        body.append(
            f'  <text x="{cx:.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
            f'font-size="9.5" fill="#334155">{_svg_escape(_trunc(lbl, 11))}</text>'
        )

    body.append(
        f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" '
        f'font-weight="600" fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">'
        f"{_svg_escape(ylabel)}</text>"
    )
    return _svg_canvas(title, subtitle, body, legend=legend)


def _draw_mini_bars(
    body: list[str],
    px: float,
    py: float,
    pw: float,
    ph: float,
    panel_title: str,
    bars: list[tuple[str, float, str]],
) -> None:
    body.append(
        f'  <text x="{px:.1f}" y="{py - 6:.1f}" font-size="10.5" font-weight="700" fill="#1e293b">'
        f"{_svg_escape(panel_title)}</text>"
    )
    body.append(
        f'  <rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" '
        'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
    )
    if not bars:
        return
    hi = max([b[1] for b in bars] + [1.0]) * 1.15
    n = max(len(bars), 1)
    slot_w = pw / n
    bw = max(8.0, min(32.0, slot_w * 0.62))
    for i, (lbl, val, col) in enumerate(bars):
        cx = px + i * slot_w + slot_w / 2.0
        bh = max(0.0, min(ph - 18.0, (max(0.0, val) / max(hi, 1e-9)) * (ph - 22.0)))
        by = py + ph - bh
        body.append(
            f'  <rect x="{cx - bw / 2:.2f}" y="{by:.2f}" width="{bw:.2f}" height="{bh:.2f}" '
            f'rx="2" fill="{_svg_escape(col)}"/>'
        )
        body.append(
            f'  <text x="{cx:.1f}" y="{max(py + 12, by - 4):.1f}" text-anchor="middle" '
            f'font-size="8.5" font-weight="600" fill="#334155">{_fmt_num(val)}</text>'
        )
        body.append(
            f'  <text x="{cx:.1f}" y="{py + ph + 13:.1f}" text-anchor="middle" '
            f'font-size="8.5" fill="#475569">{_svg_escape(_trunc(lbl, 9))}</text>'
        )


def _blue_heat(val: float, max_v: float) -> str:
    if max_v <= 0:
        return "#eff6ff"
    u = max(0.0, min(1.0, val / max_v))
    c0, c1 = (239, 246, 255), (30, 58, 138)
    r = int(round(c0[0] + (c1[0] - c0[0]) * u))
    g = int(round(c0[1] + (c1[1] - c0[1]) * u))
    b = int(round(c0[2] + (c1[2] - c0[2]) * u))
    return f"#{r:02x}{g:02x}{b:02x}"


# ---------------------------------------------------------------------------
# 1. Transcriptomics & Visualization: Sample Distance Matrix, GSEA, SUPPA2, RiboTISH, Arriba
# ---------------------------------------------------------------------------

def _generate_sample_distance_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    dist_files = [x for x in all_files if x.name.lower() == "sample_distance.tsv" and _is_readable(x)][:1]
    for p in dist_files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                rows_raw = list(csv.reader(fh, delimiter="\t"))
            if len(rows_raw) < 3:
                continue
            col_names = [c.strip() for c in rows_raw[0][1:]]
            n = min(len(col_names), len(rows_raw) - 1, 14)
            if n < 2:
                continue
            labels = [r[0].strip() for r in rows_raw[1 : n + 1]]
            mat: list[list[float]] = []
            max_d = 0.0
            for r in rows_raw[1 : n + 1]:
                vals = [float(v) for v in r[1 : n + 1]]
                mat.append(vals)
                max_d = max(max_d, max(vals))

            hm_x, hm_y, hm_w, hm_h = 128.0, 62.0, 380.0, 214.0
            cell_w, cell_h = hm_w / n, hm_h / n
            body: list[str] = [
                f'  <rect x="{hm_x - 1:.1f}" y="{hm_y - 1:.1f}" width="{hm_w + 2:.1f}" height="{hm_h + 2:.1f}" '
                'fill="none" stroke="#cbd5e1" stroke-width="1"/>'
            ]
            for ri in range(n):
                for ci in range(n):
                    v = mat[ri][ci]
                    fill = _blue_heat(v, max_d)
                    cx = hm_x + ci * cell_w
                    cy = hm_y + ri * cell_h
                    body.append(
                        f'  <rect x="{cx:.2f}" y="{cy:.2f}" width="{cell_w + 0.4:.2f}" height="{cell_h + 0.4:.2f}" '
                        f'fill="{fill}" stroke="#e2e8f0" stroke-width="0.5"/>'
                    )
                    if n <= 8:
                        tcol = "#ffffff" if max_d > 0 and v > 0.58 * max_d else "#0f172a"
                        body.append(
                            f'  <text x="{cx + cell_w / 2:.1f}" y="{cy + cell_h / 2 + 3.5:.1f}" text-anchor="middle" '
                            f'font-size="9" font-weight="600" fill="{tcol}">{v:.1f}</text>'
                        )
                body.append(
                    f'  <text x="{hm_x - 6:.1f}" y="{hm_y + ri * cell_h + cell_h / 2 + 3.5:.1f}" text-anchor="end" '
                    f'font-size="9.5" font-weight="600" fill="#1e293b">{_svg_escape(_trunc(labels[ri], 15))}</text>'
                )
            for ci in range(n):
                tx = hm_x + ci * cell_w + cell_w / 2.0
                body.append(
                    f'  <text x="{tx:.1f}" y="{hm_y + hm_h + 14:.1f}" text-anchor="middle" '
                    f'font-size="9.5" fill="#334155">{_svg_escape(_trunc(labels[ci], 12))}</text>'
                )
            cb_x = hm_x + hm_w + 24.0
            for step in range(20):
                frac = 1.0 - step / 19.0
                body.append(
                    f'  <rect x="{cb_x:.1f}" y="{hm_y + (step / 20.0) * hm_h:.1f}" width="14" height="{hm_h / 20.0 + 0.8:.1f}" '
                    f'fill="{_blue_heat(frac * max_d, max_d)}"/>'
                )
            body.append(f'  <text x="{cb_x + 20:.1f}" y="{hm_y + 9:.1f}" font-size="9" fill="#475569">{max_d:.1f}</text>')
            body.append(f'  <text x="{cb_x + 20:.1f}" y="{hm_y + hm_h:.1f}" font-size="9" fill="#475569">0.0</text>')
            body.append(f'  <text x="{cb_x + 7:.1f}" y="{hm_y - 6:.1f}" text-anchor="middle" font-size="9" fill="#64748b">Dist</text>')
            svg = _svg_canvas(
                "Sample-to-Sample Euclidean Distance",
                f"{n} × {n} stabilized expression distance matrix",
                body,
            )
            return _write_svg(tdir, "sample_distance_heatmap", "Sample Distance Matrix", svg)
        except Exception:
            continue
    return None


def _generate_gsea_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    cands = [
        x
        for x in all_files
        if x.suffix.lower() in (".csv", ".tsv")
        and any(k in x.name.lower() for k in ("prerank", "enrichr", "gsea"))
        and _is_readable(x)
    ][:2]
    for p in cands:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                sample = fh.readline()
                fh.seek(0)
                reader = csv.DictReader(fh, delimiter=_detect_delim(p, sample))
                fields = reader.fieldnames or []
                term_col = next((c for c in ("Term", "term", "Pathway", "pathway") if c in fields), None)
                nes_col = next((c for c in ("NES", "nes", "Odds Ratio", "Combined Score") if c in fields), None)
                fdr_col = next((c for c in ("FDR q-val", "fdr", "Adjusted P-value", "NOM p-val", "P-value") if c in fields), None)
                if not (term_col and nes_col):
                    continue
                items: list[tuple[str, float, float]] = []
                for row in reader:
                    try:
                        nes = float(row[nes_col])
                    except (TypeError, ValueError, KeyError):
                        continue
                    if not math.isfinite(nes):
                        continue
                    fdr = 1.0
                    if fdr_col and row.get(fdr_col) not in (None, ""):
                        try:
                            fdr = max(0.0, float(row[fdr_col]))
                        except ValueError:
                            fdr = 1.0
                    items.append((str(row[term_col]).strip(), nes, fdr))
            if not items:
                continue
            items.sort(key=lambda t: abs(t[1]), reverse=True)
            shown = items[:12]
            plot_x, plot_y, plot_w, plot_h = 196.0, 68.0, 326.0, 232.0
            max_abs = max([abs(t[1]) for t in shown] + [1.0]) * 1.2
            zero_x = plot_x + plot_w / 2.0

            def sx(v: float) -> float:
                return zero_x + (v / max_abs) * (plot_w / 2.0)

            body: list[str] = [
                f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
                'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>',
                f'  <line x1="{zero_x:.1f}" y1="{plot_y:.1f}" x2="{zero_x:.1f}" y2="{plot_y + plot_h:.1f}" '
                'stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="4,3"/>',
            ]
            slot_h = plot_h / max(len(shown), 1)
            for idx, (term, nes, fdr) in enumerate(shown):
                cy = plot_y + idx * slot_h + slot_h / 2.0
                px = sx(nes)
                col = "#dc2626" if nes >= 0 else "#2563eb"
                rad = min(9.0, max(4.0, 4.0 + min(3.0, -math.log10(max(fdr, 1e-4))) * 1.5))
                body.append(
                    f'  <text x="{plot_x - 8:.1f}" y="{cy + 3.5:.1f}" text-anchor="end" '
                    f'font-size="9.5" font-weight="600" fill="#1e293b">{_svg_escape(_trunc(term, 28))}</text>'
                )
                body.append(
                    f'  <line x1="{zero_x:.1f}" y1="{cy:.1f}" x2="{px:.1f}" y2="{cy:.1f}" '
                    f'stroke="{col}" stroke-width="2.2" stroke-opacity="0.7"/>'
                )
                body.append(
                    f'  <circle cx="{px:.1f}" cy="{cy:.1f}" r="{rad:.1f}" fill="{col}" stroke="#ffffff" stroke-width="1.2"/>'
                )
                body.append(
                    f'  <text x="{plot_x + plot_w + 8:.1f}" y="{cy + 3.5:.1f}" font-size="9" fill="#334155">'
                    f"NES={nes:+.2f}, FDR={fdr:.2g}</text>"
                )
            for tick in (-max_abs, 0.0, max_abs):
                tx = sx(tick)
                body.append(
                    f'  <text x="{tx:.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
                    f'font-size="9.5" fill="#64748b">{tick:+.1f}</text>'
                )
            body.append(
                f'  <text x="{zero_x:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
                'font-size="10.5" font-weight="600" fill="#334155">Normalized Enrichment Score (NES)</text>'
            )
            svg = _svg_canvas(
                "GSEA Pathway Enrichment",
                f"Top {len(shown)} pathways | Red: Positive NES, Blue: Negative NES, Size: -log10(FDR)",
                body,
                legend=[("Enriched (NES > 0)", "#dc2626"), ("Depleted (NES < 0)", "#2563eb")],
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_gsea", "GSEA Enrichment", svg)
        except Exception:
            continue
    return None


def _generate_suppa2_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    psi_files = [x for x in all_files if x.suffix.lower() == ".psi" and _is_readable(x)][:1]
    ioe_files = [x for x in all_files if x.name.lower() == "all_events.ioe" and _is_readable(x)][:1]
    target = psi_files[0] if psi_files else (ioe_files[0] if ioe_files else None)
    if target is None:
        return None
    tdir = _target_dir(target, out_dir)
    if tdir is None:
        return None
    try:
        ev_counts: dict[str, int] = {}
        psis: list[float] = []
        if psi_files:
            with psi_files[0].open("r", encoding="utf-8", errors="replace") as fh:
                _ = fh.readline()
                for i, line in enumerate(fh):
                    if i >= 20000:
                        break
                    cols = line.rstrip("\r\n").split("\t")
                    if not cols:
                        continue
                    m = re.search(r";([A-Z0-9]{2}):", cols[0])
                    if m:
                        et = m.group(1)
                        ev_counts[et] = ev_counts.get(et, 0) + 1
                    for tok in cols[1:]:
                        try:
                            v = float(tok)
                            if math.isfinite(v) and 0.0 <= v <= 1.0:
                                psis.append(v)
                        except ValueError:
                            pass
        if not ev_counts and ioe_files:
            with ioe_files[0].open("r", encoding="utf-8", errors="replace") as fh:
                _ = fh.readline()
                for i, line in enumerate(fh):
                    if i >= 20000:
                        break
                    cols = line.split("\t")
                    if len(cols) >= 3:
                        m = re.search(r";([A-Z0-9]{2}):", cols[2])
                        if m:
                            ev_counts[m.group(1)] = ev_counts.get(m.group(1), 0) + 1
        if not ev_counts and not psis:
            return None
        ev_order = sorted(ev_counts.items(), key=lambda kv: kv[1], reverse=True)
        ev_bars = [(k, float(v), _PALETTE[i % len(_PALETTE)]) for i, (k, v) in enumerate(ev_order[:7])]
        bins = [0] * 10
        for v in psis:
            bins[min(9, max(0, int(v * 10)))] += 1
        psi_bars = [(f".{i}", float(bins[i]), "#10b981") for i in range(10)]
        body: list[str] = []
        _draw_mini_bars(body, 42.0, 82.0, 260.0, 210.0, "Event Classes", ev_bars)
        _draw_mini_bars(body, 344.0, 82.0, 272.0, 210.0, "PSI Distribution (0.0-1.0)", psi_bars)
        svg = _svg_canvas(
            "SUPPA2 Alternative Splicing Profile",
            f"{sum(ev_counts.values()):,} events ({len(ev_counts)} types) | {len(psis):,} quantified PSI values",
            body,
        )
        return _write_svg(tdir, "suppa2_splicing", "SUPPA2 Splicing Events", svg)
    except Exception:
        return None


def _generate_ribotish_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x for x in all_files if "ribotish" in x.name.lower() and x.suffix.lower() in (".tsv", ".txt") and _is_readable(x)
    ]
    files.sort(key=lambda p: (0 if p.name.lower().endswith("_all.txt") else 1, p.name))
    for p in files[:1]:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            tis_counts: dict[str, int] = {}
            codons: dict[str, int] = {}
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                if not reader.fieldnames or "TisType" not in reader.fieldnames:
                    continue
                for i, row in enumerate(reader):
                    if i >= 50000:
                        break
                    tt = (row.get("TisType") or "Other").strip() or "Other"
                    sc = (row.get("StartCodon") or "").strip()
                    tis_counts[tt] = tis_counts.get(tt, 0) + 1
                    if sc:
                        codons[sc] = codons.get(sc, 0) + 1
            if not tis_counts:
                continue
            tot = sum(tis_counts.values())
            rows = [
                (k, float(v), _PALETTE[i % len(_PALETTE)], f"{v:,} ({100.0 * v / tot:.1f}%)")
                for i, (k, v) in enumerate(sorted(tis_counts.items(), key=lambda kv: kv[1], reverse=True))
            ]
            top_codons = ", ".join(f"{k}:{v:,}" for k, v in sorted(codons.items(), key=lambda kv: kv[1], reverse=True)[:4])
            svg = _svg_horizontal_value_bars(
                "Ribo-TISH Predicted Open Reading Frames",
                f"{tot:,} ORFs | Start codons: {top_codons}" if top_codons else f"{tot:,} ORFs",
                rows,
            )
            return _write_svg(tdir, "ribotish_orfs", "Ribo-TISH ORF Classes", svg)
        except Exception:
            continue
    return None


def _generate_arriba_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x
        for x in all_files
        if "arriba" in x.name.lower() and "discarded" not in x.name.lower() and x.suffix.lower() == ".tsv" and _is_readable(x)
    ][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            fusions: list[tuple[str, float, str, str]] = []
            conf_colors = {"high": "#dc2626", "medium": "#f59e0b", "low": "#64748b"}
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                first = fh.readline().lstrip("#")
                rest = fh.readlines()[:2000]
            reader = csv.DictReader([first] + rest, delimiter="\t")
            fields = reader.fieldnames or []
            if "gene1" not in fields or "gene2" not in fields:
                continue
            for row in reader:
                g1 = (row.get("gene1") or "").split(",")[0].strip()
                g2 = (row.get("gene2") or "").split(",")[0].strip()
                conf = (row.get("confidence") or "low").strip().lower()
                s1 = float(row.get("split_reads1") or 0)
                s2 = float(row.get("split_reads2") or 0)
                dm = float(row.get("discordant_mates") or 0)
                sup = s1 + s2 + dm
                if g1 and g2:
                    fusions.append((f"{g1}::{g2}", sup, conf_colors.get(conf, "#64748b"), f"{conf} ({int(sup)} reads)"))
            if not fusions:
                continue
            fusions.sort(key=lambda t: t[1], reverse=True)
            svg = _svg_horizontal_value_bars(
                "Arriba Candidate Gene Fusions",
                f"{len(fusions)} candidate fusion(s) | Split + discordant read support",
                fusions[:10],
            )
            return _write_svg(tdir, "arriba_fusions", "Arriba Gene Fusions", svg)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# 2. Variant Calling & Ancient DNA: BCFtools Stats, iVar, Sniffles SV, mapDamage2
# ---------------------------------------------------------------------------

def _generate_bcftools_stats_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x
        for x in all_files
        if ("bcftools" in x.name.lower() or x.name.lower().endswith(".stats.txt"))
        and x.suffix.lower() in (".txt", ".stats")
        and _is_readable(x)
    ][:2]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            sn_vals: dict[str, float] = {}
            st_raw: dict[str, float] = {}
            tstv = None
            has_bcftools = False
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if "bcftools stats" in line:
                    has_bcftools = True
                cols = line.split("\t")
                if len(cols) >= 4 and cols[0] == "SN":
                    key = cols[2].rstrip(":").strip().lower()
                    if any(k in key for k in ("snps", "indels", "mnps", "multiallelic sites")):
                        has_bcftools = True
                    try:
                        sn_vals[key] = float(cols[3])
                    except ValueError:
                        pass
                elif len(cols) >= 5 and cols[0] == "TSTV":
                    try:
                        tstv = float(cols[4])
                    except ValueError:
                        pass
                elif len(cols) >= 4 and cols[0] == "ST":
                    try:
                        st_raw[cols[2].strip()] = float(cols[3])
                    except ValueError:
                        pass
            if not has_bcftools or not (sn_vals or st_raw):
                continue

            var_bars = [
                ("SNPs", sn_vals.get("number of snps", 0.0), "#2563eb"),
                ("Indels", sn_vals.get("number of indels", 0.0), "#10b981"),
                ("MNPs", sn_vals.get("number of mnps", 0.0), "#f59e0b"),
                ("Multi", sn_vals.get("number of multiallelic sites", 0.0), "#8b5cf6"),
            ]
            sub_specs = [
                ("C>A", ("C>A", "G>T"), "#0284c7"),
                ("C>G", ("C>G", "G>C"), "#1e293b"),
                ("C>T", ("C>T", "G>A"), "#e11d48"),
                ("T>A", ("T>A", "A>T"), "#64748b"),
                ("T>C", ("T>C", "A>G"), "#16a34a"),
                ("T>G", ("T>G", "A>C"), "#ec4899"),
            ]
            sub_bars = [(lbl, sum(st_raw.get(k, 0.0) for k in keys), col) for lbl, keys, col in sub_specs]
            body: list[str] = []
            _draw_mini_bars(body, 42.0, 82.0, 224.0, 210.0, "Variant Classes", var_bars)
            _draw_mini_bars(body, 304.0, 82.0, 312.0, 210.0, "SNV Substitution Spectrum (6-Class)", sub_bars)
            n_rec = int(sn_vals.get("number of records", 0))
            tstv_s = f" | Ti/Tv = {tstv:.2f}" if tstv is not None else ""
            svg = _svg_canvas(
                "BCFtools Variant & Substitution Spectrum",
                f"{n_rec:,} total VCF records{tstv_s}",
                body,
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_vcf_stats", "Variant Spectrum", svg)
        except Exception:
            continue
    return None


def _generate_ivar_variants_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().endswith(".ivar.tsv") and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            pts: list[tuple[float, float, bool]] = []
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                fields = reader.fieldnames or []
                if not ("POS" in fields and "ALT_FREQ" in fields):
                    continue
                for i, row in enumerate(reader):
                    if i >= 4000:
                        break
                    try:
                        pos = float(row["POS"])
                        af = float(row["ALT_FREQ"]) * 100.0
                    except (TypeError, ValueError):
                        continue
                    passed = str(row.get("PASS", "")).strip().upper() == "TRUE"
                    pts.append((pos, max(0.0, min(100.0, af)), passed))
            if not pts:
                continue
            plot_x, plot_y, plot_w, plot_h = 64.0, 74.0, 548.0, 222.0
            max_pos = max([pt[0] for pt in pts] + [1.0]) * 1.03

            def sx(v: float) -> float:
                return plot_x + (v / max_pos) * plot_w

            def sy(v: float) -> float:
                return plot_y + plot_h - (v / 100.0) * plot_h

            body: list[str] = [
                f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
                'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
            ]
            for pct in (0, 25, 50, 75, 100):
                py = sy(pct)
                body.append(
                    f'  <line x1="{plot_x:.1f}" y1="{py:.1f}" x2="{plot_x + plot_w:.1f}" y2="{py:.1f}" '
                    'stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3,3"/>'
                )
                body.append(
                    f'  <text x="{plot_x - 6:.1f}" y="{py + 3.5:.1f}" text-anchor="end" '
                    f'font-size="9.5" fill="#64748b">{pct}%</text>'
                )
            n_pass = sum(1 for _, _, ok in pts if ok)
            for pos, af, ok in pts[:1200]:
                px, py = sx(pos), sy(af)
                col = "#10b981" if ok else "#94a3b8"
                op = "0.85" if ok else "0.45"
                if ok:
                    body.append(
                        f'  <line x1="{px:.1f}" y1="{plot_y + plot_h:.1f}" x2="{px:.1f}" y2="{py:.1f}" '
                        'stroke="#10b981" stroke-width="1" stroke-opacity="0.35"/>'
                    )
                body.append(f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="3.2" fill="{col}" fill-opacity="{op}"/>')
            for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
                xv = max_pos * frac
                body.append(
                    f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
                    f'font-size="9.5" fill="#64748b">{_fmt_num(xv)} bp</text>'
                )
            body.append(
                f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
                'font-size="11" font-weight="600" fill="#334155">Genome Position (bp)</text>'
            )
            body.append(
                f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
                f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">Alt Allele Frequency (%)</text>'
            )
            svg = _svg_canvas(
                "iVar Viral Variant Allele Frequencies",
                f"{len(pts)} called sites | PASS={n_pass}, Filtered={len(pts) - n_pass}",
                body,
                legend=[("PASS", "#10b981"), ("Filtered", "#94a3b8")],
            )
            return _write_svg(tdir, "ivar_allele_freq", "iVar Allele Frequency", svg)
        except Exception:
            continue
    return None


def _generate_mapdamage_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    f5 = [x for x in all_files if x.name == "5pCtoT_freq.txt" and _is_readable(x)][:1]
    f3 = [x for x in all_files if x.name == "3pGtoA_freq.txt" and _is_readable(x)][:1]
    if not (f5 or f3):
        return None
    target = f5[0] if f5 else f3[0]
    tdir = _target_dir(target, out_dir)
    if tdir is None:
        return None
    try:
        def _read_freq(path: Path) -> list[tuple[float, float]]:
            pts: list[tuple[float, float]] = []
            with path.open("r", encoding="utf-8", errors="replace") as fh:
                _ = fh.readline()
                for line in fh:
                    cols = line.strip().split("\t")
                    if len(cols) >= 2:
                        try:
                            pts.append((float(cols[0]), float(cols[1]) * 100.0))
                        except ValueError:
                            pass
            return sorted(pts, key=lambda t: t[0])[:25]

        curves: list[tuple[str, list[tuple[float, float]], str]] = []
        if f5:
            pts5 = _read_freq(f5[0])
            if len(pts5) >= 2:
                curves.append(("5' C -> T (%)", pts5, "#dc2626"))
        if f3:
            pts3 = _read_freq(f3[0])
            if len(pts3) >= 2:
                curves.append(("3' G -> A (%)", pts3, "#2563eb"))
        if not curves:
            return None
        p5 = curves[0][1][0][1]
        svg = _svg_line_curves(
            "mapDamage Ancient DNA Deamination",
            f"Terminal nucleotide misincorporation across read ends (pos 1 C->T = {p5:.1f}%)",
            curves,
            "Distance from Fragment End (bp)",
            "Misincorporation Frequency (%)",
        )
        return _write_svg(tdir, "mapdamage_deamination", "mapDamage Deamination", svg)
    except Exception:
        return None


def _generate_sv_vcf_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x
        for x in all_files
        if ("sniffles" in x.name.lower() or "cutesv" in x.name.lower() or x.name.lower().endswith(".sv.vcf"))
        and (x.suffix.lower() == ".vcf" or x.name.lower().endswith(".vcf.gz"))
        and _is_readable(x)
    ][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            sv_counts: dict[str, int] = {}
            sv_lens: list[int] = []
            opener = gzip.open if p.suffix.lower() == ".gz" else open
            with opener(p, "rt", encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh):
                    if line.startswith("#"):
                        continue
                    if i >= 20000:
                        break
                    cols = line.split("\t")
                    if len(cols) < 8:
                        continue
                    info = cols[7]
                    m_type = re.search(r"SVTYPE=([^;\s]+)", info)
                    svt = m_type.group(1) if m_type else "OTHER"
                    sv_counts[svt] = sv_counts.get(svt, 0) + 1
                    m_len = re.search(r"SVLEN=(-?\d+)", info)
                    if m_len:
                        sv_lens.append(abs(int(m_len.group(1))))
            if not sv_counts:
                continue
            tot = sum(sv_counts.values())
            med_len = sorted(sv_lens)[len(sv_lens) // 2] if sv_lens else 0
            rows = [
                (k, float(v), _PALETTE[i % len(_PALETTE)], f"{v:,} ({100.0 * v / tot:.1f}%)")
                for i, (k, v) in enumerate(sorted(sv_counts.items(), key=lambda kv: kv[1], reverse=True))
            ]
            sub = f"{tot:,} structural variants" + (f" | Median |SVLEN| = {med_len:,} bp" if med_len else "")
            svg = _svg_horizontal_value_bars("Structural Variant Composition", sub, rows)
            return _write_svg(tdir, f"{_safe_sample_id(p)}_sv_types", "Structural Variant Types", svg)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# 3. Epigenomics & 3D Genome: Peaks, HOMER Annotation, Bismark Methylation, Hi-C, MAGeCK
# ---------------------------------------------------------------------------

def _generate_peaks_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x
        for x in all_files
        if (
            x.name.lower().endswith((".narrowpeak", ".broadpeak"))
            or (".seacr." in x.name.lower() and x.suffix.lower() == ".bed")
            or ("_peaks" in x.name.lower() and x.suffix.lower() == ".bed")
        )
        and _is_readable(x)
    ][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            widths: list[int] = []
            with p.open("r", encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh):
                    if line.startswith("#") or not line.strip():
                        continue
                    if i >= 50000:
                        break
                    cols = line.split("\t")
                    if len(cols) >= 3:
                        try:
                            w = int(cols[2]) - int(cols[1])
                            if w > 0:
                                widths.append(w)
                        except ValueError:
                            pass
            if not widths:
                continue
            widths.sort()
            med = widths[len(widths) // 2]
            edges = (0, 200, 400, 600, 1000, 2000, 5000, 10**9)
            labels = ("<200", "200-400", "400-600", "0.6-1k", "1k-2k", "2k-5k", ">5kb")
            counts = [0] * len(labels)
            for w in widths:
                for idx, (lo, hi) in enumerate(zip(edges[:-1], edges[1:])):
                    if lo <= w < hi:
                        counts[idx] += 1
                        break
            bars = [(lbl, float(cnt), "#2563eb") for lbl, cnt in zip(labels, counts)]
            svg = _svg_vertical_bars(
                "Called Peak Width Distribution",
                f"{len(widths):,} peaks | Median = {med:,} bp | Range = {widths[0]:,}–{widths[-1]:,} bp",
                bars,
                "Peak Count",
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_peaks", "Peak Width Distribution", svg)
        except Exception:
            continue
    return None


def _generate_homer_annotation_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().endswith(".annotated.tsv") and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            ann_counts: dict[str, int] = {}
            chr_counts: dict[str, int] = {}
            with p.open("r", encoding="utf-8", errors="replace") as fh:
                header = fh.readline().split("\t")
                if not header or not header[0].lower().startswith("peakid"):
                    continue
                for i, line in enumerate(fh):
                    if i >= 50000:
                        break
                    cols = line.rstrip("\r\n").split("\t")
                    if len(cols) >= 2:
                        chrom = cols[1].strip() or "unknown"
                        chr_counts[chrom] = chr_counts.get(chrom, 0) + 1
                    if len(cols) >= 8:
                        raw_ann = cols[7].strip()
                        if raw_ann and raw_ann.upper() != "NA":
                            cat = raw_ann.split("(", 1)[0].strip() or "Other"
                            ann_counts[cat] = ann_counts.get(cat, 0) + 1
            if ann_counts:
                tot = sum(ann_counts.values())
                rows = [
                    (k, float(v), _PALETTE[i % len(_PALETTE)], f"{v:,} ({100.0 * v / tot:.1f}%)")
                    for i, (k, v) in enumerate(sorted(ann_counts.items(), key=lambda kv: kv[1], reverse=True)[:10])
                ]
                svg = _svg_horizontal_value_bars("HOMER Peak Genomic Annotation", f"{tot:,} annotated peaks", rows)
                return _write_svg(tdir, f"{_safe_sample_id(p)}_homer_ann", "HOMER Peak Annotation", svg)
            if chr_counts:
                tot = sum(chr_counts.values())
                rows = [
                    (k, float(v), _PALETTE[i % len(_PALETTE)], f"{v:,} ({100.0 * v / tot:.1f}%)")
                    for i, (k, v) in enumerate(sorted(chr_counts.items(), key=lambda kv: kv[1], reverse=True)[:10])
                ]
                svg = _svg_horizontal_value_bars(
                    "HOMER Peak Chromosome Distribution",
                    f"{tot:,} peaks across {len(chr_counts)} chromosome(s)",
                    rows,
                )
                return _write_svg(tdir, f"{_safe_sample_id(p)}_homer_chr", "HOMER Peak Annotation", svg)
        except Exception:
            continue
    return None


def _generate_bismark_methylation_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().endswith("_splitting_report.txt") and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
            cpg = chg = chh = None
            total_c = None
            for line in txt.splitlines():
                m_tot = re.search(r"Total number of C's analysed:\s*(\d+)", line)
                if m_tot:
                    total_c = int(m_tot.group(1))
                m_cpg = re.search(r"C methylated in CpG context:\s*([0-9.]+)%", line)
                if m_cpg:
                    cpg = float(m_cpg.group(1))
                m_chg = re.search(r"C methylated in CHG context:\s*([0-9.]+)%", line)
                if m_chg:
                    chg = float(m_chg.group(1))
                m_chh = re.search(r"C methylated in CHH context:\s*([0-9.]+)%", line)
                if m_chh:
                    chh = float(m_chh.group(1))
            if cpg is None and chg is None and chh is None:
                continue
            bars = [
                ("CpG", cpg or 0.0, "#2563eb"),
                ("CHG", chg or 0.0, "#10b981"),
                ("CHH", chh or 0.0, "#f59e0b"),
            ]
            sub = f"Total cytosines analyzed: {total_c:,}" if total_c is not None else "Bismark context methylation %"
            svg = _svg_vertical_bars(
                "Bismark Cytosine Methylation by Context",
                sub,
                bars,
                "Methylation (%)",
                ymax=100.0,
            )
            return _write_svg(tdir, "bismark_methylation", "Bismark Methylation", svg)
        except Exception:
            continue
    return None


def _generate_hic_insulation_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().endswith(".insulation.tsv") and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            by_chrom: dict[str, list[tuple[float, float, bool]]] = {}
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                fields = reader.fieldnames or []
                score_col = next((c for c in fields if c.startswith("log2_insulation_score")), None)
                bnd_col = next((c for c in fields if c.startswith("is_boundary")), None)
                if not score_col or "chrom" not in fields or "start" not in fields:
                    continue
                for i, row in enumerate(reader):
                    if i >= 20000:
                        break
                    try:
                        mid = (float(row["start"]) + float(row.get("end") or row["start"])) / 2.0
                        sc = float(row[score_col])
                    except (TypeError, ValueError):
                        continue
                    if not math.isfinite(sc):
                        continue
                    is_b = bool(bnd_col and str(row.get(bnd_col, "")).strip().lower() == "true")
                    by_chrom.setdefault(row["chrom"], []).append((mid, sc, is_b))
            if not by_chrom:
                continue
            chrom, pts = max(by_chrom.items(), key=lambda kv: len(kv[1]))
            step = max(1, len(pts) // 250)
            sampled = pts[::step][:250]
            plot_x, plot_y, plot_w, plot_h = 64.0, 68.0, 548.0, 228.0
            xs = [pt[0] for pt in sampled]
            ys = [pt[1] for pt in sampled]
            min_x, max_x = min(xs), max(xs)
            max_abs_y = max([abs(y) for y in ys] + [0.5]) * 1.15

            def sx(v: float) -> float:
                return plot_x + ((v - min_x) / max(max_x - min_x, 1.0)) * plot_w

            def sy(v: float) -> float:
                return plot_y + plot_h / 2.0 - (v / max_abs_y) * (plot_h / 2.0)

            body: list[str] = [
                f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
                'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>',
                f'  <line x1="{plot_x:.1f}" y1="{sy(0.0):.1f}" x2="{plot_x + plot_w:.1f}" y2="{sy(0.0):.1f}" '
                'stroke="#94a3b8" stroke-width="1" stroke-dasharray="4,3"/>',
            ]
            n_bnds = 0
            for mid, _, is_b in pts:
                if is_b:
                    n_bnds += 1
                    bx = sx(mid)
                    body.append(
                        f'  <line x1="{bx:.1f}" y1="{plot_y:.1f}" x2="{bx:.1f}" y2="{plot_y + plot_h:.1f}" '
                        'stroke="#ef4444" stroke-width="1" stroke-opacity="0.45"/>'
                    )
            if len(sampled) >= 2:
                pts_attr = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y, _ in sampled)
                body.append(
                    f'  <polyline fill="none" stroke="#2563eb" stroke-width="2" points="{pts_attr}"/>'
                )
            for yv in (-max_abs_y * 0.8, 0.0, max_abs_y * 0.8):
                body.append(
                    f'  <text x="{plot_x - 6:.1f}" y="{sy(yv) + 3.5:.1f}" text-anchor="end" '
                    f'font-size="9.5" fill="#64748b">{yv:.2f}</text>'
                )
            for frac in (0.0, 0.5, 1.0):
                xv = min_x + (max_x - min_x) * frac
                body.append(
                    f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
                    f'font-size="9.5" fill="#64748b">{_fmt_num(xv)} bp</text>'
                )
            body.append(
                f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
                f'font-size="10.5" font-weight="600" fill="#334155">{_svg_escape(_trunc(chrom, 28))} Coordinate (bp)</text>'
            )
            body.append(
                f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="10.5" font-weight="600" '
                f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">log2(Insulation)</text>'
            )
            svg = _svg_canvas(
                "Hi-C TAD Insulation Score Track",
                f"{_trunc(chrom, 24)} | {len(pts)} bins, {n_bnds} TAD boundaries (red)",
                body,
            )
            return _write_svg(tdir, "hic_insulation", "Hi-C TAD Insulation", svg)
        except Exception:
            continue
    return None


def _generate_mageck_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().endswith(".gene_summary.txt") and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            pts: list[tuple[str, float, float, str]] = []
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                fields = reader.fieldnames or []
                if not ("id" in fields and "neg|fdr" in fields and "neg|lfc" in fields):
                    continue
                for i, row in enumerate(reader):
                    if i >= 30000:
                        break
                    try:
                        nfdr = float(row["neg|fdr"])
                        pfdr = float(row.get("pos|fdr") or 1.0)
                        lfc = float(row.get("pos|lfc") if pfdr < nfdr and row.get("pos|lfc") else row["neg|lfc"])
                        fdr = min(nfdr, pfdr)
                    except (TypeError, ValueError):
                        continue
                    if not (math.isfinite(lfc) and math.isfinite(fdr)):
                        continue
                    y = min(10.0, -math.log10(max(fdr, 1e-10)))
                    cat = "neg" if (fdr <= 0.1 and lfc < 0) else ("pos" if (fdr <= 0.1 and lfc > 0) else "ns")
                    pts.append((row["id"].strip(), lfc, y, cat))
            if not pts:
                continue
            plot_x, plot_y, plot_w, plot_h = 64.0, 74.0, 548.0, 222.0
            max_abs_x = max([abs(pt[1]) for pt in pts] + [1.0]) * 1.15
            max_y = max([pt[2] for pt in pts] + [2.0]) * 1.1

            def sx(v: float) -> float:
                return plot_x + ((v + max_abs_x) / (2.0 * max_abs_x)) * plot_w

            def sy(v: float) -> float:
                return plot_y + plot_h - (v / max_y) * plot_h

            fdr_y = sy(-math.log10(0.1))
            body: list[str] = [
                f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
                'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>',
                f'  <line x1="{plot_x:.1f}" y1="{fdr_y:.1f}" x2="{plot_x + plot_w:.1f}" y2="{fdr_y:.1f}" '
                'stroke="#94a3b8" stroke-width="1" stroke-dasharray="4,3"/>',
                f'  <line x1="{sx(0.0):.1f}" y1="{plot_y:.1f}" x2="{sx(0.0):.1f}" y2="{plot_y + plot_h:.1f}" '
                'stroke="#cbd5e1" stroke-width="1" stroke-dasharray="4,3"/>',
            ]
            cmap = {"neg": "#2563eb", "pos": "#dc2626", "ns": "#94a3b8"}
            ns_pts = [pt for pt in pts if pt[3] == "ns"][:: max(1, len(pts) // 800)][:800]
            sig_pts = [pt for pt in pts if pt[3] != "ns"][:400]
            for _, lfc, y, cat in ns_pts + sig_pts:
                r = 3.2 if cat != "ns" else 2.0
                body.append(
                    f'  <circle cx="{sx(lfc):.1f}" cy="{sy(y):.1f}" r="{r:.1f}" '
                    f'fill="{cmap[cat]}" fill-opacity="{0.88 if cat != "ns" else 0.45}"/>'
                )
            for gene, lfc, y, _ in sorted(sig_pts, key=lambda t: t[2], reverse=True)[:6]:
                px = sx(lfc)
                anchor = "end" if px > plot_x + plot_w - 60 else "start"
                dx = -5 if anchor == "end" else 5
                body.append(
                    f'  <text x="{px + dx:.1f}" y="{max(plot_y + 11, sy(y) - 3):.1f}" text-anchor="{anchor}" '
                    f'font-size="9.5" font-weight="700" fill="#0f172a">{_svg_escape(_trunc(gene, 14))}</text>'
                )
            for frac in (0.0, 0.5, 1.0):
                xv = -max_abs_x + 2.0 * max_abs_x * frac
                body.append(
                    f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
                    f'font-size="9.5" fill="#64748b">{xv:+.1f}</text>'
                )
            for yv in (0.0, max_y * 0.5, max_y):
                body.append(
                    f'  <text x="{plot_x - 6:.1f}" y="{sy(yv) + 3.5:.1f}" text-anchor="end" '
                    f'font-size="9.5" fill="#64748b">{yv:.1f}</text>'
                )
            body.append(
                f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
                'font-size="11" font-weight="600" fill="#334155">sgRNA Log2 Fold Change</text>'
            )
            body.append(
                f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
                f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">-log10(FDR)</text>'
            )
            n_neg = sum(1 for pt in pts if pt[3] == "neg")
            n_pos = sum(1 for pt in pts if pt[3] == "pos")
            svg = _svg_canvas(
                "MAGeCK CRISPR Gene Essentiality Screen",
                f"{len(pts):,} genes tested | Depleted (FDR<=0.1)={n_neg}, Enriched={n_pos}",
                body,
                legend=[("Depleted", "#2563eb"), ("Enriched", "#dc2626"), ("NS", "#94a3b8")],
            )
            return _write_svg(tdir, "mageck_screen", "MAGeCK Screen Selection", svg)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# 4. Metagenomics & Amplicon: Taxonomic Composition, DADA2 Quality/Stats, Alpha Diversity
# ---------------------------------------------------------------------------

def _generate_taxonomy_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    comm_files = [x for x in all_files if x.name.lower() == "community_summary.tsv" and _is_readable(x)]
    bracken_tsv = [x for x in all_files if ".bracken." in x.name.lower() and x.suffix.lower() == ".tsv" and _is_readable(x)]
    metaphlan = [x for x in all_files if "metaphlan" in x.name.lower() and x.suffix.lower() == ".txt" and _is_readable(x)]
    kraken_rep = [
        x
        for x in all_files
        if x.name.lower().endswith("report.txt")
        and ".bracken." not in x.name.lower()
        and _is_readable(x)
    ]
    if not bracken_tsv:
        kraken_rep.extend([x for x in all_files if ".bracken." in x.name.lower() and x.name.lower().endswith(".report.txt") and _is_readable(x)])

    # Priority order ensures 1 clean taxonomic barplot per node
    if comm_files:
        p = comm_files[0]
        tdir = _target_dir(p, out_dir)
        if tdir is not None:
            try:
                taxa: dict[str, float] = {}
                with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                    reader = csv.DictReader(fh, delimiter="\t")
                    for row in reader:
                        pct = float(row.get("Rel_Abundance_Pct") or 0.0)
                        name = (row.get("Genus") or "").strip()
                        if not name or name.lower() == "unclassified":
                            ph = (row.get("Phylum") or "Unclassified").strip()
                            name = f"{ph} (uncl.)" if ph.lower() != "unclassified" else "Unclassified"
                        taxa[name] = taxa.get(name, 0.0) + pct
                if taxa:
                    return _render_taxonomy_bars(tdir, "phyloseq_taxonomy", "Phyloseq Community Composition", taxa)
            except Exception:
                pass

    if bracken_tsv:
        p = bracken_tsv[0]
        tdir = _target_dir(p, out_dir)
        if tdir is not None:
            try:
                taxa = {}
                with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                    reader = csv.DictReader(fh, delimiter="\t")
                    for row in reader:
                        nm = (row.get("name") or "").strip()
                        frac = float(row.get("fraction_total_reads") or 0.0) * 100.0
                        if nm:
                            taxa[nm] = taxa.get(nm, 0.0) + frac
                if taxa:
                    return _render_taxonomy_bars(tdir, "bracken_taxonomy", "Bracken Taxonomic Composition", taxa)
            except Exception:
                pass

    if metaphlan:
        p = metaphlan[0]
        tdir = _target_dir(p, out_dir)
        if tdir is not None:
            try:
                species_taxa: dict[str, float] = {}
                fallback_taxa: dict[str, float] = {}
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line or line.startswith("#"):
                        continue
                    cols = line.split("\t")
                    if len(cols) < 3:
                        continue
                    try:
                        pct = float(cols[2])
                    except ValueError:
                        continue
                    clade = cols[0].strip()
                    if "UNCLASSIFIED" in clade.upper():
                        fallback_taxa["Unclassified"] = pct
                    elif "|s__" in clade and "|t__" not in clade:
                        sp = clade.split("|s__", 1)[-1].replace("_", " ")
                        species_taxa[sp] = species_taxa.get(sp, 0.0) + pct
                    elif "|" not in clade:
                        fallback_taxa[clade.split("__", 1)[-1]] = pct
                chosen = species_taxa or fallback_taxa
                if chosen:
                    return _render_taxonomy_bars(tdir, "metaphlan_taxonomy", "MetaPhlAn Taxonomic Profile", chosen)
            except Exception:
                pass

    if kraken_rep:
        p = kraken_rep[0]
        tdir = _target_dir(p, out_dir)
        if tdir is not None:
            try:
                sp_taxa: dict[str, float] = {}
                uncl = 0.0
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    cols = line.split("\t")
                    if len(cols) < 6:
                        continue
                    try:
                        pct = float(cols[0].strip())
                    except ValueError:
                        continue
                    rank = cols[3].strip()
                    name = cols[5].strip()
                    if rank == "U":
                        uncl += pct
                    elif rank in ("S", "G"):
                        sp_taxa[name] = sp_taxa.get(name, 0.0) + pct
                if not sp_taxa and uncl > 0:
                    sp_taxa["Unclassified"] = uncl
                elif uncl > 0:
                    sp_taxa["Unclassified"] = uncl
                if sp_taxa:
                    return _render_taxonomy_bars(tdir, "kraken2_taxonomy", "Kraken2 Taxonomic Classification", sp_taxa)
            except Exception:
                pass
    return None


def _render_taxonomy_bars(
    tdir: Path,
    slug: str,
    title: str,
    taxa_pct: dict[str, float],
) -> Optional[dict[str, Any]]:
    ordered = sorted(taxa_pct.items(), key=lambda kv: kv[1], reverse=True)
    top = ordered[:9]
    other = sum(v for _, v in ordered[9:])
    if other > 0.05:
        top.append(("Other", other))
    rows = [(k, v, _PALETTE[i % len(_PALETTE)], f"{v:.1f}%") for i, (k, v) in enumerate(top)]
    svg = _svg_horizontal_value_bars(
        title,
        f"Top {len(top)} taxa across {len(ordered)} detected group(s)",
        rows,
        max_val=max(100.0, max(v for _, v in top)),
        unit_suffix="%",
    )
    return _write_svg(tdir, slug, "Taxonomic Composition", svg)


def _generate_dada2_quality_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    q_files = [x for x in all_files if x.name.lower() == "qual_stats.tsv" and _is_readable(x)][:1]
    t_files = [x for x in all_files if x.name.lower() == "trunclen.tsv" and _is_readable(x)][:1]
    for p in q_files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            by_dir: dict[str, list[tuple[float, float]]] = {}
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                for row in reader:
                    try:
                        d = (row.get("Direction") or "FW").strip()
                        cyc = float(row["Cycle"])
                        mean_q = float(row["Mean"])
                    except (TypeError, ValueError, KeyError):
                        continue
                    by_dir.setdefault(d, []).append((cyc, mean_q))
            if not by_dir:
                continue
            truncs: dict[str, int] = {}
            if t_files:
                with t_files[0].open("r", encoding="utf-8", errors="replace", newline="") as fh:
                    for row in csv.DictReader(fh, delimiter="\t"):
                        try:
                            truncs[row["Direction"].strip()] = int(row["TruncLen"])
                        except (KeyError, ValueError):
                            pass
            colors = {"FW": "#2563eb", "RV": "#10b981"}
            plot_x, plot_y, plot_w, plot_h = 64.0, 74.0, 548.0, 222.0
            all_pts = [pt for pts in by_dir.values() for pt in pts]
            max_x = max([pt[0] for pt in all_pts] + [10.0])
            max_y = 42.0

            def sx(v: float) -> float:
                return plot_x + (max(0.0, v) / max_x) * plot_w

            def sy(v: float) -> float:
                return plot_y + plot_h - (max(0.0, min(max_y, v)) / max_y) * plot_h

            body: list[str] = [
                f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
                'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
            ]
            for qref, qcol in ((20, "#f59e0b"), (30, "#10b981")):
                qy = sy(qref)
                body.append(
                    f'  <line x1="{plot_x:.1f}" y1="{qy:.1f}" x2="{plot_x + plot_w:.1f}" y2="{qy:.1f}" '
                    f'stroke="{qcol}" stroke-width="1" stroke-dasharray="4,3" stroke-opacity="0.65"/>'
                )
            legend: list[tuple[str, str]] = []
            for d, pts in sorted(by_dir.items()):
                pts.sort(key=lambda t: t[0])
                col = colors.get(d, "#8b5cf6")
                legend.append((f"{d} Mean Quality", col))
                if len(pts) >= 2:
                    pstr = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in pts)
                    body.append(f'  <polyline fill="none" stroke="{col}" stroke-width="2.2" points="{pstr}"/>')
                tc = truncs.get(d, 0)
                if tc > 0:
                    tx = sx(tc)
                    body.append(
                        f'  <line x1="{tx:.1f}" y1="{plot_y:.1f}" x2="{tx:.1f}" y2="{plot_y + plot_h:.1f}" '
                        f'stroke="{col}" stroke-width="1.4" stroke-dasharray="3,3"/>'
                    )
            for yq in (0, 10, 20, 30, 40):
                body.append(
                    f'  <text x="{plot_x - 6:.1f}" y="{sy(yq) + 3.5:.1f}" text-anchor="end" font-size="9.5" fill="#64748b">Q{yq}</text>'
                )
            for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
                xv = max_x * frac
                body.append(
                    f'  <text x="{sx(xv):.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" font-size="9.5" fill="#64748b">{xv:.0f}</text>'
                )
            body.append(
                f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" font-size="11" font-weight="600" fill="#334155">Sequencing Cycle</text>'
            )
            body.append(
                f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
                f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">Mean Phred Score</text>'
            )
            trunc_s = ", ".join(f"{k}:{v}bp" for k, v in truncs.items() if v > 0)
            sub = f"Auto truncLen: {trunc_s}" if trunc_s else "Aggregated read quality per sequencing cycle"
            svg = _svg_canvas("DADA2 Amplicon Quality Profile", sub, body, legend=legend)
            return _write_svg(tdir, "dada2_quality_profile", "DADA2 Quality Profile", svg)
        except Exception:
            continue
    return None


def _generate_dada2_stats_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower() == "dada2_stats.tsv" and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            stages = ["input", "filtered", "denoisedF", "merged", "nonchim"]
            sums = {s: 0.0 for s in stages}
            n_samp = 0
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                avail = [s for s in stages if reader.fieldnames and s in reader.fieldnames]
                if len(avail) < 2:
                    continue
                for row in reader:
                    n_samp += 1
                    for s in avail:
                        try:
                            sums[s] += float(row[s])
                        except (TypeError, ValueError):
                            pass
            if n_samp == 0 or sums[avail[0]] <= 0:
                continue
            base = sums[avail[0]]
            labels = {"input": "Raw Input", "filtered": "Filtered", "denoisedF": "Denoised", "merged": "Merged", "nonchim": "Non-Chimeric"}
            rows = [
                (labels.get(s, s), 100.0 * sums[s] / base, _PALETTE[i % len(_PALETTE)], f"{int(sums[s]):,} ({100.0 * sums[s] / base:.1f}%)")
                for i, s in enumerate(avail)
            ]
            svg = _svg_horizontal_value_bars(
                "DADA2 Denoising & Chimera Removal",
                f"{n_samp} sample(s) | Read retention through ASV inference",
                rows,
                max_val=100.0,
                unit_suffix="%",
            )
            return _write_svg(tdir, "dada2_read_tracking", "DADA2 Read Tracking", svg)
        except Exception:
            continue
    return None


def _generate_alpha_diversity_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower() == "alpha_diversity.tsv" and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            metrics = ["Observed", "Chao1", "Shannon", "Simpson", "Pielou_Evenness"]
            sums: dict[str, float] = {}
            counts: dict[str, int] = {}
            n_samp = 0
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                fields = reader.fieldnames or []
                avail = [m for m in metrics if m in fields]
                if not avail:
                    continue
                for row in reader:
                    n_samp += 1
                    for m in avail:
                        try:
                            v = float(row[m])
                            if math.isfinite(v):
                                sums[m] = sums.get(m, 0.0) + v
                                counts[m] = counts.get(m, 0) + 1
                        except (TypeError, ValueError):
                            pass
            if not sums:
                continue
            avg = {m: sums[m] / max(counts.get(m, 1), 1) for m in avail}
            rich_bars = [(m, avg[m], _PALETTE[i]) for i, m in enumerate(avail) if m in ("Observed", "Chao1")]
            div_bars = [(m.replace("_Evenness", ""), avg[m], _PALETTE[2 + i]) for i, m in enumerate(avail) if m in ("Shannon", "Simpson", "Pielou_Evenness")]
            body: list[str] = []
            _draw_mini_bars(body, 54.0, 82.0, 236.0, 210.0, "ASV Richness", rich_bars or div_bars)
            _draw_mini_bars(body, 336.0, 82.0, 268.0, 210.0, "Diversity & Evenness", div_bars or rich_bars)
            svg = _svg_canvas(
                "Microbiome Alpha Diversity Summary",
                f"Mean across {n_samp} sample(s) | Observed, Chao1, Shannon, Simpson, Pielou",
                body,
            )
            return _write_svg(tdir, "alpha_diversity", "Alpha Diversity Metrics", svg)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# 5. Genome Assembly & QC: BUSCO, QUAST, SeqKit Stats
# ---------------------------------------------------------------------------

def _generate_busco_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().startswith("short_summary.") and x.suffix.lower() == ".txt" and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m = re.search(
                r"C:([0-9.]+)%\[S:([0-9.]+)%,D:([0-9.]+)%\],F:([0-9.]+)%,M:([0-9.]+)%,n:(\d+)",
                txt,
            )
            if not m:
                continue
            c_pct, s_pct, d_pct, f_pct, m_pct = (float(m.group(i)) for i in range(1, 6))
            n_tot = int(m.group(6))
            lin_m = re.search(r"lineage dataset is:\s*([^\s(]+)", txt)
            lin = lin_m.group(1) if lin_m else "lineage"
            cats = [
                ("Complete Single (S)", "#56b4e9"),
                ("Complete Duplicated (D)", "#0072b2"),
                ("Fragmented (F)", "#f0e442"),
                ("Missing (M)", "#d55e00"),
            ]
            svg = _svg_horizontal_percent_bars(
                "BUSCO Assembly Completeness",
                f"{lin} (n={n_tot}) | Complete={c_pct:.1f}% (S={s_pct:.1f}%, D={d_pct:.1f}%)",
                [(lin, [s_pct, d_pct, f_pct, m_pct], f"C={c_pct:.1f}% ({n_tot:,})")],
                cats,
                stacked=True,
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_busco", "BUSCO Completeness", svg)
        except Exception:
            continue
    return None


def _generate_quast_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower() == "report.tsv" and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            kv: dict[str, str] = {}
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                cols = line.split("\t")
                if len(cols) >= 2:
                    kv[cols[0].strip()] = cols[1].strip()
            if "N50" not in kv:
                continue
            thresholds = [
                (">=0bp", "Total length (>= 0 bp)"),
                (">=1k", "Total length (>= 1000 bp)"),
                (">=5k", "Total length (>= 5000 bp)"),
                (">=10k", "Total length (>= 10000 bp)"),
                (">=25k", "Total length (>= 25000 bp)"),
                (">=50k", "Total length (>= 50000 bp)"),
            ]
            len_bars: list[tuple[str, float, str]] = []
            for lbl, key in thresholds:
                if key in kv:
                    try:
                        len_bars.append((lbl, float(kv[key]) / 1000.0, "#2563eb"))
                    except ValueError:
                        pass
            if not len_bars and "Total length" in kv:
                len_bars.append(("Total", float(kv["Total length"]) / 1000.0, "#2563eb"))
            stat_bars: list[tuple[str, float, str]] = []
            for lbl, key, col in (
                ("Largest", "Largest contig", "#10b981"),
                ("N50", "N50", "#0284c7"),
                ("N90", "N90", "#8b5cf6"),
            ):
                if key in kv:
                    try:
                        stat_bars.append((lbl, float(kv[key]) / 1000.0, col))
                    except ValueError:
                        pass
            body: list[str] = []
            _draw_mini_bars(body, 48.0, 82.0, 326.0, 210.0, "Cumulative Length by Contig Size (kb)", len_bars)
            _draw_mini_bars(body, 404.0, 82.0, 212.0, 210.0, "Contiguity Benchmarks (kb)", stat_bars or len_bars)
            n50_s = _fmt_num(float(kv["N50"])) + " bp" if kv.get("N50") else ""
            gc_s = kv.get("GC (%)", "")
            ct_s = kv.get("# contigs", "")
            svg = _svg_canvas(
                "QUAST Assembly Contiguity Summary",
                f"N50 = {n50_s}, Contigs = {ct_s}, GC = {gc_s}%, L50 = {kv.get('L50', '')}",
                body,
            )
            return _write_svg(tdir, "quast_assembly", "QUAST Assembly Metrics", svg)
        except Exception:
            continue
    return None


def _generate_seqkit_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x
        for x in all_files
        if (x.name.lower() == "seqkit_stats.tsv" or x.name.lower().endswith(".seqkit_stats.tsv"))
        and _is_readable(x)
    ][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            rows: list[tuple[str, float, str, str]] = []
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                fields = reader.fieldnames or []
                if not ("num_seqs" in fields and "sum_len" in fields):
                    continue
                for i, row in enumerate(reader):
                    nm = Path((row.get("file") or f"file_{i + 1}").strip()).name
                    nseq = float(str(row["num_seqs"]).replace(",", ""))
                    slen = float(str(row["sum_len"]).replace(",", ""))
                    avg_l = float(str(row.get("avg_len") or 0).replace(",", ""))
                    rows.append((nm, slen, _PALETTE[i % len(_PALETTE)], f"{_fmt_num(slen)} bp ({int(nseq):,} seqs, avg {avg_l:.0f})"))
            if not rows:
                continue
            svg = _svg_horizontal_value_bars(
                "SeqKit Sequence Statistics",
                f"{len(rows)} input file(s) | Total sequence bases & read counts",
                rows,
            )
            return _write_svg(tdir, "seqkit_stats", "SeqKit Sequence Stats", svg)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# 6. Sequencing Depth & QC: Mosdepth, Picard Insert Size
# ---------------------------------------------------------------------------

def _generate_mosdepth_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    dist_files = [x for x in all_files if x.name.lower().endswith(".mosdepth.global.dist.txt") and _is_readable(x)][:1]
    sum_files = [x for x in all_files if x.name.lower().endswith(".mosdepth.summary.txt") and _is_readable(x)][:1]
    for p in dist_files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            by_chr: dict[str, list[tuple[float, float]]] = {}
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                cols = line.split("\t")
                if len(cols) >= 3:
                    try:
                        by_chr.setdefault(cols[0].strip(), []).append((float(cols[1]), float(cols[2]) * 100.0))
                    except ValueError:
                        pass
            if not by_chr:
                continue
            label = "total" if "total" in by_chr else max(by_chr, key=lambda k: len(by_chr[k]))
            pts = sorted(by_chr[label], key=lambda t: t[0])
            nonzero = [x for x, y in pts if y >= 1.0]
            xmax = max(nonzero) * 1.1 if nonzero else max([x for x, _ in pts] + [10.0])
            pts = [(x, y) for x, y in pts if x <= xmax]
            if len(pts) < 2:
                continue
            mean_s = ""
            if sum_files:
                with sum_files[0].open("r", encoding="utf-8", errors="replace", newline="") as fh:
                    for row in csv.DictReader(fh, delimiter="\t"):
                        if row.get("chrom") in ("total", label):
                            mean_s = f" | Mean depth = {row.get('mean', '')}x, Max = {row.get('max', '')}x"
                            break
            svg = _svg_line_curves(
                "Mosdepth Cumulative Coverage Distribution",
                f"Region: {label}{mean_s}",
                [(f"{label} coverage %", pts, "#2563eb")],
                "Coverage Depth (X)",
                "Reference Covered (%)",
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_mosdepth", "Mosdepth Coverage Curve", svg)
        except Exception:
            continue
    return None


def _generate_picard_insert_size_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().endswith(".insert_size_metrics") and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            med = mean = None
            hist: list[tuple[float, float]] = []
            mode = ""
            for line in lines:
                s = line.strip()
                if not s:
                    continue
                if s.startswith("## METRICS CLASS"):
                    mode = "metrics_hdr"
                    continue
                if s.startswith("## HISTOGRAM"):
                    mode = "hist_hdr"
                    continue
                if s.startswith("#"):
                    continue
                cols = s.split("\t")
                if mode == "metrics_hdr":
                    mode = "metrics_row"
                elif mode == "metrics_row":
                    try:
                        med = float(cols[0])
                        mean = float(cols[5]) if len(cols) > 5 else None
                    except ValueError:
                        pass
                    mode = ""
                elif mode == "hist_hdr":
                    mode = "hist_row"
                elif mode == "hist_row" and len(cols) >= 2:
                    try:
                        hist.append((float(cols[0]), float(cols[1])))
                    except ValueError:
                        pass
            if len(hist) < 2:
                continue
            step = max(1, len(hist) // 250)
            sampled = sorted(hist)[::step]
            sub = (
                f"Median = {med:.0f} bp" + (f", Mean = {mean:.1f} bp" if mean is not None else "")
                if med is not None
                else "Read-pair insert size distribution"
            )
            svg = _svg_line_curves(
                "Picard Fragment Insert Size Distribution",
                sub,
                [("Read Pairs", sampled, "#2563eb")],
                "Insert Size (bp)",
                "Read Pairs",
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_insert_size", "Picard Insert Size", svg)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# 7. Comparative, Pangenome, Virology & Structural Fallback: Newick, MAF, ODGI, Nextclade, pLDDT
# ---------------------------------------------------------------------------

def _parse_newick(text: str) -> dict[str, Any]:
    s = re.sub(r"\s+", "", text.strip().rstrip(";"))
    if not s:
        raise ValueError("Empty Newick tree")

    def parse_node(pos: int) -> tuple[dict[str, Any], int]:
        children: list[dict[str, Any]] = []
        if pos < len(s) and s[pos] == "(":
            pos += 1
            while pos < len(s):
                child, pos = parse_node(pos)
                children.append(child)
                if pos < len(s) and s[pos] == ",":
                    pos += 1
                elif pos < len(s) and s[pos] == ")":
                    pos += 1
                    break
                else:
                    raise ValueError("Malformed Newick")
        start = pos
        in_q = False
        while pos < len(s):
            ch = s[pos]
            if ch == "'":
                in_q = not in_q
            elif not in_q and ch in (":", ",", ")"):
                break
            pos += 1
        label = s[start:pos].strip("'")
        length = 0.0
        if pos < len(s) and s[pos] == ":":
            pos += 1
            lstart = pos
            while pos < len(s) and s[pos] not in (",", ")"):
                pos += 1
            try:
                length = max(0.0, float(s[lstart:pos]))
            except ValueError:
                length = 0.0
        return {"name": label, "length": length, "children": children}, pos

    root, _ = parse_node(0)
    return root


def _generate_phylogeny_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [
        x
        for x in all_files
        if x.suffix.lower() in (".treefile", ".nwk", ".newick") and _is_readable(x, 2 * 1024 * 1024)
    ][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            root = _parse_newick(p.read_text(encoding="utf-8", errors="replace"))
            leaves: list[dict[str, Any]] = []
            max_depth_x = [0.0]

            def assign_coords(node: dict[str, Any], cur_x: float) -> float:
                nx = cur_x + (node["length"] if node["length"] > 0 else 0.05 if node is not root else 0.0)
                node["x"] = nx
                max_depth_x[0] = max(max_depth_x[0], nx)
                if not node["children"]:
                    node["y"] = float(len(leaves))
                    leaves.append(node)
                    return node["y"]
                ys = [assign_coords(ch, nx) for ch in node["children"]]
                node["y"] = sum(ys) / len(ys)
                return node["y"]

            assign_coords(root, 0.0)
            if len(leaves) < 2:
                continue
            plot_x, plot_y, plot_w, plot_h = 34.0, 62.0, 444.0, 240.0
            span_x = max(max_depth_x[0], 1e-9)
            n_tips = len(leaves)

            def sx(x: float) -> float:
                return plot_x + (x / span_x) * plot_w

            def sy(y: float) -> float:
                return plot_y + (y / max(n_tips - 1, 1)) * plot_h

            body: list[str] = [
                f'  <rect x="20" y="54" width="600" height="260" rx="4" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>'
            ]

            def draw_edges(node: dict[str, Any]) -> None:
                if not node["children"]:
                    return
                px_v = sx(node["x"])
                ys = [sy(ch["y"]) for ch in node["children"]]
                body.append(
                    f'  <line x1="{px_v:.1f}" y1="{min(ys):.1f}" x2="{px_v:.1f}" y2="{max(ys):.1f}" '
                    'stroke="#334155" stroke-width="1.6"/>'
                )
                for ch in node["children"]:
                    cy_v = sy(ch["y"])
                    cx_v = sx(ch["x"])
                    body.append(
                        f'  <line x1="{px_v:.1f}" y1="{cy_v:.1f}" x2="{cx_v:.1f}" y2="{cy_v:.1f}" '
                        'stroke="#334155" stroke-width="1.6"/>'
                    )
                    draw_edges(ch)

            draw_edges(root)
            show_every = max(1, n_tips // 26)
            for idx, leaf in enumerate(leaves):
                lx, ly = sx(leaf["x"]), sy(leaf["y"])
                body.append(f'  <circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.6" fill="#2563eb"/>')
                if idx % show_every == 0:
                    lbl = leaf["name"] or f"Tip_{idx + 1}"
                    body.append(
                        f'  <text x="{lx + 6:.1f}" y="{ly + 3:.1f}" font-size="{9.5 if n_tips <= 24 else 7.5}" '
                        f'font-weight="600" fill="#0f172a">{_svg_escape(_trunc(lbl, 22))}</text>'
                    )
            svg = _svg_canvas(
                "Phylogenetic Tree Topology",
                f"{n_tips} taxa | Rectangular phylogram (horizontal distance = substitutions/site)",
                body,
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_tree", "Phylogenetic Tree", svg)
        except Exception:
            continue
    return None


def _generate_maf_dotplot_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.suffix.lower() == ".maf" and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            blocks: list[tuple[float, float, float, float, bool]] = []
            cur_s: list[tuple[float, float, str, float]] = []
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("s "):
                    cols = line.split()
                    if len(cols) >= 6:
                        try:
                            cur_s.append((float(cols[2]), float(cols[3]), cols[4], float(cols[5])))
                        except ValueError:
                            pass
                    if len(cur_s) == 2:
                        (t_st, t_ln, t_sd, t_sz), (q_st, q_ln, q_sd, q_sz) = cur_s
                        same = (t_sd == q_sd)
                        tx0, tx1 = t_st / max(t_sz, 1.0), (t_st + t_ln) / max(t_sz, 1.0)
                        qy0 = q_st / max(q_sz, 1.0) if same else (q_sz - q_st) / max(q_sz, 1.0)
                        qy1 = (q_st + q_ln) / max(q_sz, 1.0) if same else (q_sz - q_st - q_ln) / max(q_sz, 1.0)
                        blocks.append((tx0, tx1, qy0, qy1, same))
                        cur_s = []
                elif line.startswith("a ") or not line.strip():
                    cur_s = []
            if not blocks:
                continue
            plot_x, plot_y, plot_w, plot_h = 64.0, 74.0, 548.0, 222.0
            body: list[str] = [
                f'  <rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{plot_w:.1f}" height="{plot_h:.1f}" '
                'rx="4" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
            ]
            for tx0, tx1, qy0, qy1, same in blocks[:1500]:
                col = "#10b981" if same else "#ef4444"
                x1, x2 = plot_x + tx0 * plot_w, plot_x + tx1 * plot_w
                y1, y2 = plot_y + plot_h - qy0 * plot_h, plot_y + plot_h - qy1 * plot_h
                body.append(
                    f'  <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                    f'stroke="{col}" stroke-width="2.6" stroke-linecap="round"/>'
                )
            for frac in (0.0, 0.5, 1.0):
                body.append(
                    f'  <text x="{plot_x + frac * plot_w:.1f}" y="{plot_y + plot_h + 15:.1f}" text-anchor="middle" '
                    f'font-size="9.5" fill="#64748b">{int(frac * 100)}%</text>'
                )
                body.append(
                    f'  <text x="{plot_x - 6:.1f}" y="{plot_y + plot_h - frac * plot_h + 3.5:.1f}" text-anchor="end" '
                    f'font-size="9.5" fill="#64748b">{int(frac * 100)}%</text>'
                )
            body.append(
                f'  <text x="{plot_x + plot_w / 2:.1f}" y="{SVG_HEIGHT - 10:.1f}" text-anchor="middle" '
                'font-size="11" font-weight="600" fill="#334155">Reference Coordinate (%)</text>'
            )
            body.append(
                f'  <text x="16" y="{plot_y + plot_h / 2:.1f}" text-anchor="middle" font-size="11" font-weight="600" '
                f'fill="#334155" transform="rotate(-90 16 {plot_y + plot_h / 2:.1f})">Query Coordinate (%)</text>'
            )
            svg = _svg_canvas(
                "LAST Pairwise Genome Alignment Dotplot",
                f"{len(blocks)} syntenic alignment block(s)",
                body,
                legend=[("Forward (+)", "#10b981"), ("Reverse (-)", "#ef4444")],
            )
            return _write_svg(tdir, f"{_safe_sample_id(p)}_dotplot", "LAST Alignment Dotplot", svg)
        except Exception:
            continue
    return None


def _generate_nextclade_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if "nextclade" in x.name.lower() and x.suffix.lower() == ".tsv" and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                rows = list(reader)[:100]
            if not rows or "totalSubstitutions" not in (reader.fieldnames or []):
                continue
            r0 = rows[0]
            clade = (r0.get("clade_display") or r0.get("clade") or "N/A").strip()
            pango = (r0.get("Nextclade_pango") or "").strip()
            qc_st = (r0.get("qc.overallStatus") or "").strip()
            metrics = [
                ("Substitutions", "totalSubstitutions", "#2563eb"),
                ("Deletions", "totalDeletions", "#f59e0b"),
                ("Insertions", "totalInsertions", "#10b981"),
                ("Missing (N)", "totalMissing", "#64748b"),
                ("FrameShifts", "totalFrameShifts", "#dc2626"),
            ]
            bars: list[tuple[str, float, str, str]] = []
            for lbl, key, col in metrics:
                vals = [float(r[key]) for r in rows if r.get(key) not in (None, "")]
                avg = sum(vals) / len(vals) if vals else 0.0
                bars.append((lbl, avg, col, f"{avg:.0f}"))
            sub = f"Clade: {clade}" + (f" | Pango: {pango}" if pango else "") + (f" | QC: {qc_st}" if qc_st else "")
            svg = _svg_horizontal_value_bars("Nextclade Mutation & QC Profile", sub, bars)
            return _write_svg(tdir, "nextclade_mutations", "Nextclade Mutation Profile", svg)
        except Exception:
            continue
    return None


def _generate_odgi_stats_preview(all_files: list[Path], out_dir: Optional[Path]) -> Optional[dict[str, Any]]:
    files = [x for x in all_files if x.name.lower().endswith(".odgi_stats.tsv") and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            lines = [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            if len(lines) < 2:
                continue
            lines[0] = lines[0].lstrip("#").strip()
            reader = csv.DictReader(lines, delimiter="\t")
            fields = reader.fieldnames or []
            row = next(reader, None)
            if not row or "length" not in fields:
                continue
            bars: list[tuple[str, float, str, str]] = []
            for lbl, key, col in (
                ("Graph Length (bp)", "length", "#2563eb"),
                ("Graph Nodes", "nodes", "#10b981"),
                ("Graph Edges", "edges", "#f59e0b"),
                ("Haplotype Paths", "paths", "#8b5cf6"),
            ):
                if key in row and row[key] not in (None, ""):
                    v = float(row[key])
                    bars.append((lbl, v, col, f"{int(v):,}"))
            if not bars:
                continue
            svg = _svg_horizontal_value_bars(
                "ODGI Pangenome Variation Graph Stats",
                f"{_safe_sample_id(p)} | Pangenome graph structural metrics",
                bars,
            )
            return _write_svg(tdir, "odgi_graph_stats", "Pangenome Graph Stats", svg)
        except Exception:
            continue
    return None


def _generate_colabfold_plddt_fallback_preview(
    all_files: list[Path],
    out_dir: Optional[Path],
    existing_previews: list[dict[str, Any]],
) -> Optional[dict[str, Any]]:
    # Do not duplicate if ColabFold native PNG (e.g. *_plddt.png) was already collected
    if any("plddt" in str(item.get("title", "") + item.get("filename", "")).lower() for item in existing_previews):
        return None
    files = [x for x in all_files if "scores" in x.name.lower() and x.suffix.lower() == ".json" and _is_readable(x)][:1]
    for p in files:
        tdir = _target_dir(p, out_dir)
        if tdir is None:
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            vals = data.get("plddt")
            if not isinstance(vals, list) or len(vals) < 2:
                continue
            pts = [(float(i + 1), float(v)) for i, v in enumerate(vals)]
            mean_p = sum(v for _, v in pts) / len(pts)
            svg = _svg_line_curves(
                "ColabFold Predicted Confidence (pLDDT)",
                f"{len(pts)} residues | Mean pLDDT = {mean_p:.1f}",
                [("pLDDT", pts, "#2563eb")],
                "Residue Index",
                "pLDDT Score (0-100)",
            )
            return _write_svg(tdir, "colabfold_plddt_fallback", "ColabFold pLDDT", svg)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Entrypoint called by nodes.preview_plots.collect_node_previews
# ---------------------------------------------------------------------------

def collect_domain_previews(
    all_files: list[Path],
    out_dir: Optional[Path],
    existing_previews: Optional[list[dict[str, Any]]] = None,
) -> list[dict[str, Any]]:
    """Generate domain-specific Pure-SVG previews across all 11 ComfyBIO domains."""
    out: list[dict[str, Any]] = []
    for gen in (
        _generate_sample_distance_preview,
        _generate_gsea_preview,
        _generate_suppa2_preview,
        _generate_ribotish_preview,
        _generate_arriba_preview,
        _generate_bcftools_stats_preview,
        _generate_ivar_variants_preview,
        _generate_mapdamage_preview,
        _generate_sv_vcf_preview,
        _generate_peaks_preview,
        _generate_homer_annotation_preview,
        _generate_bismark_methylation_preview,
        _generate_hic_insulation_preview,
        _generate_mageck_preview,
        _generate_taxonomy_preview,
        _generate_dada2_quality_preview,
        _generate_dada2_stats_preview,
        _generate_alpha_diversity_preview,
        _generate_busco_preview,
        _generate_quast_preview,
        _generate_seqkit_preview,
        _generate_mosdepth_preview,
        _generate_picard_insert_size_preview,
        _generate_phylogeny_preview,
        _generate_maf_dotplot_preview,
        _generate_nextclade_preview,
        _generate_odgi_stats_preview,
    ):
        item = gen(all_files, out_dir)
        if item is not None:
            out.append(item)
    fb = _generate_colabfold_plddt_fallback_preview(all_files, out_dir, existing_previews or out)
    if fb is not None:
        out.append(fb)
    return out
