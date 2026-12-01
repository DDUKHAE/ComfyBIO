"""Detect and report gene fusions from RNA-seq alignments with Arriba and fusion-report.

Python packages: none
External binary: arriba, fusion_report
"""

import sqlite3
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

_BAM = (".bam", ".sam")
_FASTA = (".fa", ".fasta", ".fna")
_GTF = (".gtf",)
_TSV = (".tsv", ".txt")


class ArribaFusion:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("fusions_tsv", "discarded_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "genome_fasta": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "blacklist_tsv": ("STRING", {"default": ""}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, genome_fasta, gtf_file, blacklist_tsv="", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        check_input_format(gtf_file, "gtf_file", _GTF)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        genome = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0]
        exe = require_tool("arriba", "arriba")
        extra = safe_extra_tokens(extra_command, {"-x", "-a", "-g", "-o", "-O"})
        out = resolve_output_dir(output_dir, "ArribaFusion")

        def one(sample):
            sid, bam = sample
            fusions = out / f"{sid}.arriba.fusions.tsv"
            discarded = out / f"{sid}.arriba.discarded.tsv"
            argv = [exe, "-x", str(bam), "-a", str(genome), "-g", str(gtf), "-o", str(fusions), "-O", str(discarded)]
            if blacklist_tsv.strip():
                argv += ["-b", str(blacklist_tsv.strip())]
            else:
                argv += ["-f", "blacklist"]
            if "-i" not in extra:
                argv += ["-i", "*"]
            argv += extra
            run_checked_command(argv, out, "arriba", sid=sid, expected=[fusions])
            return str(fusions), (str(discarded) if discarded.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


class FusionReport:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("report_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"arriba_fusions_tsv": ("STRING", {"default": ""})},
            "optional": {
                "sample_id": ("STRING", {"default": "sample"}),
                "db_dir": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, arriba_fusions_tsv, sample_id="sample", db_dir="", output_dir="", extra_command=""):
        check_input_format(arriba_fusions_tsv, "arriba_fusions_tsv", _TSV)
        fusions = discover_files(arriba_fusions_tsv, "arriba_fusions_tsv", _TSV)[0]
        exe = require_tool("fusion_report", "fusion-report")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "FusionReport")
        rdir = out / sample_id
        rdir.mkdir(parents=True, exist_ok=True)
        db_path = Path(db_dir.strip()).expanduser().resolve() if db_dir.strip() else out
        db_path.mkdir(parents=True, exist_ok=True)
        argv = [exe, "run", sample_id, str(rdir), str(db_path), "--arriba", str(fusions)]
        if "--allow-multiple-gene-symbols" not in extra:
            argv += ["--allow-multiple-gene-symbols"]
        if "--tool-cutoff" not in extra:
            argv += ["--tool-cutoff", "1"]
        if not (db_path / "cosmic.db").is_file() and "--no-cosmic" not in extra:
            argv.append("--no-cosmic")
        # fusion-report 4.0.1 swaps no_fusiongdb2/no_mitelman checks in app.py; when mitelman.db
        # is present, ensure fusiongdb2.db has an empty schema table instead of passing --no-fusiongdb2.
        mitelman_ok = (db_path / "mitelman.db").is_file() and (db_path / "mitelman.db").stat().st_size > 0
        fgdb2 = db_path / "fusiongdb2.db"
        if mitelman_ok and (not fgdb2.is_file() or fgdb2.stat().st_size == 0):
            with sqlite3.connect(fgdb2) as conn:
                conn.execute('CREATE TABLE IF NOT EXISTS "fusiongdb2" ("fusions" varchar(50) NOT NULL DEFAULT \'\')')
                conn.commit()
        elif not mitelman_ok:
            if not fgdb2.is_file() and "--no-fusiongdb2" not in extra:
                argv.append("--no-fusiongdb2")
            if "--no-mitelman" not in extra:
                argv.append("--no-mitelman")
        argv += extra
        run_checked_command(argv, out, "fusion_report")
        return (str(rdir),)


NODE_CLASS_MAPPINGS = {"ArribaFusion": ArribaFusion, "FusionReport": FusionReport}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ArribaFusion": "Arriba: Detect Gene Fusions",
    "FusionReport": "fusion-report: Summarize RNA Fusions",
}
