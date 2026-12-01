"""Nucleosome positioning and MNase-seq analysis with DANPOS.

Python packages: none
External binary: danpos.py (danpos)
"""

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        run_checked_command,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )

_ALN = (".bam", ".bed")


class DanposDpos:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("positions_xls", "result_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "paired": ("BOOLEAN", {"default": True}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, paired=True, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _ALN)
        bams = discover_files(input_bam, "input_bam", _ALN)
        exe = require_tool("danpos.py", "danpos")
        extra = safe_extra_tokens(extra_command, {"-o"})
        out = resolve_output_dir(output_dir, "DanposDpos")
        ddir = out / "danpos_out"
        ddir.mkdir(exist_ok=True)
        argv = [exe, "dpos", ",".join(str(b) for b in bams), "-o", str(ddir), "-m", "1" if paired else "0", *extra]
        run_checked_command(argv, out, "danpos.py dpos")
        xls = sorted(ddir.rglob("*.positions.xls"))
        return (str(xls[0]) if xls else str(ddir)), str(ddir)


NODE_CLASS_MAPPINGS = {"DanposDpos": DanposDpos}
NODE_DISPLAY_NAME_MAPPINGS = {"DanposDpos": "DANPOS: Nucleosome Positioning"}
