"""Trim adapters and low-quality bases from single-end or paired-end FASTQ reads.

Python packages: none
External binary: cutadapt
"""

import shlex
from pathlib import Path

try:
    from ..common import check_input_format, find_tool, get_default_output_root, record_command, resolve_output_dir, run_per_sample, run_tool
    from .fastp import _samples
except (ImportError, ValueError):
    try:
        from .common import check_input_format, find_tool, get_default_output_root, record_command, resolve_output_dir, run_per_sample, run_tool
        from .fastp import _samples
    except (ImportError, ValueError):
        from nodes.common import check_input_format, find_tool, get_default_output_root, record_command, resolve_output_dir, run_per_sample, run_tool
        from nodes.fastp import _samples

class Cutadapt:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "report")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "lane_mode": (["error", "merge", "separate"], {"default": "merge"}),
                "adapter_r1": ("STRING", {"default": ""}),
                "adapter_r2": ("STRING", {"default": ""}),
                "quality_cutoff": ("INT", {"default": 0, "min": 0, "max": 93}),
                "minimum_length": ("INT", {"default": 0, "min": 0, "max": 1000000}),
                "cores": ("INT", {"default": 1, "min": 0, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "error_rate": ("FLOAT", {"default": 0.1, "min": 0.0, "max": 1000000.0}),
                "overlap": ("INT", {"default": 3, "min": 1, "max": 1000000}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", adapter_r1="", adapter_r2="", quality_cutoff=0,
            minimum_length=0, cores=1, extra_command="", max_parallel=1,
            error_rate=0.1, overlap=3, output_dir="", lane_mode="merge"):
        check_input_format(read1, 'read1', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        check_input_format(read2, 'read2', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        merge_dir = (
            Path(output_dir).expanduser().resolve() / "_merged_lanes"
            if str(output_dir).strip()
            else get_default_output_root() / "Cutadapt_merged_lanes"
        )
        samples = _samples(read1, read2, lane_mode=lane_mode, merge_dir=merge_dir)
        if adapter_r2 and any(rev is None for _, _, rev in samples):
            raise ValueError("adapter_r2: requires read2 for every sample; supply mate paths or leave adapter_r2 empty")
        executable = find_tool("cutadapt")
        if executable is None:
            raise RuntimeError("cutadapt executable not found; install bioconda package cutadapt")
        extra = shlex.split(extra_command)
        for token in extra:
            if token.split("=", 1)[0] in {
                    "--output", "--paired-output", "--interleaved", "--fasta", "--help", "--version"} or (
                    token.startswith("-") and not token.startswith("--") and len(token) > 1
                    and token[1] in "oph"):
                raise ValueError(f"extra_command: {token!r} replaces managed FASTQ outputs or bypasses execution; use read1/read2/output_dir")
        help_proc = run_tool([executable, "--help"], capture_output=True, text=True)
        if help_proc.returncode:
            raise RuntimeError(f"cutadapt --help failed: {help_proc.stderr}")
        # Cutadapt 1.9.1 has no multicore option; retain -j on versions that support it.
        core_args = ["-j", str(cores)] if "--cores" in help_proc.stdout else []
        out = resolve_output_dir(output_dir, "Cutadapt")

        def one(sample):
            sid, fwd, rev = sample
            first = out / f"{sid}.trimmed.R1.fastq.gz"
            second = out / f"{sid}.trimmed.R2.fastq.gz" if rev else None
            report = out / f"{sid}.cutadapt.txt"
            argv = [executable] + core_args + ["-q", str(quality_cutoff),
                    "-m", str(minimum_length), "-e", str(error_rate), "-O", str(overlap),
                    "-o", str(first)]
            if adapter_r1:
                argv += ["-a", adapter_r1]
            if rev:
                argv += ["-p", str(second)]
                if adapter_r2:
                    argv += ["-A", adapter_r2]
            argv += extra + [str(fwd)] + ([str(rev)] if rev else [])
            record_command(out, argv)
            with report.open("w", encoding="utf-8") as stream:
                proc = run_tool(argv, cwd=str(out), stdout=stream, stderr=-1, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"cutadapt failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check adapters and extra_command")
            for path in (first, second, report):
                if path is not None and not path.is_file():
                    raise RuntimeError(f"cutadapt: expected output missing for {sid}: {path}; check extra_command")
            return str(first), str(second) if second else "", str(report)

        results = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in results) for i in range(3))


NODE_CLASS_MAPPINGS = {"Cutadapt": Cutadapt}
NODE_DISPLAY_NAME_MAPPINGS = {"Cutadapt": "cutadapt: Trim Adapters and Quality"}
