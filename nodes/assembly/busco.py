"""Assess genome, transcriptome, and proteome completeness with BUSCO.

Python packages: none
External binary: busco
"""

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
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
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTA = (".fa", ".fasta", ".fna", ".faa")


class BuscoAssess:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("short_summary_txt", "busco_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"assembly_fasta": ("STRING", {"default": ""})},
            "optional": {
                "mode": (["genome", "transcriptome", "proteins"], {"default": "genome"}),
                "lineage": ("STRING", {"default": "bacteria_odb10"}),
                "auto_lineage": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, assembly_fasta, mode="genome", lineage="bacteria_odb10", auto_lineage=True, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(assembly_fasta, "assembly_fasta", _FASTA)
        samples = resolve_single_inputs(assembly_fasta, "assembly_fasta", _FASTA)
        exe = require_tool("busco", "busco")
        extra = safe_extra_tokens(extra_command, {"-i", "--in", "-o", "--out", "--out_path"})
        out = resolve_output_dir(output_dir, "BuscoAssess")

        def one(sample):
            sid, fa = sample
            run_name = f"{sid}_busco"
            argv = [exe, "-i", str(fa), "-o", run_name, "--out_path", str(out), "-m", mode, "-c", str(threads), "-f"]
            if auto_lineage:
                argv.append("--auto-lineage")
            elif lineage.strip():
                argv += ["-l", lineage.strip()]
            argv += extra
            run_checked_command(argv, out, "busco", sid=sid)
            rdir = out / run_name
            summaries = sorted(rdir.glob("short_summary*.txt"))
            return (str(summaries[0]) if summaries else str(rdir)), str(rdir)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"BuscoAssess": BuscoAssess}
NODE_DISPLAY_NAME_MAPPINGS = {"BuscoAssess": "BUSCO: Assembly Completeness"}
