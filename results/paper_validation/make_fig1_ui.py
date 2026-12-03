#!/usr/bin/env python3
"""Generate publication-ready Figure 1 composite from lossless UI screenshots."""

from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image


def _load_rgb(path: Path) -> Image.Image:
    im = Image.open(path)
    if im.mode == "RGBA":
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[3])
        return bg
    return im.convert("RGB")


def main() -> None:
    repo = Path(__file__).resolve().parents[2]
    src_a = repo / "figures" / "source" / "fig1a_rnaseq_workflow.png"
    src_b = repo / "figures" / "source" / "fig1b_all_results_modal.png"
    out_png = repo / "figures" / "fig1_comfybio_interface.png"
    out_pdf = repo / "figures" / "fig1_comfybio_interface.pdf"

    img_a = _load_rgb(src_a)
    img_b = _load_rgb(src_b)

    fig_w = 6.60  # inches (167.6 mm, OUP Bioinformatics 2-column figure width; keeps fig_h <= 6.30 in)
    margin_x = 0.06
    panel_w = fig_w - 2 * margin_x

    w_a, h_a_px = img_a.size
    w_b, h_b_px = img_b.size
    panel_h_a = panel_w * (h_a_px / w_a)
    panel_h_b = panel_w * (h_b_px / w_b)

    top_margin = 0.22
    gap_ab = 0.22
    bottom_margin = 0.05

    fig_h = top_margin + panel_h_a + gap_ab + panel_h_b + bottom_margin

    fig = plt.figure(figsize=(fig_w, fig_h), dpi=400, facecolor="#FFFFFF")
    fig.patch.set_facecolor("#FFFFFF")

    def _add_panel(img: Image.Image, y_bottom_in: float, panel_h_in: float, letter: str, subtitle: str) -> None:
        ax = fig.add_axes([
            margin_x / fig_w,
            y_bottom_in / fig_h,
            panel_w / fig_w,
            panel_h_in / fig_h,
        ])
        ax.imshow(img, interpolation="lanczos")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#CBD5E1")
            spine.set_linewidth(0.8)

        label_y = (y_bottom_in + panel_h_in + 0.05) / fig_h
        fig.text(
            margin_x / fig_w,
            label_y,
            letter,
            fontsize=12,
            fontweight="bold",
            color="#0F172A",
            va="bottom",
            ha="left",
            family="sans-serif",
        )
        fig.text(
            (margin_x + 0.20) / fig_w,
            label_y + 0.002,
            subtitle,
            fontsize=8.6,
            fontweight="normal",
            color="#334155",
            va="bottom",
            ha="left",
            family="sans-serif",
        )

    y_b = bottom_margin
    y_a = bottom_margin + panel_h_b + gap_ab

    _add_panel(
        img_a,
        y_a,
        panel_h_a,
        "A",
        "ComfyBIO visual workflow canvas (nfcore_rnaseq template: 5 nodes across 4 stage groups)",
    )
    _add_panel(
        img_b,
        y_b,
        panel_h_b,
        "B",
        "Unified All Results & MultiQC Overview modal (nfcore_rnaseq: Salmon + DESeq2, 4 samples)",
    )

    out_tif = repo / "figures" / "fig1_comfybio_interface.tif"
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=400, facecolor="#FFFFFF")
    fig.savefig(out_pdf, dpi=400, facecolor="#FFFFFF")
    plt.close(fig)
    with Image.open(out_png) as tif_src:
        tif_src.convert("RGB").save(out_tif, format="TIFF", compression="tiff_lzw", dpi=(400, 400))
    print(
        f"Saved {out_png} ({out_png.stat().st_size:,} B, {fig_w:.2f}x{fig_h:.2f} in @400dpi), "
        f"{out_pdf} ({out_pdf.stat().st_size:,} B), and {out_tif} ({out_tif.stat().st_size:,} B)"
    )


if __name__ == "__main__":
    main()
