"""Mark duplicates and collect alignment metrics with Picard.

Python packages: none
External binary: picard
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

_BAM = (".bam", ".sam", ".cram")
_FASTA = (".fa", ".fasta", ".fna")


class PicardMarkDuplicates:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("marked_bam", "metrics_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "remove_duplicates": ("BOOLEAN", {"default": False}),
                "validation_stringency": (["LENIENT", "SILENT", "STRICT"], {"default": "LENIENT"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    @staticmethod
    def _ensure_read_group(exe, out, sid, bam):
        """Add a default @RG read group with Picard AddOrReplaceReadGroups if absent."""
        try:
            from ..common import find_tool, run_tool
        except (ImportError, ValueError):
            from nodes.common import find_tool, run_tool

        work_bam = Path(bam)
        samtools = find_tool("samtools")
        if not samtools:
            return work_bam
        hdr = run_tool([samtools, "view", "-H", str(work_bam)], capture_output=True, text=True)
        hdr_text = hdr.stdout or ""
        if hdr.returncode != 0 or not hdr_text.lstrip().startswith("@") or "@RG\t" in hdr_text:
            return work_bam

        rg_bam = out / f"{sid}.with_rg.bam"
        argv = [
            exe, "AddOrReplaceReadGroups",
            "-I", str(work_bam), "-O", str(rg_bam),
            "--RGID", sid, "--RGLB", "lib1", "--RGPL", "ILLUMINA",
            "--RGPU", f"{sid}.unit1", "--RGSM", sid,
        ]
        try:
            run_checked_command(argv, out, "picard AddOrReplaceReadGroups", sid=sid, expected=[rg_bam])
        except RuntimeError as exc:
            msg = str(exc)
            if "Invalid argument '-I'" not in msg and "is not a recognized option" not in msg:
                raise
            argv_v2 = [
                exe, "AddOrReplaceReadGroups",
                f"INPUT={work_bam}", f"OUTPUT={rg_bam}",
                f"RGID={sid}", "RGLB=lib1", "RGPL=ILLUMINA",
                f"RGPU={sid}.unit1", f"RGSM={sid}",
            ]
            run_checked_command(argv_v2, out, "picard AddOrReplaceReadGroups", sid=sid, expected=[rg_bam])
        return rg_bam

    def run(self, input_bam, remove_duplicates=False, validation_stringency="LENIENT", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("picard", "picard")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "PicardMarkDuplicates")

        def one(sample):
            sid, bam = sample
            work_bam = self._ensure_read_group(exe, out, sid, bam)
            marked = out / f"{sid}.picard.markdup.bam"
            metrics = out / f"{sid}.markdup.metrics.txt"
            argv = [
                exe, "MarkDuplicates",
                "-I", str(work_bam), "-O", str(marked), "-M", str(metrics),
                "--REMOVE_DUPLICATES", str(remove_duplicates).lower(),
                "--VALIDATION_STRINGENCY", validation_stringency,
                "--CREATE_INDEX", "true", *extra,
            ]
            try:
                run_checked_command(argv, out, "picard MarkDuplicates", sid=sid, expected=[marked, metrics])
            except RuntimeError as exc:
                msg = str(exc)
                if "Invalid argument '-I'" not in msg and "is not a recognized option" not in msg:
                    raise
                argv_v2 = [
                    exe, "MarkDuplicates",
                    f"INPUT={work_bam}", f"OUTPUT={marked}", f"METRICS_FILE={metrics}",
                    f"REMOVE_DUPLICATES={str(remove_duplicates).lower()}",
                    f"VALIDATION_STRINGENCY={validation_stringency}",
                    "CREATE_INDEX=true", *extra,
                ]
                run_checked_command(argv_v2, out, "picard MarkDuplicates", sid=sid, expected=[marked, metrics])
            return str(marked), str(metrics)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


class PicardCollectMultipleMetrics:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("alignment_summary_metrics", "insert_size_metrics")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "validation_stringency": (["LENIENT", "SILENT", "STRICT"], {"default": "LENIENT"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, validation_stringency="LENIENT", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("picard", "picard")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "PicardCollectMultipleMetrics")

        def one(sample):
            sid, bam = sample
            prefix = out / f"{sid}.picard"
            aln_metrics = out / f"{sid}.picard.alignment_summary_metrics"
            ins_metrics = out / f"{sid}.picard.insert_size_metrics"
            argv = [
                exe, "CollectMultipleMetrics",
                "-I", str(bam), "-O", str(prefix), "-R", str(ref),
                "--VALIDATION_STRINGENCY", validation_stringency,
                "--DO_NOT_CREATE_PLOTS", "true",
                *extra,
            ]
            try:
                run_checked_command(argv, out, "picard CollectMultipleMetrics", sid=sid, expected=[aln_metrics])
            except RuntimeError as exc:
                msg = str(exc)
                if "Invalid argument '-I'" not in msg and "is not a recognized option" not in msg:
                    raise
                argv_v2 = [
                    exe, "CollectMultipleMetrics",
                    f"INPUT={bam}", f"OUTPUT={prefix}", f"REFERENCE_SEQUENCE={ref}",
                    f"VALIDATION_STRINGENCY={validation_stringency}",
                    "PROGRAM=CollectAlignmentSummaryMetrics",
                    *extra,
                ]
                run_checked_command(argv_v2, out, "picard CollectMultipleMetrics", sid=sid, expected=[aln_metrics])
            return str(aln_metrics), (str(ins_metrics) if ins_metrics.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {
    "PicardMarkDuplicates": PicardMarkDuplicates,
    "PicardCollectMultipleMetrics": PicardCollectMultipleMetrics,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "PicardMarkDuplicates": "Picard: Mark Duplicates",
    "PicardCollectMultipleMetrics": "Picard: Collect Multiple Metrics",
}
