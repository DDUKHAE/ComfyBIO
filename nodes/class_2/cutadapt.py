"""cutadapt adapter/quality trimming node.

Direct cutadapt call (Trim Galore wraps cutadapt but trims mates separately and adds its
own defaults, so it cannot reproduce a published `cutadapt -a ... -A ...` command).

Python packages: none
External binary: cutadapt (Conda: bioconda::cutadapt)
Galaxy wrapper: galaxyproject/tools-iuc tools/cutadapt/cutadapt.xml
"""

import shlex
import shutil
import subprocess
from pathlib import Path

try:
    from .common import run_per_sample
except ImportError:
    from nodes.class_2.common import run_per_sample

try:
    from .common import discover_samples, record_command
except ImportError:
    from nodes.class_2.common import discover_samples, record_command


try:
    from .common import find_tool, run_tool
except ImportError:
    from nodes.class_2.common import find_tool, run_tool


def _output_dir(node_name: str, custom_dir: str = "") -> Path:
    if custom_dir and str(custom_dir).strip():
        return Path(custom_dir).expanduser().resolve()
    try:
        base = Path(__import__("folder_paths").get_output_directory())
    except Exception:
        base = Path.cwd() / "ComfyUI" / "output"
    return base / node_name


class Cutadapt:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "report")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "adapter_r1": ("STRING", {"default": "AGATCGGAAGAGC"}),
                "adapter_r2": ("STRING", {"default": "AGATCGGAAGAGC"}),
                "quality_cutoff": ("INT", {"default": 0, "min": 0, "max": 60}),
                "minimum_length": ("INT", {"default": 0, "min": 0, "max": 1000}),
                "cores": ("INT", {"default": 1, "min": 1, "max": 256}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
            },
        }

    def run(
        self,
        read1: str,
        read2: str = "",
        output_dir: str = "",
        adapter_r1: str = "AGATCGGAAGAGC",
        adapter_r2: str = "AGATCGGAAGAGC",
        quality_cutoff: int = 0,
        minimum_length: int = 0,
        cores: int = 1,
        max_parallel: int = 1,
        extra_command: str = "",
    ):
        samples = discover_samples(read1, read2)

        executable = find_tool("cutadapt")
        if not executable:
            raise RuntimeError("cutadapt executable not found on PATH; install bioconda package cutadapt")

        out = _output_dir("Cutadapt", output_dir)
        out.mkdir(parents=True, exist_ok=True)
        extra = shlex.split(extra_command) if extra_command.strip() else []

        def one(sample):
            sample_id, fwd, rev = sample
            o1 = out / f"{sample_id}_R1.fastq.gz"
            o2 = out / f"{sample_id}_R2.fastq.gz"
            report = out / f"{sample_id}_cutadapt.log"
            # --cores only exists from cutadapt 1.15; the paper used 1.9.1
            argv = [executable] + (["--cores", str(cores)] if cores > 1 else []) + [
                    f"--minimum-length={minimum_length}", f"--quality-cutoff={quality_cutoff}",
                    "-a", adapter_r1]
            if rev:
                argv += ["-A", adapter_r2, "-o", str(o1), "-p", str(o2)]
            else:
                argv += ["-o", str(o1)]
            argv += extra + [str(fwd)] + ([str(rev)] if rev else [])

            with open(report, "w", encoding="utf-8") as log:
                record_command(out, argv)
                proc = run_tool(argv, stdout=log, stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"cutadapt failed ({proc.returncode}) for {sample_id}: {proc.stderr}")
            if not o1.is_file():
                raise RuntimeError(f"cutadapt did not create {o1}")

            return str(o1), (str(o2) if rev else ""), str(report)

        r1s, r2s, reports = zip(*run_per_sample(one, samples, max_parallel))

        return (",".join(r1s), ",".join(r2s) if any(r2s) else "", ",".join(reports))


NODE_CLASS_MAPPINGS = {"Cutadapt": Cutadapt}
NODE_DISPLAY_NAME_MAPPINGS = {"Cutadapt": "cutadapt: Adapter & Quality Trimming"}

__all__ = ["Cutadapt", "NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
