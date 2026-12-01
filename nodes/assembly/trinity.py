"""De novo transcriptome assembly with Trinity.

Python packages: none
External binary: Trinity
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

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class TrinityAssemble:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Genome Assembly"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("transcripts_fasta", "gene_trans_map")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "max_memory": ("STRING", {"default": "16G"}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", max_memory="16G", threads=4, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        r1s = discover_files(read1, "read1", _FASTQ)
        r2s = discover_files(read2, "read2", _FASTQ) if read2.strip() else []
        exe = require_tool("Trinity", "trinity")
        extra = safe_extra_tokens(extra_command, {"--output", "--left", "--right", "--single"})
        out = resolve_output_dir(output_dir, "TrinityAssemble")
        tdir = out / "trinity_out_dir"
        fa = tdir / "Trinity.fasta"
        gmap = tdir / "Trinity.fasta.gene_trans_map"
        argv = [exe, "--seqType", "fq", "--max_memory", max_memory, "--CPU", str(threads), "--output", str(tdir)]
        if r2s:
            argv += ["--left", ",".join(map(str, r1s)), "--right", ",".join(map(str, r2s))]
        else:
            argv += ["--single", ",".join(map(str, r1s))]
        argv += extra
        run_checked_command(argv, out, "Trinity", expected=[fa])
        return str(fa), (str(gmap) if gmap.exists() else "")


NODE_CLASS_MAPPINGS = {"TrinityAssemble": TrinityAssemble}
NODE_DISPLAY_NAME_MAPPINGS = {"TrinityAssemble": "Trinity: De Novo Transcriptome Assembly"}
