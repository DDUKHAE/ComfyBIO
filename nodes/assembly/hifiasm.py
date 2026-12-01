"""Haplotype-resolved PacBio HiFi and ONT assembly with Hifiasm.

Python packages: none
External binary: hifiasm
"""

try:
    from ..common import (
        check_input_format,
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
            require_tool,
            resolve_output_dir,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_READS = (".fastq", ".fq", ".fastq.gz", ".fq.gz", ".fa", ".fasta", ".fa.gz", ".fasta.gz")


class HifiasmAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("primary_contigs_fasta", "primary_gfa")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"reads": ("STRING", {"default": ""})},
            "optional": {
                "ont_mode": ("BOOLEAN", {"default": False}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 128}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, reads, ont_mode=False, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(reads, "reads", _READS)
        samples = resolve_single_inputs(reads, "reads", _READS)
        exe = require_tool("hifiasm", "hifiasm")
        extra = safe_extra_tokens(extra_command, {"-o"})
        out = resolve_output_dir(output_dir, "HifiasmAssemble")

        def one(sample):
            sid, src = sample
            prefix = out / sid
            gfa = out / f"{sid}.bp.p_ctg.gfa"
            fa = out / f"{sid}.p_ctg.fasta"
            argv = [exe, "-o", str(prefix), "-t", str(threads)]
            if ont_mode:
                argv.append("--ont")
            argv += [*extra, str(src)]
            run_checked_command(argv, out, "hifiasm", sid=sid, expected=[gfa])
            seq_lines = []
            for line in gfa.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("S\t"):
                    parts = line.split("\t")
                    if len(parts) >= 3 and parts[2] != "*":
                        seq_lines.append(f">{parts[1]}\n{parts[2]}\n")
            fa.write_text("".join(seq_lines), encoding="utf-8")
            return str(fa), str(gfa)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"HifiasmAssemble": HifiasmAssemble}
NODE_DISPLAY_NAME_MAPPINGS = {"HifiasmAssemble": "Hifiasm: HiFi/ONT Assembly"}
