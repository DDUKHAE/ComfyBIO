"""Bisulfite sequencing (WGBS/RRBS) alignment and methylation calling with Bismark.

Python packages: none
External binary: bismark_genome_preparation, bismark, deduplicate_bismark, bismark_methylation_extractor
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        resolve_paired_inputs,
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
            resolve_paired_inputs,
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
            resolve_paired_inputs,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTA = (".fa", ".fasta", ".fna")
_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_BAM = (".bam",)


class BismarkGenomePreparation:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("bismark_index_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"genome_fasta": ("STRING", {"default": ""})},
            "optional": {
                "bowtie2": ("BOOLEAN", {"default": True}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, genome_fasta, bowtie2=True, output_dir="", extra_command=""):
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        fa = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        exe = require_tool("bismark_genome_preparation", "bismark")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BismarkGenomePreparation")
        gdir = out / "bismark_genome"
        gdir.mkdir(exist_ok=True)
        link_fa = gdir / fa.name
        if not link_fa.exists():
            link_fa.symlink_to(fa)
        argv = [exe, "--bowtie2" if bowtie2 else "--hisat2", *extra, str(gdir)]
        run_checked_command(argv, out, "bismark_genome_preparation", expected=[gdir / "Bisulfite_Genome"])
        return (str(gdir),)


class BismarkAlign:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("aligned_bam", "report_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bismark_index_dir": ("STRING", {"default": ""}),
                "reads_fwd": ("STRING", {"default": ""}),
            },
            "optional": {
                "reads_rev": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 2, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, bismark_index_dir, reads_fwd, reads_rev="", threads=2, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(reads_fwd, "reads_fwd", _FASTQ)
        check_input_format(reads_rev, "reads_rev", _FASTQ)
        samples = resolve_paired_inputs(reads_fwd, reads_rev, "reads_fwd", "reads_rev", _FASTQ)
        idx = Path(bismark_index_dir.strip()).expanduser().resolve()
        exe = require_tool("bismark", "bismark")
        extra = safe_extra_tokens(extra_command, {"-o", "--output_dir"})
        out = resolve_output_dir(output_dir, "BismarkAlign")

        def one(sample):
            sid, fwd, rev = sample
            sdir = out / sid
            sdir.mkdir(exist_ok=True)
            argv = [exe, "--genome", str(idx), "-o", str(sdir), "--parallel", str(threads)]
            argv += (["-1", str(fwd), "-2", str(rev)] if rev else [str(fwd)]) + extra
            run_checked_command(argv, out, "bismark", sid=sid)
            bams = sorted(sdir.glob("*.bam"))
            reps = sorted(sdir.glob("*_report.txt"))
            if not bams:
                raise RuntimeError(f"bismark produced no BAM for {sid}")
            return str(bams[0]), (str(reps[0]) if reps else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


class BismarkDeduplicate:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("dedup_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "paired_end": ("BOOLEAN", {"default": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, paired_end=True, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("deduplicate_bismark", "bismark")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BismarkDeduplicate")

        def one(sample):
            sid, bam = sample
            argv = [exe, "-p" if paired_end else "-s", "--bam", "--output_dir", str(out), *extra, str(bam)]
            run_checked_command(argv, out, "deduplicate_bismark", sid=sid)
            bams = sorted(out.glob(f"{bam.stem}*.deduplicated.bam"))
            return str(bams[0]) if bams else str(bam)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BismarkMethylationExtractor:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("bedgraph_gz", "cov_gz")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "paired_end": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 2, "min": 1, "max": 32}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, paired_end=True, threads=2, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("bismark_methylation_extractor", "bismark")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BismarkMethylationExtractor")

        def one(sample):
            sid, bam = sample
            sdir = out / sid
            sdir.mkdir(exist_ok=True)
            argv = [exe, "-p" if paired_end else "-s", "--bedGraph", "--gzip", "--multicore", str(threads),
                    "-o", str(sdir), *extra, str(bam)]
            run_checked_command(argv, out, "bismark_methylation_extractor", sid=sid)
            bgs = sorted(sdir.glob("*.bedGraph.gz"))
            covs = sorted(sdir.glob("*.bismark.cov.gz"))
            return (str(bgs[0]) if bgs else str(sdir)), (str(covs[0]) if covs else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {
    "BismarkGenomePreparation": BismarkGenomePreparation,
    "BismarkAlign": BismarkAlign,
    "BismarkDeduplicate": BismarkDeduplicate,
    "BismarkMethylationExtractor": BismarkMethylationExtractor,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "BismarkGenomePreparation": "Bismark: Prepare Bisulfite Genome",
    "BismarkAlign": "Bismark: Align Bisulfite Reads",
    "BismarkDeduplicate": "Bismark: Deduplicate Alignments",
    "BismarkMethylationExtractor": "Bismark: Extract Methylation Calls",
}
