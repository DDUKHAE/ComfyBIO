"""Prokaryotic gene prediction and genome annotation with Prodigal, Prokka, and Bakta.

Python packages: none
External binary: prodigal, prokka, bakta
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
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
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTA = (".fa", ".fasta", ".fna")


class ProdigalPredict:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("proteins_faa", "genes_fna", "annotation_gff")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"assembly_fasta": ("STRING", {"default": ""})},
            "optional": {
                "mode": (["single", "meta"], {"default": "meta"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, assembly_fasta, mode="meta", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(assembly_fasta, "assembly_fasta", _FASTA)
        samples = resolve_single_inputs(assembly_fasta, "assembly_fasta", _FASTA)
        exe = require_tool("prodigal", "prodigal")
        extra = safe_extra_tokens(extra_command, {"-i", "-a", "-d", "-o"})
        out = resolve_output_dir(output_dir, "ProdigalPredict")

        def one(sample):
            sid, fa = sample
            faa = out / f"{sid}.proteins.faa"
            fna = out / f"{sid}.genes.fna"
            gff = out / f"{sid}.prodigal.gff"
            argv = [exe, "-i", str(fa), "-a", str(faa), "-d", str(fna), "-o", str(gff), "-f", "gff", "-p", mode, *extra]
            run_checked_command(argv, out, "prodigal", sid=sid, expected=[faa, gff])
            return str(faa), str(fna), str(gff)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


class ProkkaAnnotate:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("annotation_gff", "proteins_faa", "summary_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"assembly_fasta": ("STRING", {"default": ""})},
            "optional": {
                "kingdom": (["Bacteria", "Archaea", "Viruses", "Mitochondria"], {"default": "Bacteria"}),
                "metagenome": ("BOOLEAN", {"default": False}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, assembly_fasta, kingdom="Bacteria", metagenome=False, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(assembly_fasta, "assembly_fasta", _FASTA)
        samples = resolve_single_inputs(assembly_fasta, "assembly_fasta", _FASTA)
        exe = require_tool("prokka", "prokka")
        extra = safe_extra_tokens(extra_command, {"--outdir", "--prefix"})
        out = resolve_output_dir(output_dir, "ProkkaAnnotate")

        def one(sample):
            sid, fa = sample
            sdir = out / sid
            gff = sdir / f"{sid}.gff"
            faa = sdir / f"{sid}.faa"
            txt = sdir / f"{sid}.txt"
            argv = [exe, "--outdir", str(sdir), "--prefix", sid, "--kingdom", kingdom, "--cpus", str(threads), "--force"]
            if metagenome:
                argv.append("--metagenome")
            argv += [*extra, str(fa)]
            run_checked_command(argv, out, "prokka", sid=sid, expected=[gff])
            return str(gff), (str(faa) if faa.exists() else ""), (str(txt) if txt.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


class BaktaAnnotate:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("annotation_gff3", "proteins_faa", "summary_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "assembly_fasta": ("STRING", {"default": ""}),
                "bakta_db_dir": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, assembly_fasta, bakta_db_dir, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(assembly_fasta, "assembly_fasta", _FASTA)
        samples = resolve_single_inputs(assembly_fasta, "assembly_fasta", _FASTA)
        exe = require_tool("bakta", "bakta")
        extra = safe_extra_tokens(extra_command, {"--output", "-o", "--db"})
        out = resolve_output_dir(output_dir, "BaktaAnnotate")

        def one(sample):
            sid, fa = sample
            sdir = out / sid
            gff = sdir / f"{sid}.gff3"
            faa = sdir / f"{sid}.faa"
            tsv = sdir / f"{sid}.tsv"
            argv = [exe, "--db", str(Path(bakta_db_dir).expanduser().resolve()), "--output", str(sdir),
                    "--prefix", sid, "--threads", str(threads), "--force", *extra, str(fa)]
            run_checked_command(argv, out, "bakta", sid=sid, expected=[gff])
            return str(gff), (str(faa) if faa.exists() else ""), (str(tsv) if tsv.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


NODE_CLASS_MAPPINGS = {
    "ProdigalPredict": ProdigalPredict,
    "ProkkaAnnotate": ProkkaAnnotate,
    "BaktaAnnotate": BaktaAnnotate,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ProdigalPredict": "Prodigal: Predict Prokaryotic Genes",
    "ProkkaAnnotate": "Prokka: Annotate Bacterial Genome",
    "BaktaAnnotate": "Bakta: Annotate Bacterial Genome",
}
