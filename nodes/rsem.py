"""RSEM (RNA-Seq by Expectation-Maximization) node.

Python packages: none
External binaries: rsem-prepare-reference, rsem-calculate-expression
Galaxy wrapper: galaxyproject/tools-iuc tools/rsem/
"""

import shlex
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from .common import record_command, sample_name, split_paths, run_per_sample
except ImportError:
    from nodes.common import record_command, sample_name, split_paths, run_per_sample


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
    record_command(cwd, argv)
    try:
        run_tool(argv, cwd=str(cwd), check=True)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"RSEM exited with code {e.returncode}: {shlex.join(argv)}") from e


def _reference_prefix(ref_dir: str) -> str:
    """RSEM wants a prefix; the reference folder holds exactly one <prefix>.grp."""
    d = Path(ref_dir).expanduser().resolve()
    if not d.is_dir():
        raise FileNotFoundError(f"rsem_reference_dir is not a folder: {d}")
    grp = sorted(d.glob("*.grp"))
    if len(grp) != 1:
        raise FileNotFoundError(f"rsem_reference_dir {d} must hold exactly one <prefix>.grp, found {len(grp)}")
    return str(grp[0])[: -len(".grp")]


def _rsem_strandedness(value: str) -> str:
    """RSEM cannot infer strandedness; silently falling back to unstranded skews counts."""
    s = str(value).strip().lower()
    if s in ("reverse", "rf", "isr", "sr"):
        return "reverse"  # == --forward-prob 0
    if s in ("forward", "fr", "isf", "sf"):
        return "forward"  # == --forward-prob 1
    if s in ("none", "unstranded", "iu", "u"):
        return "none"  # == --forward-prob 0.5
    raise ValueError(
        f"RSEM strandedness must be explicit (none/forward/reverse), got {value!r}; "
        "run RSeQCInferExperiment or InferStrandedness first"
    )


class RSEMPrepareReference:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("rsem_reference_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "genome_fasta": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "reference_name": ("STRING", {"default": "rsem_ref"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 128}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        genome_fasta: str,
        gtf_file: str,
        output_dir: str = "",
        reference_name: str = "rsem_ref",
        threads: int = 4,
        extra_command: str = "",
    ):
        fasta = _file(genome_fasta, "Genome FASTA")
        gtf = _file(gtf_file, "GTF annotation")

        executable = find_tool("rsem-prepare-reference")
        if not executable:
            raise RuntimeError("rsem-prepare-reference executable not found on PATH; install bioconda package rsem")

        out = _output_dir("RSEMPrepareReference", output_dir)
        out.mkdir(parents=True, exist_ok=True)
        ref_dir = out / reference_name
        ref_dir.mkdir(parents=True, exist_ok=True)
        prefix = ref_dir / reference_name

        argv = [executable, "--gtf", str(gtf), "--num-threads", str(threads)]
        if extra_command.strip():
            argv.extend(shlex.split(extra_command))
        argv += [str(fasta), str(prefix)]
        _run(argv, out)

        for ext in (".grp", ".ti", ".seq", ".transcripts.fa"):
            p = Path(f"{prefix}{ext}")
            if not p.is_file() or p.stat().st_size == 0:
                raise RuntimeError(f"RSEM reference incomplete, missing {p}")
        return (str(ref_dir),)


class RSEMCalculateExpression:
    OUTPUT_NODE = True
    OUPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("genes_results_tsv", "isoforms_results_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "transcriptome_bam": ("STRING", {"default": ""}),
                "rsem_reference_dir": ("STRING", {"default": ""}),
            },
            "optional": {
                "strandedness": (["none", "forward", "reverse"], {"default": "none"}),
                "paired_end": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 128}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
            },
        }

    def run(
        self,
        transcriptome_bam: str,
        rsem_reference_dir: str,
        output_dir: str = "",
        strandedness: str = "none",
        paired_end: bool = True,
        threads: int = 4,
        max_parallel: int = 1,
        extra_command: str = "",
    ):
        bams = [_file(str(p), "Transcriptome BAM") for p in split_paths(transcriptome_bam)]
        if not bams:
            raise FileNotFoundError("Transcriptome BAM input is empty")

        executable = find_tool("rsem-calculate-expression")
        if not executable:
            raise RuntimeError("rsem-calculate-expression executable not found on PATH; install bioconda package rsem")

        out = _output_dir("RSEMCalculateExpression", output_dir)
        out.mkdir(parents=True, exist_ok=True)
        reference_prefix = _reference_prefix(rsem_reference_dir)

        genes, isoforms = zip(*run_per_sample(
            lambda bam_path: self._one(executable, bam_path, reference_prefix, out, strandedness, paired_end,
                                       threads, extra_command), bams, max_parallel))
        return (",".join(genes), ",".join(isoforms))

    @staticmethod
    def _one(executable, bam_path, reference_prefix, out, strandedness, paired_end, threads, extra_command):
        sample_prefix = str(out / f"{sample_name(bam_path)}")

        argv = [
            executable,
            "--bam",
            "--num-threads",
            str(threads),
        ]
        if paired_end:
            argv.append("--paired-end")

        argv += ["--strandedness", _rsem_strandedness(strandedness)]

        argv += [str(bam_path), reference_prefix, sample_prefix]

        if extra_command.strip():
            argv.extend(shlex.split(extra_command))
        _run(argv, out)

        genes_out = Path(f"{sample_prefix}.genes.results")
        isoforms_out = Path(f"{sample_prefix}.isoforms.results")

        if not genes_out.is_file() or genes_out.stat().st_size == 0:
            raise RuntimeError(f"RSEM failed to produce genes results at {genes_out}")

        return str(genes_out), (str(isoforms_out) if isoforms_out.is_file() else "")


NODE_CLASS_MAPPINGS = {
    "RSEMPrepareReference": RSEMPrepareReference,
    "RSEMCalculateExpression": RSEMCalculateExpression,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "RSEMPrepareReference": "RSEM: Prepare Reference",
    "RSEMCalculateExpression": "RSEM: Calculate Expression from BAM",
}


# Backward compatibility aliases
RSEMCalculateExpressionNode = RSEMCalculateExpression

__all__ = ["RSEMPrepareReference", "RSEMCalculateExpression",
    "RSEMCalculateExpressionNode", "NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
