"""Trim adapters and filter single-end or paired-end FASTQ reads with fastp.

Python packages: none
External binary: fastp
"""

import shlex
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_samples,
        find_tool,
        get_default_output_root,
        is_same_directory_pair,
        record_command,
        resolve_output_dir,
        run_per_sample,
        run_tool,
        sample_name,
        scan_directory,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_samples,
            find_tool,
            get_default_output_root,
            is_same_directory_pair,
            record_command,
            resolve_output_dir,
            run_per_sample,
            run_tool,
            sample_name,
            scan_directory,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_samples,
            find_tool,
            get_default_output_root,
            is_same_directory_pair,
            record_command,
            resolve_output_dir,
            run_per_sample,
            run_tool,
            sample_name,
            scan_directory,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


def _files(value, port):
    paths = []
    for raw in value.split(","):
        if not raw.strip():
            if port == "read2":
                paths.append(None)
                continue
            raise ValueError(f"{port}: empty path {raw!r}")
        path = Path(raw.strip()).expanduser().resolve()
        if path.is_dir():
            found = scan_directory(path, _FASTQ)
            if not found:
                raise ValueError(f"{port}: no FASTQ files in {path}")
            paths.extend(found)
        elif path.is_file() and path.name.lower().endswith(_FASTQ):
            paths.append(path)
        else:
            raise ValueError(f"{port}: FASTQ file or directory not found: {path}")
    return paths


def _samples(read1, read2, lane_mode="error", merge_dir=None):
    if is_same_directory_pair(read1, read2):
        read2 = ""
    fwds = _files(read1, "read1")
    if read2.strip(" ,"):
        revs = _files(read2, "read2")
        if len(fwds) != len(revs):
            raise ValueError(f"read2: {read2!r}: expected {len(fwds)} mate paths, got {len(revs)}")
        samples = [
            discover_samples(str(f), str(r) if r else "", extensions=_FASTQ, lane_mode=lane_mode, merge_dir=merge_dir)[0]
            for f, r in zip(fwds, revs)
        ]
    else:
        # Let the shared discovery routine pair R1/R2 in each directory.
        samples = []
        for raw in read1.split(","):
            path = Path(raw.strip()).expanduser().resolve()
            found = discover_samples(str(path), extensions=_FASTQ, lane_mode=lane_mode, merge_dir=merge_dir)
            if path.is_dir():
                samples.extend(s for s in found if s[1].name.lower().endswith(_FASTQ))
            else:
                samples.extend(found)
        discovered = {p for _, f, r in samples for p in (f, r) if p is not None}
        if lane_mode != "merge" and discovered != set(fwds):
            raise ValueError(f"read1: ambiguous sample names in {read1!r}; use distinct sample names in each directory")
    samples = [(sample_name(Path(sid)), f, r) for sid, f, r in samples]
    ids = [s[0] for s in samples]
    if len(set(ids)) != len(ids):
        raise ValueError(f"read1: duplicate sample ids in {read1!r}: {ids}; use distinct names before the first '.'")
    return samples


class Fastp:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "json", "html")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "read2": ("STRING", {"default": ""}),
                "lane_mode": (["error", "merge", "separate"], {"default": "merge"}),
                "qualified_quality_phred": ("INT", {"default": 15, "min": 0, "max": 93}),
                "unqualified_percent_limit": ("INT", {"default": 40, "min": 0, "max": 100}),
                "n_base_limit": ("INT", {"default": 5, "min": 0, "max": 1000000}),
                "length_required": ("INT", {"default": 15, "min": 0, "max": 1000000}),
                "detect_adapter_for_pe": ("BOOLEAN", {"default": False}),
                "correction": ("BOOLEAN", {"default": False}),
                "cut_front": ("BOOLEAN", {"default": False}),
                "cut_tail": ("BOOLEAN", {"default": False}),
                "cut_window_size": ("INT", {"default": 4, "min": 1, "max": 1000}),
                "cut_mean_quality": ("INT", {"default": 20, "min": 1, "max": 36}),
                "threads": ("INT", {"default": 3, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, output_dir="", read2="", qualified_quality_phred=15,
            unqualified_percent_limit=40, n_base_limit=5, length_required=15,
            detect_adapter_for_pe=False, correction=False, cut_front=False, cut_tail=False,
            cut_window_size=4, cut_mean_quality=20, threads=3, extra_command="", max_parallel=1,
            lane_mode="merge"):
        check_input_format(read1, 'read1', _FASTQ)
        check_input_format(read2, 'read2', _FASTQ)
        merge_dir = (
            Path(output_dir).expanduser().resolve() / "_merged_lanes"
            if str(output_dir).strip()
            else get_default_output_root() / "Fastp_merged_lanes"
        )
        samples = _samples(read1, read2, lane_mode=lane_mode, merge_dir=merge_dir)
        executable = find_tool("fastp")
        if executable is None:
            raise RuntimeError("fastp executable not found; install bioconda package fastp")
        extra = shlex.split(extra_command)
        # These options replace the path ports or bypass normal file production.
        reserved_long = {"--in1", "--in2", "--out1", "--out2", "--json", "--html",
                         "--stdin", "--stdout", "--interleaved_in", "--split", "--split_by_lines",
                         "--help", "--version"}
        for token in extra:
            if token.split("=", 1)[0] in reserved_long or (
                    token.startswith("-") and not token.startswith("--") and len(token) > 1
                    and token[1] in "iIoOjhsS?v"):
                raise ValueError(f"extra_command: {token!r} replaces managed input/output paths or bypasses file output; use read1/read2/output_dir ports")
        out = resolve_output_dir(output_dir, "Fastp")

        def one(sample):
            sid, fwd, rev = sample
            paths = [out / f"{sid}.filtered.R1.fastq.gz",
                     out / f"{sid}.filtered.R2.fastq.gz" if rev else None,
                     out / f"{sid}.fastp.json", out / f"{sid}.fastp.html"]
            argv = [executable, "-i", str(fwd), "-o", str(paths[0]),
                    "-j", str(paths[2]), "-h", str(paths[3]), "-w", str(threads),
                    "-q", str(qualified_quality_phred), "-u", str(unqualified_percent_limit),
                    "-n", str(n_base_limit), "-l", str(length_required),
                    "--cut_window_size", str(cut_window_size), "--cut_mean_quality", str(cut_mean_quality)]
            if rev:
                argv += ["-I", str(rev), "-O", str(paths[1])]
            for flag, enabled in (("--detect_adapter_for_pe", detect_adapter_for_pe),
                                  ("--correction", correction), ("--cut_front", cut_front),
                                  ("--cut_tail", cut_tail)):
                if enabled:
                    argv.append(flag)
            argv += extra
            record_command(out, argv)
            proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"fastp failed (exit {proc.returncode}) for {sid}: {proc.stderr}")
            for path in paths:
                if path is not None and not path.is_file():
                    raise RuntimeError(f"fastp: expected output missing for {sid}: {path}; check output/stream/split options in extra_command")
            return tuple(str(p) if p is not None else "" for p in paths)

        results = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in results) for i in range(4))


NODE_CLASS_MAPPINGS = {"Fastp": Fastp}
NODE_DISPLAY_NAME_MAPPINGS = {"Fastp": "fastp: Trim and QC Reads"}
