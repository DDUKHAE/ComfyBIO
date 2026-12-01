"""Bacterial/hybrid genome assembly with Unicycler.

Python packages: none
External binary: unicycler
"""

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

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class UnicyclerAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("assembly_fasta", "assembly_gfa")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "long_reads": ("STRING", {"default": ""}),
                "mode": (["normal", "conservative", "bold"], {"default": "normal"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", long_reads="", mode="normal", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        check_input_format(long_reads, "long_reads", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        longs = discover_files(long_reads, "long_reads", _FASTQ) if long_reads.strip() else []
        exe = require_tool("unicycler", "unicycler")
        extra = safe_extra_tokens(extra_command, {"-1", "-2", "-s", "-l", "-o"})
        out = resolve_output_dir(output_dir, "UnicyclerAssemble")

        def one(item):
            i, (sid, fwd, rev) = item
            sdir = out / sid
            fasta = sdir / "assembly.fasta"
            gfa = sdir / "assembly.gfa"
            argv = [exe, "-t", str(threads), "--mode", mode, "-o", str(sdir)]
            argv += ["-1", str(fwd), "-2", str(rev)] if rev else ["-s", str(fwd)]
            if longs:
                argv += ["-l", str(longs[i] if i < len(longs) else longs[0])]
            argv += extra
            run_checked_command(argv, out, "unicycler", sid=sid, expected=[fasta])
            return str(fasta), (str(gfa) if gfa.exists() else "")

        rows = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"UnicyclerAssemble": UnicyclerAssemble}
NODE_DISPLAY_NAME_MAPPINGS = {"UnicyclerAssemble": "Unicycler: Hybrid Bacterial Assembly"}
