"""Protein 3D structure prediction with ESMFold.

Python packages: none
External binary: esm-fold (esm)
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

_FASTA = (".fa", ".fasta", ".faa")

_ESMFOLD_PY = r"""
import sys
from pathlib import Path
import esm
import torch

fa_path, out_dir, chunk_size = sys.argv[1:4]
records = []
hdr = None
seq_chunks = []
with open(fa_path, encoding="utf-8") as fh:
    for raw in fh:
        line = raw.strip()
        if not line:
            continue
        if line.startswith(">"):
            if hdr is not None:
                records.append((hdr, "".join(seq_chunks)))
            hdr = line[1:].split()[0].replace("/", "_")
            seq_chunks = []
        else:
            seq_chunks.append(line)
    if hdr is not None:
        records.append((hdr, "".join(seq_chunks)))

model = esm.pretrained.esmfold_v1().eval()
if torch.cuda.is_available():
    model = model.cuda()
model.set_chunk_size(int(chunk_size))

out_root = Path(out_dir)
out_root.mkdir(parents=True, exist_ok=True)
with torch.no_grad():
    for sid, seq in records:
        pdb_txt = model.infer_pdb(seq)
        (out_root / f"{sid}.pdb").write_text(pdb_txt, encoding="utf-8")
"""


class ESMFoldPredict:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Structural & Comparative"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("pdb_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"protein_fasta": ("STRING", {"default": ""})},
            "optional": {
                "chunk_size": ("INT", {"default": 128, "min": 16, "max": 512}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, protein_fasta, chunk_size=128, output_dir="", extra_command=""):
        check_input_format(protein_fasta, "protein_fasta", _FASTA)
        fa = discover_files(protein_fasta, "protein_fasta", _FASTA)[0]
        extra = safe_extra_tokens(extra_command, {"-i", "-o"})
        out = resolve_output_dir(output_dir, "ESMFoldPredict")
        pdir = out / "esmfold_pdbs"
        pdir.mkdir(exist_ok=True)
        exe = find_tool("esm-fold")
        if exe:
            argv = [exe, "-i", str(fa), "-o", str(pdir), "--chunk-size", str(chunk_size), *extra]
            run_checked_command(argv, out, "esm-fold")
        else:
            py = require_tool("python", "fair-esm")
            script = out / "run_esmfold.py"
            script.write_text(_ESMFOLD_PY, encoding="utf-8")
            run_checked_command([py, str(script), str(fa), str(pdir), str(chunk_size)], out, "esmfold")
        return (str(pdir),)


NODE_CLASS_MAPPINGS = {"ESMFoldPredict": ESMFoldPredict}
NODE_DISPLAY_NAME_MAPPINGS = {"ESMFoldPredict": "ESMFold: Language-Model Structure Prediction"}
