"""Taxonomic classification of metagenomic reads using Kraken2.

Python packages: none
External binary: kraken2
"""

from pathlib import Path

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


class Kraken2Classify:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("kraken_report", "kraken_output", "unclassified_reads")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
                "kraken2_db_dir": ("STRING", {"default": ""}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "confidence": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1.0}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 128}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, kraken2_db_dir, read2="", confidence=0.0, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        db = Path(kraken2_db_dir.strip()).expanduser().resolve()
        exe = require_tool("kraken2", "kraken2")
        extra = safe_extra_tokens(extra_command, {"--db", "--report", "--output"})
        out = resolve_output_dir(output_dir, "Kraken2Classify")

        def one(sample):
            sid, fwd, rev = sample
            rep = out / f"{sid}.kraken2.report.txt"
            kout = out / f"{sid}.kraken2.out.txt"
            uncl = out / f"{sid}.unclassified#.fastq"
            argv = [exe, "--db", str(db), "--threads", str(threads), "--confidence", str(confidence),
                    "--report", str(rep), "--output", str(kout), "--unclassified-out", str(uncl)]
            if rev:
                argv += ["--paired", str(fwd), str(rev)]
            else:
                argv.append(str(fwd))
            argv += extra
            run_checked_command(argv, out, "kraken2", sid=sid, expected=[rep, kout])
            uncl_real = out / (f"{sid}.unclassified_1.fastq" if rev else f"{sid}.unclassified.fastq")
            return str(rep), str(kout), (str(uncl_real) if uncl_real.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


NODE_CLASS_MAPPINGS = {"Kraken2Classify": Kraken2Classify}
NODE_DISPLAY_NAME_MAPPINGS = {"Kraken2Classify": "Kraken2: Taxonomic Read Classification"}
