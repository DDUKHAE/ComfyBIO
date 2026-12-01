"""Viral clade typing, lineage assignment, and wastewater abundance demixing with Nextclade, Pangolin, and Freyja.

Python packages: none
External binary: nextclade, pangolin, freyja
"""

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

_FASTA = (".fa", ".fasta", ".fna")
_BAM = (".bam",)


class NextcladeClassify:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("nextclade_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"consensus_fasta": ("STRING", {"default": ""})},
            "optional": {
                "dataset_name": ("STRING", {"default": "sars-cov-2"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, consensus_fasta, dataset_name="sars-cov-2", output_dir="", extra_command=""):
        check_input_format(consensus_fasta, "consensus_fasta", _FASTA)
        fastas = discover_files(consensus_fasta, "consensus_fasta", _FASTA)
        exe = require_tool("nextclade", "nextclade")
        extra = safe_extra_tokens(extra_command, {"--output-tsv"})
        out = resolve_output_dir(output_dir, "NextcladeClassify")
        ds_dir = out / "dataset"
        run_checked_command([exe, "dataset", "get", "--name", dataset_name, "--output-dir", str(ds_dir)], out, "nextclade dataset get")
        tsv = out / "nextclade.tsv"
        argv = [exe, "run", "--input-dataset", str(ds_dir), "--output-tsv", str(tsv), *extra, *[str(f) for f in fastas]]
        run_checked_command(argv, out, "nextclade run", expected=[tsv])
        return (str(tsv),)


class PangolinLineage:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("lineage_report_csv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"consensus_fasta": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, consensus_fasta, threads=4, output_dir="", extra_command=""):
        check_input_format(consensus_fasta, "consensus_fasta", _FASTA)
        fa = discover_files(consensus_fasta, "consensus_fasta", _FASTA)[0]
        exe = require_tool("pangolin", "pangolin")
        extra = safe_extra_tokens(extra_command, {"-o", "--outdir"})
        out = resolve_output_dir(output_dir, "PangolinLineage")
        csv = out / "lineage_report.csv"
        argv = [exe, str(fa), "--outdir", str(out), "--outfile", "lineage_report.csv", "--threads", str(threads), *extra]
        run_checked_command(argv, out, "pangolin", expected=[csv])
        return (str(csv),)


class FreyjaDemix:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("variants_tsv", "demix_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("freyja", "freyja")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "FreyjaDemix")

        def one(sample):
            sid, bam = sample
            var = out / f"{sid}.freyja.variants.tsv"
            dep = out / f"{sid}.freyja.depth.tsv"
            demix = out / f"{sid}.freyja.demix.tsv"
            run_checked_command([exe, "variants", str(bam), "--variants", str(var), "--depths", str(dep), "--ref", str(ref)], out, "freyja variants", sid=sid, expected=[var, dep])
            run_checked_command([exe, "demix", str(var), str(dep), "--output", str(demix), *extra], out, "freyja demix", sid=sid, expected=[demix])
            return str(var), str(demix)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {
    "NextcladeClassify": NextcladeClassify,
    "PangolinLineage": PangolinLineage,
    "FreyjaDemix": FreyjaDemix,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "NextcladeClassify": "Nextclade: Viral Clade & Mutation Typing",
    "PangolinLineage": "Pangolin: SARS-CoV-2 Lineage Typing",
    "FreyjaDemix": "Freyja: Viral Variant Demixing",
}
