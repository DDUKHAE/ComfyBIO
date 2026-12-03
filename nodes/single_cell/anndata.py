"""Inspect AnnData (.h5ad) datasets and convert single-cell matrices (alevin-fry, IsoQuant, 10x, TSV) to .h5ad.

Python packages: anndata (inside workflow conda env)
External binary: python
"""

import json
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        run_checked_command,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
        )

_H5AD = (".h5ad",)
_TSV = (".tsv", ".txt", ".tab", ".csv", ".tsv.gz", ".csv.gz")

_INSPECT_PY = r"""
import json, sys
import anndata as ad
inp, out_json = sys.argv[1:3]
adata = ad.read_h5ad(inp, backed="r")
try:
    summary = {
        "n_obs": int(adata.n_obs),
        "n_vars": int(adata.n_vars),
        "obs_columns": list(map(str, adata.obs.columns)),
        "var_columns": list(map(str, adata.var.columns)),
        "layers": list(map(str, adata.layers.keys())),
        "obsm": list(map(str, adata.obsm.keys())),
    }
finally:
    if getattr(adata, "file", None) is not None:
        adata.file.close()
with open(out_json, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
"""

_ALEVIN_PY = r"""
import csv, os, sys
from pathlib import Path
import anndata as ad
import pandas as pd
import scipy.io
import scipy.sparse as sp

inputs_arg, t2g_arg, out_h5ad = sys.argv[1:4]
quant_dirs = [Path(p) for p in inputs_arg.split(",") if p.strip()]

t2g_map = {}
if t2g_arg and Path(t2g_arg).is_file():
    with open(t2g_arg, "r", encoding="utf-8", errors="replace") as fh:
        for row in csv.reader(fh, delimiter="\t"):
            if len(row) >= 2:
                t2g_map[row[0]] = row[1]

adatas = []
sample_keys = []
for qdir in quant_dirs:
    sub = qdir / "alevin" if (qdir / "alevin" / "quants_mat.mtx").is_file() else qdir
    mtx_file = sub / "quants_mat.mtx"
    if not mtx_file.is_file():
        hits = sorted(qdir.rglob("quants_mat.mtx"))
        if not hits:
            raise FileNotFoundError(f"quants_mat.mtx not found in {qdir}")
        mtx_file = hits[0]
        sub = mtx_file.parent
    rows_file = sub / "quants_mat_rows.txt"
    cols_file = sub / "quants_mat_cols.txt"
    if not rows_file.is_file() or not cols_file.is_file():
        raise FileNotFoundError(f"Missing quants_mat_rows.txt or quants_mat_cols.txt next to {mtx_file}")
    mat = scipy.io.mmread(str(mtx_file))
    if not sp.issparse(mat):
        mat = sp.csr_matrix(mat)
    else:
        mat = mat.tocsr()
    barcodes = [ln.strip() for ln in rows_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    genes = [ln.strip().split("\t")[0] for ln in cols_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if mat.shape != (len(barcodes), len(genes)):
        if mat.shape == (len(genes), len(barcodes)):
            mat = mat.T.tocsr()
        else:
            raise ValueError(f"Matrix shape {mat.shape} disagrees with barcodes={len(barcodes)}, genes={len(genes)}")
    obs = pd.DataFrame(index=pd.Index(barcodes, name="barcode"))
    var = pd.DataFrame(index=pd.Index(genes, name="gene_id"))
    if t2g_map:
        var["gene_symbol"] = [t2g_map.get(g, g) for g in genes]
    a = ad.AnnData(X=mat, obs=obs, var=var)
    a.var_names_make_unique()
    a.obs_names_make_unique()
    adatas.append(a)
    sample_keys.append(qdir.name or f"sample_{len(sample_keys) + 1}")

if len(adatas) == 1:
    combined = adatas[0]
    combined.obs["sample"] = sample_keys[0]
else:
    combined = ad.concat(adatas, label="sample", keys=sample_keys, join="outer", fill_value=0)
combined.obs_names_make_unique()
combined.write_h5ad(out_h5ad)
"""

_MATRIX_PY = r"""
import gzip, re, sys
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
import scipy.io
import scipy.sparse as sp

inp_raw, out_h5ad = sys.argv[1:3]
paths = [Path(p) for p in inp_raw.split(",") if p.strip()]


def _load_isoquant_barcodes(base_dir: Path):
    read_tables = sorted(
        list(base_dir.rglob("*transcript_model_reads.tsv.gz"))
        + list(base_dir.rglob("*read_assignments.tsv.gz"))
    )
    if not read_tables:
        return None
    tbl = read_tables[0]
    pairs = {}
    barcodes_set = set()
    tx_set = set()
    opener = gzip.open if str(tbl).endswith(".gz") else open
    with opener(tbl, "rt", encoding="utf-8", errors="replace") as fh:
        header = None
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            cols = line.rstrip("\r\n").split("\t")
            if header is None and ("read_id" in cols[0] or "transcript" in line.lower()):
                header = cols
                continue
            if len(cols) < 2:
                continue
            rid = cols[0].strip()
            tid = cols[1].strip()
            if not tid or tid in (".", "*", "NA", "unassigned"):
                continue
            # UMI-tools puts `<read_name>_<CB>` or `<read_name>_<CB>_<UMI>`
            parts = rid.rsplit("_", 2)
            if len(parts) >= 2 and re.fullmatch(r"[ACGTNacgtn]{6,32}", parts[-1]):
                cb = parts[-2] if (len(parts) == 3 and re.fullmatch(r"[ACGTNacgtn]{4,24}", parts[-2])) else parts[-1]
            else:
                continue
            barcodes_set.add(cb)
            tx_set.add(tid)
            pairs[(cb, tid)] = pairs.get((cb, tid), 0) + 1
    if len(barcodes_set) < 2 or len(tx_set) < 1:
        return None
    barcodes = sorted(barcodes_set)
    txs = sorted(tx_set)
    b_idx = {b: i for i, b in enumerate(barcodes)}
    t_idx = {t: i for i, t in enumerate(txs)}
    rows = [b_idx[b] for (b, _t) in pairs]
    cols = [t_idx[t] for (_b, t) in pairs]
    vals = [v for v in pairs.values()]
    mat = sp.csr_matrix((vals, (rows, cols)), shape=(len(barcodes), len(txs)), dtype=np.float32)
    return ad.AnnData(X=mat, obs=pd.DataFrame(index=barcodes), var=pd.DataFrame(index=txs))


def _load_one(p: Path) -> ad.AnnData:
    if p.is_dir():
        mtx = sorted(list(p.glob("matrix.mtx*")) + list(p.rglob("matrix.mtx*")))
        if mtx:
            mfile = mtx[0]
            mdir = mfile.parent
            mat = scipy.io.mmread(str(mfile))
            mat = mat.T.tocsr() if not sp.issparse(mat) else mat.T.tocsr()
            bfile = next(mdir.glob("barcodes.tsv*"))
            ffile = next(list(mdir.glob("features.tsv*")) + list(mdir.glob("genes.tsv*")))
            op_b = gzip.open if str(bfile).endswith(".gz") else open
            op_f = gzip.open if str(ffile).endswith(".gz") else open
            with op_b(bfile, "rt") as fb:
                bcs = [x.strip().split("\t")[0] for x in fb if x.strip()]
            with op_f(ffile, "rt") as ff:
                feats = [x.strip().split("\t")[0] for x in ff if x.strip()]
            a = ad.AnnData(X=mat, obs=pd.DataFrame(index=bcs), var=pd.DataFrame(index=feats))
            a.var_names_make_unique()
            return a
        iso_cb = _load_isoquant_barcodes(p)
        if iso_cb is not None:
            return iso_cb
        tsvs = sorted(list(p.rglob("*transcript_counts.tsv")) + list(p.rglob("*gene_counts.tsv")) + list(p.rglob("*.tsv")))
        if not tsvs:
            raise FileNotFoundError(f"No counts matrix found in {p}")
        p = tsvs[0]

    # Check if sibling IsoQuant per-read barcode assignments exist next to TSV
    iso_cb = _load_isoquant_barcodes(p.parent)
    if iso_cb is not None:
        return iso_cb

    sep = "," if str(p).lower().endswith((".csv", ".csv.gz")) else "\t"
    df = pd.read_csv(p, sep=sep, index_col=0, comment="#")
    df = df.select_dtypes(include=[np.number])
    if df.empty:
        raise ValueError(f"No numeric count columns in {p}")
    # Standard gene x cell/sample orientation -> transpose so obs=cells/samples, var=genes/transcripts
    tdf = df.T
    mat = sp.csr_matrix(tdf.to_numpy(dtype=np.float32))
    a = ad.AnnData(X=mat, obs=pd.DataFrame(index=tdf.index.astype(str)), var=pd.DataFrame(index=tdf.columns.astype(str)))
    a.var_names_make_unique()
    a.obs_names_make_unique()
    return a


adatas = []
keys = []
for p in paths:
    adatas.append(_load_one(p))
    keys.append(p.stem or f"sample_{len(keys) + 1}")

combined = adatas[0] if len(adatas) == 1 else ad.concat(adatas, label="sample", keys=keys, join="outer", fill_value=0)
if "sample" not in combined.obs:
    combined.obs["sample"] = keys[0]
combined.write_h5ad(out_h5ad)
"""


class AnnDataInspect:
    """Zero-copy AnnData (.h5ad) metadata inspector using backed='r'."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("h5ad_file", "summary_json")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"h5ad_file": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, h5ad_file, output_dir=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        exe = require_tool("python", "anndata")
        out = resolve_output_dir(output_dir, "AnnDataInspect")
        script = out / "inspect_h5ad.py"
        script.write_text(_INSPECT_PY, encoding="utf-8")
        summary_json = out / f"{inp.stem}.summary.json"
        run_checked_command(
            [exe, str(script), str(inp), str(summary_json)],
            out,
            "anndata inspect",
            expected=[summary_json],
        )
        return str(inp), str(summary_json)


class AlevinFryToH5ad:
    """Convert Simpleaf / alevin-fry quant_dir (quants_mat.mtx) into Scanpy-ready .h5ad."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("h5ad_file",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"af_quant_dir": ("STRING", {"default": ""})},
            "optional": {
                "t2g_tsv": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, af_quant_dir, t2g_tsv="", output_dir=""):
        raw = str(af_quant_dir or "").strip()
        if not raw:
            raise ValueError("af_quant_dir cannot be empty")
        dirs = [Path(x.strip()).expanduser().resolve() for x in raw.split(",") if x.strip()]
        for d in dirs:
            if not d.exists():
                raise FileNotFoundError(f"af_quant_dir not found: {d}")
        t2g = str(discover_files(t2g_tsv, "t2g_tsv", _TSV)[0]) if str(t2g_tsv).strip() else ""
        exe = require_tool("python", "anndata")
        out = resolve_output_dir(output_dir, "AlevinFryToH5ad")
        script = out / "alevin_to_h5ad.py"
        script.write_text(_ALEVIN_PY, encoding="utf-8")
        dest = out / "alevin_fry.h5ad"
        run_checked_command(
            [exe, str(script), ",".join(str(d) for d in dirs), t2g, str(dest)],
            out,
            "alevin-fry to h5ad",
            expected=[dest],
        )
        return (str(dest),)


class CountsMatrixToH5ad:
    """Convert IsoQuant transcript counts, 10x MTX dir, or TSV/CSV count matrix to .h5ad."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("h5ad_file",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"counts_input": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, counts_input, output_dir=""):
        raw = str(counts_input or "").strip()
        if not raw:
            raise ValueError("counts_input cannot be empty")
        items = [Path(x.strip()).expanduser().resolve() for x in raw.split(",") if x.strip()]
        for p in items:
            if not p.exists():
                raise FileNotFoundError(f"counts_input not found: {p}")
        exe = require_tool("python", "anndata")
        out = resolve_output_dir(output_dir, "CountsMatrixToH5ad")
        script = out / "counts_to_h5ad.py"
        script.write_text(_MATRIX_PY, encoding="utf-8")
        dest = out / "counts_matrix.h5ad"
        run_checked_command(
            [exe, str(script), ",".join(str(p) for p in items), str(dest)],
            out,
            "counts matrix to h5ad",
            expected=[dest],
        )
        return (str(dest),)


NODE_CLASS_MAPPINGS = {
    "AnnDataInspect": AnnDataInspect,
    "AlevinFryToH5ad": AlevinFryToH5ad,
    "CountsMatrixToH5ad": CountsMatrixToH5ad,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "AnnDataInspect": "AnnData: Inspect H5AD Dataset",
    "AlevinFryToH5ad": "alevin-fry: Convert Quant to H5AD",
    "CountsMatrixToH5ad": "Counts Matrix / IsoQuant: Convert to H5AD",
}
