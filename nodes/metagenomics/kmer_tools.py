"""K-mer sketching and MinHash distance comparison with sourmash and Mash.

Python packages: none
External binary: sourmash, mash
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

_SEQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz", ".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz")
_SIG = (".sig", ".zip")


class SourmashSketch:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("signature_sig",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequences": ("STRING", {"default": ""})},
            "optional": {
                "param_string": ("STRING", {"default": "k=31,scaled=1000,abund"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequences, param_string="k=31,scaled=1000,abund", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(sequences, "sequences", _SEQ)
        samples = resolve_single_inputs(sequences, "sequences", _SEQ)
        exe = require_tool("sourmash", "sourmash")
        extra = safe_extra_tokens(extra_command, {"-o", "--output"})
        out = resolve_output_dir(output_dir, "SourmashSketch")

        def one(sample):
            sid, src = sample
            sig = out / f"{sid}.sig"
            argv = [exe, "sketch", "dna", "-p", param_string, "-o", str(sig), *extra, str(src)]
            run_checked_command(argv, out, "sourmash sketch", sid=sid, expected=[sig])
            return str(sig)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class SourmashCompare:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("similarity_csv", "matrix_npy")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"signatures": ("STRING", {"default": ""})},
            "optional": {
                "ksize": ("INT", {"default": 31, "min": 7, "max": 127}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, signatures, ksize=31, threads=4, output_dir="", extra_command=""):
        check_input_format(signatures, "signatures", _SIG)
        sigs = discover_files(signatures, "signatures", _SIG)
        exe = require_tool("sourmash", "sourmash")
        extra = safe_extra_tokens(extra_command, {"-o", "--csv"})
        out = resolve_output_dir(output_dir, "SourmashCompare")
        csv = out / "sourmash_compare.csv"
        npy = out / "sourmash_compare.npy"
        argv = [exe, "compare", "-k", str(ksize), "-p", str(threads), "--csv", str(csv), "-o", str(npy), *extra, *[str(s) for s in sigs]]
        run_checked_command(argv, out, "sourmash compare", expected=[csv])
        return str(csv), (str(npy) if npy.exists() else "")


class MashDist:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("distances_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequences": ("STRING", {"default": ""})},
            "optional": {
                "sketch_size": ("INT", {"default": 1000, "min": 100, "max": 100000}),
                "kmer_size": ("INT", {"default": 21, "min": 7, "max": 32}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequences, sketch_size=1000, kmer_size=21, threads=4, output_dir="", extra_command=""):
        check_input_format(sequences, "sequences", _SEQ)
        files = discover_files(sequences, "sequences", _SEQ)
        exe = require_tool("mash", "mash")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "MashDist")
        msh = out / "all.msh"
        tsv = out / "mash_dist.tsv"
        run_checked_command([exe, "sketch", "-s", str(sketch_size), "-k", str(kmer_size), "-p", str(threads), "-o", str(out / "all"), *[str(f) for f in files]], out, "mash sketch", expected=[msh])
        run_checked_command([exe, "dist", "-p", str(threads), *extra, str(msh), str(msh)], out, "mash dist", expected=[tsv], stdout_path=tsv)
        return (str(tsv),)


NODE_CLASS_MAPPINGS = {
    "SourmashSketch": SourmashSketch,
    "SourmashCompare": SourmashCompare,
    "MashDist": MashDist,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "SourmashSketch": "sourmash: Sketch K-mer Signatures",
    "SourmashCompare": "sourmash: Compare Signatures",
    "MashDist": "Mash: Pairwise MinHash Distance",
}
