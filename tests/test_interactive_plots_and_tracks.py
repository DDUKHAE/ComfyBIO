"""Offline tests for Phase 4 interactive plot JSON API, HTTP 206 Range streaming, and Figure Export."""

from __future__ import annotations

import os
from pathlib import Path
import pytest

from nodes.interactive_data import (
    MAX_UNTHINNED_POINTS,
    build_plot_data,
    export_publication_figure,
    parse_http_range_header,
)


def test_volcano_plot_data_stratified_downsampling_over_20k(tmp_path: Path):
    csv_path = tmp_path / "big_deg.csv"
    lines = ["gene_id,baseMean,log2FoldChange,pvalue,padj"]
    for i in range(25000):
        if i < 50:
            lines.append(f"SIG_{i},1000,{2.5 if i % 2 == 0 else -2.5},1e-8,1e-6")
        else:
            lines.append(f"BG_{i},50,0.05,0.7,0.9")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    data = build_plot_data("volcano", csv_path, limit=50000)
    assert data["kind"] == "volcano"
    assert data["total_points"] == 25000
    assert data["downsampled"] is True
    assert data["returned_points"] <= MAX_UNTHINNED_POINTS
    sig_ids = {p["id"] for p in data["points"] if p.get("sig")}
    assert len(sig_ids) == 50  # 100% of significant genes preserved!


def test_pca_and_heatmap_plot_data(tmp_path: Path):
    pca_tsv = tmp_path / "sample_pca.tsv"
    pca_tsv.write_text("sample\tPC1\tPC2\tgroup\tpc1_pct\tpc2_pct\nS1\t1.2\t-0.5\tWT\t55.0\t22.0\nS2\t-1.1\t0.6\tMUT\t55.0\t22.0\n")
    pca = build_plot_data("pca", pca_tsv)
    assert pca["kind"] == "pca" and len(pca["points"]) == 2 and pca["pc1_pct"] == 55.0

    counts_csv = tmp_path / "norm_counts.csv"
    counts_csv.write_text("gene_id,S1,S2,S3\nG1,100,200,300\nG2,10,10,10\n")
    hm = build_plot_data("heatmap", counts_csv)
    assert hm["kind"] == "heatmap" and hm["genes"] == ["G1", "G2"]
    assert len(hm["zscores"]) == 2 and len(hm["zscores"][0]) == 3


def test_http_range_header_206_and_416_semantics():
    assert parse_http_range_header("bytes=0-9", 100) == (0, 9)
    assert parse_http_range_header("bytes=50-", 100) == (50, 99)
    assert parse_http_range_header("bytes=-16", 100) == (84, 99)

    for bad in ("bytes=100-120", "bytes=10-5", "items=0-5", "bytes=0-1,2-3", "bytes=-0"):
        with pytest.raises(ValueError):
            parse_http_range_header(bad, 100)


def test_export_publication_figure_svg_pdf_png():
    base_payload = {
        "title": "Volcano Plot",
        "width_mm": 85,
        "height_mm": 70,
        "dpi": 300,
        "palette": "okabe_ito",
        "points": [{"id": "TP53", "lfc": 2.4, "neglog10p": 6.1, "sig": True}],
    }
    svg_b, svg_mime, _ = export_publication_figure({**base_payload, "format": "svg"})
    assert svg_mime == "image/svg+xml"
    assert b"<svg" in svg_b and b"85" in svg_b and b"#D55E00" in svg_b

    pdf_b, pdf_mime, _ = export_publication_figure({**base_payload, "format": "pdf"})
    assert pdf_mime == "application/pdf"
    assert pdf_b.startswith(b"%PDF-")

    png_b, png_mime, _ = export_publication_figure({**base_payload, "format": "png", "dpi": 600})
    assert png_mime == "image/png"
    assert png_b.startswith(b"\x89PNG\r\n\x1a\n")


def test_aiohttp_route_registration_has_no_duplicate_head():
    aiohttp_web = pytest.importorskip("aiohttp.web")
    import sys

    class FakeServer:
        def __init__(self):
            self.routes = aiohttp_web.RouteTableDef()
            self._comfybio_routes_registered = False

    mod = sys.modules.get("__init__")
    if mod is None:
        import importlib
        mod = importlib.import_module("__init__")
    fake = FakeServer()
    mod._register_summary_route(server_instance=fake)
    app = aiohttp_web.Application()
    app.add_routes(fake.routes)  # raises RuntimeError if duplicate HEAD route registered

