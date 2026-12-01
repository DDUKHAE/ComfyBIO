"""Long-read structural variant calling with Sniffles2 and cuteSV.

Python packages: none
External binary: sniffles, cuteSV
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

_BAM = (".bam", ".cram")
_FASTA = (".fa", ".fasta", ".fna")


class Sniffles2SV:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("sv_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "reference_fasta": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta="", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0] if reference_fasta.strip() else None
        exe = require_tool("sniffles", "sniffles")
        extra = safe_extra_tokens(extra_command, {"-i", "--input", "-v", "--vcf"})
        out = resolve_output_dir(output_dir, "Sniffles2SV")

        def one(sample):
            sid, bam = sample
            vcf = out / f"{sid}.sniffles.vcf"
            argv = [exe, "--input", str(bam), "--vcf", str(vcf), "--threads", str(threads)]
            if ref:
                argv += ["--reference", str(ref)]
            argv += extra
            run_checked_command(argv, out, "sniffles", sid=sid, expected=[vcf])
            return str(vcf)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class CuteSV:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("sv_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("cuteSV", "cutesv")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "CuteSV")

        def one(sample):
            sid, bam = sample
            work = out / f"{sid}_work"
            work.mkdir(exist_ok=True)
            vcf = out / f"{sid}.cutesv.vcf"
            argv = [exe, str(bam), str(ref), str(vcf), str(work), "--threads", str(threads), *extra]
            run_checked_command(argv, out, "cuteSV", sid=sid, expected=[vcf])
            return str(vcf)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"Sniffles2SV": Sniffles2SV, "CuteSV": CuteSV}
NODE_DISPLAY_NAME_MAPPINGS = {
    "Sniffles2SV": "Sniffles2: Long-Read SV Calling",
    "CuteSV": "cuteSV: Long-Read SV Calling",
}
