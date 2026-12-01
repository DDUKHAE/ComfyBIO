"""Maximum-likelihood phylogenetic tree inference with IQ-TREE and FastTree.

Python packages: none
External binary: iqtree2 / iqtree, FastTree
"""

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
