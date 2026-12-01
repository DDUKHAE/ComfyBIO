"""Fast species-level metagenomic profiling with sylph.

Python packages: none
External binary: sylph
"""

try:
    from ..common import (
        check_input_format,
        discover_files,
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
            discover_files,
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
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_DB = (".syldb",)


class SylphProfile:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("profile_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
                "sylph_db": ("STRING", {"default": ""}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, sylph_db, read2="", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        check_input_format(sylph_db, "sylph_db", _DB)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        db = discover_files(sylph_db, "sylph_db", _DB)[0]
        exe = require_tool("sylph", "sylph")
        extra = safe_extra_tokens(extra_command, {"-o"})
        out = resolve_output_dir(output_dir, "SylphProfile")

        def one(sample):
            sid, fwd, rev = sample
            tsv = out / f"{sid}.sylph.tsv"
            argv = [exe, "profile", str(db), "-t", str(threads), "-o", str(tsv)]
            argv += (["-1", str(fwd), "-2", str(rev)] if rev else [str(fwd)]) + extra
            run_checked_command(argv, out, "sylph profile", sid=sid, expected=[tsv])
            return str(tsv)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"SylphProfile": SylphProfile}
NODE_DISPLAY_NAME_MAPPINGS = {"SylphProfile": "sylph: Fast Metagenomic Taxonomic Profiling"}
