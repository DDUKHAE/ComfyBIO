"""HOMER tag directories, peak calling, peak annotation, and motif discovery.

Python packages: none
External binary: makeTagDirectory, findPeaks, annotatePeaks.pl, findMotifsGenome.pl (homer)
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

_ALN = (".bam", ".sam", ".bed")
_PEAKS = (".bed", ".narrowPeak", ".broadPeak", ".txt")
_FASTA = (".fa", ".fasta", ".fna")
_GTF = (".gtf", ".gff", ".gff3")


class HomerMakeTagDirectory:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("tag_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_alignment": ("STRING", {"default": ""})},
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_alignment, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_alignment, "input_alignment", _ALN)
        samples = resolve_single_inputs(input_alignment, "input_alignment", _ALN)
        exe = require_tool("makeTagDirectory", "homer")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "HomerMakeTagDirectory")

        def one(sample):
            sid, aln = sample
            tdir = out / f"{sid}_tags"
            argv = [exe, str(tdir), str(aln), *extra]
            run_checked_command(argv, out, "makeTagDirectory", sid=sid, expected=[tdir / "tagInfo.txt"])
            return str(tdir)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class HomerFindPeaks:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("peaks_txt",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"tag_dir": ("STRING", {"default": ""})},
            "optional": {
                "style": (["factor", "histone", "groseq", "tss"], {"default": "factor"}),
                "control_tag_dir": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, tag_dir, style="factor", control_tag_dir="", output_dir="", extra_command=""):
        tdirs = [Path(x.strip()).expanduser().resolve() for x in tag_dir.split(",") if x.strip()]
        cdirs = [Path(x.strip()).expanduser().resolve() for x in control_tag_dir.split(",") if x.strip()] if control_tag_dir.strip() else []
        exe = require_tool("findPeaks", "homer")
        extra = safe_extra_tokens(extra_command, {"-o", "-style"})
        out = resolve_output_dir(output_dir, "HomerFindPeaks")
        results = []
        for i, td in enumerate(tdirs):
            pk = out / f"{td.name}.peaks.txt"
            argv = [exe, str(td), "-style", style, "-o", str(pk)]
            if cdirs:
                argv += ["-i", str(cdirs[i] if i < len(cdirs) else cdirs[0])]
            argv += extra
            run_checked_command(argv, out, "findPeaks", sid=td.name, expected=[pk])
            results.append(str(pk))
        return (",".join(results),)


class HomerAnnotatePeaks:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("annotated_peaks_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "peaks_file": ("STRING", {"default": ""}),
                "genome_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "gtf_file": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, peaks_file, genome_fasta, gtf_file="", output_dir="", extra_command=""):
        check_input_format(peaks_file, "peaks_file", _PEAKS)
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        check_input_format(gtf_file, "gtf_file", _GTF)
        peaks = discover_files(peaks_file, "peaks_file", _PEAKS)
        genome = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0] if gtf_file.strip() else None
        exe = require_tool("annotatePeaks.pl", "homer")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "HomerAnnotatePeaks")
        outs = []
        for pk in peaks:
            tsv = out / f"{pk.stem}.annotated.tsv"
            argv = [exe, str(pk), str(genome)]
            if gtf:
                argv += ["-gtf", str(gtf)]
            argv += extra
            run_checked_command(argv, out, "annotatePeaks.pl", sid=pk.stem, expected=[tsv], stdout_path=tsv)
            outs.append(str(tsv))
        return (",".join(outs),)


class HomerFindMotifsGenome:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("motif_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "peaks_file": ("STRING", {"default": ""}),
                "genome_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "region_size": ("INT", {"default": 200, "min": 50, "max": 2000}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, peaks_file, genome_fasta, region_size=200, threads=4, output_dir="", extra_command=""):
        check_input_format(peaks_file, "peaks_file", _PEAKS)
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        pk = discover_files(peaks_file, "peaks_file", _PEAKS)[0]
        genome = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        exe = require_tool("findMotifsGenome.pl", "homer")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "HomerFindMotifsGenome")
        mdir = out / f"{pk.stem}_motifs"
        argv = [exe, str(pk), str(genome), str(mdir), "-size", str(region_size), "-p", str(threads), *extra]
        run_checked_command(argv, out, "findMotifsGenome.pl")
        return (str(mdir),)


NODE_CLASS_MAPPINGS = {
    "HomerMakeTagDirectory": HomerMakeTagDirectory,
    "HomerFindPeaks": HomerFindPeaks,
    "HomerAnnotatePeaks": HomerAnnotatePeaks,
    "HomerFindMotifsGenome": HomerFindMotifsGenome,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "HomerMakeTagDirectory": "HOMER: Make Tag Directory",
    "HomerFindPeaks": "HOMER: Find Peaks",
    "HomerAnnotatePeaks": "HOMER: Annotate Peaks",
    "HomerFindMotifsGenome": "HOMER: Motif Discovery",
}
