"""Standby deepTools visualization nodes for BAM/BigWig signal profiles and heatmaps.

Python packages: none
External binary: plotProfile, plotHeatmap (deeptools)
"""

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

_GZ = (".gz", ".npz")


class DeepToolsPlotProfile:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Visualization"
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
    CATEGORY = "ComfyBIO/Visualization"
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
    "DeepToolsPlotProfile": DeepToolsPlotProfile,
    "DeepToolsPlotHeatmap": DeepToolsPlotHeatmap,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "DeepToolsPlotProfile": "deepTools: Plot Signal Profile",
    "DeepToolsPlotHeatmap": "deepTools: Plot Signal Heatmap",
}
