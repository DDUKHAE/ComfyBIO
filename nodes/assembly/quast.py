"""Genome and metagenome assembly quality assessment with QUAST.

Python packages: none
External binary: quast.py (quast)
"""

import subprocess
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        resolve_tool_environment,
        run_checked_command,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_tool_environment,
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_tool_environment,
            run_checked_command,
            safe_extra_tokens,
        )

_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")


def _quast_works(exe: str) -> bool:
    if not exe:
        return False
    if not Path(exe).is_file():
        return True
    try:
        return subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10).returncode == 0
    except OSError:
        return False


def _resolve_quast() -> str:
    exe = require_tool("quast.py", "quast")
    if _quast_works(exe):
        return exe
    for env_name in ("nfcore_genomeqc", "nfcore_bacass", "nfcore_mag", "genome_assembly"):
        try:
            cand = resolve_tool_environment("quast.py", requested_env=env_name)[1]
        except (EnvironmentError, FileNotFoundError):
            continue
        if _quast_works(cand):
            return cand
    return exe


class QuastQC:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("report_tsv", "report_html", "report_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"assemblies_fasta": ("STRING", {"default": ""})},
            "optional": {
                "reference_fasta": ("STRING", {"default": ""}),
                "min_contig": ("INT", {"default": 500, "min": 50, "max": 100000}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, assemblies_fasta, reference_fasta="", min_contig=500, threads=4, output_dir="", extra_command=""):
        check_input_format(assemblies_fasta, "assemblies_fasta", _FASTA)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        fastas = discover_files(assemblies_fasta, "assemblies_fasta", _FASTA)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0] if reference_fasta.strip() else None
        exe = _resolve_quast()
        extra = safe_extra_tokens(extra_command, {"-o"})
        out = resolve_output_dir(output_dir, "QuastQC")
        qdir = out / "quast_results"
        tsv = qdir / "report.tsv"
        html = qdir / "report.html"
        argv = [exe, *[str(f) for f in fastas], "-o", str(qdir), "--threads", str(threads), "--min-contig", str(min_contig)]
        if ref:
            argv += ["-r", str(ref)]
        argv += extra
        run_checked_command(argv, out, "quast.py", expected=[tsv])
        return str(tsv), (str(html) if html.exists() else ""), str(qdir)


NODE_CLASS_MAPPINGS = {"QuastQC": QuastQC}
NODE_DISPLAY_NAME_MAPPINGS = {"QuastQC": "QUAST: Assembly Quality Assessment"}
