"""Viral amplicon primer trimming, variant calling, and consensus generation with iVar.

Python packages: none
External binary: ivar, samtools
"""

from pathlib import Path
import subprocess

try:
    from ..common import (
        check_input_format,
        discover_files,
        record_command,
        require_tool,
        resolve_output_dir,
        resolve_single_inputs,
        run_checked_command,
        run_per_sample,
        run_tool,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            record_command,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            record_command,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )

_BAM = (".bam",)
_BED = (".bed",)
_FASTA = (".fa", ".fasta", ".fna")


class IvarTrim:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("trimmed_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "primer_bed": ("STRING", {"default": ""}),
            },
            "optional": {
                "min_len": ("INT", {"default": 30, "min": 1, "max": 500}),
                "min_qual": ("INT", {"default": 20, "min": 0, "max": 45}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, primer_bed, min_len=30, min_qual=20, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(primer_bed, "primer_bed", _BED)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        bed = discover_files(primer_bed, "primer_bed", _BED)[0]
        exe = require_tool("ivar", "ivar")
        extra = safe_extra_tokens(extra_command, {"-i", "-b", "-p"})
        out = resolve_output_dir(output_dir, "IvarTrim")

        def one(sample):
            sid, bam = sample
            prefix = out / f"{sid}.ivar_trim"
            out_bam = out / f"{sid}.ivar_trim.bam"
            argv = [exe, "trim", "-i", str(bam), "-b", str(bed), "-p", str(prefix),
                    "-m", str(min_len), "-q", str(min_qual), "-e", *extra]
            run_checked_command(argv, out, "ivar trim", sid=sid, expected=[out_bam])
            return str(out_bam)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


def _run_mpileup_ivar(out, mp_argv, iv_argv, sid, expected_file, label):
    """Run ``samtools mpileup`` piped via bytes into ``ivar`` and verify output."""
    record_command(out, mp_argv)
    record_command(out, iv_argv)
    p1 = run_tool(mp_argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p1.returncode != 0:
        err = p1.stderr.decode(errors="replace") if isinstance(p1.stderr, bytes) else (p1.stderr or "")
        raise RuntimeError(f"samtools mpileup failed for {sid}: {err}")
    mp_bytes = p1.stdout if isinstance(p1.stdout, bytes) else (p1.stdout or "").encode("utf-8")
    p2 = run_tool(iv_argv, input=mp_bytes, capture_output=True)
    if p2.returncode != 0 or not expected_file.is_file():
        err = p2.stderr.decode(errors="replace") if isinstance(p2.stderr, bytes) else (p2.stderr or "")
        raise RuntimeError(f"{label} failed for {sid}: {err}")
    return str(expected_file)


class IvarVariants:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("variants_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "min_freq": ("FLOAT", {"default": 0.03, "min": 0.0, "max": 1.0}),
                "min_depth": ("INT", {"default": 10, "min": 1, "max": 100000}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, min_freq=0.03, min_depth=10, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        ivar_exe = require_tool("ivar", "ivar")
        sam_exe = require_tool("samtools", "samtools")
        extra = safe_extra_tokens(extra_command, {"-p", "-r"})
        out = resolve_output_dir(output_dir, "IvarVariants")

        def one(sample):
            sid, bam = sample
            prefix = out / f"{sid}.ivar"
            tsv = out / f"{sid}.ivar.tsv"
            mp_argv = [sam_exe, "mpileup", "-aa", "-A", "-d", "0", "-B", "-Q", "0", "--reference", str(ref), str(bam)]
            iv_argv = [ivar_exe, "variants", "-p", str(prefix), "-t", str(min_freq), "-m", str(min_depth), "-r", str(ref), *extra]
            return _run_mpileup_ivar(out, mp_argv, iv_argv, sid, tsv, "ivar variants")

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class IvarConsensus:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("consensus_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "min_freq": ("FLOAT", {"default": 0.75, "min": 0.0, "max": 1.0}),
                "min_depth": ("INT", {"default": 10, "min": 1, "max": 100000}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, min_freq=0.75, min_depth=10, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ivar_exe = require_tool("ivar", "ivar")
        sam_exe = require_tool("samtools", "samtools")
        extra = safe_extra_tokens(extra_command, {"-p"})
        out = resolve_output_dir(output_dir, "IvarConsensus")

        def one(sample):
            sid, bam = sample
            prefix = out / f"{sid}.consensus"
            fa = out / f"{sid}.consensus.fa"
            mp_argv = [sam_exe, "mpileup", "-aa", "-A", "-d", "0", "-Q", "0", str(bam)]
            iv_argv = [ivar_exe, "consensus", "-p", str(prefix), "-t", str(min_freq), "-m", str(min_depth), *extra]
            return _run_mpileup_ivar(out, mp_argv, iv_argv, sid, fa, "ivar consensus")

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"IvarTrim": IvarTrim, "IvarVariants": IvarVariants, "IvarConsensus": IvarConsensus}
NODE_DISPLAY_NAME_MAPPINGS = {
    "IvarTrim": "iVar: Trim Amplicon Primers",
    "IvarVariants": "iVar: Call Intrahost Variants",
    "IvarConsensus": "iVar: Generate Consensus FASTA",
}
