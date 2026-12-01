"""Sparse enrichment peak calling for CUT&RUN and CUT&Tag with SEACR.

Python packages: none
External binary: SEACR_1.3.sh (seacr)
"""

try:
    from ..common import (
        check_input_format,
        discover_files,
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
            discover_files,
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
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_BG = (".bedgraph", ".bg", ".bed")


class SEACRCallpeak:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("peaks_bed",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"target_bedgraph": ("STRING", {"default": ""})},
            "optional": {
                "control_bedgraph": ("STRING", {"default": ""}),
                "numeric_threshold": ("FLOAT", {"default": 0.01, "min": 0.0001, "max": 1.0}),
                "norm_mode": (["norm", "non"], {"default": "norm"}),
                "stringency": (["stringent", "relaxed"], {"default": "stringent"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        target_bedgraph,
        control_bedgraph="",
        numeric_threshold=0.01,
        norm_mode="norm",
        stringency="stringent",
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(target_bedgraph, "target_bedgraph", _BG)
        check_input_format(control_bedgraph, "control_bedgraph", _BG)
        samples = resolve_single_inputs(target_bedgraph, "target_bedgraph", _BG)
        ctrls = discover_files(control_bedgraph, "control_bedgraph", _BG) if control_bedgraph.strip() else []
        exe = require_tool("SEACR_1.3.sh", "seacr")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "SEACRCallpeak")

        def one(item):
            i, (sid, bg) = item
            ctrl_arg = str(ctrls[i] if i < len(ctrls) else ctrls[0]) if ctrls else str(numeric_threshold)
            prefix = out / f"{sid}.seacr"
            peak = out / f"{sid}.seacr.{stringency}.bed"
            argv = [exe, str(bg), ctrl_arg, norm_mode, stringency, str(prefix), *extra]
            run_checked_command(argv, out, "SEACR_1.3.sh", sid=sid, expected=[peak])
            return str(peak)

        return (",".join(run_per_sample(one, enumerate(samples), max_parallel)),)


NODE_CLASS_MAPPINGS = {"SEACRCallpeak": SEACRCallpeak}
NODE_DISPLAY_NAME_MAPPINGS = {"SEACRCallpeak": "SEACR: CUT&RUN / CUT&Tag Peak Calling"}
