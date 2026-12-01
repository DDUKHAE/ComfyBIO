"""Call germline and somatic small variants with Strelka2.

Python packages: none
External binary: configureStrelkaGermlineWorkflow.py, configureStrelkaSomaticWorkflow.py (strelka)
"""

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

_BAM = (".bam", ".cram")
_FASTA = (".fa", ".fasta", ".fna")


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

        def one(sample):
            sid, bam = sample
            rdir = out / sid
            argv = [cfg, "--bam", str(bam), "--referenceFasta", str(ref), "--runDir", str(rdir)]
            if exome:
                argv.append("--exome")
            argv += extra
            run_checked_command(argv, out, "configureStrelkaGermlineWorkflow.py", sid=sid)
            vcf = rdir / "results" / "variants" / "variants.vcf.gz"
            run_checked_command([str(rdir / "runWorkflow.py"), "-m", "local", "-j", str(threads)], out, "strelka runWorkflow.py", sid=sid, expected=[vcf])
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
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, tumor_bam, normal_bam, reference_fasta, exome=False, threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(tumor_bam, "tumor_bam", _BAM)
        check_input_format(normal_bam, "normal_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        tumors = resolve_single_inputs(tumor_bam, "tumor_bam", _BAM)
        normals = resolve_single_inputs(normal_bam, "normal_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        cfg = require_tool("configureStrelkaSomaticWorkflow.py", "strelka")
        extra = safe_extra_tokens(extra_command, {"--tumorBam", "--normalBam", "--referenceFasta", "--runDir"})
        out = resolve_output_dir(output_dir, "StrelkaSomatic")

        def one(item):
            i, (sid, tbam) = item
            nbam = normals[i][1] if i < len(normals) else normals[0][1]
            rdir = out / sid
            argv = [cfg, "--tumorBam", str(tbam), "--normalBam", str(nbam), "--referenceFasta", str(ref), "--runDir", str(rdir)]
            if exome:
                argv.append("--exome")
            argv += extra
            run_checked_command(argv, out, "configureStrelkaSomaticWorkflow.py", sid=sid)
            snvs = rdir / "results" / "variants" / "somatic.snvs.vcf.gz"
            indels = rdir / "results" / "variants" / "somatic.indels.vcf.gz"
            run_checked_command([str(rdir / "runWorkflow.py"), "-m", "local", "-j", str(threads)], out, "strelka somatic", sid=sid, expected=[snvs, indels])
            return str(snvs), str(indels)

        rows = run_per_sample(one, enumerate(tumors), max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


NODE_CLASS_MAPPINGS = {"StrelkaGermline": StrelkaGermline, "StrelkaSomatic": StrelkaSomatic}
NODE_DISPLAY_NAME_MAPPINGS = {
    "StrelkaGermline": "Strelka2: Germline Variant Calling",
    "StrelkaSomatic": "Strelka2: Somatic Variant Calling",
}
