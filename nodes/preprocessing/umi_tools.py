"""Extract UMI barcodes from FASTQ reads and deduplicate aligned BAMs with UMI-tools.

Python packages: none
External binary: umi_tools
"""

try:
    from ..common import (
        check_input_format,
        require_tool,
        resolve_output_dir,
        resolve_paired_inputs,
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
            resolve_paired_inputs,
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
            resolve_paired_inputs,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_BAM = (".bam",)


class UmiToolsExtract:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "log_file")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
                "bc_pattern": ("STRING", {"default": "NNNNNN"}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "extract_method": (["string", "regex"], {"default": "string"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, bc_pattern="NNNNNN", read2="", extract_method="string", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        exe = require_tool("umi_tools", "umi_tools")
        extra = safe_extra_tokens(extra_command, {"-I", "--stdin", "-S", "--stdout", "--read2-in", "--read2-out"})
        out = resolve_output_dir(output_dir, "UmiToolsExtract")

        def one(sample):
            sid, fwd, rev = sample
            o1 = out / f"{sid}.umi.R1.fastq.gz"
            o2 = (out / f"{sid}.umi.R2.fastq.gz") if rev else None
            log = out / f"{sid}.umi_extract.log"
            argv = [exe, "extract", f"--extract-method={extract_method}", f"--bc-pattern={bc_pattern}",
                    "-I", str(fwd), "-S", str(o1), "-L", str(log)]
            if rev:
                argv += [f"--read2-in={rev}", f"--read2-out={o2}"]
            argv += extra
            run_checked_command(argv, out, "umi_tools extract", sid=sid, expected=[o1, o2, log])
            return str(o1), (str(o2) if o2 else ""), str(log)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


class UmiToolsDedup:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("dedup_bam", "log_file")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "paired": ("BOOLEAN", {"default": True}),
                "method": (["directional", "unique", "percentile", "cluster", "adjacency"], {"default": "directional"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, paired=True, method="directional", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("umi_tools", "umi_tools")
        extra = safe_extra_tokens(extra_command, {"-I", "--stdin", "-S", "--stdout"})
        out = resolve_output_dir(output_dir, "UmiToolsDedup")

        def one(sample):
            try:
                from ..common import ensure_bam_index
            except (ImportError, ValueError):
                from nodes.common import ensure_bam_index

            sid, bam = sample
            ensure_bam_index(bam)
            dedup = out / f"{sid}.umi_dedup.bam"
            log = out / f"{sid}.umi_dedup.log"
            argv = [exe, "dedup", "-I", str(bam), "-S", str(dedup), "-L", str(log), f"--method={method}"]
            if paired:
                argv.append("--paired")
            argv += extra
            run_checked_command(argv, out, "umi_tools dedup", sid=sid, expected=[dedup, log])
            return str(dedup), str(log)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"UmiToolsExtract": UmiToolsExtract, "UmiToolsDedup": UmiToolsDedup}
NODE_DISPLAY_NAME_MAPPINGS = {
    "UmiToolsExtract": "UMI-tools: Extract UMI Barcodes",
    "UmiToolsDedup": "UMI-tools: Deduplicate BAM",
}
