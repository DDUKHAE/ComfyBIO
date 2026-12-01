"""Simulate synthetic sequencing reads with wgsim or InSilicoSeq.

Python packages: none
External binary: wgsim (samtools/wgsim) or iss (insilicoseq)
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        run_checked_command,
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
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )

_FASTA = (".fa", ".fasta", ".fna")


class WgsimSimulate:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("read1", "read2")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"genome_fasta": ("STRING", {"default": ""})},
            "optional": {
                "num_pairs": ("INT", {"default": 10000, "min": 10, "max": 100000000}),
                "read_length": ("INT", {"default": 150, "min": 25, "max": 1000}),
                "base_error_rate": ("FLOAT", {"default": 0.02, "min": 0.0, "max": 0.2}),
                "seed": ("INT", {"default": 42, "min": 0, "max": 2147483647, "control_after_generate": False}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, genome_fasta, num_pairs=10000, read_length=150, base_error_rate=0.02, seed=42, output_dir="", extra_command=""):
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        fasta = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        exe = require_tool("wgsim", "samtools")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "WgsimSimulate")
        r1 = out / f"{fasta.stem}.sim_R1.fastq"
        r2 = out / f"{fasta.stem}.sim_R2.fastq"
        argv = [exe, "-N", str(num_pairs), "-1", str(read_length), "-2", str(read_length),
                "-e", str(base_error_rate), "-S", str(seed), *extra, str(fasta), str(r1), str(r2)]
        run_checked_command(argv, out, "wgsim", expected=[r1, r2])
        return str(r1), str(r2)


class InSilicoSeqSimulate:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("read1", "read2")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"genomes_fasta": ("STRING", {"default": ""})},
            "optional": {
                "n_reads": ("INT", {"default": 20000, "min": 100, "max": 100000000}),
                "model": (["novaseq", "hiseq", "miseq", "nextseq"], {"default": "novaseq"}),
                "cpus": ("INT", {"default": 4, "min": 1, "max": 256}),
                "seed": ("INT", {"default": 42, "min": 0, "max": 2147483647, "control_after_generate": False}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, genomes_fasta, n_reads=20000, model="novaseq", cpus=4, seed=42, output_dir="", extra_command=""):
        check_input_format(genomes_fasta, "genomes_fasta", _FASTA)
        fastas = discover_files(genomes_fasta, "genomes_fasta", _FASTA)
        exe = require_tool("iss", "insilicoseq")
        extra = safe_extra_tokens(extra_command, {"--output", "-o", "--genomes", "-g"})
        out = resolve_output_dir(output_dir, "InSilicoSeqSimulate")
        prefix = out / "iss_sim"
        r1 = out / "iss_sim_R1.fastq"
        r2 = out / "iss_sim_R2.fastq"
        argv = [exe, "generate", "--genomes", *[str(f) for f in fastas], "--model", model,
                "--n_reads", str(n_reads), "--cpus", str(cpus), "--seed", str(seed), "--output", str(prefix), *extra]
        run_checked_command(argv, out, "iss generate", expected=[r1, r2])
        return str(r1), str(r2)


NODE_CLASS_MAPPINGS = {"WgsimSimulate": WgsimSimulate, "InSilicoSeqSimulate": InSilicoSeqSimulate}
NODE_DISPLAY_NAME_MAPPINGS = {
    "WgsimSimulate": "wgsim: Simulate WGS Reads",
    "InSilicoSeqSimulate": "InSilicoSeq: Simulate Metagenomic Reads",
}
