"""Filter BAM alignments and compute BAM statistics using BamTools.

Python packages: none
External binary: bamtools
"""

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

_BAM = (".bam",)


class BamtoolsFilter:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filtered_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "map_quality": ("STRING", {"default": ">=30"}),
                "is_mapped": ("BOOLEAN", {"default": True}),
                "is_proper_pair": ("BOOLEAN", {"default": False}),
                "is_primary_alignment": ("BOOLEAN", {"default": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        input_bam,
        map_quality=">=30",
        is_mapped=True,
        is_proper_pair=False,
        is_primary_alignment=True,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("bamtools", "bamtools")
        extra = safe_extra_tokens(extra_command, {"-in", "-out"})
        out = resolve_output_dir(output_dir, "BamtoolsFilter")

        def one(sample):
            sid, bam = sample
            dest = out / f"{sid}.bamtools.filtered.bam"
            argv = [exe, "filter", "-in", str(bam), "-out", str(dest), "-mapQuality", map_quality,
                    "-isMapped", str(is_mapped).lower(), "-isPrimaryAlignment", str(is_primary_alignment).lower()]
            if is_proper_pair:
                argv += ["-isProperPair", "true"]
            argv += extra
            run_checked_command(argv, out, "bamtools filter", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BamtoolsStats:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("stats_txt",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "insert_size": ("BOOLEAN", {"default": False}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, insert_size=False, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("bamtools", "bamtools")
        extra = safe_extra_tokens(extra_command, {"-in"})
        out = resolve_output_dir(output_dir, "BamtoolsStats")

        def one(sample):
            sid, bam = sample
            txt = out / f"{sid}.bamtools.stats.txt"
            argv = [exe, "stats", "-in", str(bam)]
            if insert_size:
                argv.append("-insert")
            argv += extra
            run_checked_command(argv, out, "bamtools stats", sid=sid, expected=[txt], stdout_path=txt)
            return str(txt)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"BamtoolsFilter": BamtoolsFilter, "BamtoolsStats": BamtoolsStats}
NODE_DISPLAY_NAME_MAPPINGS = {
    "BamtoolsFilter": "BamTools: Filter Alignments",
    "BamtoolsStats": "BamTools: Alignment Statistics",
}
