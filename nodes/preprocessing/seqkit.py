"""Sequence statistics and filtering with SeqKit.

Python packages: none
External binary: seqkit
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

_SEQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz", ".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")


class SeqKitStats:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("stats_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequences": ("STRING", {"default": ""})},
            "optional": {
                "all_stats": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequences, all_stats=True, threads=4, output_dir="", extra_command=""):
        check_input_format(sequences, "sequences", _SEQ)
        files = discover_files(sequences, "sequences", _SEQ)
        exe = require_tool("seqkit", "seqkit")
        extra = safe_extra_tokens(extra_command, {"-o", "--out-file", "-T", "--tabular"})
        out = resolve_output_dir(output_dir, "SeqKitStats")
        tsv = out / "seqkit_stats.tsv"
        argv = [exe, "stats", "-T", "-j", str(threads), "-o", str(tsv)]
        if all_stats:
            argv.append("-a")
        argv += extra + [str(f) for f in files]
        run_checked_command(argv, out, "seqkit stats", expected=[tsv])
        return (str(tsv),)


class SeqKitFilter:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filtered_sequences",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequences": ("STRING", {"default": ""})},
            "optional": {
                "min_len": ("INT", {"default": 100, "min": 0, "max": 10000000}),
                "max_len": ("INT", {"default": 0, "min": 0, "max": 10000000}),
                "min_qual": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 93.0}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequences, min_len=100, max_len=0, min_qual=0.0, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(sequences, "sequences", _SEQ)
        samples = resolve_single_inputs(sequences, "sequences", _SEQ)
        exe = require_tool("seqkit", "seqkit")
        extra = safe_extra_tokens(extra_command, {"-o", "--out-file"})
        out = resolve_output_dir(output_dir, "SeqKitFilter")

        def one(sample):
            sid, src = sample
            ext = ".fasta.gz" if any(src.name.lower().endswith(x) for x in (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")) else ".fastq.gz"
            dest = out / f"{sid}.seqkit_filtered{ext}"
            argv = [exe, "seq", "-m", str(min_len), "-j", str(threads), "-o", str(dest)]
            if max_len > 0:
                argv += ["-M", str(max_len)]
            if min_qual > 0:
                argv += ["-Q", str(int(min_qual))]
            argv += extra + [str(src)]
            run_checked_command(argv, out, "seqkit seq", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"SeqKitStats": SeqKitStats, "SeqKitFilter": SeqKitFilter}
NODE_DISPLAY_NAME_MAPPINGS = {
    "SeqKitStats": "SeqKit: Sequence Statistics",
    "SeqKitFilter": "SeqKit: Filter Sequences by Length/Quality",
}
