"""GATK4 preprocessing, base recalibration, and germline/somatic/RNA variant calling nodes.

Python packages: none
External binary: gatk (gatk4)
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
_VCF = (".vcf", ".vcf.gz")
_TBL = (".table", ".grp", ".txt")


class GatkMarkDuplicates:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("marked_bam", "metrics_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"input_bam": ("STRING", {"default": ""})},
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    @staticmethod
    def _prepare_inputs(exe, out, sid, bam, ref=None, need_bam_index=False):
        try:
            from ..common import ensure_bam_index, ensure_fasta_index, find_tool, run_tool
        except (ImportError, ValueError):
            from nodes.common import ensure_bam_index, ensure_fasta_index, find_tool, run_tool
        from pathlib import Path

        if ref is not None:
            ref_path = Path(ref)
            ensure_fasta_index(ref_path)
            dict_path = ref_path.with_suffix(".dict")
            if not dict_path.exists() and not Path(f"{ref_path}.dict").exists():
                proc = run_tool(
                    [exe, "CreateSequenceDictionary", "-R", str(ref_path), "-O", str(dict_path)],
                    capture_output=True,
                    text=True,
                )
                if Path(exe).is_file() and proc.returncode != 0 and not dict_path.exists():
                    detail = (proc.stderr or proc.stdout or "").strip()
                    raise RuntimeError(f"gatk CreateSequenceDictionary failed for {ref_path}: {detail}")

        work_bam = Path(bam)
        samtools = find_tool("samtools")
        if samtools:
            hdr = run_tool([samtools, "view", "-H", str(work_bam)], capture_output=True, text=True)
            hdr_text = hdr.stdout or ""
            if hdr.returncode == 0 and hdr_text.lstrip().startswith("@") and "@RG\t" not in hdr_text:
                rg_bam = out / f"{sid}.with_rg.bam"
                rg_argv = [
                    exe, "AddOrReplaceReadGroups",
                    "-I", str(work_bam), "-O", str(rg_bam),
                    "--RGID", sid, "--RGLB", "lib1", "--RGPL", "ILLUMINA",
                    "--RGPU", f"{sid}.unit1", "--RGSM", sid,
                ]
                run_checked_command(rg_argv, out, "gatk AddOrReplaceReadGroups", sid=sid, expected=[rg_bam])
                work_bam = rg_bam

        if need_bam_index:
            ensure_bam_index(work_bam)
        return work_bam

    def run(self, input_bam, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-M"})
        out = resolve_output_dir(output_dir, "GatkMarkDuplicates")

        def one(sample):
            sid, bam = sample
            work_bam = self._prepare_inputs(exe, out, sid, bam)
            dest = out / f"{sid}.gatk_markdup.bam"
            metrics = out / f"{sid}.gatk_markdup.metrics.txt"
            argv = [exe, "MarkDuplicates", "-I", str(work_bam), "-O", str(dest), "-M", str(metrics),
                    "--CREATE_INDEX", "true", *extra]
            run_checked_command(argv, out, "gatk MarkDuplicates", sid=sid, expected=[dest, metrics])
            return str(dest), str(metrics)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


class GatkSplitNCigarReads:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("split_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-R"})
        out = resolve_output_dir(output_dir, "GatkSplitNCigarReads")

        def one(sample):
            sid, bam = sample
            work_bam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, bam, ref=ref, need_bam_index=True)
            dest = out / f"{sid}.splitncigar.bam"
            argv = [exe, "SplitNCigarReads", "-R", str(ref), "-I", str(work_bam), "-O", str(dest), *extra]
            run_checked_command(argv, out, "gatk SplitNCigarReads", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class GatkBaseRecalibrator:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("recal_table",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
                "known_sites_vcf": ("STRING", {"default": ""}),
            },
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, known_sites_vcf, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        check_input_format(known_sites_vcf, "known_sites_vcf", _VCF)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        known = discover_files(known_sites_vcf, "known_sites_vcf", _VCF)
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-R"})
        out = resolve_output_dir(output_dir, "GatkBaseRecalibrator")

        def one(sample):
            sid, bam = sample
            tbl = out / f"{sid}.recal.table"
            argv = [exe, "BaseRecalibrator", "-R", str(ref), "-I", str(bam), "-O", str(tbl)]
            for k in known:
                argv += ["--known-sites", str(k)]
            argv += extra
            run_checked_command(argv, out, "gatk BaseRecalibrator", sid=sid, expected=[tbl])
            return str(tbl)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class GatkApplyBQSR:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("recalibrated_bam",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
                "recal_table": ("STRING", {"default": ""}),
            },
            "optional": {
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, recal_table, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        check_input_format(recal_table, "recal_table", _TBL)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        tables = discover_files(recal_table, "recal_table", _TBL)
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-R"})
        out = resolve_output_dir(output_dir, "GatkApplyBQSR")

        def one(item):
            i, (sid, bam) = item
            tbl = tables[i] if i < len(tables) else tables[0]
            dest = out / f"{sid}.bqsr.bam"
            argv = [exe, "ApplyBQSR", "-R", str(ref), "-I", str(bam), "--bqsr-recal-file", str(tbl), "-O", str(dest), *extra]
            run_checked_command(argv, out, "gatk ApplyBQSR", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, enumerate(samples), max_parallel)),)


class GatkHaplotypeCaller:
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
                "emit_ref_confidence": (["NONE", "GVCF", "BP_RESOLUTION"], {"default": "NONE"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, emit_ref_confidence="NONE", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-R"})
        out = resolve_output_dir(output_dir, "GatkHaplotypeCaller")

        def one(sample):
            sid, bam = sample
            work_bam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, bam, ref=ref, need_bam_index=True)
            suffix = ".g.vcf.gz" if emit_ref_confidence != "NONE" else ".vcf.gz"
            vcf = out / f"{sid}.haplotypecaller{suffix}"
            argv = [exe, "HaplotypeCaller", "-R", str(ref), "-I", str(work_bam), "-O", str(vcf)]
            if emit_ref_confidence != "NONE":
                argv += ["-ERC", emit_ref_confidence]
            argv += extra
            run_checked_command(argv, out, "gatk HaplotypeCaller", sid=sid, expected=[vcf])
            return str(vcf)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class GatkMutect2:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("somatic_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "tumor_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "normal_bam": ("STRING", {"default": ""}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, tumor_bam, reference_fasta, normal_bam="", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(tumor_bam, "tumor_bam", _BAM)
        check_input_format(normal_bam, "normal_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        tumors = resolve_single_inputs(tumor_bam, "tumor_bam", _BAM)
        normals = resolve_single_inputs(normal_bam, "normal_bam", _BAM) if normal_bam.strip() else []
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-R"})
        out = resolve_output_dir(output_dir, "GatkMutect2")

        def one(item):
            i, (sid, tbam) = item
            work_tbam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, tbam, ref=ref, need_bam_index=True)
            vcf = out / f"{sid}.mutect2.vcf.gz"
            argv = [exe, "Mutect2", "-R", str(ref), "-I", str(work_tbam), "-O", str(vcf)]
            if i < len(normals):
                work_nbam = GatkMarkDuplicates._prepare_inputs(exe, out, f"{sid}_normal", normals[i][1], ref=ref, need_bam_index=True)
                argv += ["-I", str(work_nbam)]
            argv += extra
            run_checked_command(argv, out, "gatk Mutect2", sid=sid, expected=[vcf])
            return str(vcf)

        return (",".join(run_per_sample(one, enumerate(tumors), max_parallel)),)


class GatkVariantFiltration:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filtered_vcf",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_vcf": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "filter_name": ("STRING", {"default": "LowQual"}),
                "filter_expression": ("STRING", {"default": "QUAL < 30.0"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_vcf, reference_fasta, filter_name="LowQual", filter_expression="QUAL < 30.0",
            max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_vcf, "input_vcf", _VCF)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        samples = resolve_single_inputs(input_vcf, "input_vcf", _VCF)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-V", "-O", "-R"})
        out = resolve_output_dir(output_dir, "GatkVariantFiltration")

        def one(sample):
            sid, vcf = sample
            from pathlib import Path
            try:
                from ..common import ensure_fasta_index
            except (ImportError, ValueError):
                from nodes.common import ensure_fasta_index
            ensure_fasta_index(ref)
            dict_path = ref.with_suffix(".dict")
            if not dict_path.exists() and not Path(f"{ref}.dict").exists():
                run_checked_command([exe, "CreateSequenceDictionary", "-R", str(ref), "-O", str(dict_path)], out, "gatk CreateSequenceDictionary", expected=[dict_path])
            if vcf.name.lower().endswith(".vcf.gz") and not Path(f"{vcf}.tbi").exists():
                run_checked_command([exe, "IndexFeatureFile", "-I", str(vcf)], out, "gatk IndexFeatureFile", sid=sid)
            dest = out / f"{sid}.gatk_filtered.vcf.gz"
            argv = [exe, "VariantFiltration", "-R", str(ref), "-V", str(vcf), "-O", str(dest),
                    "--filter-name", filter_name, "--filter-expression", filter_expression, *extra]
            run_checked_command(argv, out, "gatk VariantFiltration", sid=sid, expected=[dest])
            return str(dest)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


NODE_CLASS_MAPPINGS = {
    "GatkMarkDuplicates": GatkMarkDuplicates,
    "GatkSplitNCigarReads": GatkSplitNCigarReads,
    "GatkBaseRecalibrator": GatkBaseRecalibrator,
    "GatkApplyBQSR": GatkApplyBQSR,
    "GatkHaplotypeCaller": GatkHaplotypeCaller,
    "GatkMutect2": GatkMutect2,
    "GatkVariantFiltration": GatkVariantFiltration,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "GatkMarkDuplicates": "GATK4: MarkDuplicates",
    "GatkSplitNCigarReads": "GATK4: SplitNCigarReads",
    "GatkBaseRecalibrator": "GATK4: BaseRecalibrator",
    "GatkApplyBQSR": "GATK4: ApplyBQSR",
    "GatkHaplotypeCaller": "GATK4: HaplotypeCaller",
    "GatkMutect2": "GATK4: Mutect2 Somatic Calling",
    "GatkVariantFiltration": "GATK4: VariantFiltration",
}
