"""Single-cell RNA-seq indexing and alevin-fry quantification with simpleaf.

Python packages: none
External binary: simpleaf
"""

from pathlib import Path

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

_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz")
_GTF = (".gtf", ".gtf.gz")
_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class SimpleafIndex:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("simpleaf_index_dir",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "genome_fasta": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "rlen": ("INT", {"default": 91, "min": 25, "max": 300}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, genome_fasta, gtf_file, rlen=91, threads=4, output_dir="", extra_command=""):
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        check_input_format(gtf_file, "gtf_file", _GTF)
        fa = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0]
        import os

        exe = require_tool("simpleaf", "simpleaf")
        extra = safe_extra_tokens(extra_command, {"-o", "--output"})
        out = resolve_output_dir(output_dir, "SimpleafIndex")
        af_home = Path(os.environ.get("ALEVIN_FRY_HOME") or (out / "alevin_fry_home"))
        af_home.mkdir(parents=True, exist_ok=True)
        os.environ["ALEVIN_FRY_HOME"] = str(af_home)
        if Path(exe).is_file() and not (af_home / "simpleaf_info.json").exists():
            run_checked_command([exe, "set-paths"], out, "simpleaf set-paths")
        idx_dir = out / "simpleaf_index"
        argv = [exe, "index", "-f", str(fa), "-g", str(gtf), "-r", str(rlen), "-t", str(threads), "-o", str(idx_dir), *extra]
        try:
            run_checked_command(argv, out, "simpleaf index", expected=[idx_dir / "index"])
        except RuntimeError as exc:
            if any(tok in str(exc) for tok in ("ALEVIN_FRY_HOME", "set-paths", "simpleaf_info.json")):
                run_checked_command([exe, "set-paths"], out, "simpleaf set-paths")
                run_checked_command(argv, out, "simpleaf index", expected=[idx_dir / "index"])
            else:
                raise
        return (str(idx_dir),)


class SimpleafQuant:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Single-Cell"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("af_quant_dir", "h5ad_or_mtx_dir")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "simpleaf_index_dir": ("STRING", {"default": ""}),
                "reads1": ("STRING", {"default": ""}),
            },
            "optional": {
                "reads2": ("STRING", {"default": ""}),
                "chemistry": (["10xv3", "10xv2", "10xv4-3p"], {"default": "10xv3"}),
                "resolution": (["cr-like", "cr-like-em", "parsimony", "parsimony-em"], {"default": "cr-like"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        simpleaf_index_dir,
        reads1,
        reads2="",
        chemistry="10xv3",
        resolution="cr-like",
        threads=4,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(reads1, "reads1", _FASTQ)
        check_input_format(reads2, "reads2", _FASTQ)
        samples = resolve_paired_inputs(reads1, reads2, "reads1", "reads2", _FASTQ)
        idx = Path(simpleaf_index_dir.strip()).expanduser().resolve()
        if (idx / "index").is_dir():
            idx = idx / "index"
        t2g = idx.parent / "ref" / "t2g_3col.tsv"
        exe = require_tool("simpleaf", "simpleaf")
        extra = safe_extra_tokens(extra_command, {"-o", "--output"})
        out = resolve_output_dir(output_dir, "SimpleafQuant")

        def one(sample):
            sid, r1, r2 = sample
            if r2 is None:
                raise ValueError(f"reads2: SimpleafQuant requires paired barcode+cDNA FASTQs for {sid}")
            sdir = out / sid
            import os

            af_home = Path(os.environ.get("ALEVIN_FRY_HOME") or (out / "alevin_fry_home"))
            af_home.mkdir(parents=True, exist_ok=True)
            os.environ["ALEVIN_FRY_HOME"] = str(af_home)
            if Path(exe).is_file() and not (af_home / "simpleaf_info.json").exists():
                run_checked_command([exe, "set-paths"], out, "simpleaf set-paths")
            argv = [
                exe, "quant", "-c", chemistry, "-t", str(threads), "-i", str(idx),
                "-1", str(r1), "-2", str(r2), "-r", resolution, "-u", "-o", str(sdir),
            ]
            if t2g.is_file():
                argv += ["-m", str(t2g)]
            argv += extra
            run_checked_command(argv, out, "simpleaf quant", sid=sid, expected=[sdir / "af_quant"])
            return str(sdir / "af_quant"), str(sdir / "af_quant" / "alevin")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"SimpleafIndex": SimpleafIndex, "SimpleafQuant": SimpleafQuant}
NODE_DISPLAY_NAME_MAPPINGS = {
    "SimpleafIndex": "simpleaf: Build scRNA-seq Reference Index",
    "SimpleafQuant": "simpleaf: Quantify Single-Cell RNA-seq",
}
