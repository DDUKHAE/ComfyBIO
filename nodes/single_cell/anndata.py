"""Inspect AnnData (.h5ad) single-cell datasets using Python in the workflow Conda environment.

Python packages: anndata (inside workflow conda env)
External binary: python
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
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
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )

_H5AD = (".h5ad",)

_PY = r"""
import json, sys
import anndata as ad
inp, out_h5ad, out_json = sys.argv[1:4]
adata = ad.read_h5ad(inp)
summary = {
    "n_obs": int(adata.n_obs),
    "n_vars": int(adata.n_vars),
    "obs_columns": list(map(str, adata.obs.columns)),
    "var_columns": list(map(str, adata.var.columns)),
    "layers": list(map(str, adata.layers.keys())),
    "obsm": list(map(str, adata.obsm.keys())),
}
with open(out_json, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
adata.write_h5ad(out_h5ad)
"""


class AnnDataInspect:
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
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, h5ad_file, output_dir="", extra_command=""):
        check_input_format(h5ad_file, "h5ad_file", _H5AD)
        inp = discover_files(h5ad_file, "h5ad_file", _H5AD)[0]
        exe = require_tool("python", "anndata")
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "AnnDataInspect")
        script = out / "inspect_h5ad.py"
        script.write_text(_PY, encoding="utf-8")
        out_h5ad = out / inp.name
        summary_json = out / f"{inp.stem}.summary.json"
        run_checked_command([exe, str(script), str(inp), str(out_h5ad), str(summary_json)], out, "anndata inspect", expected=[out_h5ad, summary_json])
        return str(out_h5ad), str(summary_json)


NODE_CLASS_MAPPINGS = {"AnnDataInspect": AnnDataInspect}
NODE_DISPLAY_NAME_MAPPINGS = {"AnnDataInspect": "AnnData: Inspect H5AD Dataset"}
