"""Trim adapters and collapse overlapping paired reads (ancient DNA / short inserts) with AdapterRemoval.

Python packages: none
External binary: AdapterRemoval
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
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
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")


class AdapterRemoval:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "collapsed_reads", "settings_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "collapse": ("BOOLEAN", {"default": True}),
                "trimns": ("BOOLEAN", {"default": True}),
                "trimqualities": ("BOOLEAN", {"default": True}),
                "minlength": ("INT", {"default": 30, "min": 1, "max": 1000}),
                "minquality": ("INT", {"default": 20, "min": 0, "max": 45}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        read1,
        read2="",
        collapse=True,
        trimns=True,
        trimqualities=True,
        minlength=30,
        minquality=20,
        threads=4,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        try:
            from ..common import find_tool
        except (ImportError, ValueError):
            from nodes.common import find_tool
        import subprocess

        exe = find_tool("AdapterRemoval") or find_tool("adapterremoval") or require_tool("AdapterRemoval", "adapterremoval")
        extra = safe_extra_tokens(
            extra_command,
            {"--file1", "--file2", "--basename", "--in-file1", "--in-file2", "--out-prefix", "--out-file1", "--out-file2"},
        )
        out = resolve_output_dir(output_dir, "AdapterRemoval")

        is_v3 = False
        if Path(exe).is_file():
            try:
                ver = subprocess.run([exe, "--version"], capture_output=True, text=True)
                ver_text = f"{ver.stdout or ''}\n{ver.stderr or ''}".lower()
                is_v3 = "adapterremoval3" in ver_text
            except OSError:
                is_v3 = False

        def one(sample):
            sid, fwd, rev = sample
            prefix = out / sid
            if is_v3:
                r1_out = out / (f"{sid}.pair1.truncated.fastq.gz" if rev else f"{sid}.truncated.fastq.gz")
                r2_out = (out / f"{sid}.pair2.truncated.fastq.gz") if rev else None
                coll = (out / f"{sid}.collapsed.fastq.gz") if (rev and collapse) else None
                settings = out / f"{sid}.settings.json"
                argv = [
                    exe, "--in-file1", str(fwd),
                    "--out-prefix", str(prefix),
                    "--out-file1", str(r1_out),
                    "--out-json", str(settings),
                    "--min-length", str(minlength),
                    "--threads", str(threads),
                ]
                if rev:
                    argv += ["--in-file2", str(rev), "--out-file2", str(r2_out)]
                    if collapse:
                        argv += ["--merge", "--out-merged", str(coll)]
                if trimqualities:
                    argv += ["--quality-trimming", "window", "--trim-min-quality", str(minquality)]
                else:
                    argv += ["--quality-trimming", "none"]
                argv += extra
            else:
                argv = [exe, "--file1", str(fwd), "--basename", str(prefix), "--gzip",
                        "--minlength", str(minlength), "--minquality", str(minquality), "--threads", str(threads)]
                if rev:
                    argv += ["--file2", str(rev)]
                    if collapse:
                        argv.append("--collapse")
                if trimns:
                    argv.append("--trimns")
                if trimqualities:
                    argv.append("--trimqualities")
                argv += extra
                r1_out = out / (f"{sid}.pair1.truncated.gz" if rev else f"{sid}.truncated.gz")
                r2_out = (out / f"{sid}.pair2.truncated.gz") if rev else None
                coll = (out / f"{sid}.collapsed.gz") if (rev and collapse) else None
                settings = out / f"{sid}.settings"
            run_checked_command(argv, out, "AdapterRemoval", sid=sid, expected=[r1_out, r2_out, settings])
            return str(r1_out), (str(r2_out) if r2_out else ""), (str(coll) if coll and coll.exists() else ""), str(settings)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(4))


NODE_CLASS_MAPPINGS = {"AdapterRemoval": AdapterRemoval}
NODE_DISPLAY_NAME_MAPPINGS = {"AdapterRemoval": "AdapterRemoval: Trim & Collapse Reads"}
