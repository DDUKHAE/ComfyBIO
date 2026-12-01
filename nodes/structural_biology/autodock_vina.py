"""Protein-ligand molecular docking with AutoDock Vina.

Python packages: none
External binary: vina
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

_PDBQT = (".pdbqt",)


class AutoDockVinaDock:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Structural & Comparative"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("docked_pdbqt",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "receptor_pdbqt": ("STRING", {"default": ""}),
                "ligand_pdbqt": ("STRING", {"default": ""}),
            },
            "optional": {
                "center_x": ("FLOAT", {"default": 0.0, "min": -500.0, "max": 500.0}),
                "center_y": ("FLOAT", {"default": 0.0, "min": -500.0, "max": 500.0}),
                "center_z": ("FLOAT", {"default": 0.0, "min": -500.0, "max": 500.0}),
                "size_x": ("FLOAT", {"default": 20.0, "min": 1.0, "max": 200.0}),
                "size_y": ("FLOAT", {"default": 20.0, "min": 1.0, "max": 200.0}),
                "size_z": ("FLOAT", {"default": 20.0, "min": 1.0, "max": 200.0}),
                "exhaustiveness": ("INT", {"default": 8, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        receptor_pdbqt,
        ligand_pdbqt,
        center_x=0.0,
        center_y=0.0,
        center_z=0.0,
        size_x=20.0,
        size_y=20.0,
        size_z=20.0,
        exhaustiveness=8,
        output_dir="",
        extra_command="",
    ):
        check_input_format(receptor_pdbqt, "receptor_pdbqt", _PDBQT)
        check_input_format(ligand_pdbqt, "ligand_pdbqt", _PDBQT)
        rec = discover_files(receptor_pdbqt, "receptor_pdbqt", _PDBQT)[0]
        lig = discover_files(ligand_pdbqt, "ligand_pdbqt", _PDBQT)[0]
        exe = require_tool("vina", "vina")
        extra = safe_extra_tokens(extra_command, {"--receptor", "--ligand", "--out"})
        out = resolve_output_dir(output_dir, "AutoDockVinaDock")
        docked = out / f"{lig.stem}.docked.pdbqt"
        argv = [
            exe, "--receptor", str(rec), "--ligand", str(lig), "--out", str(docked),
            "--center_x", str(center_x), "--center_y", str(center_y), "--center_z", str(center_z),
            "--size_x", str(size_x), "--size_y", str(size_y), "--size_z", str(size_z),
            "--exhaustiveness", str(exhaustiveness), *extra,
        ]
        run_checked_command(argv, out, "vina", expected=[docked])
        return (str(docked),)


NODE_CLASS_MAPPINGS = {"AutoDockVinaDock": AutoDockVinaDock}
NODE_DISPLAY_NAME_MAPPINGS = {"AutoDockVinaDock": "AutoDock Vina: Molecular Docking"}
