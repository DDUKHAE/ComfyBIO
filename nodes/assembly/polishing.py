"""Assembly polishing and contig ordering with Racon, Medaka, and ABACAS.

Python packages: none
External binary: racon, medaka_consensus, abacas.pl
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

_FASTA = (".fa", ".fasta", ".fna")
_READS = (".fastq", ".fq", ".fastq.gz", ".fq.gz", ".fa", ".fasta")
_ALN = (".paf", ".sam")


class RaconPolish:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("polished_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "reads": ("STRING", {"default": ""}),
                "overlaps_paf_or_sam": ("STRING", {"default": ""}),
                "target_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads, overlaps_paf_or_sam, target_fasta, threads=4, output_dir="", extra_command=""):
        check_input_format(reads, "reads", _READS)
        check_input_format(overlaps_paf_or_sam, "overlaps_paf_or_sam", _ALN)
        check_input_format(target_fasta, "target_fasta", _FASTA)
        r = discover_files(reads, "reads", _READS)[0]
        ovl = discover_files(overlaps_paf_or_sam, "overlaps_paf_or_sam", _ALN)[0]
        tgt = discover_files(target_fasta, "target_fasta", _FASTA)[0]
        exe = require_tool("racon", "racon")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "RaconPolish")
        polished = out / f"{tgt.stem}.racon.fasta"
        argv = [exe, "-t", str(threads), *extra, str(r), str(ovl), str(tgt)]
        run_checked_command(argv, out, "racon", expected=[polished], stdout_path=polished)
        return (str(polished),)


class MedakaConsensus:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("consensus_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "reads": ("STRING", {"default": ""}),
                "draft_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "model": ("STRING", {"default": "r1041_e82_400bps_sup_v4.2.0"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads, draft_fasta, model="r1041_e82_400bps_sup_v4.2.0", threads=4, output_dir="", extra_command=""):
        check_input_format(reads, "reads", _READS)
        check_input_format(draft_fasta, "draft_fasta", _FASTA)
        r = discover_files(reads, "reads", _READS)[0]
        draft = discover_files(draft_fasta, "draft_fasta", _FASTA)[0]
        exe = require_tool("medaka_consensus", "medaka")
        extra = safe_extra_tokens(extra_command, {"-i", "-d", "-o"})
        out = resolve_output_dir(output_dir, "MedakaConsensus")
        mdir = out / "medaka_out"
        cons = mdir / "consensus.fasta"
        argv = [exe, "-i", str(r), "-d", str(draft), "-o", str(mdir), "-t", str(threads)]
        if model.strip():
            argv += ["-m", model.strip()]
        argv += extra
        run_checked_command(argv, out, "medaka_consensus", expected=[cons])
        return (str(cons),)


class AbacasOrder:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("ordered_fasta",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "reference_fasta": ("STRING", {"default": ""}),
                "contigs_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "aligner": (["nucmer", "promer"], {"default": "nucmer"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reference_fasta, contigs_fasta, aligner="nucmer", output_dir="", extra_command=""):
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        check_input_format(contigs_fasta, "contigs_fasta", _FASTA)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        ctg = discover_files(contigs_fasta, "contigs_fasta", _FASTA)[0]
        exe = require_tool("abacas.pl", "abacas")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "AbacasOrder")
        prefix = out / f"{ctg.stem}.abacas"
        ordered = out / f"{ctg.stem}.abacas.fasta"
        argv = [exe, "-r", str(ref), "-q", str(ctg), "-p", aligner, "-o", str(prefix), "-d", "-m", *extra]
        run_checked_command(argv, out, "abacas.pl", expected=[ordered], cwd=out)
        return (str(ordered),)


NODE_CLASS_MAPPINGS = {
    "RaconPolish": RaconPolish,
    "MedakaConsensus": MedakaConsensus,
    "AbacasOrder": AbacasOrder,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "RaconPolish": "Racon: Polish Long-Read Assembly",
    "MedakaConsensus": "Medaka: ONT Consensus Polishing",
    "AbacasOrder": "ABACAS: Order Contigs Against Reference",
}
