"""Metagenome and metatranscriptome assembly with MEGAHIT.

Python packages: none
External binary: megahit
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


class MegahitAssemble:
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
                "min_contig_len": ("INT", {"default": 200, "min": 50, "max": 10000}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", min_contig_len=200, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        exe = require_tool("megahit", "megahit")
        extra = safe_extra_tokens(extra_command, {"-1", "-2", "-r", "-o"})
        out = resolve_output_dir(output_dir, "MegahitAssemble")

        def one(sample):
            sid, fwd, rev = sample
            sdir = out / sid
            contigs = sdir / f"{sid}.contigs.fa"
            argv = [exe, "-t", str(threads), "--min-contig-len", str(min_contig_len), "--out-prefix", sid, "-o", str(sdir)]
            argv += (["-1", str(fwd), "-2", str(rev)] if rev else ["-r", str(fwd)]) + extra
            run_checked_command(argv, out, "megahit", sid=sid, expected=[contigs])
            return str(contigs)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"MegahitAssemble": MegahitAssemble}
NODE_DISPLAY_NAME_MAPPINGS = {"MegahitAssemble": "MEGAHIT: Metagenome Assembly"}
