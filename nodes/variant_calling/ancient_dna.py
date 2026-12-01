"""Ancient DNA post-mortem damage profiling and quality score rescaling with mapDamage2.

Python packages: none
External binary: mapDamage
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

_BAM = (".bam", ".sam")
_FASTA = (".fa", ".fasta", ".fna")


class MapDamage2:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("rescaled_bam", "report_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "rescale": ("BOOLEAN", {"default": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, rescale=True, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("mapDamage", "mapdamage2")
        extra = safe_extra_tokens(extra_command, {"-i", "-r", "-d"})
        out = resolve_output_dir(output_dir, "MapDamage2")

        def one(sample):
            sid, bam = sample
            sdir = out / sid
            argv = [exe, "-i", str(bam), "-r", str(ref), "-d", str(sdir)]
            if rescale:
                argv.append("--rescale")
            else:
                argv.append("--no-stats")
            argv += extra
            rescaled = sdir / f"{bam.stem}.rescaled.bam"
            run_checked_command(argv, out, "mapDamage", sid=sid)
            return (str(rescaled) if rescaled.exists() else str(bam)), str(sdir)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"MapDamage2": MapDamage2}
NODE_DISPLAY_NAME_MAPPINGS = {"MapDamage2": "mapDamage2: Ancient DNA Damage Profiling"}
