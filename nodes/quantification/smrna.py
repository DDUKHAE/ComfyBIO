"""Small-RNA discovery and miRNA quantification with miRDeep2, mirtop, and seqcluster.

Python packages: none
External binary: miRDeep2.pl, mirtop, seqcluster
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
_ARF = (".arf",)
_BAM = (".bam", ".sam")
_GFF = (".gff", ".gff3")


class MiRDeep2:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("result_csv", "report_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "collapsed_reads_fasta": ("STRING", {"default": ""}),
                "genome_fasta": ("STRING", {"default": ""}),
                "mappings_arf": ("STRING", {"default": ""}),
            },
            "optional": {
                "mature_mirna_fasta": ("STRING", {"default": ""}),
                "hairpin_mirna_fasta": ("STRING", {"default": ""}),
                "species": ("STRING", {"default": "Human"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        collapsed_reads_fasta,
        genome_fasta,
        mappings_arf,
        mature_mirna_fasta="",
        hairpin_mirna_fasta="",
        species="Human",
        output_dir="",
        extra_command="",
    ):
        check_input_format(collapsed_reads_fasta, "collapsed_reads_fasta", _FASTA)
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        check_input_format(mappings_arf, "mappings_arf", _ARF)
        reads = discover_files(collapsed_reads_fasta, "collapsed_reads_fasta", _FASTA)[0]
        genome = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        arf = discover_files(mappings_arf, "mappings_arf", _ARF)[0]
        mature = discover_files(mature_mirna_fasta, "mature_mirna_fasta", _FASTA)[0] if mature_mirna_fasta.strip() else None
        hairpin = discover_files(hairpin_mirna_fasta, "hairpin_mirna_fasta", _FASTA)[0] if hairpin_mirna_fasta.strip() else None
        exe = require_tool("miRDeep2.pl", "mirdeep2")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "MiRDeep2")
        argv = [
            exe, str(reads), str(genome), str(arf),
            str(mature) if mature else "none",
            "none",
            str(hairpin) if hairpin else "none",
            "-t", species, *extra,
        ]
        run_checked_command(argv, out, "miRDeep2.pl", cwd=out)
        csvs = sorted(out.glob("result_*.csv"))
        return (str(csvs[0]) if csvs else str(out)), str(out)


class MirtopQuant:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("mirtop_gff",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "aligned_bams": ("STRING", {"default": ""}),
                "hairpin_fasta": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "species": ("STRING", {"default": "hsa"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, aligned_bams, hairpin_fasta, gtf_file, species="hsa", output_dir="", extra_command=""):
        check_input_format(aligned_bams, "aligned_bams", _BAM)
        check_input_format(hairpin_fasta, "hairpin_fasta", _FASTA)
        check_input_format(gtf_file, "gtf_file", _GFF)
        bams = discover_files(aligned_bams, "aligned_bams", _BAM)
        hairpin = discover_files(hairpin_fasta, "hairpin_fasta", _FASTA)[0]
        gtf = discover_files(gtf_file, "gtf_file", _GFF)[0]
        exe = require_tool("mirtop", "mirtop")
        extra = safe_extra_tokens(extra_command, {"-o", "--out"})
        out = resolve_output_dir(output_dir, "MirtopQuant")
        raw_gff = gtf.read_text(encoding="utf-8", errors="replace")
        if "<br" in raw_gff[:2000].lower() or raw_gff.lstrip().startswith("<p>"):
            import html
            import re

            cleaned = re.sub(r"<br\s*/?>", "\n", raw_gff, flags=re.IGNORECASE)
            cleaned = re.sub(r"</?p[^>]*>", "\n", cleaned, flags=re.IGNORECASE)
            cleaned = html.unescape(cleaned)
            clean_gff = out / gtf.name
            clean_gff.write_text("\n".join(line.strip() for line in cleaned.splitlines() if line.strip()) + "\n", encoding="utf-8")
            gtf = clean_gff
        gff_dir = out / "mirtop_gff"
        gff_dir.mkdir(exist_ok=True)
        argv = [exe, "gff", "--sps", species, "--hairpin", str(hairpin), "--gtf", str(gtf),
                "-o", str(gff_dir), *extra, *[str(b) for b in bams]]
        run_checked_command(argv, out, "mirtop gff")
        gffs = sorted(gff_dir.glob("*.gff*"))
        return (str(gffs[0]) if gffs else str(gff_dir),)


class SeqCluster:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("clusters_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"aligned_bam": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, aligned_bam, output_dir="", extra_command=""):
        check_input_format(aligned_bam, "aligned_bam", _BAM)
        bam = discover_files(aligned_bam, "aligned_bam", _BAM)[0]
        exe = require_tool("seqcluster", "seqcluster")
        extra = safe_extra_tokens(extra_command, {"-o", "--output"})
        out = resolve_output_dir(output_dir, "SeqCluster")
        cdir = out / "seqcluster_out"
        cdir.mkdir(exist_ok=True)
        argv = [exe, "cluster", "-a", str(bam), "-o", str(cdir), *extra]
        run_checked_command(argv, out, "seqcluster cluster")
        return (str(cdir),)


NODE_CLASS_MAPPINGS = {"MiRDeep2": MiRDeep2, "MirtopQuant": MirtopQuant, "SeqCluster": SeqCluster}
NODE_DISPLAY_NAME_MAPPINGS = {
    "MiRDeep2": "miRDeep2: Discover & Quantify miRNAs",
    "MirtopQuant": "mirtop: Standardized miRNA/isomiR GFF",
    "SeqCluster": "seqcluster: Small RNA Cluster Analysis",
}
