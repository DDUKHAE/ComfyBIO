"""Multiple sequence alignment with MAFFT and Clustal Omega.

Python packages: none
External binary: mafft, clustalo
"""

import json
import logging
import shutil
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

_FASTA = (".fa", ".fasta", ".fna", ".faa")
_logger = logging.getLogger("ComfyBIO")


def _count_fasta_records(fasta_path: Path) -> int:
    with fasta_path.open("r", encoding="utf-8", errors="replace") as fh:
        return sum(1 for ln in fh if ln.startswith(">"))


class MafftAlign:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("aligned_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_fasta": ("STRING", {"default": ""})},
            "optional": {
                "auto": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_fasta, auto=True, threads=4, output_dir="", extra_command=""):
        check_input_format(input_fasta, "input_fasta", _FASTA)
        fasta = discover_files(input_fasta, "input_fasta", _FASTA)[0]
        seq_count = _count_fasta_records(fasta)
        if seq_count < 2:
            out = resolve_output_dir(output_dir, "MafftAlign")
            aln = out / f"{fasta.stem}.mafft.fasta"
            shutil.copyfile(fasta, aln)
            warn_msg = "Insufficient sequences (< 2) for multiple sequence alignment; skipping alignment"
            _logger.warning("MafftAlign: %s (%d sequences in %s)", warn_msg, seq_count, fasta)
            (out / "status.json").write_text(
                json.dumps({"status": "WARN", "skipped": True, "reason": warn_msg, "sequence_count": seq_count}, indent=2) + "\n",
                encoding="utf-8",
            )
            return (str(aln),)
        exe = require_tool("mafft", "mafft")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "MafftAlign")
        aln = out / f"{fasta.stem}.mafft.fasta"
        argv = [exe, "--thread", str(threads)]
        if auto:
            argv.append("--auto")
        argv += [*extra, str(fasta)]
        run_checked_command(argv, out, "mafft", expected=[aln], stdout_path=aln)
        return (str(aln),)


class ClustalOmegaAlign:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("aligned_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_fasta": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_fasta, threads=4, output_dir="", extra_command=""):
        check_input_format(input_fasta, "input_fasta", _FASTA)
        fasta = discover_files(input_fasta, "input_fasta", _FASTA)[0]
        exe = require_tool("clustalo", "clustalo")
        extra = safe_extra_tokens(extra_command, {"-i", "--in", "-o", "--out"})
        out = resolve_output_dir(output_dir, "ClustalOmegaAlign")
        aln = out / f"{fasta.stem}.clustalo.fasta"
        argv = [exe, "-i", str(fasta), "-o", str(aln), f"--threads={threads}", "--force", *extra]
        run_checked_command(argv, out, "clustalo", expected=[aln])
        return (str(aln),)


class ConcatenateMultiFasta:
    """Merge multi-sample FASTA files into one multi-FASTA normalized by sample_id for phylogenetics."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("multi_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"fasta_files": ("STRING", {"default": ""})},
            "optional": {
                "extra_alignment_fasta": ("STRING", {"default": ""}),
                "header_mode": (["sample_id", "filename", "original"], {"default": "sample_id"}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, fasta_files, extra_alignment_fasta="", header_mode="sample_id", output_dir=""):
        check_input_format(fasta_files, "fasta_files", _FASTA)
        files = discover_files(fasta_files, "fasta_files", _FASTA)
        if extra_alignment_fasta.strip():
            check_input_format(extra_alignment_fasta, "extra_alignment_fasta", _FASTA)
            files.extend(discover_files(extra_alignment_fasta, "extra_alignment_fasta", _FASTA))

        out = resolve_output_dir(output_dir, "ConcatenateMultiFasta")
        dest = out / "combined_multifasta.fasta"
        blocks: list[str] = []
        for idx, fp in enumerate(files, 1):
            label = fp.name.split(".", 1)[0] if header_mode == "sample_id" else fp.stem
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
            if header_mode == "original":
                for ln in lines:
                    if ln.strip():
                        blocks.append(ln.strip())
                continue
            seq_parts = [ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith(">")]
            if not seq_parts:
                continue
            blocks.append(f">{label}_{idx}" if header_mode == "filename" else f">{label}")
            seq = "".join(seq_parts)
            for pos in range(0, len(seq), 80):
                blocks.append(seq[pos : pos + 80])

        if not blocks:
            raise ValueError("ConcatenateMultiFasta: no sequences found in input FASTA files")
        dest.write_text("\n".join(blocks) + "\n", encoding="utf-8")
        return (str(dest),)


NODE_CLASS_MAPPINGS = {
    "MafftAlign": MafftAlign,
    "ClustalOmegaAlign": ClustalOmegaAlign,
    "ConcatenateMultiFasta": ConcatenateMultiFasta,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "MafftAlign": "MAFFT: Multiple Sequence Alignment",
    "ClustalOmegaAlign": "Clustal Omega: Multiple Sequence Alignment",
    "ConcatenateMultiFasta": "Concatenate Multi-Sample FASTA",
}
