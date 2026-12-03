"""Maximum-likelihood phylogenetic tree inference with IQ-TREE and FastTree.

Python packages: none
External binary: iqtree2 / iqtree, FastTree
"""

import json
import logging
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        find_tool,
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
            find_tool,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            find_tool,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )

_ALN = (".fa", ".fasta", ".aln", ".phy")
_logger = logging.getLogger("ComfyBIO")


def _count_alignment_sequences(aln_path: Path) -> int:
    with aln_path.open("r", encoding="utf-8", errors="replace") as fh:
        lines = [ln.strip() for ln in fh if ln.strip()]
    if not lines:
        return 0
    if lines[0].startswith(">"):
        return sum(1 for ln in lines if ln.startswith(">"))
    # PHYLIP first line holds "<n_taxa> <seq_len>"
    parts = lines[0].split()
    if parts and parts[0].isdigit():
        return int(parts[0])
    return len(lines)


class IqTreePhylogeny:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("treefile_nwk", "iqtree_log")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"alignment_fasta": ("STRING", {"default": ""})},
            "optional": {
                "model": ("STRING", {"default": "MFP"}),
                "bootstrap": ("INT", {"default": 1000, "min": 0, "max": 10000}),
                "threads": ("STRING", {"default": "AUTO"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, alignment_fasta, model="MFP", bootstrap=1000, threads="AUTO", output_dir="", extra_command=""):
        check_input_format(alignment_fasta, "alignment_fasta", _ALN)
        aln = discover_files(alignment_fasta, "alignment_fasta", _ALN)[0]
        seq_count = _count_alignment_sequences(aln)
        if seq_count < 3:
            out = resolve_output_dir(output_dir, "IqTreePhylogeny")
            tree = out / f"{aln.stem}.treefile"
            log = out / f"{aln.stem}.iqtree"
            warn_msg = "Insufficient sequences (< 3) for ML phylogenetic tree reconstruction; skipping IQ-TREE"
            _logger.warning("IqTreePhylogeny: %s (%d sequences in %s)", warn_msg, seq_count, aln)
            tree.write_text(f"# WARN: {warn_msg}\n", encoding="utf-8")
            log.write_text(f"WARN: {warn_msg}\n", encoding="utf-8")
            (out / "status.json").write_text(
                json.dumps({"status": "WARN", "skipped": True, "reason": warn_msg, "sequence_count": seq_count}, indent=2) + "\n",
                encoding="utf-8",
            )
            return str(tree), str(log)
        exe = find_tool("iqtree2") or require_tool("iqtree", "iqtree")
        extra = safe_extra_tokens(extra_command, {"-s", "--prefix"})
        out = resolve_output_dir(output_dir, "IqTreePhylogeny")
        prefix = out / aln.stem
        tree = out / f"{aln.stem}.treefile"
        log = out / f"{aln.stem}.iqtree"
        argv = [exe, "-s", str(aln), "-m", model, "-T", str(threads), "--prefix", str(prefix), "-redo"]
        if bootstrap >= 1000:
            argv += ["-B", str(bootstrap)]
        argv += extra
        run_checked_command(argv, out, "iqtree", expected=[tree])
        return str(tree), (str(log) if log.exists() else "")


class FastTreePhylogeny:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("treefile_nwk",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"alignment_fasta": ("STRING", {"default": ""})},
            "optional": {
                "nucleotide": ("BOOLEAN", {"default": True}),
                "gtr": ("BOOLEAN", {"default": True}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, alignment_fasta, nucleotide=True, gtr=True, output_dir="", extra_command=""):
        check_input_format(alignment_fasta, "alignment_fasta", _ALN)
        aln = discover_files(alignment_fasta, "alignment_fasta", _ALN)[0]
        seq_count = _count_alignment_sequences(aln)
        if seq_count < 3:
            out = resolve_output_dir(output_dir, "FastTreePhylogeny")
            nwk = out / f"{aln.stem}.fasttree.nwk"
            warn_msg = "Insufficient sequences (< 3) for phylogenetic tree construction; skipping tree"
            _logger.warning("FastTreePhylogeny: %s (%d sequences in %s)", warn_msg, seq_count, aln)
            nwk.write_text(f"# WARN: {warn_msg}\n", encoding="utf-8")
            (out / "status.json").write_text(
                json.dumps({"status": "WARN", "skipped": True, "reason": warn_msg, "sequence_count": seq_count}, indent=2) + "\n",
                encoding="utf-8",
            )
            return (str(nwk),)
        exe = find_tool("FastTreeMP") or require_tool("FastTree", "fasttree")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "FastTreePhylogeny")
        nwk = out / f"{aln.stem}.fasttree.nwk"
        argv = [exe]
        if nucleotide:
            argv.append("-nt")
            if gtr:
                argv.append("-gtr")
        argv += [*extra, str(aln)]
        run_checked_command(argv, out, "FastTree", expected=[nwk], stdout_path=nwk)
        return (str(nwk),)


NODE_CLASS_MAPPINGS = {"IqTreePhylogeny": IqTreePhylogeny, "FastTreePhylogeny": FastTreePhylogeny}
NODE_DISPLAY_NAME_MAPPINGS = {
    "IqTreePhylogeny": "IQ-TREE: Maximum-Likelihood Phylogeny",
    "FastTreePhylogeny": "FastTree: Fast Approximate ML Tree",
}
