"""Small RNA sequencing quality control with miRTrace.

Python packages: none
External binary: mirtrace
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

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class MiRTraceQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_html", "report_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reads": ("STRING", {"default": ""})},
            "optional": {
                "species": ("STRING", {"default": "hsa"}),
                "adapter": ("STRING", {"default": "TGGAATTCTCGGGTGCCAAGG"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads, species="hsa", adapter="TGGAATTCTCGGGTGCCAAGG", threads=4, output_dir="", extra_command=""):
        check_input_format(reads, "reads", _FASTQ)
        files = discover_files(reads, "reads", _FASTQ)
        exe = require_tool("mirtrace", "mirtrace")
        extra = safe_extra_tokens(extra_command, {"-o", "--output-dir"})
        out = resolve_output_dir(output_dir, "MiRTraceQC")
        mdir = out / "mirtrace_out"
        html = mdir / "mirtrace-report.html"
        argv = [exe, "qc", "--species", species, "--num-threads", str(threads), "--output-dir", str(mdir), "--force"]
        if adapter.strip():
            argv += ["--adapter", adapter.strip()]
        argv += extra + [str(f) for f in files]
        run_checked_command(argv, out, "mirtrace qc", expected=[html])
        return str(html), str(mdir)


NODE_CLASS_MAPPINGS = {"MiRTraceQC": MiRTraceQC}
NODE_DISPLAY_NAME_MAPPINGS = {"MiRTraceQC": "miRTrace: Small RNA QC"}
