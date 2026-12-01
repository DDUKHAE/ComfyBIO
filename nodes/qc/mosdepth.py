"""Calculate fast BAM/CRAM sequencing depth with mosdepth.

Python packages: none
External binary: mosdepth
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

_BAM = (".bam", ".cram")


class Mosdepth:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("summary_txt", "global_dist_txt", "regions_bed_gz")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "window_size": ("INT", {"default": 500, "min": 0, "max": 10000000}),
                "no_per_base": ("BOOLEAN", {"default": True}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, window_size=500, no_per_base=True, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("mosdepth", "mosdepth")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "Mosdepth")

        def one(sample):
            try:
                from ..common import ensure_bam_index
            except (ImportError, ValueError):
                from nodes.common import ensure_bam_index

            sid, bam = sample
            ensure_bam_index(bam)
            prefix = out / sid
            summary = out / f"{sid}.mosdepth.summary.txt"
            dist = out / f"{sid}.mosdepth.global.dist.txt"
            regions = out / f"{sid}.regions.bed.gz"
            argv = [exe, "--threads", str(threads)]
            if no_per_base:
                argv.append("--no-per-base")
            if window_size > 0:
                argv += ["--by", str(window_size)]
            argv += [*extra, str(prefix), str(bam)]
            run_checked_command(argv, out, "mosdepth", sid=sid, expected=[summary, dist])
            return str(summary), str(dist), (str(regions) if regions.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


NODE_CLASS_MAPPINGS = {"Mosdepth": Mosdepth}
NODE_DISPLAY_NAME_MAPPINGS = {"Mosdepth": "mosdepth: Sequencing Depth QC"}
