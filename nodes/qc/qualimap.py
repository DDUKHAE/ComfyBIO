"""Evaluate alignment and RNA-seq quality with Qualimap.

Python packages: none
External binary: qualimap
"""

import gzip
import os
import struct
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        find_tool,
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
            find_tool,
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
            find_tool,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )

_BAM = (".bam",)
_GTF = (".gtf",)


def _qualimap_headless_env() -> dict[str, str]:
    env = dict(os.environ)
    cur = env.get("JAVA_TOOL_OPTIONS", "").strip()
    if "-Djava.awt.headless=true" not in cur:
        env["JAVA_TOOL_OPTIONS"] = f"{cur} -Djava.awt.headless=true".strip()
    return env


def _detect_bam_paired(bam_path: Path) -> bool:
    """Detect whether a BAM contains paired-end reads via samtools or pure-Python BAM record inspection."""
    samtools = find_tool("samtools")
    if samtools:
        proc = run_tool([samtools, "view", "-c", "-f", "1", str(bam_path)], capture_output=True, text=True)
        if proc.returncode == 0:
            val = (proc.stdout or "").strip()
            if val.isdigit():
                return int(val) > 0
    try:
        with gzip.open(bam_path, "rb") as fh:
            if fh.read(4) != b"BAM\x01":
                return False
            l_text = struct.unpack("<I", fh.read(4))[0]
            if l_text > 64 * 1024 * 1024:
                return False
            fh.read(l_text)
            n_ref = struct.unpack("<i", fh.read(4))[0]
            if not (0 <= n_ref <= 1_000_000):
                return False
            for _ in range(n_ref):
                l_name = struct.unpack("<I", fh.read(4))[0]
                if l_name > 4096:
                    return False
                fh.read(l_name + 4)
            for _ in range(256):
                b_size = fh.read(4)
                if len(b_size) < 4:
                    break
                block_size = struct.unpack("<I", b_size)[0]
                if block_size < 32:
                    break
                rec = fh.read(block_size)
                if len(rec) < 20:
                    break
                flag_nc = struct.unpack("<I", rec[12:16])[0]
                flag = flag_nc >> 16
                if flag & 0x1:
                    return True
    except Exception:
        return False
    return False


class QualimapBamQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_dir", "genome_results_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "java_mem": ("STRING", {"default": "4G"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, threads=4, java_mem="4G", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("qualimap", "qualimap")
        extra = safe_extra_tokens(extra_command, {"-bam", "-outdir"})
        out = resolve_output_dir(output_dir, "QualimapBamQC")
        q_env = _qualimap_headless_env()

        def one(sample):
            sid, bam = sample
            sdir = out / sid
            res_txt = sdir / "genome_results.txt"
            argv = [exe, "bamqc", "-bam", str(bam), "-outdir", str(sdir), "-nt", str(threads),
                    f"--java-mem-size={java_mem}", *extra]
            run_checked_command(argv, out, "qualimap bamqc", sid=sid, expected=[res_txt], env=q_env)
            return str(sdir), str(res_txt)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


class QualimapRNASeq:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quality Control"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report_dir", "rnaseq_qc_results_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "protocol": (["non-strand-specific", "strand-specific-forward", "strand-specific-reverse"], {"default": "non-strand-specific"}),
                "paired_end": (["auto", "paired", "single"], {"default": "auto"}),
                "java_mem": ("STRING", {"default": "4G"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, gtf_file, protocol="non-strand-specific", paired_end="auto", java_mem="4G",
            max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(gtf_file, "gtf_file", _GTF)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0]
        if isinstance(paired_end, bool):
            pe_mode = "paired" if paired_end else "single"
        else:
            pe_mode = str(paired_end or "auto").strip().lower()
            if pe_mode not in ("auto", "paired", "single"):
                raise ValueError(f"paired_end: expected 'auto', 'paired', or 'single', got {paired_end!r}")
        exe = require_tool("qualimap", "qualimap")
        extra = safe_extra_tokens(extra_command, {"-bam", "-gtf", "-outdir"})
        out = resolve_output_dir(output_dir, "QualimapRNASeq")
        q_env = _qualimap_headless_env()

        def one(sample):
            sid, bam = sample
            sdir = out / sid
            res_txt = sdir / "rnaseq_qc_results.txt"
            is_pe = _detect_bam_paired(bam) if pe_mode == "auto" else (pe_mode == "paired")
            base_argv = [exe, "rnaseq", "-bam", str(bam), "-gtf", str(gtf), "-outdir", str(sdir),
                         "-p", protocol, f"--java-mem-size={java_mem}"]
            argv = [*base_argv, "-pe", *extra] if is_pe else [*base_argv, *extra]
            run_checked_command(argv, out, "qualimap rnaseq", sid=sid, expected=[res_txt], env=q_env)
            return str(sdir), str(res_txt)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"QualimapBamQC": QualimapBamQC, "QualimapRNASeq": QualimapRNASeq}
NODE_DISPLAY_NAME_MAPPINGS = {
    "QualimapBamQC": "Qualimap: BAM QC",
    "QualimapRNASeq": "Qualimap: RNA-seq QC",
}
