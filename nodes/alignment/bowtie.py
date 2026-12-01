"""Build Bowtie1 indexes and align short reads / small RNAs with Bowtie.

Python packages: none
External binary: bowtie-build, bowtie (bioconda package bowtie)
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

_FASTA = (".fa", ".fasta", ".fna")
_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


def _find_bowtie_prefix(index_dir: str) -> str:
    p = Path(index_dir.strip()).expanduser().resolve()
    if p.is_file():
        return str(p).split(".1.ebwt")[0]
    ebwts = sorted(p.rglob("*.1.ebwt"))
    if not ebwts:
        raise ValueError(f"bowtie_index_dir: no *.1.ebwt index found in {p}")
    return str(ebwts[0])[:-len(".1.ebwt")]


class BowtieBuild:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("bowtie_index_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"genome_fasta": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, genome_fasta, threads=4, output_dir="", extra_command=""):
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        fastas = discover_files(genome_fasta, "genome_fasta", _FASTA)
        exe = require_tool("bowtie-build", "bowtie")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BowtieBuild")
        idx_dir = out / "bowtie_index"
        idx_dir.mkdir(exist_ok=True)
        prefix = idx_dir / "genome"
        argv = [exe, "--threads", str(threads), *extra, ",".join(map(str, fastas)), str(prefix)]
        run_checked_command(argv, out, "bowtie-build", expected=[idx_dir / "genome.1.ebwt"])
        return (str(idx_dir),)


class BowtieAlign:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("aligned_sam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bowtie_index_dir": ("STRING", {"default": ""}),
                "reads_fwd": ("STRING", {"default": ""}),
            },
            "optional": {
                "reads_rev": ("STRING", {"default": ""}),
                "best": ("BOOLEAN", {"default": True}),
                "strata": ("BOOLEAN", {"default": True}),
                "max_mismatches": ("INT", {"default": 1, "min": 0, "max": 3}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        bowtie_index_dir,
        reads_fwd,
        reads_rev="",
        best=True,
        strata=True,
        max_mismatches=1,
        threads=4,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(reads_fwd, "reads_fwd", _FASTQ)
        check_input_format(reads_rev, "reads_rev", _FASTQ)
        samples = resolve_paired_inputs(reads_fwd, reads_rev, "reads_fwd", "reads_rev", _FASTQ)
        prefix = _find_bowtie_prefix(bowtie_index_dir)
        exe = require_tool("bowtie", "bowtie")
        extra = safe_extra_tokens(extra_command, {"-S", "--sam"})
        out = resolve_output_dir(output_dir, "BowtieAlign")

        def one(sample):
            sid, fwd, rev = sample
            sam = out / f"{sid}.bowtie.sam"
            argv = [exe, "-S", "-p", str(threads), "-v", str(max_mismatches)]
            if best:
                argv.append("--best")
            if strata and best:
                argv.append("--strata")
                if not any(tok in ("-a", "--all") or tok.startswith(("-k", "-m")) for tok in extra):
                    argv.append("-a")
            argv += [*extra, prefix]
            argv += ["-1", str(fwd), "-2", str(rev)] if rev else [str(fwd)]
            argv.append(str(sam))
            run_checked_command(argv, out, "bowtie", sid=sid, expected=[sam])
            return str(sam)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"BowtieBuild": BowtieBuild, "BowtieAlign": BowtieAlign}
NODE_DISPLAY_NAME_MAPPINGS = {
    "BowtieBuild": "Bowtie: Build Genome Index",
    "BowtieAlign": "Bowtie: Align Short Reads",
}
