"""Run FastQC sequence quality control reports on FASTQ/BAM files.

Python packages: none
External binary: fastqc
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        run_checked_command,
        run_per_sample,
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
            run_per_sample,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_INPUTS = (".fastq", ".fq", ".fastq.gz", ".fq.gz", ".bam", ".sam")


class FastQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_dir", "html_reports")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reads": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 2, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads, threads=2, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(reads, "reads", _INPUTS)
        files = discover_files(reads, "reads", _INPUTS)
        exe = require_tool("fastqc", "fastqc")
        extra = safe_extra_tokens(extra_command, {"-o", "--outdir", "--extract"})
        out = resolve_output_dir(output_dir, "FastQC")

        def one(path):
            base = path.name
            for ext in (".fastq.gz", ".fq.gz", ".fastq", ".fq", ".bam", ".sam"):
                if base.lower().endswith(ext):
                    base = base[:-len(ext)]
                    break
            html = out / f"{base}_fastqc.html"
            argv = [exe, "--outdir", str(out), "--threads", str(threads), *extra, str(path)]
            run_checked_command(argv, out, "fastqc", sid=base, expected=[html])
            return str(html)

        htmls = run_per_sample(one, files, max_parallel)
        return str(out), ",".join(htmls)


NODE_CLASS_MAPPINGS = {"FastQC": FastQC}
NODE_DISPLAY_NAME_MAPPINGS = {"FastQC": "FastQC: Sequence Quality Control"}
