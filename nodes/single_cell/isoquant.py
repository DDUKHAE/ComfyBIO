"""Long-read transcript reconstruction and quantification with IsoQuant.

Python packages: none
External binary: isoquant.py (isoquant)
"""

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

_BAM = (".bam",)
_FASTA = (".fa", ".fasta", ".fna")
_GTF = (".gtf", ".gff", ".gff3")


class IsoQuantLongRead:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("transcript_counts_tsv", "transcript_models_gtf")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "genome_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "gtf_file": ("STRING", {"default": ""}),
                "data_type": (["nanopore", "pacbio_ccs", "assembly"], {"default": "nanopore"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, genome_fasta, gtf_file="", data_type="nanopore", threads=4, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        check_input_format(gtf_file, "gtf_file", _GTF)
        bams = discover_files(input_bam, "input_bam", _BAM)
        ref = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0] if gtf_file.strip() else None
        try:
            from ..common import ensure_bam_index, ensure_fasta_index, find_tool
        except (ImportError, ValueError):
            from nodes.common import ensure_bam_index, ensure_fasta_index, find_tool

        ensure_fasta_index(ref)
        for b in bams:
            ensure_bam_index(b)
        exe = find_tool("isoquant.py") or find_tool("isoquant") or require_tool("isoquant.py", "isoquant")
        extra = safe_extra_tokens(extra_command, {"-o", "--output"})
        out = resolve_output_dir(output_dir, "IsoQuantLongRead")
        idir = out / "isoquant_out"
        argv = [exe, "--reference", str(ref), "--bam", *[str(b) for b in bams],
                "--data_type", data_type, "--threads", str(threads), "-o", str(idir)]
        if gtf:
            argv += ["--genedb", str(gtf)]
        argv += extra
        run_checked_command(argv, out, "isoquant.py")
        tsvs = sorted(idir.rglob("*transcript_counts.tsv"))
        gtfs = sorted(idir.rglob("*transcript_models.gtf"))
        return (str(tsvs[0]) if tsvs else str(idir)), (str(gtfs[0]) if gtfs else "")


NODE_CLASS_MAPPINGS = {"IsoQuantLongRead": IsoQuantLongRead}
NODE_DISPLAY_NAME_MAPPINGS = {"IsoQuantLongRead": "IsoQuant: Long-Read Isoform Quantification"}
