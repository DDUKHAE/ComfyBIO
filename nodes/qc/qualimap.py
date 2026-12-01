"""Evaluate alignment and RNA-seq quality with Qualimap.

Python packages: none
External binary: qualimap
"""

import os
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        resolve_single_inputs,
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
            resolve_single_inputs,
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
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_BAM = (".bam",)
_GTF = (".gtf",)


class QualimapBamQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_dir", "genome_results_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "java_mem": ("STRING", {"default": "4G"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, threads=4, java_mem="4G", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("qualimap", "qualimap")
        extra = safe_extra_tokens(extra_command, {"-bam", "-outdir"})
        out = resolve_output_dir(output_dir, "QualimapBamQC")
        os.environ.setdefault("JAVA_TOOL_OPTIONS", "-Djava.awt.headless=true")

        def one(sample):
            sid, bam = sample
            sdir = out / sid
            res_txt = sdir / "genome_results.txt"
            argv = [exe, "bamqc", "-bam", str(bam), "-outdir", str(sdir), "-nt", str(threads),
                    f"--java-mem-size={java_mem}", *extra]
            run_checked_command(argv, out, "qualimap bamqc", sid=sid, expected=[res_txt])
            return str(sdir), str(res_txt)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


class QualimapRNASeq:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_dir", "rnaseq_qc_results_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "protocol": (["non-strand-specific", "strand-specific-forward", "strand-specific-reverse"], {"default": "non-strand-specific"}),
                "paired_end": ("BOOLEAN", {"default": True}),
                "java_mem": ("STRING", {"default": "4G"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, gtf_file, protocol="non-strand-specific", paired_end=True, java_mem="4G",
            max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(gtf_file, "gtf_file", _GTF)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0]
        exe = require_tool("qualimap", "qualimap")
        extra = safe_extra_tokens(extra_command, {"-bam", "-gtf", "-outdir"})
        out = resolve_output_dir(output_dir, "QualimapRNASeq")
        os.environ.setdefault("JAVA_TOOL_OPTIONS", "-Djava.awt.headless=true")

        def one(sample):
            sid, bam = sample
            sdir = out / sid
            res_txt = sdir / "rnaseq_qc_results.txt"
            base_argv = [exe, "rnaseq", "-bam", str(bam), "-gtf", str(gtf), "-outdir", str(sdir),
                         "-p", protocol, f"--java-mem-size={java_mem}"]
            argv = [*base_argv, "-pe", *extra] if paired_end else [*base_argv, *extra]
            try:
                run_checked_command(argv, out, "qualimap rnaseq", sid=sid, expected=[res_txt])
            except RuntimeError:
                if not paired_end:
                    raise
                run_checked_command([*base_argv, *extra], out, "qualimap rnaseq", sid=sid, expected=[res_txt])
            return str(sdir), str(res_txt)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"QualimapBamQC": QualimapBamQC, "QualimapRNASeq": QualimapRNASeq}
NODE_DISPLAY_NAME_MAPPINGS = {
    "QualimapBamQC": "Qualimap: BAM QC",
    "QualimapRNASeq": "Qualimap: RNA-seq QC",
}
