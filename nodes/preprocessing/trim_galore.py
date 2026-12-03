"""Trim adapters and low-quality bases from single-end or paired-end FASTQ reads.

Python packages: none
External binary: trim-galore
"""

import shlex
import shutil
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

class TrimGalore:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "report")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reads_fwd": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "reads_rev": ("STRING", {"default": ""}),
                "lane_mode": (["error", "merge", "separate"], {"default": "merge"}),
                "quality": ("INT", {"default": 20, "min": 0, "max": 93}),
                "length": ("INT", {"default": 20, "min": 0, "max": 1000000}),
                "adapter": ("STRING", {"default": ""}),
                "adapter2": ("STRING", {"default": ""}),
                "stringency": ("INT", {"default": 1, "min": 1, "max": 1000000}),
                "error_rate": ("FLOAT", {"default": 0.1, "min": 0.0, "max": 1.0}),
                "rrbs": ("BOOLEAN", {"default": False}),
                "rrbs_library": (["unspecified", "directional", "non_directional"], {"default": "unspecified"}),
                "threads": ("INT", {"default": 1, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads_fwd, output_dir="", reads_rev="", quality=20, length=20,
            adapter="", adapter2="", stringency=1, error_rate=0.1, rrbs=False,
            rrbs_library="unspecified", threads=1, extra_command="", max_parallel=1,
            lane_mode="merge"):
        check_input_format(reads_fwd, 'reads_fwd', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        check_input_format(reads_rev, 'reads_rev', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        merge_dir = (
            Path(output_dir).expanduser().resolve() / "_merged_lanes"
            if str(output_dir).strip()
            else get_default_output_root() / "TrimGalore_merged_lanes"
        )
        try:
            samples = _samples(reads_fwd, reads_rev, lane_mode=lane_mode, merge_dir=merge_dir)
        except ValueError as error:
            raise ValueError(str(error).replace("read1:", "reads_fwd:").replace("read2:", "reads_rev:")) from error
        executable = find_tool("trim_galore")
        if executable is None:
            raise RuntimeError("Trim Galore! executable not found; install bioconda package trim-galore")
        extra = shlex.split(extra_command)
        flags = {token.split("=", 1)[0] for token in extra}
        reserved = {"--output_dir", "--basename", "--paired", "--no_report_file", "--output-format",
                    "--hardtrim5", "--hardtrim3", "--clock", "--implicon", "--demux", "--passthrough",
                    "--help", "--version"}
        for token in extra:
            if token.split("=", 1)[0] in reserved or (
                    token.startswith("-") and not token.startswith("--") and len(token) > 1
                    and token[1] in "ohV"):
                raise ValueError(f"extra_command: {token!r} changes managed paths, output layout, or bypasses trimming; use reads_fwd/reads_rev/output_dir")
        rrbs = rrbs or "--rrbs" in flags
        if rrbs and rrbs_library not in ("directional", "non_directional"):
            raise ValueError("rrbs_library: choose directional or non_directional from the library preparation protocol when --rrbs is enabled")
        if "--non_directional" in flags and (not rrbs or rrbs_library != "non_directional"):
            raise ValueError("rrbs_library: --non_directional requires rrbs=True and rrbs_library=non_directional")
        if adapter2 and any(rev is None for _, _, rev in samples):
            raise ValueError(f"reads_rev: {reads_rev!r}: adapter2 requires a mate for every sample")
        if "--nextseq" in flags and quality != 20:
            raise ValueError("quality: leave at default when using --nextseq, which supplies its own quality cutoff")
        out = resolve_output_dir(output_dir, "TrimGalore")

        def one(sample):
            sid, fwd, rev = sample
            work = out / sid
            work.mkdir(parents=True, exist_ok=True)
            argv = [executable, "--cores", str(threads), "--stringency", str(stringency),
                    "--error_rate", str(error_rate), "--basename", sid, "--output_dir", str(work)]
            if "--nextseq" not in flags:
                argv += ["--quality", str(quality)]
            # Omission preserves the tool's conditional default (18 with --small_rna).
            if length != 20 or "--small_rna" not in flags:
                argv += ["--length", str(length)]
            for flag, value in (("--adapter", adapter), ("--adapter2", adapter2)):
                if value:
                    argv += [flag, value]
            if rev:
                argv.append("--paired")
            if rrbs and "--rrbs" not in flags:
                argv.append("--rrbs")
            if rrbs and rrbs_library == "non_directional" and "--non_directional" not in flags:
                argv.append("--non_directional")
            argv += extra + [str(fwd)] + ([str(rev)] if rev else [])
            record_command(out, argv)
            # Remove only the expected native outputs so old files cannot mask a failed run.
            compressed = fwd.name.endswith(".gz") and "--dont_gzip" not in flags
            suffix = ".fq.gz" if compressed else ".fq"
            native = [work / (sid + ("_val_1" if rev else "_trimmed") + suffix)]
            if rev:
                native.append(work / (sid + "_val_2" + suffix))
            reports = [work / (p.name + "_trimming_report.txt") for p in (fwd, rev) if p]
            for path in native + reports:
                path.unlink(missing_ok=True)
            proc = run_tool(argv, cwd=str(work), capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"trim_galore failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check extra_command and library settings")
            for path in native + reports:
                if not path.is_file():
                    raise RuntimeError(f"trim_galore: expected output missing for {sid}: {path}; check extra_command")
            outputs = [work / f"{sid}.trimmed.R{i+1}{suffix}" for i in range(len(native))]
            for source, target in zip(native, outputs):
                source.replace(target)
            report = work / f"{sid}.trimgalore.txt"
            with report.open("wb") as stream:
                for path in reports:
                    with path.open("rb") as source:
                        shutil.copyfileobj(source, stream)
            return str(outputs[0]), str(outputs[1]) if rev else "", str(report)

        results = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in results) for i in range(3))


NODE_CLASS_MAPPINGS = {"TrimGalore": TrimGalore}
NODE_DISPLAY_NAME_MAPPINGS = {"TrimGalore": "Trim Galore: Trim Adapters and Quality"}
