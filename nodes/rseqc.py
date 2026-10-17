"""RSeQC (RNA-seq Quality Control package) nodes.

Python packages: RSeQC
External binaries: geneBody_coverage.py, junction_saturation.py, infer_experiment.py
Galaxy wrapper: galaxyproject/tools-iuc tools/rseqc/
"""

import shlex
import shutil
import subprocess
import sys
from pathlib import Path


try:
    from .common import find_tool, run_tool
except ImportError:
    from nodes.common import find_tool, run_tool


def _file(value: str, label: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"{label} is not a file: {path}")
    return path

def _output_dir(node_name: str, custom_dir: str = "") -> Path:
    if custom_dir and str(custom_dir).strip():
        out = Path(custom_dir).expanduser().resolve()
    else:
        try:
            folder_paths = __import__("folder_paths")
            base = Path(folder_paths.get_output_directory())
        except Exception:
            base = Path.cwd() / "ComfyUI" / "output"
        out = base / node_name
    return out



def _run(argv: list[str], cwd: Path) -> None:
    try:
        run_tool(argv, cwd=str(cwd), check=True)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"RSeQC tool exited with code {e.returncode}: {shlex.join(argv)}") from e


class RSeQCInferExperiment:
    OUTPUT_NODE = True
    OUPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("infer_experiment_txt",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bam_file": ("STRING", {"default": ""}),
                "ref_gene_bed": ("STRING", {"default": ""}),
            },
            "optional": {
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, bam_file: str, ref_gene_bed: str, output_dir: str = "", extra_command: str = ""):
        bam_path = _file(bam_file, "Input BAM")
        bed_path = _file(ref_gene_bed, "Reference Gene BED12")

        executable = find_tool("infer_experiment.py")
        if not executable:
            raise RuntimeError(
                "infer_experiment.py not found on PATH; install bioconda package rseqc"
            )

        out = _output_dir("RSeQCInferExperiment", output_dir)
        out.mkdir(parents=True, exist_ok=True)


        out_txt = out / f"{bam_path.stem}_infer_experiment.txt"
        kept = shlex.split(extra_command) if extra_command.strip() else []
        with open(out_txt, "w", encoding="utf-8") as wf:
            proc = run_tool([executable, "-i", str(bam_path), "-r", str(bed_path)] + kept, stdout=wf, stderr=subprocess.PIPE, text=True)

        if proc.returncode != 0:
            raise RuntimeError(f"infer_experiment.py failed: {proc.stderr}")

        return (str(out_txt),)


NODE_CLASS_MAPPINGS = {
    "RSeQCInferExperiment": RSeQCInferExperiment,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "RSeQCInferExperiment": "RSeQC: Infer Experiment Strandedness",
}


# Backward compatibility aliases
RSeQCInferExperimentNode = RSeQCInferExperiment

__all__ = [
    "RSeQCInferExperiment",
    "RSeQCInferExperimentNode",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
]
