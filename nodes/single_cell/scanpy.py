"""Single-cell RNA-seq QC, normalization, doublet detection, batch integration, clustering, and marker ranking with Scanpy.

Python packages: scanpy (inside workflow conda env)
External binary: python
"""

import json
import subprocess
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        parse_python_extra_kwargs,
        require_tool,
        resolve_output_dir,
        resolve_tool_environment,
        run_checked_command,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            parse_python_extra_kwargs,
            require_tool,
            resolve_output_dir,
            resolve_tool_environment,
            run_checked_command,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            parse_python_extra_kwargs,
            require_tool,
            resolve_output_dir,
            resolve_tool_environment,
            run_checked_command,
        )

_H5AD = (".h5ad",)
_GTF = (".gtf", ".gtf.gz", ".gff", ".gff3", ".gff3.gz")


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
import gzip, json, os, re, sys
from pathlib import Path
import anndata as ad
import scanpy as sc

in_raw, out_p, min_g, min_c, max_mt, mt_prefix, gtf_path = sys.argv[1:8]
extra = json.loads(sys.argv[8]) if len(sys.argv) > 8 and sys.argv[8] else {}
in_paths = [Path(x) for x in in_raw.split(",") if x.strip()]
if len(in_paths) == 1:
    adata = sc.read_h5ad(str(in_paths[0]))
    if "sample" not in adata.obs:
        adata.obs["sample"] = in_paths[0].stem
else:
    adatas = [sc.read_h5ad(str(p)) for p in in_paths]
    keys = [p.stem for p in in_paths]
    adata = ad.concat(adatas, label="sample", keys=keys, join="outer", fill_value=0)
    adata.obs_names_make_unique()

gtf_mt_ids = set()
if gtf_path and Path(gtf_path).is_file():
    opener = gzip.open if gtf_path.endswith(".gz") else open
    attr_re = re.compile(r'([A-Za-z0-9_]+)\s+"([^"]*)"|([A-Za-z0-9_]+)=([^;\s]+)')
    with opener(gtf_path, "rt", encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if not ln or ln.startswith("#"):
                continue
            cols = ln.rstrip("\r\n").split("\t")
            if len(cols) < 9:
                continue
            if cols[0].strip().lower() in ("chrm", "mt", "mitochondrion", "m", "chr_mt"):
                for m in attr_re.finditer(cols[8]):
                    k = m.group(1) or m.group(3)
                    v = (m.group(2) if m.group(1) else m.group(4)).strip('"')
                    if k in ("gene_id", "gene_name", "Name") and v:
                        gtf_mt_ids.add(v.split(".", 1)[0])

sym_series = None
for cand_col in ("gene_symbols", "gene_symbol", "gene_name", "feature_name"):
    if cand_col in adata.var:
        sym_series = adata.var[cand_col].astype(str)
        break

if mt_prefix and mt_prefix.lower() != "auto":
    prefixes = tuple(p.strip().upper() for p in mt_prefix.split(",") if p.strip())
else:
    prefixes = ("MT-", "MT.", "MT:")

name_mt = adata.var_names.astype(str).str.upper().str.startswith(prefixes)
if sym_series is not None:
    name_mt = name_mt | sym_series.str.upper().str.startswith(prefixes)
if gtf_mt_ids:
    stripped_var = adata.var_names.astype(str).map(lambda x: x.split(".", 1)[0])
    name_mt = name_mt | stripped_var.isin(gtf_mt_ids)
    if sym_series is not None:
        name_mt = name_mt | sym_series.isin(gtf_mt_ids)

adata.var["mt"] = name_mt
qc_kw = {"qc_vars": ["mt"], "percent_top": extra.get("percent_top", None), "log1p": bool(extra.get("log1p", False)), "inplace": True}
sc.pp.calculate_qc_metrics(adata, **qc_kw)
sc.pp.filter_cells(adata, min_genes=int(min_g))
sc.pp.filter_genes(adata, min_cells=int(min_c))
if "pct_counts_mt" in adata.obs:
    adata = adata[adata.obs["pct_counts_mt"] < float(max_mt), :].copy()
if adata.n_obs == 0 or adata.n_vars == 0:
    raise ValueError(f"ScanpyQC filtered out all cells/genes (shape={adata.shape}); lower min_genes={min_g} or min_cells={min_c}")
adata.write_h5ad(out_p)
try:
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
import json, sys, scanpy as sc
inp, out_p, tgt_sum, n_hvg = sys.argv[1:5]
extra = json.loads(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] else {}
adata = sc.read_h5ad(inp)
norm_kw = {"target_sum": float(tgt_sum)}
if "exclude_highly_expressed" in extra:
    norm_kw["exclude_highly_expressed"] = bool(extra["exclude_highly_expressed"])
if "layer" in extra:
    norm_kw["layer"] = extra["layer"]
sc.pp.normalize_total(adata, **norm_kw)
sc.pp.log1p(adata)
adata.raw = adata
hvg_kw = {"n_top_genes": min(int(n_hvg), max(1, adata.n_vars))}
for k in ("flavor", "batch_key", "span", "subset"):
    if k in extra:
        hvg_kw[k] = extra[k]
if adata.n_vars >= 2 and adata.n_obs >= 2:
    try:
        sc.pp.highly_variable_genes(adata, **hvg_kw)
    except Exception:
        adata.var["highly_variable"] = True
adata.write_h5ad(out_p)
"""

_CLUST_PY = r"""
import json, os, sys
import numpy as np
import scanpy as sc

inp, out_p, out_png, n_pcs, n_nbrs, res = sys.argv[1:7]
extra = json.loads(sys.argv[7]) if len(sys.argv) > 7 and sys.argv[7] else {}
adata = sc.read_h5ad(inp)

if adata.n_obs < 3 or adata.n_vars < 2:
    warn = {
        "status": "WARN",
        "skipped": False,
        "reason": f"Too few cells/genes ({adata.shape}) for PCA+UMAP+Leiden; saved summary scatter.",
    }
    with open(os.path.join(os.path.dirname(out_p), "status.json"), "w", encoding="utf-8") as fh:
        json.dump(warn, fh, indent=2)
    adata.obs["leiden"] = "0"
    adata.write_h5ad(out_p)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.scatter(range(adata.n_obs), np.asarray(adata.X.sum(axis=1)).ravel() if adata.n_obs else [0])
    ax.set_title(f"Small Cohort Summary ({adata.n_obs} cells, {adata.n_vars} genes)")
    fig.savefig(out_png, dpi=150, bbox_inches="tight")
    plt.close(fig)
    sys.exit(0)

eff_pcs = max(2, min(int(n_pcs), adata.n_obs - 1, adata.n_vars - 1))
pca_kw = {"n_comps": eff_pcs}
for k in ("svd_solver", "random_state", "use_highly_variable"):
    if k in extra:
        pca_kw[k] = extra[k]
sc.tl.pca(adata, **pca_kw)
eff_nbrs = max(2, min(int(n_nbrs), adata.n_obs - 1))
nbr_kw = {"n_neighbors": eff_nbrs, "n_pcs": min(eff_pcs, adata.obsm["X_pca"].shape[1])}
for k in ("metric", "use_rep", "random_state"):
    if k in extra:
        nbr_kw[k] = extra[k]
sc.pp.neighbors(adata, **nbr_kw)
umap_kw = {}
for k in ("min_dist", "spread", "random_state"):
    if k in extra:
        umap_kw[k] = extra[k]
sc.tl.umap(adata, **umap_kw)
leiden_kw = {"resolution": float(res)}
for k in ("key_added", "random_state"):
    if k in extra:
        leiden_kw[k] = extra[k]
sc.tl.leiden(adata, **leiden_kw)
color_key = str(leiden_kw.get("key_added", "leiden"))
adata.write_h5ad(out_p)
sc.settings.autoshow = False
fig = sc.pl.umap(adata, color=color_key, show=False, return_fig=True)
fig.savefig(out_png, dpi=150, bbox_inches="tight")
"""

_DOUBLET_PY = r"""
import json, sys
import pandas as pd
import scanpy as sc

inp, out_p, out_csv, out_png, exp_rate, do_filter, batch_key = sys.argv[1:8]
extra = json.loads(sys.argv[8]) if len(sys.argv) > 8 and sys.argv[8] else {}
adata = sc.read_h5ad(inp)

if hasattr(sc.pp, "scrublet"):
    kw = {"expected_doublet_rate": float(exp_rate)}
    if batch_key and batch_key in adata.obs:
        kw["batch_key"] = batch_key
    for k in ("n_prin_comps", "sim_doublet_ratio", "random_state"):
        if k in extra:
            kw[k] = extra[k]
    sc.pp.scrublet(adata, **kw)
else:
    try:
        import scrublet as scr
    except ImportError as exc:
        raise RuntimeError("Neither scanpy.pp.scrublet nor scrublet package is installed in Scanpy env") from exc
    scrub = scr.Scrublet(adata.X, expected_doublet_rate=float(exp_rate))
    scores, preds = scrub.scrub_doublets(n_prin_comps=min(30, max(2, min(adata.shape) - 1)), verbose=False)
    adata.obs["doublet_score"] = scores
    adata.obs["predicted_doublet"] = preds if preds is not None else (scores > 0.25)

df = pd.DataFrame({
    "barcode": adata.obs_names.astype(str),
    "doublet_score": adata.obs["doublet_score"].to_numpy(),
    "predicted_doublet": adata.obs["predicted_doublet"].to_numpy(),
})
df.to_csv(out_csv, index=False)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(5.5, 3.6))
ax.hist(df["doublet_score"].dropna(), bins=30, color="#6366f1", alpha=0.8, edgecolor="#ffffff")
ax.set_xlabel("Doublet Score")
ax.set_ylabel("Cells")
ax.set_title(f"Scrublet Doublet Detection ({int(df['predicted_doublet'].sum())} predicted)")
fig.tight_layout()
fig.savefig(out_png, dpi=150, bbox_inches="tight")
plt.close(fig)

if do_filter.lower() == "true":
    adata = adata[~adata.obs["predicted_doublet"].astype(bool), :].copy()
adata.write_h5ad(out_p)
"""

_INTEGRATE_PY = r"""
import json, sys
import scanpy as sc

inp, out_p, out_png, batch_key, method, n_pcs = sys.argv[1:7]
extra = json.loads(sys.argv[7]) if len(sys.argv) > 7 and sys.argv[7] else {}
adata = sc.read_h5ad(inp)
if batch_key not in adata.obs:
    raise ValueError(f"ScanpyIntegrate: batch_key {batch_key!r} not in adata.obs columns {list(adata.obs.columns)}")
if "X_pca" not in adata.obsm:
    sc.tl.pca(adata, n_comps=max(2, min(int(n_pcs), adata.n_obs - 1, adata.n_vars - 1)))

if method == "harmony":
    try:
        import scanpy.external as sce
        sce.pp.harmony_integrate(adata, key=batch_key, **{k: v for k, v in extra.items() if k in ("max_iter_harmony", "theta")})
        rep = "X_pca_harmony"
    except Exception:
        try:
            import harmonypy
            ho = harmonypy.run_harmony(adata.obsm["X_pca"], adata.obs, batch_key)
            adata.obsm["X_pca_harmony"] = ho.Z_corr.T
            rep = "X_pca_harmony"
        except Exception as exc:
            raise RuntimeError("Harmony integration requires harmonypy installed in the Scanpy env") from exc
    sc.pp.neighbors(adata, use_rep=rep, n_pcs=min(int(n_pcs), adata.obsm[rep].shape[1]))
else:
    try:
        import bbknn
        bbknn.bbknn(adata, batch_key=batch_key)
    except Exception as exc:
        raise RuntimeError("BBKNN integration requires bbknn installed in the Scanpy env") from exc

sc.tl.umap(adata)
adata.write_h5ad(out_p)
sc.settings.autoshow = False
fig = sc.pl.umap(adata, color=batch_key, show=False, return_fig=True)
fig.savefig(out_png, dpi=150, bbox_inches="tight")
"""

_RANK_PY = r"""
import json, os, sys
import numpy as np
import pandas as pd
import scanpy as sc

inp, out_csv, out_png, groupby, method, n_genes = sys.argv[1:7]
extra = json.loads(sys.argv[7]) if len(sys.argv) > 7 and sys.argv[7] else {}
adata = sc.read_h5ad(inp)
if groupby not in adata.obs:
    raise ValueError(f"ScanpyRankGenes: groupby {groupby!r} not in adata.obs columns {list(adata.obs.columns)}")
adata.obs[groupby] = adata.obs[groupby].astype("category")
counts = adata.obs[groupby].value_counts()
valid_groups = counts[counts >= 2]
if len(valid_groups) < 2 or adata.n_vars < 1:
    warn = {
        "status": "WARN",
        "skipped": False,
        "reason": f"Too few clusters with >=2 cells ({counts.to_dict()}) for differential marker testing; exported top expressed features.",
    }
    with open(os.path.join(os.path.dirname(out_csv), "status.json"), "w", encoding="utf-8") as fh:
        json.dump(warn, fh, indent=2)
    top_k = min(int(n_genes), adata.n_vars)
    grp_label = str(adata.obs[groupby].iloc[0]) if adata.n_obs else "0"
    if top_k > 0 and adata.n_obs > 0:
        mean_expr = np.asarray(adata.X.mean(axis=0)).ravel()
        order = np.argsort(mean_expr)[::-1][:top_k]
        top_df = pd.DataFrame({
            "group": grp_label,
            "names": adata.var_names.astype(str)[order],
            "scores": mean_expr[order],
            "logfoldchanges": 0.0,
            "pvals": 1.0,
            "pvals_adj": 1.0,
        })
    else:
        top_df = pd.DataFrame(columns=["group", "names", "scores", "logfoldchanges", "pvals", "pvals_adj"])
    top_df.to_csv(out_csv, index=False)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    plot_df = top_df.head(10).iloc[::-1]
    if len(plot_df):
        ax.barh(plot_df["names"], plot_df["scores"], color="#2563eb", alpha=0.85)
        ax.set_xlabel("Mean Normalized Expression")
    else:
        ax.text(0.5, 0.5, "No features available", ha="center", va="center", transform=ax.transAxes)
    ax.set_title(f"Top Expressed Features ({len(valid_groups)} cluster >=2 cells)")
    fig.tight_layout()
    fig.savefig(out_png, dpi=150, bbox_inches="tight")
    plt.close(fig)
    sys.exit(0)

if len(valid_groups) < len(counts):
    adata = adata[adata.obs[groupby].isin(valid_groups.index), :].copy()
    adata.obs[groupby] = adata.obs[groupby].cat.remove_unused_categories()

eff_genes = min(int(n_genes), adata.n_vars)
kw = {"groupby": groupby, "method": method, "n_genes": eff_genes}
for k in ("use_raw", "corr_method", "pts"):
    if k in extra:
        kw[k] = extra[k]
sc.tl.rank_genes_groups(adata, **kw)
df = sc.get.rank_genes_groups_df(adata, group=None)
df.to_csv(out_csv, index=False)
sc.settings.autoshow = False
try:
    fig = sc.pl.rank_genes_groups_dotplot(adata, n_genes=min(5, eff_genes), show=False, return_fig=True)
    if hasattr(fig, "savefig"):
        fig.savefig(out_png, dpi=150, bbox_inches="tight")
    else:
        import matplotlib.pyplot as plt
        plt.savefig(out_png, dpi=150, bbox_inches="tight")
except Exception:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    top_df = df.head(10).iloc[::-1]
    if len(top_df) and "scores" in top_df:
        ax.barh(top_df["names"].astype(str), top_df["scores"], color="#2563eb", alpha=0.85)
    ax.set_title(f"Top Ranked Markers ({groupby})")
    fig.tight_layout()
    fig.savefig(out_png, dpi=150, bbox_inches="tight")
    plt.close(fig)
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
                "mt_prefix": ("STRING", {"default": "auto"}),
                "gtf_file": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, min_genes=200, min_cells=3, max_pct_mt=20.0, mt_prefix="auto", gtf_file="", output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inps = discover_files(h5ad_file, "h5ad_file", _H5AD)
        gtf = str(discover_files(gtf_file, "gtf_file", _GTF)[0]) if str(gtf_file).strip() else ""
        extra_kw = parse_python_extra_kwargs(extra_command, {"percent_top", "log1p"})
        exe = _resolve_scanpy()
        out = resolve_output_dir(output_dir, "ScanpyQC")
        script = out / "scanpy_qc.py"
        script.write_text(_QC_PY, encoding="utf-8")
        dest = out / f"{inps[0].stem}.qc.h5ad"
        run_checked_command(
            [
                exe,
                str(script),
                ",".join(str(p) for p in inps),
                str(dest),
                str(min_genes),
                str(min_cells),
                str(max_pct_mt),
                str(mt_prefix or "auto"),
                gtf,
                json.dumps(extra_kw),
            ],
            out,
            "scanpy qc",
            expected=[dest],
        )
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
        extra_kw = parse_python_extra_kwargs(extra_command, {"flavor", "batch_key", "layer", "span", "subset", "exclude_highly_expressed"})
        exe = _resolve_scanpy()
        out = resolve_output_dir(output_dir, "ScanpyNormalize")
        script = out / "scanpy_norm.py"
        script.write_text(_NORM_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.norm.h5ad"
        run_checked_command([exe, str(script), str(inp), str(dest), str(target_sum), str(n_top_genes), json.dumps(extra_kw)], out, "scanpy normalize", expected=[dest])
        return (str(dest),)


class ScanpyDoubletDetect:
    """Detect potential doublets using Scrublet and export per-barcode scores + histogram."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("doublet_h5ad", "doublet_scores_csv", "doublet_hist_png")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"h5ad_file": ("STRING", {"default": ""})},
            "optional": {
                "expected_doublet_rate": ("FLOAT", {"default": 0.06, "min": 0.001, "max": 0.5}),
                "filter_doublets": ("BOOLEAN", {"default": False}),
                "batch_key": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, expected_doublet_rate=0.06, filter_doublets=False, batch_key="", output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        extra_kw = parse_python_extra_kwargs(extra_command, {"n_prin_comps", "sim_doublet_ratio", "random_state"})
        exe = _resolve_scanpy()
        out = resolve_output_dir(output_dir, "ScanpyDoubletDetect")
        script = out / "scanpy_doublets.py"
        script.write_text(_DOUBLET_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.doublets.h5ad"
        csv_out = out / "doublet_scores.csv"
        png_out = out / "doublet_scores.png"
        run_checked_command(
            [exe, str(script), str(inp), str(dest), str(csv_out), str(png_out), str(expected_doublet_rate), str(bool(filter_doublets)), batch_key, json.dumps(extra_kw)],
            out,
            "scanpy doublet detect",
            expected=[dest, csv_out],
        )
        return str(dest), str(csv_out), (str(png_out) if png_out.is_file() else "")


class ScanpyIntegrate:
    """Correct single-cell batch effects using Harmony or BBKNN and recompute UMAP."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("integrated_h5ad", "integrated_umap_png")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"h5ad_file": ("STRING", {"default": ""})},
            "optional": {
                "batch_key": ("STRING", {"default": "sample"}),
                "method": (["harmony", "bbknn"], {"default": "harmony"}),
                "n_pcs": ("INT", {"default": 30, "min": 2, "max": 100}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, batch_key="sample", method="harmony", n_pcs=30, output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        extra_kw = parse_python_extra_kwargs(extra_command, {"max_iter_harmony", "theta"})
        exe = _resolve_scanpy()
        out = resolve_output_dir(output_dir, "ScanpyIntegrate")
        script = out / "scanpy_integrate.py"
        script.write_text(_INTEGRATE_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.{method}.h5ad"
        png = out / f"{inp.stem}.{method}_umap.png"
        run_checked_command(
            [exe, str(script), str(inp), str(dest), str(png), batch_key, method, str(n_pcs), json.dumps(extra_kw)],
            out,
            f"scanpy integrate ({method})",
            expected=[dest],
        )
        return str(dest), (str(png) if png.is_file() else "")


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
        extra_kw = parse_python_extra_kwargs(
            extra_command,
            {"svd_solver", "random_state", "use_highly_variable", "metric", "use_rep", "min_dist", "spread", "key_added"},
        )
        exe = _resolve_scanpy(need_leiden=True)
        out = resolve_output_dir(output_dir, "ScanpyCluster")
        script = out / "scanpy_cluster.py"
        script.write_text(_CLUST_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.clustered.h5ad"
        png = out / f"{inp.stem}.umap.png"
        run_checked_command([exe, str(script), str(inp), str(dest), str(png), str(n_pcs), str(n_neighbors), str(resolution), json.dumps(extra_kw)], out, "scanpy cluster", expected=[dest, png])
        return str(dest), str(png)


class ScanpyRankGenes:
    """Rank cluster-specific marker genes (`sc.tl.rank_genes_groups`) and export CSV + DotPlot PNG."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("markers_csv", "marker_dotplot_png")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"h5ad_file": ("STRING", {"default": ""})},
            "optional": {
                "groupby": ("STRING", {"default": "leiden"}),
                "method": (["wilcoxon", "t-test", "logreg"], {"default": "wilcoxon"}),
                "n_genes": ("INT", {"default": 25, "min": 1, "max": 500}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, groupby="leiden", method="wilcoxon", n_genes=25, output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        extra_kw = parse_python_extra_kwargs(extra_command, {"use_raw", "corr_method", "pts"})
        exe = _resolve_scanpy()
        out = resolve_output_dir(output_dir, "ScanpyRankGenes")
        script = out / "scanpy_rank_genes.py"
        script.write_text(_RANK_PY, encoding="utf-8")
        csv_out = out / "cluster_markers.csv"
        png_out = out / "marker_dotplot.png"
        run_checked_command(
            [exe, str(script), str(inp), str(csv_out), str(png_out), groupby, method, str(n_genes), json.dumps(extra_kw)],
            out,
            "scanpy rank genes",
            expected=[csv_out],
        )
        return str(csv_out), (str(png_out) if png_out.is_file() else "")


NODE_CLASS_MAPPINGS = {
    "ScanpyQC": ScanpyQC,
    "ScanpyNormalize": ScanpyNormalize,
    "ScanpyDoubletDetect": ScanpyDoubletDetect,
    "ScanpyIntegrate": ScanpyIntegrate,
    "ScanpyCluster": ScanpyCluster,
    "ScanpyRankGenes": ScanpyRankGenes,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ScanpyQC": "Scanpy: Single-Cell QC & Filter",
    "ScanpyNormalize": "Scanpy: Normalize & HVGs",
    "ScanpyDoubletDetect": "Scanpy: Doublet Detection (Scrublet)",
    "ScanpyIntegrate": "Scanpy: Batch Integration (Harmony/BBKNN)",
    "ScanpyCluster": "Scanpy: PCA, UMAP & Leiden Clustering",
    "ScanpyRankGenes": "Scanpy: Rank Cluster Marker Genes",
}
