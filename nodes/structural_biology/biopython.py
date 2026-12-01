"""Sequence statistics, GC content, filtering, and transformation with Biopython.

Python packages: biopython (inside workflow conda env)
External binary: python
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

_SEQ = (".fa", ".fasta", ".fna", ".faa", ".fastq", ".fq")


def _has_biopython(exe: str) -> bool:
    if not exe:
        return False
    if not Path(exe).is_file():
        return True
    try:
        return subprocess.run([exe, "-c", "import Bio"], capture_output=True, text=True, timeout=10).returncode == 0
    except OSError:
        return False


def _resolve_biopython() -> str:
    exe = require_tool("python", "biopython")
    if _has_biopython(exe):
        return exe
    for env_name in ("nfcore_multiplesequencealign", "nfcore_proteinfold", "biopython"):
        try:
            cand = resolve_tool_environment("python", requested_env=env_name)[1]
        except (EnvironmentError, FileNotFoundError):
            continue
        if _has_biopython(cand):
            return cand
    return exe

_STATS_PY = r"""
import sys
from Bio import SeqIO
inp, out_tsv = sys.argv[1:3]
fmt = "fastq" if inp.lower().endswith((".fastq", ".fq")) else "fasta"
recs = list(SeqIO.parse(inp, fmt))
lines = ["id\tlength\tgc_pct"]
for r in recs:
    s = str(r.seq).upper()
    gc = 100.0 * (s.count("G") + s.count("C")) / max(len(s), 1)
    lines.append(f"{r.id}\t{len(s)}\t{gc:.2f}")
open(out_tsv, "w", encoding="utf-8").write("\n".join(lines) + "\n")
"""

_FILTER_PY = r"""
import sys
from Bio import SeqIO
inp, out_fa, min_len = sys.argv[1:4]
fmt = "fastq" if inp.lower().endswith((".fastq", ".fq")) else "fasta"
kept = [r for r in SeqIO.parse(inp, fmt) if len(r.seq) >= int(min_len)]
SeqIO.write(kept, out_fa, fmt)
"""

_TRANSFORM_PY = r"""
import sys
from Bio import SeqIO
inp, out_fa, mode = sys.argv[1:4]
recs = list(SeqIO.parse(inp, "fasta"))
for r in recs:
    if mode == "reverse_complement":
        r.seq = r.seq.reverse_complement()
    elif mode == "transcribe":
        r.seq = r.seq.transcribe()
    elif mode == "translate":
        r.seq = r.seq.translate(to_stop=False)
SeqIO.write(recs, out_fa, "fasta")
"""


class BiopythonSeqIOStats:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Structural & Comparative"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("stats_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequence_file": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequence_file, output_dir="", extra_command=""):
        check_input_format(sequence_file, "sequence_file", _SEQ)
        inp = discover_files(sequence_file, "sequence_file", _SEQ)[0]
        exe = _resolve_biopython()
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BiopythonSeqIOStats")
        script = out / "seq_stats.py"
        script.write_text(_STATS_PY, encoding="utf-8")
        tsv = out / f"{inp.stem}.seq_stats.tsv"
        run_checked_command([exe, str(script), str(inp), str(tsv)], out, "biopython stats", expected=[tsv])
        return (str(tsv),)


class BiopythonGCContent:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Structural & Comparative"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("gc_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequence_file": ("STRING", {"default": ""})},
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequence_file, output_dir="", extra_command=""):
        check_input_format(sequence_file, "sequence_file", _SEQ)
        inp = discover_files(sequence_file, "sequence_file", _SEQ)[0]
        exe = _resolve_biopython()
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BiopythonGCContent")
        script = out / "gc_stats.py"
        script.write_text(_STATS_PY, encoding="utf-8")
        tsv = out / f"{inp.stem}.gc.tsv"
        run_checked_command([exe, str(script), str(inp), str(tsv)], out, "biopython gc", expected=[tsv])
        return (str(tsv),)


class BiopythonSeqFilter:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Structural & Comparative"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filtered_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequence_file": ("STRING", {"default": ""})},
            "optional": {
                "min_length": ("INT", {"default": 100, "min": 1, "max": 1000000}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequence_file, min_length=100, output_dir="", extra_command=""):
        check_input_format(sequence_file, "sequence_file", _SEQ)
        inp = discover_files(sequence_file, "sequence_file", _SEQ)[0]
        exe = _resolve_biopython()
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BiopythonSeqFilter")
        script = out / "seq_filter.py"
        script.write_text(_FILTER_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.filtered{inp.suffix}"
        run_checked_command([exe, str(script), str(inp), str(dest), str(min_length)], out, "biopython filter", expected=[dest])
        return (str(dest),)


class BiopythonSeqTransform:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Structural & Comparative"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("transformed_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"fasta_file": ("STRING", {"default": ""})},
            "optional": {
                "operation": (["reverse_complement", "transcribe", "translate"], {"default": "reverse_complement"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, fasta_file, operation="reverse_complement", output_dir="", extra_command=""):
        check_input_format(fasta_file, "fasta_file", (".fa", ".fasta", ".fna"))
        inp = discover_files(fasta_file, "fasta_file", (".fa", ".fasta", ".fna"))[0]
        exe = _resolve_biopython()
        safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BiopythonSeqTransform")
        script = out / "seq_transform.py"
        script.write_text(_TRANSFORM_PY, encoding="utf-8")
        dest = out / f"{inp.stem}.{operation}.fasta"
        run_checked_command([exe, str(script), str(inp), str(dest), operation], out, "biopython transform", expected=[dest])
        return (str(dest),)


NODE_CLASS_MAPPINGS = {
    "BiopythonSeqIOStats": BiopythonSeqIOStats,
    "BiopythonGCContent": BiopythonGCContent,
    "BiopythonSeqFilter": BiopythonSeqFilter,
    "BiopythonSeqTransform": BiopythonSeqTransform,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "BiopythonSeqIOStats": "Biopython: Sequence Statistics",
    "BiopythonGCContent": "Biopython: GC Content",
    "BiopythonSeqFilter": "Biopython: Filter Sequences",
    "BiopythonSeqTransform": "Biopython: Transform Sequences",
}
