"""3D chromatin conformation (Hi-C / HiCAR) analysis with pairtools, cooler, cooltools, and chromosight.

Python packages: none
External binary: pairtools, cooler, cooltools, chromosight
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

_SAM = (".sam", ".bam")
_PAIRS = (".pairs", ".pairs.gz")
_SIZES = (".sizes", ".chrom.sizes", ".txt")
_COOL = (".cool", ".mcool")


class PairtoolsParseSort:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("pairs_gz",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "chrom_sizes": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, chrom_sizes, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _SAM)
        check_input_format(chrom_sizes, "chrom_sizes", _SIZES)
        samples = resolve_single_inputs(input_bam, "input_bam", _SAM)
        sizes = discover_files(chrom_sizes, "chrom_sizes", _SIZES)[0]
        exe = require_tool("pairtools", "pairtools")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "PairtoolsParseSort")

        def one(sample):
            sid, aln = sample
            parsed = out / f"{sid}.parsed.pairs"
            sorted_p = out / f"{sid}.sorted.pairs.gz"
            run_checked_command([exe, "parse", "-c", str(sizes), "-o", str(parsed), *extra, str(aln)], out, "pairtools parse", sid=sid, expected=[parsed])
            run_checked_command([exe, "sort", "--nproc", str(threads), "-o", str(sorted_p), str(parsed)], out, "pairtools sort", sid=sid, expected=[sorted_p])
            return str(sorted_p)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class CoolerCload:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("cool_file",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "pairs_file": ("STRING", {"default": ""}),
                "chrom_sizes": ("STRING", {"default": ""}),
            },
            "optional": {
                "bin_size": ("INT", {"default": 10000, "min": 500, "max": 10000000}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, pairs_file, chrom_sizes, bin_size=10000, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(pairs_file, "pairs_file", _PAIRS)
        check_input_format(chrom_sizes, "chrom_sizes", _SIZES)
        samples = resolve_single_inputs(pairs_file, "pairs_file", _PAIRS)
        sizes = discover_files(chrom_sizes, "chrom_sizes", _SIZES)[0]
        exe = require_tool("cooler", "cooler")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "CoolerCload")

        def one(sample):
            sid, pf = sample
            cool = out / f"{sid}.{bin_size}.cool"
            argv = [exe, "cload", "pairs", "-c1", "2", "-p1", "3", "-c2", "4", "-p2", "5",
                    f"{sizes}:{bin_size}", str(pf), str(cool), *extra]
            run_checked_command(argv, out, "cooler cload", sid=sid, expected=[cool])
            return str(cool)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class CoolerBalance:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("balanced_cool",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"cool_file": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, cool_file, threads=4, output_dir="", extra_command=""):
        check_input_format(cool_file, "cool_file", _COOL)
        cools = discover_files(cool_file, "cool_file", _COOL)
        exe = require_tool("cooler", "cooler")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "CoolerBalance")
        for c in cools:
            run_checked_command([exe, "balance", "-p", str(threads), "--force", *extra, str(c)], out, "cooler balance", sid=c.stem)
            if not any(tok == "--ignore-diags" or tok.startswith("--ignore-diags=") for tok in extra):
                import subprocess

                hdr = subprocess.run([exe, "dump", "-t", "bins", "--header", str(c)], capture_output=True, text=True)
                cols = hdr.stdout.splitlines()[0].split("\t") if hdr.stdout else []
                if "weight" not in cols:
                    run_checked_command(
                        [exe, "balance", "-p", str(threads), "--force", "--ignore-diags", "0", *extra, str(c)],
                        out, "cooler balance", sid=c.stem,
                    )
        return (",".join(str(c) for c in cools),)


class CooltoolsInsulation:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("insulation_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"cool_file": ("STRING", {"default": ""})},
            "optional": {
                "window_size": ("INT", {"default": 100000, "min": 1000, "max": 10000000}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, cool_file, window_size=100000, output_dir="", extra_command=""):
        check_input_format(cool_file, "cool_file", _COOL)
        cools = discover_files(cool_file, "cool_file", _COOL)
        exe = require_tool("cooltools", "cooltools")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "CooltoolsInsulation")
        outs = []
        for c in cools:
            tsv = out / f"{c.stem}.insulation.tsv"
            argv = [exe, "insulation", "-o", str(tsv), *extra, str(c), str(window_size)]
            try:
                run_checked_command(argv, out, "cooltools insulation", sid=c.stem, expected=[tsv])
            except RuntimeError as exc:
                if "ignore_diags not provided" in str(exc) and not any(
                    tok == "--ignore-diags" or tok.startswith("--ignore-diags=") for tok in extra
                ):
                    retry_argv = [exe, "insulation", "-o", str(tsv), "--ignore-diags", "0", *extra, str(c), str(window_size)]
                    run_checked_command(retry_argv, out, "cooltools insulation", sid=c.stem, expected=[tsv])
                else:
                    raise
            outs.append(str(tsv))
        return (",".join(outs),)


class ChromosightDetect:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("loops_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"cool_file": ("STRING", {"default": ""})},
            "optional": {
                "pattern": (["loops", "borders", "hairpins"], {"default": "loops"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, cool_file, pattern="loops", threads=4, output_dir="", extra_command=""):
        check_input_format(cool_file, "cool_file", _COOL)
        cools = discover_files(cool_file, "cool_file", _COOL)
        exe = require_tool("chromosight", "chromosight")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "ChromosightDetect")
        outs = []
        for c in cools:
            prefix = out / f"{c.stem}.{pattern}"
            tsv = out / f"{c.stem}.{pattern}.tsv"
            run_checked_command([exe, "detect", "--pattern", pattern, "--threads", str(threads), *extra, str(c), str(prefix)], out, "chromosight detect", sid=c.stem, expected=[tsv])
            outs.append(str(tsv))
        return (",".join(outs),)


NODE_CLASS_MAPPINGS = {
    "PairtoolsParseSort": PairtoolsParseSort,
    "CoolerCload": CoolerCload,
    "CoolerBalance": CoolerBalance,
    "CooltoolsInsulation": CooltoolsInsulation,
    "ChromosightDetect": ChromosightDetect,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "PairtoolsParseSort": "pairtools: Parse & Sort Hi-C Pairs",
    "CoolerCload": "cooler: Build Contact Matrix",
    "CoolerBalance": "cooler: ICE Matrix Balancing",
    "CooltoolsInsulation": "cooltools: TAD Insulation Scores",
    "ChromosightDetect": "Chromosight: Detect Chromatin Loops",
}
