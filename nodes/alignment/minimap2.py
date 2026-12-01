"""Index references and align long/short reads or transcripts with minimap2.

Python packages: none
External binary: minimap2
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
        scan_directory,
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
            scan_directory,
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
            scan_directory,
        )

_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz", ".mmi")
_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_READS = _FASTQ + (".fa", ".fasta", ".fa.gz", ".fasta.gz")


def _resolve_reads(reads_fwd: str, reads_rev: str, ref: Path):
    """Resolve Minimap2 read inputs, preferring FASTQ files when a folder also holds reference FASTAs."""
    fwd_entries = [item.strip() for item in reads_fwd.split(",") if item.strip()]
    fwd_dir = Path(fwd_entries[0]).expanduser().resolve() if len(fwd_entries) == 1 else None
    rev_entries = [item.strip() for item in reads_rev.split(",") if item.strip()]
    rev_same_or_empty = not rev_entries or (
        len(rev_entries) == 1
        and fwd_dir is not None
        and Path(rev_entries[0]).expanduser().resolve() == fwd_dir
    )
    if fwd_dir is not None and fwd_dir.is_dir() and rev_same_or_empty and scan_directory(fwd_dir, _FASTQ):
        return resolve_paired_inputs(reads_fwd, reads_rev, "reads_fwd", "reads_rev", _FASTQ)
    samples = resolve_paired_inputs(reads_fwd, reads_rev, "reads_fwd", "reads_rev", _READS)
    if fwd_dir is not None and fwd_dir.is_dir() and len(samples) > 1:
        ref_resolved = ref.resolve()
        filtered = [sample for sample in samples if sample[1].resolve() != ref_resolved]
        if filtered:
            return filtered
    return samples


class Minimap2Index:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("mmi_index",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reference_fasta": ("STRING", {"default": ""})},
            "optional": {
                "preset": (["map-ont", "map-pb", "map-hifi", "splice", "sr", "asm5"], {"default": "map-ont"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reference_fasta, preset="map-ont", threads=4, output_dir="", extra_command=""):
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("minimap2", "minimap2")
        extra = safe_extra_tokens(extra_command, {"-d"})
        out = resolve_output_dir(output_dir, "Minimap2Index")
        mmi = out / f"{ref.stem}.mmi"
        argv = [exe, "-x", preset, "-t", str(threads), "-d", str(mmi), *extra, str(ref)]
        run_checked_command(argv, out, "minimap2 index", expected=[mmi])
        return (str(mmi),)


class Minimap2Align:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("aligned_sam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "reference": ("STRING", {"default": ""}),
                "reads_fwd": ("STRING", {"default": ""}),
            },
            "optional": {
                "reads_rev": ("STRING", {"default": ""}),
                "preset": (["map-ont", "map-pb", "map-hifi", "splice", "splice:hq", "sr", "asm5", "asm10"], {"default": "map-ont"}),
                "output_format": (["sam", "paf"], {"default": "sam"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        reference,
        reads_fwd,
        reads_rev="",
        preset="map-ont",
        output_format="sam",
        threads=4,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(reference, "reference", _FASTA)
        check_input_format(reads_fwd, "reads_fwd", _READS)
        check_input_format(reads_rev, "reads_rev", _READS)
        ref = discover_files(reference, "reference", _FASTA)[0]
        samples = _resolve_reads(reads_fwd, reads_rev, ref)
        exe = require_tool("minimap2", "minimap2")
        extra = safe_extra_tokens(extra_command, {"-o"})
        out = resolve_output_dir(output_dir, "Minimap2Align")

        def one(sample):
            sid, fwd, rev = sample
            dest = out / f"{sid}.minimap2.{output_format}"
            argv = [exe, "-x", preset, "-t", str(threads)]
            if output_format == "sam":
                argv.append("-a")
            argv += ["-o", str(dest), *extra, str(ref), str(fwd)] + ([str(rev)] if rev else [])
            run_checked_command(argv, out, "minimap2", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"Minimap2Index": Minimap2Index, "Minimap2Align": Minimap2Align}
NODE_DISPLAY_NAME_MAPPINGS = {
    "Minimap2Index": "minimap2: Build Index",
    "Minimap2Align": "minimap2: Align Long/Short Reads",
}
