"""Build BWA indexes and align short reads with BWA-MEM.

Python packages: none
External binary: bwa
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

_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")
_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz", ".truncated.gz", ".collapsed.gz")


def _find_bwa_prefix(index_dir: str) -> str:
    p = Path(index_dir.strip()).expanduser().resolve()
    if p.is_file():
        return str(p)
    bwt = sorted(p.rglob("*.bwt"))
    if not bwt:
        raise ValueError(f"bwa_index_dir: no *.bwt index found in {p}")
    return str(bwt[0])[:-len(".bwt")]


class BwaIndex:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("bwa_index_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"genome_fasta": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, genome_fasta, output_dir="", extra_command=""):
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        fasta = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        exe = require_tool("bwa", "bwa")
        extra = safe_extra_tokens(extra_command, {"-p"})
        out = resolve_output_dir(output_dir, "BwaIndex")
        idx_dir = out / "bwa_index"
        idx_dir.mkdir(exist_ok=True)
        prefix = idx_dir / fasta.name
        argv = [exe, "index", "-p", str(prefix), *extra, str(fasta)]
        run_checked_command(argv, out, "bwa index", expected=[idx_dir / f"{fasta.name}.bwt"])
        return (str(idx_dir),)


class BwaMem:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("aligned_sam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bwa_index_dir": ("STRING", {"default": ""}),
                "reads_fwd": ("STRING", {"default": ""}),
            },
            "optional": {
                "reads_rev": ("STRING", {"default": ""}),
                "mark_shorter_splits": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        bwa_index_dir,
        reads_fwd,
        reads_rev="",
        mark_shorter_splits=True,
        threads=4,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(reads_fwd, "reads_fwd", _FASTQ)
        check_input_format(reads_rev, "reads_rev", _FASTQ)
        samples = resolve_paired_inputs(reads_fwd, reads_rev, "reads_fwd", "reads_rev", _FASTQ)
        prefix = _find_bwa_prefix(bwa_index_dir)
        exe = require_tool("bwa", "bwa")
        extra = safe_extra_tokens(extra_command, {"-o"})
        out = resolve_output_dir(output_dir, "BwaMem")

        def one(sample):
            sid, fwd, rev = sample
            sam = out / f"{sid}.bwa.sam"
            rg = f"@RG\\tID:{sid}\\tSM:{sid}\\tPL:ILLUMINA"
            argv = [exe, "mem", "-t", str(threads), "-R", rg]
            if mark_shorter_splits:
                argv.append("-M")
            argv += [*extra, prefix, str(fwd)] + ([str(rev)] if rev else [])
            run_checked_command(argv, out, "bwa mem", sid=sid, expected=[sam], stdout_path=sam)
            return str(sam)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"BwaIndex": BwaIndex, "BwaMem": BwaMem}
NODE_DISPLAY_NAME_MAPPINGS = {
    "BwaIndex": "BWA: Build Reference Index",
    "BwaMem": "BWA-MEM: Align Reads",
}
