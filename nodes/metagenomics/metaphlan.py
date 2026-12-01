"""Marker-gene metagenomic taxonomic profiling with MetaPhlAn4.

Python packages: none
External binary: metaphlan
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        require_tool,
        resolve_output_dir,
        resolve_paired_inputs,
        run_checked_command,
        run_per_sample,
        run_tool,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class MetaPhlAnProfile:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("profile_txt", "bowtie2out_bz2")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "db_dir": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", db_dir="", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        exe = require_tool("metaphlan", "metaphlan")
        extra = safe_extra_tokens(extra_command, {"-o", "--output_file", "--bowtie2out", "--mapout"})
        out = resolve_output_dir(output_dir, "MetaPhlAnProfile")
        help_proc = run_tool([exe, "--help"], capture_output=True, text=True)
        help_text = (help_proc.stdout or "") + (help_proc.stderr or "")
        mapout_flag = "--mapout" if "--mapout" in help_text else "--bowtie2out"
        db_flag = "--db_dir" if "--db_dir" in help_text else "--bowtie2db"
        has_offline = "--offline" in help_text

        def one(sample):
            sid, fwd, rev = sample
            prof = out / f"{sid}.metaphlan.txt"
            bt2 = out / f"{sid}.bowtie2.bz2"
            inp = f"{fwd},{rev}" if rev else str(fwd)
            argv = [exe, inp, "--input_type", "fastq", "--nproc", str(threads),
                    mapout_flag, str(bt2), "-o", str(prof)]
            if db_dir.strip():
                db_path = Path(db_dir.strip()).expanduser().resolve()
                argv += [db_flag, str(db_path)]
                if "--index" not in extra and "-x" not in extra:
                    idx = ""
                    latest_file = db_path / "mpa_latest"
                    if latest_file.is_file():
                        idx = latest_file.read_text(encoding="utf-8").strip().splitlines()[0]
                    if not idx:
                        pkls = sorted(db_path.glob("*.pkl"))
                        if pkls:
                            idx = pkls[0].name[:-4]
                    if not idx:
                        bt2s = sorted(db_path.glob("*.1.bt2*"))
                        if bt2s:
                            idx = bt2s[0].name.split(".1.bt2", 1)[0]
                    if idx:
                        argv += ["-x", idx]
                if has_offline and "--offline" not in extra:
                    argv.append("--offline")
            argv += extra
            run_checked_command(argv, out, "metaphlan", sid=sid, expected=[prof])
            return str(prof), (str(bt2) if bt2.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"MetaPhlAnProfile": MetaPhlAnProfile}
NODE_DISPLAY_NAME_MAPPINGS = {"MetaPhlAnProfile": "MetaPhlAn: Marker-Gene Microbiome Profiling"}
