"""Re-estimate metagenomic species/genus abundance from Kraken2 reports using Bracken.

Python packages: none
External binary: bracken
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        require_tool,
        resolve_output_dir,
        resolve_single_inputs,
        run_checked_command,
        run_per_sample,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_REP = (".txt", ".report", ".tsv")


class BrackenAbundance:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("bracken_tsv", "bracken_report")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "kraken_report": ("STRING", {"default": ""}),
                "bracken_db_dir": ("STRING", {"default": ""}),
            },
            "optional": {
                "read_len": ("INT", {"default": 150, "min": 35, "max": 500}),
                "level": (["S", "G", "F", "O", "C", "P", "D"], {"default": "S"}),
                "threshold": ("INT", {"default": 10, "min": 0, "max": 10000}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, kraken_report, bracken_db_dir, read_len=150, level="S", threshold=10, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(kraken_report, "kraken_report", _REP)
        samples = resolve_single_inputs(kraken_report, "kraken_report", _REP)
        db = Path(bracken_db_dir.strip()).expanduser().resolve()
        exe = require_tool("bracken", "bracken")
        extra = safe_extra_tokens(extra_command, {"-d", "-i", "-o", "-w"})
        out = resolve_output_dir(output_dir, "BrackenAbundance")

        def one(sample):
            sid, rep = sample
            tsv = out / f"{sid}.bracken.{level}.tsv"
            brep = out / f"{sid}.bracken.{level}.report.txt"
            argv = [exe, "-d", str(db), "-i", str(rep), "-o", str(tsv), "-w", str(brep),
                    "-r", str(read_len), "-l", level, "-t", str(threshold), *extra]
            run_checked_command(argv, out, "bracken", sid=sid, expected=[tsv])
            return str(tsv), (str(brep) if brep.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"BrackenAbundance": BrackenAbundance}
NODE_DISPLAY_NAME_MAPPINGS = {"BrackenAbundance": "Bracken: Species Abundance Estimation"}
