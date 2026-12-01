"""Pangenome graph construction and inspection with wfmash, seqwish, smoothxg, and odgi.

Python packages: none
External binary: wfmash, seqwish, smoothxg, odgi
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

_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz")
_PAF = (".paf",)
_GFA = (".gfa",)


class WfmashAlign:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("alignments_paf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"sequences_fasta": ("STRING", {"default": ""})},
            "optional": {
                "segment_length": ("INT", {"default": 1000, "min": 100, "max": 100000}),
                "pct_identity": ("FLOAT", {"default": 90.0, "min": 50.0, "max": 100.0}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequences_fasta, segment_length=1000, pct_identity=90.0, threads=4, output_dir="", extra_command=""):
        try:
            from ..common import ensure_fasta_index
        except (ImportError, ValueError):
            from nodes.common import ensure_fasta_index

        check_input_format(sequences_fasta, "sequences_fasta", _FASTA)
        fa = discover_files(sequences_fasta, "sequences_fasta", _FASTA)[0]
        ensure_fasta_index(fa)
        exe = require_tool("wfmash", "wfmash")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "WfmashAlign")
        paf = out / f"{fa.stem}.wfmash.paf"
        argv = [exe, "-s", str(segment_length), "-p", str(pct_identity), "-t", str(threads), *extra, str(fa)]
        run_checked_command(argv, out, "wfmash", expected=[paf], stdout_path=paf)
        return (str(paf),)


class SeqwishInduce:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("graph_gfa",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "sequences_fasta": ("STRING", {"default": ""}),
                "alignments_paf": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, sequences_fasta, alignments_paf, threads=4, output_dir="", extra_command=""):
        check_input_format(sequences_fasta, "sequences_fasta", _FASTA)
        check_input_format(alignments_paf, "alignments_paf", _PAF)
        try:
            from ..common import ensure_fasta_index
        except (ImportError, ValueError):
            from nodes.common import ensure_fasta_index

        fa = discover_files(sequences_fasta, "sequences_fasta", _FASTA)[0]
        ensure_fasta_index(fa)
        paf = discover_files(alignments_paf, "alignments_paf", _PAF)[0]
        exe = require_tool("seqwish", "seqwish")
        extra = safe_extra_tokens(extra_command, {"-s", "-p", "-g"})
        out = resolve_output_dir(output_dir, "SeqwishInduce")
        gfa = out / f"{fa.stem}.seqwish.gfa"
        argv = [exe, "-s", str(fa), "-p", str(paf), "-g", str(gfa), "-t", str(threads), *extra]
        run_checked_command(argv, out, "seqwish", expected=[gfa])
        return (str(gfa),)


class SmoothxgPolish:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("smoothed_gfa",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"graph_gfa": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, graph_gfa, threads=4, output_dir="", extra_command=""):
        check_input_format(graph_gfa, "graph_gfa", _GFA)
        gfa = discover_files(graph_gfa, "graph_gfa", _GFA)[0]
        exe = require_tool("smoothxg", "smoothxg")
        extra = safe_extra_tokens(extra_command, {"-g", "-o"})
        out = resolve_output_dir(output_dir, "SmoothxgPolish")
        sgfa = out / f"{gfa.stem}.smoothed.gfa"
        argv = [exe, "-g", str(gfa), "-o", str(sgfa), "-t", str(threads)]
        if not any(tok in ("-r", "--n-haps", "-w", "--block-weight-max") or tok.startswith(("-r=", "--n-haps=", "-w=")) for tok in extra):
            with gfa.open("r", encoding="utf-8", errors="replace") as fh:
                n_haps = sum(1 for line in fh if line.startswith(("P\t", "W\t")))
            argv += ["-r", str(max(1, n_haps))]
        argv += extra
        run_checked_command(argv, out, "smoothxg", expected=[sgfa])
        return (str(sgfa),)


class OdgiStats:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("stats_tsv", "graph_og")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"graph_gfa": ("STRING", {"default": ""})},
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, graph_gfa, threads=4, output_dir="", extra_command=""):
        check_input_format(graph_gfa, "graph_gfa", _GFA)
        gfa = discover_files(graph_gfa, "graph_gfa", _GFA)[0]
        exe = require_tool("odgi", "odgi")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "OdgiStats")
        og = out / f"{gfa.stem}.og"
        tsv = out / f"{gfa.stem}.odgi_stats.tsv"
        run_checked_command([exe, "build", "-g", str(gfa), "-o", str(og), "-t", str(threads)], out, "odgi build", expected=[og])
        run_checked_command([exe, "stats", "-i", str(og), "-S", *extra], out, "odgi stats", expected=[tsv], stdout_path=tsv)
        return str(tsv), str(og)


NODE_CLASS_MAPPINGS = {
    "WfmashAlign": WfmashAlign,
    "SeqwishInduce": SeqwishInduce,
    "SmoothxgPolish": SmoothxgPolish,
    "OdgiStats": OdgiStats,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "WfmashAlign": "wfmash: All-to-All Pangenome Alignment",
    "SeqwishInduce": "seqwish: Induce Pangenome Graph",
    "SmoothxgPolish": "smoothxg: Polish Pangenome Graph",
    "OdgiStats": "odgi: Pangenome Graph Statistics",
}
