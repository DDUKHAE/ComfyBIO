"""Long-read de novo genome assembly with Flye.

Python packages: none
External binary: flye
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


class FlyeAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("assembly_fasta", "assembly_gfa")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"long_reads": ("STRING", {"default": ""})},
            "optional": {
                "read_type": (["nano-hq", "nano-raw", "pacbio-hifi", "pacbio-raw", "pacbio-corr"], {"default": "nano-hq"}),
                "meta": ("BOOLEAN", {"default": False}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 128}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, long_reads, read_type="nano-hq", meta=False, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(long_reads, "long_reads", _READS)
        samples = resolve_single_inputs(long_reads, "long_reads", _READS)
        exe = require_tool("flye", "flye")
        extra = safe_extra_tokens(extra_command, {"--out-dir", "-o"})
        out = resolve_output_dir(output_dir, "FlyeAssemble")

        def one(sample):
            sid, reads = sample
            sdir = out / sid
            fa = sdir / "assembly.fasta"
            gfa = sdir / "assembly_graph.gfa"
            argv = [exe, f"--{read_type}", str(reads), "--out-dir", str(sdir), "--threads", str(threads)]
            if meta:
                argv.append("--meta")
            argv += extra
            run_checked_command(argv, out, "flye", sid=sid, expected=[fa])
            return str(fa), (str(gfa) if gfa.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"FlyeAssemble": FlyeAssemble}
NODE_DISPLAY_NAME_MAPPINGS = {"FlyeAssemble": "Flye: Long-Read Genome Assembly"}
