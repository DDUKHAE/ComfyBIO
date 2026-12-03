"""CRISPR genome editing quantification (CRISPResso2) and pooled screen analysis (MAGeCK).

Python packages: none
External binary: CRISPResso, mageck
"""

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        resolve_paired_inputs,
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
            resolve_paired_inputs,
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
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_TAB = (".txt", ".tsv", ".csv")


class CRISPresso2:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("report_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
                "amplicon_seq": ("STRING", {"default": ""}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "guide_seq": ("STRING", {"default": ""}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, amplicon_seq, read2="", guide_seq="", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        exe = require_tool("CRISPResso", "crispresso2")
        extra = safe_extra_tokens(extra_command, {"-r1", "-r2", "-a", "-o"})
        out = resolve_output_dir(output_dir, "CRISPresso2")

        def one(sample):
            sid, fwd, rev = sample
            sdir = out / sid
            argv = [exe, "-r1", str(fwd), "-a", amplicon_seq, "-o", str(sdir), "-n", sid]
            if rev:
                argv += ["-r2", str(rev)]
            if guide_seq.strip():
                argv += ["-g", guide_seq.strip()]
            argv += extra
            run_checked_command(argv, out, "CRISPResso", sid=sid)
            return str(sdir)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class MageckTest:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("gene_summary_txt", "sgrna_summary_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "count_table": ("STRING", {"default": ""}),
                "treatment_samples": ("STRING", {"default": "treat"}),
                "control_samples": ("STRING", {"default": "ctrl"}),
            },
            "optional": {
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, count_table, treatment_samples, control_samples, output_dir="", extra_command=""):
        check_input_format(count_table, "count_table", _TAB)
        cnt = discover_files(count_table, "count_table", _TAB)[0]
        exe = require_tool("mageck", "mageck")
        extra = safe_extra_tokens(extra_command, {"-k", "-t", "-c", "-n"})
        out = resolve_output_dir(output_dir, "MageckTest")
        prefix = out / "mageck"
        gene_txt = out / "mageck.gene_summary.txt"
        sgrna_txt = out / "mageck.sgrna_summary.txt"
        argv = [exe, "test", "-k", str(cnt), "-t", treatment_samples, "-c", control_samples, "-n", str(prefix), *extra]
        run_checked_command(argv, out, "mageck test", expected=[gene_txt, sgrna_txt])
        return str(gene_txt), str(sgrna_txt)


class MageckCount:
    """Count sgRNA abundances directly from pooled CRISPR screening FASTQ reads using `mageck count`."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("count_table", "count_summary_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
                "library_csv": ("STRING", {"default": ""}),
            },
            "optional": {
                "sample_labels": ("STRING", {"default": ""}),
                "trim_5": ("STRING", {"default": "AUTO"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, library_csv, sample_labels="", trim_5="AUTO", output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(library_csv, "library_csv", (".csv", ".tsv", ".txt"))
        fastqs = discover_files(read1, "read1", _FASTQ)
        lib = discover_files(library_csv, "library_csv", (".csv", ".tsv", ".txt"))[0]
        exe = require_tool("mageck", "mageck")
        extra = safe_extra_tokens(extra_command, {"-l", "--list-seq", "-n", "--output-prefix", "--fastq"})
        out = resolve_output_dir(output_dir, "MageckCount")
        prefix = out / "mageck_count"
        count_txt = out / "mageck_count.count.txt"
        summary_txt = out / "mageck_count.countsummary.txt"
        argv = [exe, "count", "-l", str(lib), "-n", str(prefix), "--fastq", *[str(f) for f in fastqs]]
        if sample_labels.strip():
            argv += ["--sample-label", sample_labels.strip()]
        t5 = str(trim_5 or "").strip()
        if t5 and t5.upper() != "AUTO":
            argv += ["--trim-5", t5]
        argv += extra
        run_checked_command(argv, out, "mageck count", expected=[count_txt], cwd=out)
        return str(count_txt), (str(summary_txt) if summary_txt.exists() else "")


NODE_CLASS_MAPPINGS = {"CRISPresso2": CRISPresso2, "MageckCount": MageckCount, "MageckTest": MageckTest}
NODE_DISPLAY_NAME_MAPPINGS = {
    "CRISPresso2": "CRISPResso2: Genome Editing Quantification",
    "MageckCount": "MAGeCK: Count sgRNAs from FASTQ",
    "MageckTest": "MAGeCK: CRISPR Pooled Screen Analysis",
}
