"""Pairwise whole-genome alignment using LAST (lastdb & lastal).

Python packages: none
External binary: lastdb, lastal (bioconda package last)
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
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
            run_checked_command,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            run_checked_command,
            safe_extra_tokens,
        )

_FASTA = (".fa", ".fasta", ".fna")


class LastDb:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("lastdb_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"target_fasta": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, target_fasta, threads=4, output_dir="", extra_command=""):
        check_input_format(target_fasta, "target_fasta", _FASTA)
        fasta = discover_files(target_fasta, "target_fasta", _FASTA)[0]
        exe = require_tool("lastdb", "last")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "LastDb")
        db_dir = out / "lastdb"
        db_dir.mkdir(exist_ok=True)
        prefix = db_dir / "target"
        argv = [exe, "-P", str(threads), "-uNEAR", "-R01", *extra, str(prefix), str(fasta)]
        run_checked_command(argv, out, "lastdb", expected=[db_dir / "target.prj"])
        return (str(db_dir),)


class LastAl:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Sequence Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("alignment_maf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "lastdb_dir": ("STRING", {"default": ""}),
                "query_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, lastdb_dir, query_fasta, threads=4, output_dir="", extra_command=""):
        check_input_format(query_fasta, "query_fasta", _FASTA)
        query = discover_files(query_fasta, "query_fasta", _FASTA)[0]
        db_path = Path(lastdb_dir.strip()).expanduser().resolve()
        prjs = sorted(db_path.rglob("*.prj"))
        if not prjs:
            raise ValueError(f"lastdb_dir: no *.prj found in {db_path}")
        prefix = str(prjs[0])[:-len(".prj")]
        exe = require_tool("lastal", "last")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "LastAl")
        maf = out / f"{query.stem}.maf"
        argv = [exe, "-P", str(threads), *extra, prefix, str(query)]
        run_checked_command(argv, out, "lastal", expected=[maf], stdout_path=maf)
        return (str(maf),)


NODE_CLASS_MAPPINGS = {"LastDb": LastDb, "LastAl": LastAl}
NODE_DISPLAY_NAME_MAPPINGS = {
    "LastDb": "LAST: Build Genome Index",
    "LastAl": "LAST: Pairwise Genome Alignment",
}
