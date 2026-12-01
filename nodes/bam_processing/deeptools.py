"""Generate normalized coverage tracks, signal matrices, and epigenomic plots with deepTools.

Python packages: none
External binary: bamCoverage, computeMatrix, plotProfile, plotHeatmap (deeptools)
"""

try:
    from ..common import (
        check_input_format,
        discover_files,
        ensure_bam_index,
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
            ensure_bam_index,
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
            ensure_bam_index,
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_BAM = (".bam",)
_BW = (".bw", ".bigwig")
_BED = (".bed", ".gtf", ".narrowpeak", ".broadpeak")
_GZ = (".gz",)


class DeepToolsBamCoverage:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("bigwig_file",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "bin_size": ("INT", {"default": 10, "min": 1, "max": 10000}),
                "normalize_using": (["CPM", "RPKM", "BPM", "RPGC", "None"], {"default": "CPM"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, bin_size=10, normalize_using="CPM", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("bamCoverage", "deeptools")
        extra = safe_extra_tokens(extra_command, {"-b", "--bam", "-o", "--outFileName"})
        out = resolve_output_dir(output_dir, "DeepToolsBamCoverage")

        def one(sample):
            sid, bam = sample
            ensure_bam_index(bam)
            bw = out / f"{sid}.cpm.bw"
            argv = [exe, "--bam", str(bam), "--outFileName", str(bw), "--binSize", str(bin_size),
                    "--normalizeUsing", normalize_using, "--numberOfProcessors", str(threads), *extra]
            run_checked_command(argv, out, "bamCoverage", sid=sid, expected=[bw])
            return str(bw)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class DeepToolsComputeMatrix:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("matrix_gz",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bigwig_files": ("STRING", {"default": ""}),
                "regions_bed": ("STRING", {"default": ""}),
            },
            "optional": {
                "mode": (["scale-regions", "reference-point"], {"default": "reference-point"}),
                "upstream": ("INT", {"default": 1000, "min": 0, "max": 100000}),
                "downstream": ("INT", {"default": 1000, "min": 0, "max": 100000}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, bigwig_files, regions_bed, mode="reference-point", upstream=1000, downstream=1000, threads=4, output_dir="", extra_command=""):
        check_input_format(bigwig_files, "bigwig_files", _BW)
        check_input_format(regions_bed, "regions_bed", _BED)
        bws = discover_files(bigwig_files, "bigwig_files", _BW)
        beds = discover_files(regions_bed, "regions_bed", _BED)
        exe = require_tool("computeMatrix", "deeptools")
        extra = safe_extra_tokens(extra_command, {"-S", "--scoreFileName", "-R", "--regionsFileName", "-o", "--outFileName"})
        out = resolve_output_dir(output_dir, "DeepToolsComputeMatrix")
        clean_beds = []
        for idx, bed in enumerate(beds):
            raw_lines = [
                ln.rstrip("\n")
                for ln in bed.read_text(encoding="utf-8", errors="replace").splitlines()
                if ln.strip() and not ln.startswith("#")
            ]
            needs_clean = bed.name.lower().endswith((".narrowpeak", ".broadpeak")) or any(
                len(ln.split("\t")) >= 6 and ln.split("\t")[5] not in ("+", "-", ".")
                for ln in raw_lines[:20]
            )
            if needs_clean:
                conv = out / f"{bed.stem}.{idx}.bed"
                norm_lines = []
                for ln in raw_lines:
                    cols = ln.split("\t")[:6]
                    if len(cols) >= 6 and cols[5] not in ("+", "-", "."):
                        cols[5] = "."
                    norm_lines.append("\t".join(cols))
                conv.write_text("\n".join(norm_lines) + ("\n" if norm_lines else ""), encoding="utf-8")
                clean_beds.append(conv)
            else:
                clean_beds.append(bed)
        mat = out / "deeptools_matrix.gz"
        argv = [exe, mode, "--scoreFileName", *[str(b) for b in bws], "--regionsFileName", *[str(r) for r in clean_beds],
                "--upstream", str(upstream), "--downstream", str(downstream), "--numberOfProcessors", str(threads),
                "--outFileName", str(mat), *extra]
        run_checked_command(argv, out, "computeMatrix", expected=[mat])
        return (str(mat),)


class DeepToolsPlotProfile:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("profile_png",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"matrix_gz": ("STRING", {"default": ""})},
            "optional": {
                "plot_title": ("STRING", {"default": "Signal Profile"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, matrix_gz, plot_title="Signal Profile", output_dir="", extra_command=""):
        check_input_format(matrix_gz, "matrix_gz", _GZ)
        mat = discover_files(matrix_gz, "matrix_gz", _GZ)[0]
        exe = require_tool("plotProfile", "deeptools")
        extra = safe_extra_tokens(extra_command, {"-m", "--matrixFile", "-o", "--outFileName"})
        out = resolve_output_dir(output_dir, "DeepToolsPlotProfile")
        png = out / "profile.png"
        argv = [exe, "-m", str(mat), "-o", str(png), "--plotTitle", plot_title, *extra]
        run_checked_command(argv, out, "plotProfile", expected=[png])
        return (str(png),)


class DeepToolsPlotHeatmap:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment Processing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("heatmap_png",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"matrix_gz": ("STRING", {"default": ""})},
            "optional": {
                "plot_title": ("STRING", {"default": "Signal Heatmap"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, matrix_gz, plot_title="Signal Heatmap", output_dir="", extra_command=""):
        check_input_format(matrix_gz, "matrix_gz", _GZ)
        mat = discover_files(matrix_gz, "matrix_gz", _GZ)[0]
        exe = require_tool("plotHeatmap", "deeptools")
        extra = safe_extra_tokens(extra_command, {"-m", "--matrixFile", "-o", "--outFileName"})
        out = resolve_output_dir(output_dir, "DeepToolsPlotHeatmap")
        png = out / "heatmap.png"
        argv = [exe, "-m", str(mat), "-o", str(png), "--plotTitle", plot_title, *extra]
        run_checked_command(argv, out, "plotHeatmap", expected=[png])
        return (str(png),)


NODE_CLASS_MAPPINGS = {
    "DeepToolsBamCoverage": DeepToolsBamCoverage,
    "DeepToolsComputeMatrix": DeepToolsComputeMatrix,
    "DeepToolsPlotProfile": DeepToolsPlotProfile,
    "DeepToolsPlotHeatmap": DeepToolsPlotHeatmap,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "DeepToolsBamCoverage": "deepTools: BAM to BigWig Coverage",
    "DeepToolsComputeMatrix": "deepTools: Compute Signal Matrix",
    "DeepToolsPlotProfile": "deepTools: Plot Signal Profile",
    "DeepToolsPlotHeatmap": "deepTools: Plot Signal Heatmap",
}
