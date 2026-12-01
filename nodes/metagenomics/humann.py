"""Functional profiling of metagenomic/metatranscriptomic reads with HUMAnN3.

Python packages: none
External binary: humann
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

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class HumannPathway:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Metagenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("genefamilies_tsv", "pathabundance_tsv", "pathcoverage_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reads": ("STRING", {"default": ""})},
            "optional": {
                "nucleotide_db": ("STRING", {"default": ""}),
                "protein_db": ("STRING", {"default": ""}),
                "taxonomic_profile": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads, nucleotide_db="", protein_db="", taxonomic_profile="", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(reads, "reads", _FASTQ)
        samples = resolve_single_inputs(reads, "reads", _FASTQ)
        exe = require_tool("humann", "humann")
        extra = safe_extra_tokens(extra_command, {"-i", "--input", "-o", "--output"})
        out = resolve_output_dir(output_dir, "HumannPathway")
        prof_path = ""
        if taxonomic_profile.strip():
            prof_candidate = Path(taxonomic_profile.strip()).expanduser().resolve()
            if prof_candidate.is_dir():
                prof_hits = discover_files(str(prof_candidate), "taxonomic_profile", (".tsv", ".txt"))
                prof_path = str(prof_hits[0])
            else:
                prof_path = str(prof_candidate)

        def one(sample):
            sid, src = sample
            sdir = out / sid
            sdir.mkdir(exist_ok=True)
            argv = [exe, "--input", str(src), "--output", str(sdir), "--output-basename", sid, "--threads", str(threads)]
            if nucleotide_db.strip():
                argv += ["--nucleotide-database", str(Path(nucleotide_db.strip()).expanduser().resolve())]
            if protein_db.strip():
                argv += ["--protein-database", str(Path(protein_db.strip()).expanduser().resolve())]
            if prof_path and Path(prof_path).is_file() and "--taxonomic-profile" not in extra:
                argv += ["--taxonomic-profile", prof_path]
            argv += extra
            gf = sdir / f"{sid}_genefamilies.tsv"
            pa = sdir / f"{sid}_pathabundance.tsv"
            pc = sdir / f"{sid}_pathcoverage.tsv"
            try:
                run_checked_command(argv, out, "humann", sid=sid, expected=[gf, pa, pc])
            except RuntimeError as exc:
                msg = str(exc)
                if "--bypass-prescreen" not in argv and (
                    "--taxonomic-profile" in argv or any(tok in msg for tok in ("MetaPhlAn", "database", "mpa_"))
                ):
                    retry_argv = []
                    skip_next = False
                    for tok in argv:
                        if skip_next:
                            skip_next = False
                            continue
                        if tok == "--taxonomic-profile":
                            skip_next = True
                            continue
                        retry_argv.append(tok)
                    retry_argv.append("--bypass-prescreen")
                    run_checked_command(retry_argv, out, "humann", sid=sid, expected=[gf, pa, pc])
                else:
                    raise
            return str(gf), str(pa), str(pc)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


NODE_CLASS_MAPPINGS = {"HumannPathway": HumannPathway}
NODE_DISPLAY_NAME_MAPPINGS = {"HumannPathway": "HUMAnN: Functional Pathway Profiling"}
