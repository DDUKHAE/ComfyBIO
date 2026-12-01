"""Aggregate bioinformatics logs and QC reports into a single MultiQC report.

Python packages: none
External binary: multiqc
"""

from pathlib import Path

try:
    from ..common import (
        require_tool,
        resolve_output_dir,
        run_checked_command,
        safe_extra_tokens,
        split_paths,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
            split_paths,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
            split_paths,
        )


class MultiQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_html", "data_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_paths": ("STRING", {"default": ""})},
            "optional": {
                "title": ("STRING", {"default": "ComfyBIO MultiQC Report"}),
                "force": ("BOOLEAN", {"default": True}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_paths, title="ComfyBIO MultiQC Report", force=True, output_dir="", extra_command=""):
        paths = split_paths(input_paths)
        if not paths:
            raise ValueError("input_paths: at least one report file or directory is required")
        targets = []
        for p in paths:
            if not p.exists():
                raise ValueError(f"input_paths: path not found: {p}")
            targets.append(str(p.parent if p.is_file() else p))
        targets = list(dict.fromkeys(targets))
        exe = require_tool("multiqc", "multiqc")
        extra = safe_extra_tokens(extra_command, {"-o", "--outdir", "-n", "--filename"})
        out = resolve_output_dir(output_dir, "MultiQC")
        html = out / "multiqc_report.html"
        data_dir = out / "multiqc_data"
        argv = [exe, "--outdir", str(out), "--filename", "multiqc_report.html", "--title", title]
        if force:
            argv.append("--force")
        argv += extra + targets
        run_checked_command(argv, out, "multiqc", expected=[html])
        return str(html), str(data_dir if data_dir.exists() else out)


NODE_CLASS_MAPPINGS = {"MultiQC": MultiQC}
NODE_DISPLAY_NAME_MAPPINGS = {"MultiQC": "MultiQC: Aggregate QC Reports"}
