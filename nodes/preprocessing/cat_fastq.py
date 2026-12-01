"""Concatenate multiple lane/replicate FASTQ files per sample.

Python packages: none
External binary: cat
"""

import shutil
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        record_command,
        resolve_output_dir,
        run_per_sample,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            record_command,
            resolve_output_dir,
            run_per_sample,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            record_command,
            resolve_output_dir,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class CatFastq:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("read1", "read2")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1_files": ("STRING", {"default": ""})},
            "optional": {
                "read2_files": ("STRING", {"default": ""}),
                "sample_id": ("STRING", {"default": "merged"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1_files, read2_files="", sample_id="merged", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1_files, "read1_files", _FASTQ)
        check_input_format(read2_files, "read2_files", _FASTQ)
        safe_extra_tokens(extra_command)
        r1_list = discover_files(read1_files, "read1_files", _FASTQ)
        r2_list = discover_files(read2_files, "read2_files", _FASTQ) if read2_files.strip() else []
        out = resolve_output_dir(output_dir, "CatFastq")
        ext = ".fastq.gz" if r1_list[0].name.endswith(".gz") else ".fastq"

        tasks = [(f"{sample_id}.merged.R1{ext}", r1_list)]
        if r2_list:
            tasks.append((f"{sample_id}.merged.R2{ext}", r2_list))

        def concat_one(item):
            out_name, srcs = item
            dest = out / out_name
            record_command(out, ["cat", *[str(s) for s in srcs]])
            with open(dest, "wb") as wfh:
                for src in srcs:
                    with open(src, "rb") as rfh:
                        shutil.copyfileobj(rfh, wfh, 1 << 20)
            return str(dest)

        res = run_per_sample(concat_one, tasks, max_parallel)
        return (res[0], res[1] if len(res) > 1 else "")


NODE_CLASS_MAPPINGS = {"CatFastq": CatFastq}
NODE_DISPLAY_NAME_MAPPINGS = {"CatFastq": "CatFastq: Concatenate Lane FASTQs"}
