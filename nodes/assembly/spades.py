"""De novo genome, metagenome, and transcriptome assembly with SPAdes.

Python packages: none
External binary: spades.py, rnaspades.py, metaspades.py (spades)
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


def _spades_run(cls_name, exe_name, read1, read2, threads, memory_gb, max_parallel, output_dir, extra_command, extra_flags=()):
    check_input_format(read1, "read1", _FASTQ)
    check_input_format(read2, "read2", _FASTQ)
    samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
    exe = require_tool(exe_name, "spades")
    extra = safe_extra_tokens(extra_command, {"-1", "-2", "-s", "-o"})
    out = resolve_output_dir(output_dir, cls_name)

    def one(sample):
        sid, fwd, rev = sample
        sdir = out / sid
        argv = [exe, "-t", str(threads), "-m", str(memory_gb), *extra_flags]
        argv += (["-1", str(fwd), "-2", str(rev)] if rev else ["-s", str(fwd)])
        argv += ["-o", str(sdir), *extra]
        target = sdir / ("transcripts.fasta" if exe_name == "rnaspades.py" else "contigs.fasta")
        scaffolds = sdir / "scaffolds.fasta"
        run_checked_command(argv, out, exe_name, sid=sid, expected=[target])
        return str(target), (str(scaffolds) if scaffolds.exists() else str(target))

    rows = run_per_sample(one, samples, max_parallel)
    return tuple(",".join(row[i] for row in rows) for i in range(2))


class SpadesAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("contigs_fasta", "scaffolds_fasta")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "isolate": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "memory_gb": ("INT", {"default": 16, "min": 1, "max": 1024}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", isolate=True, threads=4, memory_gb=16, max_parallel=1, output_dir="", extra_command=""):
        return _spades_run(
            "SpadesAssemble", "spades.py", read1, read2, threads, memory_gb, max_parallel, output_dir, extra_command,
            ("--isolate",) if isolate else (),
        )


class RnaSpadesAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("transcripts_fasta", "hard_filtered_fasta")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "memory_gb": ("INT", {"default": 16, "min": 1, "max": 1024}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", threads=4, memory_gb=16, max_parallel=1, output_dir="", extra_command=""):
        return _spades_run("RnaSpadesAssemble", "rnaspades.py", read1, read2, threads, memory_gb, max_parallel, output_dir, extra_command)


class MetaSpadesAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("contigs_fasta", "scaffolds_fasta")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "memory_gb": ("INT", {"default": 16, "min": 1, "max": 1024}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", threads=4, memory_gb=16, max_parallel=1, output_dir="", extra_command=""):
        return _spades_run("MetaSpadesAssemble", "metaspades.py", read1, read2, threads, memory_gb, max_parallel, output_dir, extra_command)


NODE_CLASS_MAPPINGS = {
    "SpadesAssemble": SpadesAssemble,
    "RnaSpadesAssemble": RnaSpadesAssemble,
    "MetaSpadesAssemble": MetaSpadesAssemble,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "SpadesAssemble": "SPAdes: Genome Assembly",
    "RnaSpadesAssemble": "rnaSPAdes: De Novo Transcriptome Assembly",
    "MetaSpadesAssemble": "metaSPAdes: Metagenome Assembly",
}
