"""samtools sorting, indexing, and duplicate-marking nodes.

Python packages: none
External binary: samtools==1.24 (Conda: bioconda::samtools=1.24;
Apt: samtools)
Galaxy wrappers: galaxyproject/tools-iuc@6a1769b029357f74e43c73b3da515b5e6f02a608,
tool_collections/samtools/samtools_sort, samtools_index, and samtools_markdup
"""

import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from .common import record_command, run_per_sample, sample_name, split_paths
except ImportError:
    from nodes.class_2.common import record_command, run_per_sample, sample_name, split_paths



try:
    from .common import find_tool, run_tool
except ImportError:
    from nodes.class_2.common import find_tool, run_tool


def _file(value, label):
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"{label} is not a file: {path}")
    return path

def _output_dir(node_name: str, custom_dir: str = "") -> Path:
    if custom_dir and str(custom_dir).strip():
        out = Path(custom_dir).expanduser().resolve()
    else:
        try:
            folder_paths = __import__("folder_paths")
            base = Path(folder_paths.get_output_directory())
        except Exception:
            base = Path.cwd() / "ComfyUI" / "output"
        out = base / node_name
    return out



_stem = sample_name


def _executable():
    executable = find_tool("samtools")
    if not executable:
        raise RuntimeError(
            "samtools executable not found on PATH; install conda package samtools=1.24"
        )
    return executable


def _run(argv, cwd, partial=None):
    record_command(cwd, argv)
    try:
        run_tool(argv, cwd=cwd, check=True)
    except subprocess.CalledProcessError as e:
        if partial:
            Path(partial).unlink(missing_ok=True)
        raise RuntimeError(f"samtools exited {e.returncode}: {shlex.join(argv)}") from e
    return ""


class SamtoolsSort:
    OUTPUT_NODE = True
    OUPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("sorted_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_alignment": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 1, "min": 1, "max": 256}),
                "sort_order": (["coordinate", "name", "lexicographical"], {"default": "coordinate"}),
                "memory_per_thread": ("STRING", {"default": "768M"}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
            },
        }

    def run(self, input_alignment, output_bam: str = "", threads=1, sort_order="coordinate", memory_per_thread="768M", max_parallel=1,
            extra_command=""):
        executable = _executable()
        raw = str(input_alignment).strip()
        p = Path(raw).expanduser().resolve()
        if p.is_dir():
            sources = sorted(list(p.rglob("*.sam")) + list(p.rglob("*.bam")))
            if not sources:
                raise FileNotFoundError(f"No SAM/BAM files found in directory: {p}")
        elif "," in raw:
            sources = [Path(x.strip()).expanduser().resolve() for x in raw.split(",") if x.strip()]
        else:
            sources = [_file(raw, "Input alignment")]

        base_out = _output_dir("SamtoolsSort", output_bam)
        base_out.mkdir(parents=True, exist_ok=True)
        is_single = len(sources) == 1 and p.is_file()

        def one(source):
            if is_single and output_bam and str(output_bam).strip() and not Path(output_bam).is_dir():
                output = Path(output_bam).expanduser().resolve()
            else:
                output = base_out if is_single else (base_out / _stem(source))
                output = (output / f"{_stem(source)}.sorted.bam") if not is_single else (base_out / f"{_stem(source)}.sorted.bam")
            output.parent.mkdir(parents=True, exist_ok=True)
            argv = [executable, "sort", "-@", str(threads), "-m", memory_per_thread, "-O", "BAM", "-o", str(output)]
            if sort_order == "name":
                argv.append("-n")
            elif sort_order == "lexicographical":
                argv.append("-N")
            if extra_command.strip():
                argv.extend(shlex.split(extra_command))
            argv.append(str(source))
            _run(argv, output.parent, output)
            _run([executable, "quickcheck", str(output)], output.parent)
            return str(output)

        sorted_bams = run_per_sample(one, sources, max_parallel)

        if is_single:
            return (sorted_bams[0],)
        return (",".join(sorted_bams),)


class SamtoolsIndex:
    OUTPUT_NODE = True
    OUPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("alignment_index",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 1, "min": 1, "max": 256}),
                "index_format": (["bai", "csi"], {"default": "bai"}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, output_index="", threads=1, index_format="bai", extra_command=""):
        source = _file(input_bam, "Input BAM")
        executable = _executable()
        output = Path(output_index).expanduser().resolve() if output_index else Path(str(source) + (".csi" if index_format == "csi" else ".bai")).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        argv = [executable, "index", "-@", str(threads), "-c" if index_format == "csi" else "-b", "-o", str(output)]
        if extra_command.strip():
            argv.extend(shlex.split(extra_command))
        argv.append(str(source))
        _run(argv, output.parent, output)
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError(f"samtools did not create a nonempty index: {output}")
        _run([executable, "idxstats", str(source)], output.parent)
        return (str(output),)


class SamtoolsMarkdup:
    OUTPUT_NODE = True
    OUPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("marked_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 1, "min": 1, "max": 256}),
                "remove_duplicates": ("BOOLEAN", {"default": False}),
                "mode": (["template", "sequence"], {"default": "template"}),
                "optical_distance": ("INT", {"default": 100, "min": 0}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, output_bam: str = "", threads=1, remove_duplicates=False, mode="template", optical_distance=100, extra_command=""):
        source = _file(input_bam, "Input BAM")
        executable = _executable()
        output = Path(output_bam).expanduser().resolve() if (output_bam and str(output_bam).strip()) else (_output_dir("SamtoolsMarkdup") / f"{_stem(source)}.markdup.bam")
        output.parent.mkdir(parents=True, exist_ok=True)
        extra = shlex.split(extra_command) if extra_command.strip() else []
        with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
            temporary = Path(temporary)
            namesort = temporary / "namesort.bam"
            fixmate = temporary / "fixmate.bam"
            coordsort = temporary / "coordsort.bam"
            commands = [
                [executable, "collate", "-@", str(threads), "-o", str(namesort), str(source)],
                [executable, "fixmate", "-@", str(threads), "-m", str(namesort), str(fixmate)],
                [executable, "sort", "-@", str(threads), "-O", "BAM", "-o", str(coordsort), str(fixmate)],
                [executable, "markdup", "-@", str(threads), "--mode", {"template": "t", "sequence": "s"}[mode], "-d", str(optical_distance), *(["-r"] if remove_duplicates else []), *extra, str(coordsort), str(output)],
            ]
            for argv in commands:
                _run(argv, output.parent, output if argv is commands[-1] else None)
        _run([executable, "quickcheck", str(output)], output.parent)
        return (str(output),)


class SamtoolsView:
    """Flag/MAPQ filter, e.g. BamTools `-mapQuality 255 -isProperPair true ...` == `-q 255 -f 3 -F 268`."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Alignment"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filtered_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "min_mapq": ("INT", {"default": 0, "min": 0, "max": 255}),
                "require_flags": ("INT", {"default": 0, "min": 0, "max": 4095}),
                "exclude_flags": ("INT", {"default": 0, "min": 0, "max": 4095}),
                "threads": ("INT", {"default": 1, "min": 1, "max": 256}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
            },
        }

    def run(self, input_bam, output_dir="", min_mapq=0, require_flags=0, exclude_flags=0, threads=1, max_parallel=1,
            extra_command=""):
        sources = [_file(str(p), "Input BAM") for p in split_paths(input_bam)]
        if not sources:
            raise FileNotFoundError("Input BAM is empty")
        executable = _executable()
        out = _output_dir("SamtoolsView", output_dir)
        out.mkdir(parents=True, exist_ok=True)
        extra = shlex.split(extra_command) if extra_command.strip() else []
        def one(source):
            output = out / f"{_stem(source)}.filtered.bam"
            argv = [executable, "view", "-@", str(threads), "-b", "-q", str(min_mapq),
                    "-f", str(require_flags), "-F", str(exclude_flags), *extra, "-o", str(output), str(source)]
            _run(argv, out, output)
            _run([executable, "quickcheck", str(output)], out)
            return str(output)
        return (",".join(run_per_sample(one, sources, max_parallel)),)


NODE_CLASS_MAPPINGS = {
    "SamtoolsSort": SamtoolsSort,
    "SamtoolsIndex": SamtoolsIndex,
    "SamtoolsMarkdup": SamtoolsMarkdup,
    "SamtoolsView": SamtoolsView,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "SamtoolsSort": "samtools: Sort Alignment",
    "SamtoolsIndex": "samtools: Index Alignment",
    "SamtoolsMarkdup": "samtools: Mark Duplicates",
    "SamtoolsView": "samtools: Filter Alignments (view)",
}


# Backward compatibility aliases
SamtoolsSortNode = SamtoolsSort
SamtoolsIndexNode = SamtoolsIndex
SamtoolsMarkdupNode = SamtoolsMarkdup

__all__ = [*NODE_CLASS_MAPPINGS, "NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
