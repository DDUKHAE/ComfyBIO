"""Extract CpG/CHG/CHH methylation calls from aligned BAM files using MethylDackel.

Python packages: none
External binary: MethylDackel
"""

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

_BAM = (".bam", ".cram")
_FASTA = (".fa", ".fasta", ".fna")


class MethylDackelExtract:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("cpg_bedgraph",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("MethylDackel", "methyldackel")
        extra = safe_extra_tokens(extra_command, {"-o"})
        out = resolve_output_dir(output_dir, "MethylDackelExtract")

        def one(sample):
            sid, bam = sample
            prefix = out / sid
            bg = out / f"{sid}_CpG.bedGraph"
            argv = [exe, "extract", "-@", str(threads), "-o", str(prefix), *extra, str(ref), str(bam)]
            run_checked_command(argv, out, "MethylDackel extract", sid=sid, expected=[bg])
            return str(bg)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"MethylDackelExtract": MethylDackelExtract}
NODE_DISPLAY_NAME_MAPPINGS = {"MethylDackelExtract": "MethylDackel: Extract Methylation"}
