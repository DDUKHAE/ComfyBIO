"""Antimicrobial resistance and virulence gene screening with AMRFinderPlus and ABRicate.

Python packages: none
External binary: amrfinder, abricate
"""

import os
from pathlib import Path

try:
    from ..common import (
        check_input_format,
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
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )

_FASTA = (".fa", ".fasta", ".fna", ".faa")


def _resolve_amrfinder_db(exe: str, database_dir: str = "") -> Path:
    """Resolve a valid AMRFinderPlus database directory or populate the user cache."""
    exe_path = Path(exe).resolve()
    candidates = []
    if database_dir.strip():
        candidates.append(Path(database_dir.strip()).expanduser().resolve())
    env_db = os.environ.get("AMRFINDER_DB", "").strip()
    if env_db:
        candidates.append(Path(env_db).expanduser().resolve())
    candidates.extend([
        exe_path.parents[1] / "share" / "amrfinderplus" / "data" / "latest",
        exe_path.parents[3] / "share" / "amrfinderplus" / "data" / "latest",
        Path.home() / ".cache" / "comfybio" / "amrfinderplus" / "latest",
    ])
    for cand in candidates:
        if (cand / "version.txt").is_file():
            return cand
    cache_root = Path.home() / ".cache" / "comfybio" / "amrfinderplus"
    cache_root.mkdir(parents=True, exist_ok=True)
    upd = exe_path.with_name("amrfinder_update")
    upd_argv = [str(upd), "-d", str(cache_root)] if upd.is_file() else [exe, "-U"]
    proc = run_tool(upd_argv, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f"amrfinder database update failed (exit {proc.returncode}): {proc.stderr or proc.stdout}")
    latest = cache_root / "latest"
    if (latest / "version.txt").is_file():
        return latest
    for cand in candidates:
        if (cand / "version.txt").is_file():
            return cand
    raise RuntimeError(f"amrfinder database missing version.txt after update in {cache_root}")


class AmrFinderPlus:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("amr_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"nucleotide_fasta": ("STRING", {"default": ""})},
            "optional": {
                "organism": ("STRING", {"default": ""}),
                "database_dir": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, nucleotide_fasta, organism="", database_dir="", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(nucleotide_fasta, "nucleotide_fasta", _FASTA)
        samples = resolve_single_inputs(nucleotide_fasta, "nucleotide_fasta", _FASTA)
        exe = require_tool("amrfinder", "ncbi-amrfinderplus")
        extra = safe_extra_tokens(extra_command, {"-n", "-o"})
        out = resolve_output_dir(output_dir, "AmrFinderPlus")
        db_flags = [] if any(tok in ("-d", "--database") for tok in extra) else ["-d", str(_resolve_amrfinder_db(exe, database_dir))]

        def one(sample):
            sid, fa = sample
            tsv = out / f"{sid}.amrfinder.tsv"
            argv = [exe, "-n", str(fa), "-o", str(tsv), "--threads", str(threads), *db_flags]
            if organism.strip():
                argv += ["-O", organism.strip()]
            argv += extra
            run_checked_command(argv, out, "amrfinder", sid=sid, expected=[tsv])
            return str(tsv)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class AbricateScreen:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("abricate_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"contigs_fasta": ("STRING", {"default": ""})},
            "optional": {
                "db": (["ncbi", "card", "resfinder", "vfdb", "plasmidfinder"], {"default": "ncbi"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, contigs_fasta, db="ncbi", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(contigs_fasta, "contigs_fasta", _FASTA)
        samples = resolve_single_inputs(contigs_fasta, "contigs_fasta", _FASTA)
        exe = require_tool("abricate", "abricate")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "AbricateScreen")

        def one(sample):
            sid, fa = sample
            tsv = out / f"{sid}.abricate.{db}.tsv"
            argv = [exe, "--db", db, "--threads", str(threads), *extra, str(fa)]
            run_checked_command(argv, out, "abricate", sid=sid, expected=[tsv], stdout_path=tsv)
            return str(tsv)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {"AmrFinderPlus": AmrFinderPlus, "AbricateScreen": AbricateScreen}
NODE_DISPLAY_NAME_MAPPINGS = {
    "AmrFinderPlus": "AMRFinderPlus: AMR Gene Screening",
    "AbricateScreen": "ABRicate: Resistance & Virulence Screen",
}
