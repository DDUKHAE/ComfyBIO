"""Call germline and somatic small variants with Strelka2.

Python packages: none
External binary: configureStrelkaGermlineWorkflow.py, configureStrelkaSomaticWorkflow.py (strelka)
"""

import os
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        ensure_bam_index,
        ensure_fasta_index,
        require_tool,
        resolve_output_dir,
        resolve_pair_map,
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
            ensure_bam_index,
            ensure_fasta_index,
            require_tool,
            resolve_output_dir,
            resolve_pair_map,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            ensure_bam_index,
            ensure_fasta_index,
            require_tool,
            resolve_output_dir,
            resolve_pair_map,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_BAM = (".bam", ".cram")
_FASTA = (".fa", ".fasta", ".fna")


def _strelka_env_and_runner(cfg_exe: str, workflow_script: Path, threads: int) -> tuple[list[str], dict[str, str]]:
    strelka_bin = Path(cfg_exe).resolve().parent
    env = dict(os.environ)
    env["PATH"] = str(strelka_bin) + os.pathsep + env.get("PATH", "")
    py2 = strelka_bin / "python"
    if py2.is_file():
        argv = [str(py2), str(workflow_script), "-m", "local", "-j", str(threads)]
    else:
        argv = [str(workflow_script), "-m", "local", "-j", str(threads)]
    return argv, env


class StrelkaGermline:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("variants_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "exome": ("BOOLEAN", {"default": False}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, exome=False, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        cfg = require_tool("configureStrelkaGermlineWorkflow.py", "strelka")
        extra = safe_extra_tokens(extra_command, {"--bam", "--referenceFasta", "--runDir"})
        out = resolve_output_dir(output_dir, "StrelkaGermline")
        ensure_fasta_index(ref)

        def one(sample):
            sid, bam = sample
            ensure_bam_index(bam)
            rdir = out / sid
            argv = [cfg, "--bam", str(bam), "--referenceFasta", str(ref), "--runDir", str(rdir)]
            if exome:
                argv.append("--exome")
            argv += extra
            run_checked_command(argv, out, "configureStrelkaGermlineWorkflow.py", sid=sid)
            vcf = rdir / "results" / "variants" / "variants.vcf.gz"
            run_argv, run_env = _strelka_env_and_runner(cfg, rdir / "runWorkflow.py", threads)
            run_checked_command(run_argv, out, "strelka runWorkflow.py", sid=sid, expected=[vcf], env=run_env)
            return str(vcf)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class StrelkaSomatic:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("snvs_vcf", "indels_vcf")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "tumor_bam": ("STRING", {"default": ""}),
                "normal_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "exome": ("BOOLEAN", {"default": False}),
                "pair_map_json": ("STRING", {"default": ""}),
                "allow_shared_normal": ("BOOLEAN", {"default": False}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, tumor_bam, normal_bam, reference_fasta, exome=False, pair_map_json="", allow_shared_normal=False,
            threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(tumor_bam, "tumor_bam", _BAM)
        check_input_format(normal_bam, "normal_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        tumors = resolve_single_inputs(tumor_bam, "tumor_bam", _BAM)
        normals = resolve_single_inputs(normal_bam, "normal_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        pair_map = resolve_pair_map(pair_map_json) if str(pair_map_json).strip() else {}
        normal_by_id = {nsid: np for nsid, np in normals}
        if not pair_map:
            if len(normals) > 1 and len(normals) != len(tumors):
                raise ValueError(f"normal_bam: {len(tumors)} tumor BAMs do not match {len(normals)} normal BAMs; supply pair_map_json")
            if len(normals) == 1 and len(tumors) > 1 and not allow_shared_normal:
                raise ValueError("normal_bam: multiple tumor BAMs with 1 normal BAM; enable allow_shared_normal or supply pair_map_json")

        cfg = require_tool("configureStrelkaSomaticWorkflow.py", "strelka")
        extra = safe_extra_tokens(extra_command, {"--tumorBam", "--normalBam", "--referenceFasta", "--runDir"})
        out = resolve_output_dir(output_dir, "StrelkaSomatic")
        ensure_fasta_index(ref)

        def one(item):
            i, (sid, tbam) = item
            if pair_map:
                nsid = pair_map.get(sid)
                if not nsid or nsid not in normal_by_id:
                    raise ValueError(f"StrelkaSomatic: missing mapped normal for {sid!r} in pair_map_json")
                nbam = normal_by_id[nsid]
            elif len(normals) == 1:
                nbam = normals[0][1]
            else:
                nbam = normals[i][1]
            ensure_bam_index(tbam)
            ensure_bam_index(nbam)
            rdir = out / sid
            argv = [cfg, "--tumorBam", str(tbam), "--normalBam", str(nbam), "--referenceFasta", str(ref), "--runDir", str(rdir)]
            if exome:
                argv.append("--exome")
            argv += extra
            run_checked_command(argv, out, "configureStrelkaSomaticWorkflow.py", sid=sid)
            snvs = rdir / "results" / "variants" / "somatic.snvs.vcf.gz"
            indels = rdir / "results" / "variants" / "somatic.indels.vcf.gz"
            run_argv, run_env = _strelka_env_and_runner(cfg, rdir / "runWorkflow.py", threads)
            run_checked_command(run_argv, out, "strelka somatic", sid=sid, expected=[snvs, indels], env=run_env)
            return str(snvs), str(indels)

        rows = run_per_sample(one, enumerate(tumors), max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"StrelkaGermline": StrelkaGermline, "StrelkaSomatic": StrelkaSomatic}
NODE_DISPLAY_NAME_MAPPINGS = {
    "StrelkaGermline": "Strelka2: Germline Variant Calling",
    "StrelkaSomatic": "Strelka2: Somatic Variant Calling",
}
