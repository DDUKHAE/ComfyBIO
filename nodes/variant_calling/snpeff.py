"""Annotate and filter VCF variants using SnpEff and SnpSift.

Python packages: none
External binary: snpEff, SnpSift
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

_VCF = (".vcf", ".vcf.gz")


class SnpEffAnnotate:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("annotated_vcf", "stats_html")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_vcf": ("STRING", {"default": ""}),
                "genome_db": ("STRING", {"default": "GRCh38.105"}),
            },
            "optional": {
                "data_dir": ("STRING", {"default": ""}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_vcf, genome_db="GRCh38.105", data_dir="", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_vcf, "input_vcf", _VCF)
        samples = resolve_single_inputs(input_vcf, "input_vcf", _VCF)
        exe = require_tool("snpEff", "snpeff")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "SnpEffAnnotate")

        def one(sample):
            sid, vcf = sample
            ann_vcf = out / f"{sid}.snpeff.vcf"
            html = out / f"{sid}.snpEff_summary.html"
            argv = [exe, "ann", "-s", str(html)]
            if data_dir.strip():
                argv += ["-dataDir", data_dir.strip()]
            argv += [*extra, genome_db, str(vcf)]
            run_checked_command(argv, out, "snpEff", sid=sid, expected=[ann_vcf], stdout_path=ann_vcf)
            return str(ann_vcf), (str(html) if html.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


class SnpSiftFilter:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filtered_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_vcf": ("STRING", {"default": ""}),
                "expression": ("STRING", {"default": "(QUAL >= 20)"}),
            },
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_vcf, expression="(QUAL >= 20)", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_vcf, "input_vcf", _VCF)
        samples = resolve_single_inputs(input_vcf, "input_vcf", _VCF)
        exe = require_tool("SnpSift", "snpsift")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "SnpSiftFilter")

        def one(sample):
            sid, vcf = sample
            dest = out / f"{sid}.snpsift.vcf"
            argv = [exe, "filter", *extra, expression, str(vcf)]
            run_checked_command(argv, out, "SnpSift filter", sid=sid, expected=[dest], stdout_path=dest)
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"SnpEffAnnotate": SnpEffAnnotate, "SnpSiftFilter": SnpSiftFilter}
NODE_DISPLAY_NAME_MAPPINGS = {
    "SnpEffAnnotate": "SnpEff: Annotate Variants",
    "SnpSiftFilter": "SnpSift: Filter Annotated Variants",
}
