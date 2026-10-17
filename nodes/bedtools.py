"""BEDTools genome coverage node.

Python packages: none
External binaries: bedtools
Galaxy wrapper: galaxyproject/tools-iuc tools/bedtools/genomeCoverageBed.xml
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



def _run_to_file(argv: list[str], out_file: Path) -> None:
    record_command(out_file.parent, argv)
    with open(out_file, "w", encoding="utf-8") as out_fp:
        proc = run_tool(argv, stdout=out_fp, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"bedtools genomecov failed ({proc.returncode}): {proc.stderr}")


def _negate_bedgraph(path: Path) -> None:
    """Flip coverage sign so two strands can share one browser track (display only)."""
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) >= 4 and not line.startswith(("track", "browser", "#")):
            v = cols[3]
            if float(v) != 0:  # flip the sign textually: keeps the exact digits bedtools wrote
                cols[3] = v[1:] if v.startswith("-") else "-" + v
        lines.append("\t".join(cols))
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _scale_per_bam(scale_factors: str, bams: list) -> list:
    """A file of "sample<TAB>value" lines (DESeq2 coverage_scale_factors), or typed values:
    positional "0.9,1.1" or by sample "s1=0.9,s2=1.1"."""
    text = scale_factors.strip()
    if text and Path(text).expanduser().is_file():
        lines = Path(text).expanduser().read_text(encoding="utf-8").splitlines()
        items = [l.strip().replace("\t", "=", 1) for l in lines if l.strip()]
    else:
        items = [x.strip() for x in scale_factors.split(",") if x.strip()]
    if not items:
        return []
    if all("=" in x for x in items):
        by_name = dict(x.split("=", 1) for x in items)
        missing = [sample_name(b) for b in bams if sample_name(b) not in by_name]
        if missing:
            raise ValueError(f"scale_factors has no value for samples {missing}; given {sorted(by_name)}")
        values = [by_name[sample_name(b)] for b in bams]
    elif len(items) == len(bams):
        values = items
    else:
        raise ValueError(f"scale_factors has {len(items)} values for {len(bams)} BAM files")
    for v in values:
        float(v)  # reject non-numeric early, before any bedtools run
    return values


class BedtoolsGenomeCoverage:
    OUTPUT_NODE = True
    OUPUT_NODE = True
    CATEGORY = "ComfyBIO/Visualization"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("fwd_bedgraph", "rev_bedgraph")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bam_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "split_strands": ("BOOLEAN", {"default": True}),
                "scale_factors": ("STRING", {"default": ""}),
                "negate_strand": (["none", "+", "-"], {"default": "none"}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
            },
        }

    def run(
        self,
        bam_file: str,
        output_dir: str = "",
        split_strands: bool = True,
        scale_factors: str = "",
        negate_strand: str = "none",
        max_parallel: int = 1,
        extra_command: str = "",
    ):
        bams = [_file(str(p), "Input BAM") for p in split_paths(bam_file)]
        if not bams:
            raise FileNotFoundError("Input BAM is empty")
        scales = _scale_per_bam(scale_factors, bams)
        if negate_strand != "none" and not split_strands:
            raise ValueError("negate_strand requires split_strands=True")

        executable = find_tool("bedtools")
        if not executable:
            raise RuntimeError(
                "bedtools executable not found on PATH; install bioconda package bedtools"
            )

        out = _output_dir("BedtoolsGenomeCoverage", output_dir)
        out.mkdir(parents=True, exist_ok=True)
        kept = shlex.split(extra_command) if extra_command.strip() else []

        def one(i):
            bam_path = bams[i]
            name = sample_name(bam_path)
            scale = ["-scale", scales[i]] if scales else []
            base_argv = [executable, "genomecov", "-ibam", str(bam_path), "-bg", "-split"] + scale + kept

            if split_strands:
                fwd_bg = out / f"{name}.forward.bedgraph"
                rev_bg = out / f"{name}.reverse.bedgraph"
                _run_to_file(base_argv + ["-strand", "+"], fwd_bg)
                _run_to_file(base_argv + ["-strand", "-"], rev_bg)
                if not fwd_bg.is_file() or fwd_bg.stat().st_size == 0:
                    raise RuntimeError(f"BEDTools failed to generate forward bedgraph at {fwd_bg}")
                if negate_strand != "none":
                    _negate_bedgraph(fwd_bg if negate_strand == "+" else rev_bg)
                return str(fwd_bg), str(rev_bg)
            else:
                cov_bg = out / f"{name}.coverage.bedgraph"
                _run_to_file(base_argv, cov_bg)
                if not cov_bg.is_file() or cov_bg.stat().st_size == 0:
                    raise RuntimeError(f"BEDTools failed to generate bedgraph at {cov_bg}")
                return str(cov_bg), ""

        fwd_out, rev_out = zip(*run_per_sample(one, range(len(bams)), max_parallel))

        return (",".join(fwd_out), ",".join(rev_out) if split_strands else "")


NODE_CLASS_MAPPINGS = {"BedtoolsGenomeCoverage": BedtoolsGenomeCoverage}
NODE_DISPLAY_NAME_MAPPINGS = {"BedtoolsGenomeCoverage": "BEDTools: BAM to bedGraph Coverage"}


# Backward compatibility aliases
BedtoolsGenomeCoverageNode = BedtoolsGenomeCoverage

__all__ = ["BedtoolsGenomeCoverage",
    "BedtoolsGenomeCoverageNode", "NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
