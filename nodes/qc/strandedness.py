"""Infer RNA-seq library strandedness from BAM alignments using RSeQC infer_experiment.py.

Python packages: none
External binary: infer_experiment.py (rseqc)
"""

import re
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
_BED = (".bed", ".bed12")


class InferStrandedness:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("strandedness_tsv", "inferred_strand")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "gene_bed": ("STRING", {"default": ""}),
            },
            "optional": {
                "sample_size": ("INT", {"default": 200000, "min": 1000, "max": 10000000}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, gene_bed, sample_size=200000, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(gene_bed, "gene_bed", _BED)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        bed = discover_files(gene_bed, "gene_bed", _BED)[0]
        exe = require_tool("infer_experiment.py", "rseqc")
        extra = safe_extra_tokens(extra_command, {"-i", "-r"})
        out = resolve_output_dir(output_dir, "InferStrandedness")

        def one(sample):
            sid, bam = sample
            txt = out / f"{sid}.infer_experiment.txt"
            argv = [exe, "-i", str(bam), "-r", str(bed), "-s", str(sample_size), *extra]
            run_checked_command(argv, out, "infer_experiment.py", sid=sid, expected=[txt], stdout_path=txt)
            content = txt.read_text(encoding="utf-8", errors="replace")
            nums = [float(x) for x in re.findall(r":\s*([0-9.]+)", content)]
            sense = nums[1] if len(nums) >= 3 else 0.0
            antisense = nums[2] if len(nums) >= 3 else 0.0
            strand = "forward" if sense >= 0.7 else ("reverse" if antisense >= 0.7 else "unstranded")
            return sid, sense, antisense, strand

        rows = run_per_sample(one, samples, max_parallel)
        tsv = out / "strandedness_summary.tsv"
        lines = ["sample\tsense_frac\tantisense_frac\tinferred"] + [
            f"{sid}\t{s:.4f}\t{a:.4f}\t{st}" for sid, s, a, st in rows
        ]
        tsv.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(tsv), rows[0][3]


NODE_CLASS_MAPPINGS = {"InferStrandedness": InferStrandedness}
NODE_DISPLAY_NAME_MAPPINGS = {"InferStrandedness": "InferStrandedness: Detect Library Strandedness"}
