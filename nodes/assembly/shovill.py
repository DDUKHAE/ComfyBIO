"""Fast bacterial isolate genome assembly with Shovill.

Python packages: none
External binary: shovill
"""

try:
    from ..common import (
        check_input_format,
        require_tool,
        resolve_output_dir,
        resolve_paired_inputs,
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
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class ShovillAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("contigs_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "assembler": (["spades", "skesa", "megahit", "velvet"], {"default": "spades"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", assembler="spades", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        exe = require_tool("shovill", "shovill")
        extra = safe_extra_tokens(extra_command, {"--R1", "--R2", "--outdir"})
        out = resolve_output_dir(output_dir, "ShovillAssemble")

        def one(sample):
            sid, fwd, rev = sample
            if rev is None:
                raise ValueError(f"read2: Shovill requires paired-end reads for {sid}")
            sdir = out / sid
            contigs = sdir / "contigs.fa"
            argv = [exe, "--R1", str(fwd), "--R2", str(rev), "--outdir", str(sdir),
                    "--assembler", assembler, "--cpus", str(threads), "--force", *extra]
            run_checked_command(argv, out, "shovill", sid=sid, expected=[contigs])
            return str(contigs)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"ShovillAssemble": ShovillAssemble}
NODE_DISPLAY_NAME_MAPPINGS = {"ShovillAssemble": "Shovill: Bacterial Isolate Assembly"}
