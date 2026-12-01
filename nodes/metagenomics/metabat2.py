"""Metagenome contig binning into Metagenome-Assembled Genomes (MAGs) with MetaBAT2.

Python packages: none
External binary: metabat2, jgi_summarize_bam_contig_depths (metabat2)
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

_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz")
_BAM = (".bam",)


class MetaBat2Binning:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("bins_dir", "depth_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "contigs_fasta": ("STRING", {"default": ""}),
                "input_bams": ("STRING", {"default": ""}),
            },
            "optional": {
                "min_contig": ("INT", {"default": 2500, "min": 1500, "max": 50000}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, contigs_fasta, input_bams, min_contig=2500, threads=4, output_dir="", extra_command=""):
        check_input_format(contigs_fasta, "contigs_fasta", _FASTA)
        check_input_format(input_bams, "input_bams", _BAM)
        contigs = discover_files(contigs_fasta, "contigs_fasta", _FASTA)[0]
        bams = discover_files(input_bams, "input_bams", _BAM)
        jgi = require_tool("jgi_summarize_bam_contig_depths", "metabat2")
        mb2 = require_tool("metabat2", "metabat2")
        extra = safe_extra_tokens(extra_command, {"-i", "-a", "-o"})
        out = resolve_output_dir(output_dir, "MetaBat2Binning")
        depth = out / "depth.txt"
        bins_dir = out / "bins"
        bins_dir.mkdir(exist_ok=True)
        run_checked_command([jgi, "--outputDepth", str(depth), *[str(b) for b in bams]], out, "jgi_summarize_bam_contig_depths", expected=[depth])
        run_checked_command([mb2, "-i", str(contigs), "-a", str(depth), "-o", str(bins_dir / "bin"), "-m", str(min_contig), "-t", str(threads), *extra], out, "metabat2")
        return str(bins_dir), str(depth)


NODE_CLASS_MAPPINGS = {"MetaBat2Binning": MetaBat2Binning}
NODE_DISPLAY_NAME_MAPPINGS = {"MetaBat2Binning": "MetaBAT2: Metagenome Binning"}
