"""Multiple sequence alignment with MAFFT and Clustal Omega.

Python packages: none
External binary: mafft, clustalo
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

_FASTA = (".fa", ".fasta", ".fna", ".faa")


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


NODE_CLASS_MAPPINGS = {"MafftAlign": MafftAlign, "ClustalOmegaAlign": ClustalOmegaAlign}
NODE_DISPLAY_NAME_MAPPINGS = {
    "MafftAlign": "MAFFT: Multiple Sequence Alignment",
    "ClustalOmegaAlign": "Clustal Omega: Multiple Sequence Alignment",
}
