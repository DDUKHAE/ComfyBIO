"""Trim single-end or paired-end FASTQ reads with ordered Trimmomatic steps.

Python packages: none
External binary: trimmomatic
"""

import shlex
from pathlib import Path

try:
    from .common import check_input_format, find_tool, record_command, run_per_sample, run_tool
    from .fastp import _samples
except ImportError:
    from nodes.common import check_input_format, find_tool, record_command, run_per_sample, run_tool
    from nodes.fastp import _samples


class Trimmomatic:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",) * 5
    RETURN_NAMES = ("read1", "read2", "unpaired_read1", "unpaired_read2", "report")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "trimming_steps": ("STRING", {"default": "", "multiline": True,
                    "tooltip": "Explicit SE/PE mode requires ordered steps, e.g. SLIDINGWINDOW:4:20 MINLEN:36. Quote steps containing spaces. No implicit adapter selection."}),
                "phred": (["auto", "33", "64"], {"default": "auto"}),
                "validate_pairs": ("BOOLEAN", {"default": False}),
                "threads": ("INT", {"default": 0, "min": 0, "max": 256,
                                     "tooltip": "0 uses Trimmomatic's automatic thread count."}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", trimming_steps="", phred="auto", validate_pairs=False,
            threads=0, extra_command="", max_parallel=1, output_dir=""):
        check_input_format(read1, 'read1', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        check_input_format(read2, 'read2', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        samples = _samples(read1, read2)
        executable = find_tool("trimmomatic")
        if executable is None:
            raise RuntimeError("trimmomatic executable not found; install bioconda package trimmomatic")
        if phred not in ("auto", "33", "64"):
            raise ValueError("phred: select auto, 33 or 64 matching the input FASTQ quality encoding")
        if validate_pairs and any(rev is None for _, _, rev in samples):
            raise ValueError("validate_pairs: requires read2 for every sample")
        if not 0 <= threads <= 256 or not 1 <= max_parallel <= 64:
            raise ValueError("threads must be 0..256; max_parallel must be 1..64")
        steps = shlex.split(trimming_steps)
        extra = shlex.split(extra_command)
        for token in steps + extra:
            if token.split("=", 1)[0] in {
                    "-basein", "-baseout", "-summary", "-version", "--version", "-help", "--help"}:
                raise ValueError(f"extra_command/trimming_steps: {token!r} replaces managed paths or bypasses execution; use path ports")
        if any(step.startswith('-') for step in steps):
            raise ValueError("trimming_steps: use ordered STEP:parameters tokens; put CLI options in extra_command")
        # Options may occur among positional arguments in Trimmomatic. Appending extra
        # preserves both CLI option parsing and the order of additional trimming steps.
        if not steps and not any(not token.startswith('-') and ':' in token for token in extra):
            raise ValueError("trimming_steps: explicit SE/PE mode requires steps; choose e.g. SLIDINGWINDOW:4:20 MINLEN:36 for your reads, or supply steps in extra_command")
        if output_dir:
            out = Path(output_dir).expanduser().resolve()
        else:
            try:
                import folder_paths
            except ImportError:
                out = Path("output/Trimmomatic").resolve()
            else:
                out = Path(folder_paths.get_output_directory()).resolve() / "Trimmomatic"
        out.mkdir(parents=True, exist_ok=True)

        input_paths = {p for _, fwd, rev in samples for p in (fwd, rev) if p is not None}

        def one(sample):
            sid, fwd, rev = sample
            paths = [out / f"{sid}.trimmed.R1.fastq.gz",
                     out / f"{sid}.trimmed.R2.fastq.gz" if rev else None,
                     out / f"{sid}.unpaired.R1.fastq.gz" if rev else None,
                     out / f"{sid}.unpaired.R2.fastq.gz" if rev else None,
                     out / f"{sid}.trimmomatic.txt"]
            argv = [executable, "PE" if rev else "SE", "-threads", str(threads),
                    "-summary", str(paths[4])]
            if phred != "auto":
                argv.append("-phred" + phred)
            if validate_pairs:
                argv.append("-validatePairs")
            argv += [str(fwd)] + ([str(rev)] if rev else [])
            argv += [str(paths[i]) for i in ((0, 2, 1, 3) if rev else (0,))]
            argv += steps + extra
            for path in paths:
                if path in input_paths:
                    raise ValueError(f"output_dir: output would overwrite input {path}; choose another directory")
            for path in paths:
                if path is not None:
                    path.unlink(missing_ok=True)
            record_command(out, argv)
            proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"trimmomatic failed (exit {proc.returncode}) for {sid}: {proc.stderr}; check phred, trimming_steps and extra_command")
            for path in paths:
                if path is not None and not path.is_file():
                    raise RuntimeError(f"trimmomatic: expected output missing for {sid}: {path}; check trimming_steps and extra_command")
            return tuple(str(p) if p else "" for p in paths)

        results = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in results) for i in range(5))


NODE_CLASS_MAPPINGS = {"Trimmomatic": Trimmomatic}
NODE_DISPLAY_NAME_MAPPINGS = {"Trimmomatic": "Trimmomatic: Trim Reads (SE/PE)"}
