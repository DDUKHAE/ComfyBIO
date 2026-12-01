"""Variant calling, normalization, filtering, consensus, and QC with BCFtools.

Python packages: none
External binary: bcftools
"""

from pathlib import Path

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
_VCF = (".vcf", ".vcf.gz", ".bcf")
_FASTA = (".fa", ".fasta", ".fna")


class BcftoolsMpileup:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("mpileup_bcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "max_depth": ("INT", {"default": 250, "min": 1, "max": 100000}),
                "min_bq": ("INT", {"default": 13, "min": 0, "max": 60}),
                "threads": ("INT", {"default": 2, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, max_depth=250, min_bq=13, threads=2, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("bcftools", "bcftools")
        extra = safe_extra_tokens(extra_command, {"-f", "-o", "-O"})
        out = resolve_output_dir(output_dir, "BcftoolsMpileup")

        def one(sample):
            sid, bam = sample
            bcf = out / f"{sid}.mpileup.bcf"
            argv = [exe, "mpileup", "-f", str(ref), "-d", str(max_depth), "-Q", str(min_bq),
                    "--threads", str(threads), "-Ou", "-o", str(bcf), *extra, str(bam)]
            run_checked_command(argv, out, "bcftools mpileup", sid=sid, expected=[bcf])
            return str(bcf)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BcftoolsCall:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("raw_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"mpileup_bcf": ("STRING", {"default": ""})},
            "optional": {
                "caller_mode": (["multiallelic", "consensus"], {"default": "multiallelic"}),
                "variants_only": ("BOOLEAN", {"default": True}),
                "ploidy": ("STRING", {"default": "GRCh38"}),
                "threads": ("INT", {"default": 2, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, mpileup_bcf, caller_mode="multiallelic", variants_only=True, ploidy="GRCh38", threads=2, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(mpileup_bcf, "mpileup_bcf", _VCF)
        samples = resolve_single_inputs(mpileup_bcf, "mpileup_bcf", _VCF)
        exe = require_tool("bcftools", "bcftools")
        extra = safe_extra_tokens(extra_command, {"-o", "-O"})
        out = resolve_output_dir(output_dir, "BcftoolsCall")

        def one(sample):
            sid, bcf = sample
            vcf = out / f"{sid}.raw.vcf.gz"
            argv = [exe, "call", "-m" if caller_mode == "multiallelic" else "-c",
                    "--ploidy", ploidy, "--threads", str(threads), "-Oz", "-o", str(vcf)]
            if variants_only:
                argv.append("-v")
            argv += [*extra, str(bcf)]
            run_checked_command(argv, out, "bcftools call", sid=sid, expected=[vcf])
            return str(vcf)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BcftoolsNorm:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("norm_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_vcf": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "multiallelics": (["-any", "+any", "none"], {"default": "-any"}),
                "threads": ("INT", {"default": 2, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_vcf, reference_fasta, multiallelics="-any", threads=2, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_vcf, "input_vcf", _VCF)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_vcf, "input_vcf", _VCF)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("bcftools", "bcftools")
        extra = safe_extra_tokens(extra_command, {"-o", "-O", "-f"})
        out = resolve_output_dir(output_dir, "BcftoolsNorm")

        def one(sample):
            sid, vcf = sample
            dest = out / f"{sid}.norm.vcf.gz"
            argv = [exe, "norm", "-f", str(ref), "--threads", str(threads), "-Oz", "-o", str(dest)]
            if multiallelics != "none":
                argv += ["-m", multiallelics]
            argv += [*extra, str(vcf)]
            run_checked_command(argv, out, "bcftools norm", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BcftoolsFilter:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filtered_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_vcf": ("STRING", {"default": ""})},
            "optional": {
                "include_expr": ("STRING", {"default": "QUAL>=20"}),
                "exclude_expr": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 2, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_vcf, include_expr="QUAL>=20", exclude_expr="", threads=2, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_vcf, "input_vcf", _VCF)
        samples = resolve_single_inputs(input_vcf, "input_vcf", _VCF)
        exe = require_tool("bcftools", "bcftools")
        extra = safe_extra_tokens(extra_command, {"-o", "-O"})
        out = resolve_output_dir(output_dir, "BcftoolsFilter")

        def one(sample):
            sid, vcf = sample
            dest = out / f"{sid}.filtered.vcf.gz"
            argv = [exe, "filter", "--threads", str(threads), "-Oz", "-o", str(dest)]
            if include_expr.strip():
                argv += ["-i", include_expr.strip()]
            if exclude_expr.strip():
                argv += ["-e", exclude_expr.strip()]
            argv += [*extra, str(vcf)]
            run_checked_command(argv, out, "bcftools filter", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BcftoolsStats:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("stats_txt",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_vcf": ("STRING", {"default": ""})},
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_vcf, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_vcf, "input_vcf", _VCF)
        samples = resolve_single_inputs(input_vcf, "input_vcf", _VCF)
        exe = require_tool("bcftools", "bcftools")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BcftoolsStats")

        def one(sample):
            sid, vcf = sample
            txt = out / f"{sid}.bcftools_stats.txt"
            argv = [exe, "stats", *extra, str(vcf)]
            run_checked_command(argv, out, "bcftools stats", sid=sid, expected=[txt], stdout_path=txt)
            return str(txt)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BcftoolsConsensus:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("consensus_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_vcf": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_vcf, reference_fasta, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_vcf, "input_vcf", _VCF)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_vcf, "input_vcf", _VCF)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("bcftools", "bcftools")
        extra = safe_extra_tokens(extra_command, {"-f", "-o"})
        out = resolve_output_dir(output_dir, "BcftoolsConsensus")

        def one(sample):
            sid, vcf = sample
            if str(vcf).endswith(".gz") and not Path(str(vcf) + ".tbi").exists() and not Path(str(vcf) + ".csi").exists():
                run_checked_command([exe, "index", "-f", str(vcf)], out, "bcftools index", sid=sid)
            fasta = out / f"{sid}.consensus.fasta"
            argv = [exe, "consensus", "-f", str(ref), "-o", str(fasta), *extra, str(vcf)]
            run_checked_command(argv, out, "bcftools consensus", sid=sid, expected=[fasta])
            return str(fasta)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {
    "BcftoolsMpileup": BcftoolsMpileup,
    "BcftoolsCall": BcftoolsCall,
    "BcftoolsNorm": BcftoolsNorm,
    "BcftoolsFilter": BcftoolsFilter,
    "BcftoolsStats": BcftoolsStats,
    "BcftoolsConsensus": BcftoolsConsensus,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "BcftoolsMpileup": "BCFtools: Pileup Alignments",
    "BcftoolsCall": "BCFtools: Call Variants",
    "BcftoolsNorm": "BCFtools: Normalize VCF",
    "BcftoolsFilter": "BCFtools: Filter Variants",
    "BcftoolsStats": "BCFtools: VCF Statistics",
    "BcftoolsConsensus": "BCFtools: Generate Consensus FASTA",
}
