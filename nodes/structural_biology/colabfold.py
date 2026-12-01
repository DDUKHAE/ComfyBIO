"""Protein 3D structure prediction with ColabFold (AlphaFold2/MMseqs2).

Python packages: none
External binary: colabfold_batch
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

_FASTA = (".fa", ".fasta", ".faa")


class ColabFoldPredict:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Structural & Comparative"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("predicted_pdb", "output_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"protein_fasta": ("STRING", {"default": ""})},
            "optional": {
                "num_models": ("INT", {"default": 1, "min": 1, "max": 5}),
                "num_recycle": ("INT", {"default": 3, "min": 1, "max": 20}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, protein_fasta, num_models=1, num_recycle=3, output_dir="", extra_command=""):
        check_input_format(protein_fasta, "protein_fasta", _FASTA)
        fa = discover_files(protein_fasta, "protein_fasta", _FASTA)[0]
        exe = require_tool("colabfold_batch", "colabfold")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "ColabFoldPredict")
        cdir = out / "colabfold_out"
        cdir.mkdir(exist_ok=True)
        argv = [exe, "--num-models", str(num_models), "--num-recycle", str(num_recycle), *extra, str(fa), str(cdir)]
        run_checked_command(argv, out, "colabfold_batch")
        pdbs = sorted(cdir.glob("*.pdb"))
        return (str(pdbs[0]) if pdbs else str(cdir)), str(cdir)


NODE_CLASS_MAPPINGS = {"ColabFoldPredict": ColabFoldPredict}
NODE_DISPLAY_NAME_MAPPINGS = {"ColabFoldPredict": "ColabFold: AlphaFold2 Structure Prediction"}
