"""Ambient RNA removal from single-cell count matrices with CellBender.

Python packages: none
External binary: cellbender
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

_INP = (".h5", ".h5ad", ".mtx")


class CellBenderRemoveBackground:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("filtered_h5", "report_html")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"raw_matrix": ("STRING", {"default": ""})},
            "optional": {
                "epochs": ("INT", {"default": 150, "min": 1, "max": 500}),
                "fpr": ("FLOAT", {"default": 0.01, "min": 0.0, "max": 0.5}),
                "cpu_threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, raw_matrix, epochs=150, fpr=0.01, cpu_threads=4, output_dir="", extra_command=""):
        check_input_format(raw_matrix, "raw_matrix", _INP)
        p = Path(raw_matrix.strip()).expanduser().resolve()
        inp = str(p if p.is_dir() else discover_files(raw_matrix, "raw_matrix", _INP)[0])
        exe = require_tool("cellbender", "cellbender")
        extra = safe_extra_tokens(extra_command, {"--input", "--output"})
        out = resolve_output_dir(output_dir, "CellBenderRemoveBackground")
        out_h5 = out / "cellbender_out.h5"
        filtered = out / "cellbender_out_filtered.h5"
        html = out / "cellbender_out_report.html"
        argv = [exe, "remove-background", "--input", inp, "--output", str(out_h5),
                "--epochs", str(epochs), "--fpr", str(fpr), "--cpu-threads", str(cpu_threads), *extra]
        run_checked_command(argv, out, "cellbender remove-background", expected=[out_h5])
        return str(filtered if filtered.exists() else out_h5), (str(html) if html.exists() else "")


NODE_CLASS_MAPPINGS = {"CellBenderRemoveBackground": CellBenderRemoveBackground}
NODE_DISPLAY_NAME_MAPPINGS = {"CellBenderRemoveBackground": "CellBender: Remove Ambient RNA"}
