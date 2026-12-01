"""Filter ribosomal RNA reads with SortMeRNA.

Python packages: none
External binary: sortmerna
"""

from pathlib import Path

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
_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")


class SortMeRNA:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("non_rrna_read1", "non_rrna_read2", "rrna_reads", "log_file")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
                "rrna_ref_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "fastx": ("BOOLEAN", {"default": True}),
                "paired_in": ("BOOLEAN", {"default": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        read1,
        rrna_ref_fasta,
        read2="",
        threads=4,
        fastx=True,
        paired_in=True,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        check_input_format(rrna_ref_fasta, "rrna_ref_fasta", _FASTA)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        refs = discover_files(rrna_ref_fasta, "rrna_ref_fasta", _FASTA)
        exe = require_tool("sortmerna", "sortmerna")
        extra = safe_extra_tokens(extra_command, {"--reads", "--ref", "--workdir", "--aligned", "--other"})
        out = resolve_output_dir(output_dir, "SortMeRNA")

        def one(sample):
            sid, fwd, rev = sample
            work = out / sid
            work.mkdir(parents=True, exist_ok=True)
            aligned_prefix = work / f"{sid}.rrna"
            other_prefix = work / f"{sid}.non_rrna"
            argv = [exe]
            for r in refs:
                argv += ["--ref", str(r)]
            argv += ["--reads", str(fwd)]
            if rev:
                argv += ["--reads", str(rev), "--out2"]
                if paired_in:
                    argv.append("--paired_in")
            argv += ["--workdir", str(work / "workdir"), "--aligned", str(aligned_prefix), "--other", str(other_prefix), "--threads", str(threads)]
            if fastx:
                argv.append("--fastx")
            argv += extra
            ext = ".fq.gz" if fwd.name.endswith(".gz") else ".fq"
            out_r1 = work / (f"{sid}.non_rrna_fwd{ext}" if rev else f"{sid}.non_rrna{ext}")
            out_r2 = (work / f"{sid}.non_rrna_rev{ext}") if rev else None
            rrna_out = work / (f"{sid}.rrna_fwd{ext}" if rev else f"{sid}.rrna{ext}")
            log_file = work / f"{sid}.rrna.log"
            run_checked_command(argv, out, "SortMeRNA", sid=sid, expected=[out_r1, out_r2, log_file], cwd=work)
            return (
                str(out_r1),
                str(out_r2) if out_r2 else "",
                str(rrna_out) if rrna_out.exists() else str(aligned_prefix),
                str(log_file),
            )

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(4))


NODE_CLASS_MAPPINGS = {"SortMeRNA": SortMeRNA}
NODE_DISPLAY_NAME_MAPPINGS = {"SortMeRNA": "SortMeRNA: Filter Ribosomal RNA"}
