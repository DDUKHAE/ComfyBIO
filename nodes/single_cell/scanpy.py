"""Single-cell RNA-seq QC, normalization, HVG selection, clustering, and UMAP with Scanpy.

Python packages: scanpy (inside workflow conda env)
External binary: python
"""

import subprocess
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        resolve_tool_environment,
        run_checked_command,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_tool_environment,
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_tool_environment,
            run_checked_command,
            safe_extra_tokens,
        )

_H5AD = (".h5ad",)


def _has_scanpy(exe: str, need_leiden: bool = False) -> bool:
    if not exe:
        return False
    if not Path(exe).is_file():
        return True
    code = "import scanpy, leidenalg, igraph" if need_leiden else "import scanpy"
    try:
        return subprocess.run([exe, "-c", code], capture_output=True, text=True, timeout=15).returncode == 0
    except OSError:
        return False


def _resolve_scanpy(need_leiden: bool = False) -> str:
    exe = require_tool("python", "scanpy")
    if _has_scanpy(exe, need_leiden=need_leiden):
        return exe
    for env_name in ("nfcore_scrnaseq", "single_cell_rna"):
        try:
            cand = resolve_tool_environment("python", requested_env=env_name)[1]
        except (EnvironmentError, FileNotFoundError):
            continue
        if _has_scanpy(cand, need_leiden=need_leiden):
            return cand
    return exe

_QC_PY = r"""
import sys, scanpy as sc
inp, out_p, min_g, min_c, max_mt = sys.argv[1:6]
adata = sc.read_h5ad(inp)
adata.var["mt"] = adata.var_names.str.upper().str.startswith(("MT-", "MT."))
sc.pp.calculate_qc_metrics(adata, qc_vars=["mt"], percent_top=None, log1p=False, inplace=True)
sc.pp.filter_cells(adata, min_genes=int(min_g))
sc.pp.filter_genes(adata, min_cells=int(min_c))
if "pct_counts_mt" in adata.obs:
    adata = adata[adata.obs["pct_counts_mt"] < float(max_mt), :].copy()
if adata.n_obs == 0 or adata.n_vars == 0:
    raise ValueError(f"ScanpyQC filtered out all cells/genes (shape={adata.shape}); lower min_genes={min_g} or min_cells={min_c}")
adata.write_h5ad(out_p)
try:
    import os
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    metrics = [
        ("n_genes_by_counts", "Detected Genes / Cell", float(min_g), "#2563eb"),
        ("total_counts", "Total UMI Counts", None, "#10b981"),
        ("pct_counts_mt", "Mitochondrial %", float(max_mt), "#f59e0b"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.6))
    for ax, (col, label, cutoff, colr) in zip(axes, metrics):
        vals = np.asarray(adata.obs[col].dropna(), dtype=float) if col in adata.obs else np.asarray([], dtype=float)
        if vals.size >= 3 and np.nanstd(vals) > 0:
            parts = ax.violinplot(vals, showmedians=True, showextrema=True)
            for pc in parts["bodies"]:
                pc.set_facecolor(colr)
                pc.set_alpha(0.45)
        elif vals.size >= 1:
            rng = np.random.default_rng(0)
            ax.scatter(np.ones_like(vals) + rng.uniform(-0.08, 0.08, size=vals.size), vals, color=colr, s=16, alpha=0.8)
        if cutoff is not None:
            ax.axhline(cutoff, color="#ef4444", linestyle="--", linewidth=1.1, label=f"cutoff={cutoff:g}")
            ax.legend(fontsize=8, frameon=False)
        ax.set_title(label, fontsize=10, fontweight="bold")
        ax.set_xticks([])
        ax.grid(axis="y", linestyle=":", alpha=0.45)
    fig.suptitle(f"Scanpy QC Metrics ({adata.n_obs} cells, {adata.n_vars} genes)", fontsize=11.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(os.path.dirname(out_p), "scanpy_qc_metrics.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
except Exception:
    pass
"""

_NORM_PY = r"""
import sys, scanpy as sc
inp, out_p, tgt_sum, n_hvg = sys.argv[1:5]
adata = sc.read_h5ad(inp)
sc.pp.normalize_total(adata, target_sum=float(tgt_sum))
sc.pp.log1p(adata)
adata.raw = adata
sc.pp.highly_variable_genes(adata, n_top_genes=min(int(n_hvg), adata.n_vars))
adata.write_h5ad(out_p)
"""

_CLUST_PY = r"""
import sys, scanpy as sc
inp, out_p, out_png, n_pcs, n_nbrs, res = sys.argv[1:7]
adata = sc.read_h5ad(inp)
sc.tl.pca(adata, n_comps=min(int(n_pcs), max(2, min(adata.shape) - 1)))
sc.pp.neighbors(adata, n_neighbors=int(n_nbrs), n_pcs=min(int(n_pcs), adata.obsm["X_pca"].shape[1]))
sc.tl.umap(adata)
sc.tl.leiden(adata, resolution=float(res))
adata.write_h5ad(out_p)
sc.settings.autoshow = False
fig = sc.pl.umap(adata, color="leiden", show=False, return_fig=True)
fig.savefig(out_png, dpi=150, bbox_inches="tight")
"""


class ScanpyQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("qc_h5ad",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"h5ad_file": ("STRING", {"default": ""})},
            "optional": {
                "min_genes": ("INT", {"default": 200, "min": 1, "max": 5000}),
                "min_cells": ("INT", {"default": 3, "min": 1, "max": 1000}),
                "max_pct_mt": ("FLOAT", {"default": 20.0, "min": 1.0, "max": 100.0}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, min_genes=200, min_cells=3, max_pct_mt=20.0, output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        exe = _resolve_scanpy()
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "ScanpyQC")
        script = out / "scanpy_qc.py"
        script.write_text(_QC_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.qc.h5ad"
        run_checked_command([exe, str(script), str(inp), str(dest), str(min_genes), str(min_cells), str(max_pct_mt)], out, "scanpy qc", expected=[dest])
        return (str(dest),)


class ScanpyNormalize:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("norm_h5ad",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"h5ad_file": ("STRING", {"default": ""})},
            "optional": {
                "target_sum": ("FLOAT", {"default": 10000.0, "min": 100.0, "max": 1000000.0}),
                "n_top_genes": ("INT", {"default": 2000, "min": 50, "max": 10000}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, target_sum=10000.0, n_top_genes=2000, output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        exe = _resolve_scanpy()
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "ScanpyNormalize")
        script = out / "scanpy_norm.py"
        script.write_text(_NORM_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.norm.h5ad"
        run_checked_command([exe, str(script), str(inp), str(dest), str(target_sum), str(n_top_genes)], out, "scanpy normalize", expected=[dest])
        return (str(dest),)


class ScanpyCluster:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("clustered_h5ad", "umap_png")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"h5ad_file": ("STRING", {"default": ""})},
            "optional": {
                "n_pcs": ("INT", {"default": 30, "min": 2, "max": 100}),
                "n_neighbors": ("INT", {"default": 15, "min": 2, "max": 100}),
                "resolution": ("FLOAT", {"default": 0.5, "min": 0.05, "max": 5.0}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, n_pcs=30, n_neighbors=15, resolution=0.5, output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        exe = _resolve_scanpy(need_leiden=True)
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "ScanpyCluster")
        script = out / "scanpy_cluster.py"
        script.write_text(_CLUST_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.clustered.h5ad"
        png = out / f"{inp.stem}.umap.png"
        run_checked_command([exe, str(script), str(inp), str(dest), str(png), str(n_pcs), str(n_neighbors), str(resolution)], out, "scanpy cluster", expected=[dest, png])
        return str(dest), str(png)


NODE_CLASS_MAPPINGS = {
    "ScanpyQC": ScanpyQC,
    "ScanpyNormalize": ScanpyNormalize,
    "ScanpyCluster": ScanpyCluster,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ScanpyQC": "Scanpy: Single-Cell QC & Filter",
    "ScanpyNormalize": "Scanpy: Normalize & HVGs",
    "ScanpyCluster": "Scanpy: PCA, UMAP & Leiden Clustering",
}
