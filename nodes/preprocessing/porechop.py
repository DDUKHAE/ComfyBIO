"""Trim adapters from Oxford Nanopore long reads with Porechop.

Python packages: none
External binary: porechop
"""

try:
    from ..common import (
        check_input_format,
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
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class Porechop:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("trimmed_reads",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reads": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "discard_middle": ("BOOLEAN", {"default": False}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads, threads=4, discard_middle=False, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(reads, "reads", _FASTQ)
        samples = resolve_single_inputs(reads, "reads", _FASTQ)
        exe = require_tool("porechop", "porechop")
        extra = safe_extra_tokens(extra_command, {"-i", "--input", "-o", "--output"})
        out = resolve_output_dir(output_dir, "Porechop")

        def one(sample):
            sid, src = sample
            dest = out / f"{sid}.porechop.fastq.gz"
            argv = [exe, "-i", str(src), "-o", str(dest), "-t", str(threads)]
            if discard_middle:
                argv.append("--discard_middle")
            argv += extra
            run_checked_command(argv, out, "porechop", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"Porechop": Porechop}
NODE_DISPLAY_NAME_MAPPINGS = {"Porechop": "Porechop: Trim Nanopore Adapters"}
