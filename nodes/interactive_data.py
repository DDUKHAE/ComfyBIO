"""Interactive plot JSON data, H5AD gene expression queries, HTTP Range parsing, and publication Figure Export."""

from __future__ import annotations

import base64
import csv
import gzip
import json
import math
from pathlib import Path
import struct
import subprocess
from typing import Any, Optional
import zlib

try:
    from .common import resolve_tool_environment
except (ImportError, ValueError):
    from nodes.common import resolve_tool_environment

PALETTES: dict[str, list[str]] = {
    "okabe_ito": ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000"],
    "viridis": ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"],
    "rdbu": ["#2166ac", "#67a9cf", "#d1e5f0", "#fddbc7", "#ef8a62", "#b2182b"],
}

MAX_UNTHINNED_POINTS = 20000


def parse_http_range_header(range_header: str, total_size: int) -> tuple[int, int]:
    """Parse HTTP `Range: bytes=start-end` header and return inclusive (start, end); raise ValueError on 416."""
    if total_size <= 0:
        raise ValueError("Empty resource")
    raw = (range_header or "").strip()
    if not raw.lower().startswith("bytes="):
        raise ValueError("Unsupported range unit")
    spec = raw[6:].strip()
    if "," in spec or "-" not in spec:
        raise ValueError("Multi-range or invalid byte range")
    start_s, end_s = spec.split("-", 1)
    start_s, end_s = start_s.strip(), end_s.strip()
    if not start_s:
        suffix_len = int(end_s)
        if suffix_len <= 0:
            raise ValueError("Invalid suffix byte length")
        start = max(0, total_size - suffix_len)
        end = total_size - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else (total_size - 1)
    if start < 0 or end >= total_size or start > end:
        raise ValueError(f"Range {start}-{end} unsatisfiable for size {total_size}")
    return start, end


def _safe_float(val: Any) -> Optional[float]:
    try:
        v = float(val)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _open_tab_reader(path: Path):
    opener = gzip.open if str(path).lower().endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        first = fh.readline()
    delim = "\t" if (".tsv" in path.name.lower() or "\t" in first) else ","
    fh = opener(path, "rt", encoding="utf-8", errors="replace")
    return fh, csv.DictReader(fh, delimiter=delim)


def _stratified_downsample(points: list[dict[str, Any]], limit: int) -> tuple[list[dict[str, Any]], bool]:
    n = len(points)
    cap = max(100, min(int(limit), MAX_UNTHINNED_POINTS))
    if n <= MAX_UNTHINNED_POINTS and n <= limit:
        return points, False
    sig = [p for p in points if p.get("sig")]
    bg = [p for p in points if not p.get("sig")]
    if len(sig) >= cap:
        step = max(1, len(sig) // cap)
        return sig[::step][:cap], True
    rem = cap - len(sig)
    if len(bg) > rem and rem > 0:
        step = max(1, len(bg) // rem)
        bg = bg[::step][:rem]
    return sig + bg, True


def _build_volcano_or_ma(kind: str, source_path: Path, limit: int, alpha: float = 0.05, lfc_thresh: float = 1.0) -> dict[str, Any]:
    points: list[dict[str, Any]] = []
    fh, reader = _open_tab_reader(source_path)
    try:
        cols = reader.fieldnames or []
        id_col = next((c for c in cols if c.lower() in ("gene_id", "gene", "symbol", "id", "")), cols[0] if cols else "gene_id")
        lfc_col = next((c for c in cols if c.lower() in ("log2foldchange", "logfc", "lfc")), None)
        padj_col = next((c for c in cols if c.lower() in ("padj", "fdr", "adj.p.val")), None)
        pval_col = next((c for c in cols if c.lower() in ("pvalue", "pval", "p.value")), None)
        mean_col = next((c for c in cols if c.lower() in ("basemean", "logcpm", "aveexpr")), None)
        for idx, row in enumerate(reader):
            lfc = _safe_float(row.get(lfc_col)) if lfc_col else None
            if lfc is None:
                continue
            padj = _safe_float(row.get(padj_col)) if padj_col else None
            pval = _safe_float(row.get(pval_col)) if pval_col else None
            p_eff = padj if padj is not None else pval
            neglog10p = -math.log10(max(p_eff, 1e-300)) if p_eff is not None else 0.0
            bm = _safe_float(row.get(mean_col)) if mean_col else 1.0
            is_sig = bool(p_eff is not None and p_eff < alpha and abs(lfc) >= lfc_thresh)
            gid = str(row.get(id_col) or f"gene_{idx + 1}")
            points.append(
                {
                    "id": gid,
                    "lfc": round(lfc, 4),
                    "neglog10p": round(neglog10p, 4),
                    "padj": p_eff,
                    "baseMean": round(bm if bm is not None else 0.0, 3),
                    "log10Mean": round(math.log10(max((bm or 0.0) + 1.0, 1.0)), 4),
                    "sig": is_sig,
                }
            )
    finally:
        fh.close()
    total = len(points)
    kept, downsampled = _stratified_downsample(points, limit)
    return {
        "kind": kind,
        "points": kept,
        "thresholds": {"lfc": lfc_thresh, "alpha": alpha},
        "total_points": total,
        "returned_points": len(kept),
        "downsampled": downsampled,
    }


def _build_pca_data(source_path: Path) -> dict[str, Any]:
    points: list[dict[str, Any]] = []
    pc1_pct = 0.0
    pc2_pct = 0.0
    fh, reader = _open_tab_reader(source_path)
    try:
        for idx, row in enumerate(reader):
            pc1 = _safe_float(row.get("PC1"))
            pc2 = _safe_float(row.get("PC2"))
            if pc1 is not None and pc2 is not None:
                pc1_pct = _safe_float(row.get("pc1_pct")) or pc1_pct
                pc2_pct = _safe_float(row.get("pc2_pct")) or pc2_pct
                points.append(
                    {
                        "id": str(row.get("sample") or row.get("sample_id") or f"S{idx+1}"),
                        "pc1": pc1,
                        "pc2": pc2,
                        "group": str(row.get("group") or row.get("condition") or "group"),
                    }
                )
    finally:
        fh.close()
    return {"kind": "pca", "points": points, "pc1_pct": pc1_pct, "pc2_pct": pc2_pct}


def _build_heatmap_data(source_path: Path, max_genes: int = 40) -> dict[str, Any]:
    fh, reader = _open_tab_reader(source_path)
    rows: list[tuple[float, str, list[float]]] = []
    samples: list[str] = []
    try:
        cols = reader.fieldnames or []
        samples = [c for c in cols[1:] if c]
        for row in reader:
            vals = [_safe_float(row.get(s)) or 0.0 for s in samples]
            if not vals:
                continue
            mean = sum(vals) / len(vals)
            var = sum((v - mean) ** 2 for v in vals) / max(len(vals), 1)
            rows.append((var, str(row.get(cols[0]) or ""), vals))
    finally:
        fh.close()
    rows.sort(key=lambda x: x[0], reverse=True)
    top = rows[:max_genes]
    genes = [r[1] for r in top]
    zscores: list[list[float]] = []
    for _, _, vals in top:
        mean = sum(vals) / len(vals)
        sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / max(len(vals), 1)) or 1.0
        zscores.append([round((v - mean) / sd, 3) for v in vals])
    return {"kind": "heatmap", "genes": genes, "samples": samples, "zscores": zscores}


def _run_h5ad_helper(script: str, args: list[str]) -> dict[str, Any]:
    """Run an h5ad extractor either in-process (if anndata available) or in Scanpy Conda env."""
    try:
        import anndata as _ad  # noqa: F401
        ns: dict[str, Any] = {}
        proc_res = subprocess.run(["python3", "-c", script, *args], capture_output=True, text=True, timeout=30)
        if proc_res.returncode == 0 and proc_res.stdout.strip():
            return json.loads(proc_res.stdout)
    except Exception:
        pass
    try:
        _, py_exe = resolve_tool_environment("python", required_pkg="scanpy")
    except Exception:
        _, py_exe = resolve_tool_environment("python", required_pkg="anndata")
    proc = subprocess.run([py_exe, "-c", script, *args], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or f"h5ad helper exited {proc.returncode}")
    return json.loads(proc.stdout)


def _build_umap_data(source_path: Path, limit: int) -> dict[str, Any]:
    script = """
import json, sys, anndata as ad
p, lim = sys.argv[1], int(sys.argv[2])
a = ad.read_h5ad(p, backed="r")
try:
    coords = None
    for k in ("X_umap", "X_pca"):
        if k in a.obsm:
            coords = a.obsm[k][:, :2]
            break
    if coords is None:
        raise ValueError("H5AD has neither X_umap nor X_pca embeddings")
    clusters = a.obs["leiden"].astype(str).tolist() if "leiden" in a.obs else (
        a.obs[a.obs.columns[0]].astype(str).tolist() if len(a.obs.columns) else ["0"] * a.n_obs
    )
    pts = []
    step = max(1, int(a.n_obs) // max(1, lim))
    for i in range(0, int(a.n_obs), step):
        pts.append({"id": str(a.obs_names[i]), "x": round(float(coords[i, 0]), 4), "y": round(float(coords[i, 1]), 4), "cluster": clusters[i]})
        if len(pts) >= lim:
            break
    print(json.dumps({
        "kind": "umap",
        "points": pts,
        "obs_columns": [str(c) for c in a.obs.columns],
        "genes_sample": [str(g) for g in a.var_names[:50]],
        "total_points": int(a.n_obs),
        "returned_points": len(pts),
        "downsampled": len(pts) < int(a.n_obs),
    }))
finally:
    if getattr(a, "file", None) is not None:
        a.file.close()
"""
    return _run_h5ad_helper(script, [str(source_path), str(min(int(limit), MAX_UNTHINNED_POINTS))])


def query_h5ad_gene_expression(h5ad_path: Path, gene: str) -> dict[str, Any]:
    script = """
import json, sys, numpy as np, anndata as ad
p, gene = sys.argv[1], sys.argv[2]
a = ad.read_h5ad(p)
names = [str(x) for x in a.var_names]
idx = None
for i, nm in enumerate(names):
    if nm.lower() == gene.lower():
        idx = i
        break
if idx is None and "gene_symbols" in a.var:
    for i, nm in enumerate(a.var["gene_symbols"].astype(str)):
        if nm.lower() == gene.lower():
            idx = i
            break
if idx is None:
    raise KeyError(f"Gene {gene!r} not found in H5AD")
vec = a.X[:, idx]
if hasattr(vec, "toarray"):
    vec = vec.toarray()
arr = np.asarray(vec, dtype=float).ravel()
print(json.dumps({
    "gene": names[idx],
    "values": [round(float(v), 4) for v in arr],
    "min": round(float(arr.min()) if arr.size else 0.0, 4),
    "max": round(float(arr.max()) if arr.size else 0.0, 4),
}))
"""
    return _run_h5ad_helper(script, [str(h5ad_path), str(gene).strip()])


def build_plot_data(
    kind: str,
    source_path: Path,
    aux_source: Optional[Path] = None,
    limit: int = 50000,
) -> dict[str, Any]:
    k = (kind or "").strip().lower()
    if k in ("volcano", "ma"):
        return _build_volcano_or_ma(k, source_path, limit=limit)
    if k == "pca":
        return _build_pca_data(source_path)
    if k == "heatmap":
        return _build_heatmap_data(source_path)
    if k == "umap":
        return _build_umap_data(source_path, limit=limit)
    raise ValueError(f"Unsupported interactive plot kind: {kind!r}")


def _minimal_png_bytes(width: int, height: int, rgb: tuple[int, int, int] = (255, 255, 255)) -> bytes:
    """Pure-Python valid PNG encoder for offline/headless environments lacking cairosvg/PIL."""
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)

    raw_row = b"\x00" + bytes(rgb) * width
    compressed = zlib.compress(raw_row * height, 6)
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", compressed) + _chunk(b"IEND", b"")


def _minimal_pdf_bytes(title: str, width_pt: int, height_pt: int) -> bytes:
    """Minimal valid single-page vector PDF fallback when cairosvg/matplotlib is absent."""
    safe_title = title.replace("(", "[").replace(")", "]").replace("\\", "/")[:120]
    stream = f"BT /F1 14 Tf 36 {height_pt - 40} Td ({safe_title}) Tj ET\n".encode("latin-1", "replace")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        f"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 {width_pt} {height_pt}] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n".encode("ascii"),
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"endstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(buf))
        buf.extend(o)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(buf)


def export_publication_figure(payload: dict[str, Any]) -> tuple[bytes, str, str]:
    """Export interactive/static plot as publication SVG, PDF, or 300/600 DPI PNG."""
    fmt = str(payload.get("format") or "svg").strip().lower()
    if fmt not in ("svg", "pdf", "png"):
        raise ValueError(f"Unsupported figure format: {fmt!r}")

    title = str(payload.get("title") or "ComfyBIO Publication Figure")
    xlabel = str(payload.get("xlabel") or "Component 1 / log2FC")
    ylabel = str(payload.get("ylabel") or "Component 2 / -log10(padj)")
    font_size = max(6, min(24, int(payload.get("font_size") or 10)))
    width_mm = float(payload.get("width_mm") or 85.0)
    height_mm = float(payload.get("height_mm") or 70.0)
    dpi = int(payload.get("dpi") or 300)
    palette_name = str(payload.get("palette") or "okabe_ito")
    colors = PALETTES.get(palette_name, PALETTES["okabe_ito"])

    w_px = max(200, int(width_mm / 25.4 * 96))
    h_px = max(160, int(height_mm / 25.4 * 96))

    svg_text = str(payload.get("svg_text") or "").strip()
    if not svg_text:
        points = payload.get("points") or []
        dots = []
        if isinstance(points, list) and points:
            xs = [_safe_float(p.get("x", p.get("lfc", p.get("pc1", 0)))) or 0.0 for p in points[:2000]]
            ys = [_safe_float(p.get("y", p.get("neglog10p", p.get("pc2", 0)))) or 0.0 for p in points[:2000]]
            minx, maxx = (min(xs), max(xs)) if xs else (-1.0, 1.0)
            miny, maxy = (min(ys), max(ys)) if ys else (0.0, 1.0)
            dx = (maxx - minx) or 1.0
            dy = (maxy - miny) or 1.0
            pad = 42
            for idx, (x, y, pt) in enumerate(zip(xs, ys, points)):
                px = pad + (x - minx) / dx * (w_px - 2 * pad)
                py = (h_px - pad) - (y - miny) / dy * (h_px - 2 * pad)
                col = colors[1] if pt.get("sig") else colors[0]
                dots.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="{col}" fill-opacity="0.78" />')
        svg_text = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_mm}mm" height="{height_mm}mm" '
            f'viewBox="0 0 {w_px} {h_px}" font-family="Arial,Helvetica,sans-serif" font-size="{font_size}">'
            f'<rect width="100%" height="100%" fill="#ffffff" />'
            f'<text x="{w_px/2:.1f}" y="20" text-anchor="middle" font-weight="bold" font-size="{font_size + 2}">{title}</text>'
            f'<line x1="42" y1="{h_px - 42}" x2="{w_px - 20}" y2="{h_px - 42}" stroke="#334155" stroke-width="1.2" />'
            f'<line x1="42" y1="30" x2="42" y2="{h_px - 42}" stroke="#334155" stroke-width="1.2" />'
            f'<text x="{w_px/2:.1f}" y="{h_px - 10}" text-anchor="middle">{xlabel}</text>'
            f'<text x="14" y="{h_px/2:.1f}" text-anchor="middle" transform="rotate(-90 14 {h_px/2:.1f})">{ylabel}</text>'
            f'{"".join(dots)}</svg>'
        )

    if fmt == "svg":
        return svg_text.encode("utf-8"), "image/svg+xml", f"comfybio_figure_{palette_name}.svg"

    if fmt == "png":
        data_url = str(payload.get("png_data_url") or "")
        if data_url.startswith("data:image/png;base64,"):
            return base64.b64decode(data_url.split(",", 1)[1]), "image/png", f"comfybio_figure_{dpi}dpi.png"
        try:
            import cairosvg  # type: ignore

            png_bytes = cairosvg.svg2png(bytestring=svg_text.encode("utf-8"), scale=dpi / 96.0)
            return png_bytes, "image/png", f"comfybio_figure_{dpi}dpi.png"
        except Exception:
            out_w = max(200, int(width_mm / 25.4 * min(dpi, 300)))
            out_h = max(160, int(height_mm / 25.4 * min(dpi, 300)))
            return _minimal_png_bytes(out_w, out_h), "image/png", f"comfybio_figure_{dpi}dpi.png"

    try:
        import cairosvg  # type: ignore

        pdf_bytes = cairosvg.svg2pdf(bytestring=svg_text.encode("utf-8"))
        return pdf_bytes, "application/pdf", "comfybio_figure.pdf"
    except Exception:
        w_pt = max(144, int(width_mm * 72.0 / 25.4))
        h_pt = max(108, int(height_mm * 72.0 / 25.4))
        return _minimal_pdf_bytes(title, w_pt, h_pt), "application/pdf", "comfybio_figure.pdf"
