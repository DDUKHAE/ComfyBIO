"""Count reads mapped to genomic features (genes/exons) with Subread featureCounts.

Python packages: none
External binary: featureCounts (subread)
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

_BAM = (".bam", ".sam")
_ANN = (".gtf", ".gff", ".gff3", ".saf")


class FeatureCounts:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("counts_txt", "summary_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bams": ("STRING", {"default": ""}),
                "annotation_gtf": ("STRING", {"default": ""}),
            },
            "optional": {
                "feature_type": ("STRING", {"default": "exon"}),
                "attribute_type": ("STRING", {"default": "gene_id"}),
                "paired_end": ("BOOLEAN", {"default": True}),
                "strandedness": (["0", "1", "2"], {"default": "0"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        input_bams,
        annotation_gtf,
        feature_type="exon",
        attribute_type="gene_id",
        paired_end=True,
        strandedness="0",
        threads=4,
        output_dir="",
        extra_command="",
    ):
        check_input_format(input_bams, "input_bams", _BAM)
        check_input_format(annotation_gtf, "annotation_gtf", _ANN)
        bams = discover_files(input_bams, "input_bams", _BAM)
        ann = discover_files(annotation_gtf, "annotation_gtf", _ANN)[0]
        exe = require_tool("featureCounts", "subread")
        extra = safe_extra_tokens(extra_command, {"-a", "-o"})
        out = resolve_output_dir(output_dir, "FeatureCounts")
        counts = out / "featureCounts.txt"
        summary = out / "featureCounts.txt.summary"
        argv = [exe, "-a", str(ann), "-o", str(counts), "-t", feature_type, "-g", attribute_type,
                "-s", str(strandedness), "-T", str(threads)]
        if paired_end:
            argv.append("-p")
        argv += extra + [str(b) for b in bams]
        run_checked_command(argv, out, "featureCounts", expected=[counts, summary])
        return str(counts), str(summary)


NODE_CLASS_MAPPINGS = {"FeatureCounts": FeatureCounts}
NODE_DISPLAY_NAME_MAPPINGS = {"FeatureCounts": "featureCounts: Count Mapped Reads"}
