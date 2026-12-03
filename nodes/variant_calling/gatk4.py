"""GATK4 preprocessing, base recalibration, and germline/somatic/RNA variant calling nodes.

Python packages: none
External binary: gatk (gatk4)
"""

import csv
import logging
import os
from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
        ensure_bam_index,
        ensure_fasta_index,
        extract_bam_sample_names,
        find_tool,
        require_tool,
        resolve_output_dir,
        resolve_pair_map,
        resolve_repo_relative_path,
        resolve_single_inputs,
        run_checked_command,
        run_per_sample,
        run_tool,
        safe_extra_tokens,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            ensure_bam_index,
            ensure_fasta_index,
            extract_bam_sample_names,
            find_tool,
            require_tool,
            resolve_output_dir,
            resolve_pair_map,
            resolve_repo_relative_path,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            ensure_bam_index,
            ensure_fasta_index,
            extract_bam_sample_names,
            find_tool,
            require_tool,
            resolve_output_dir,
            resolve_pair_map,
            resolve_repo_relative_path,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            run_tool,
            safe_extra_tokens,
        )

_BAM = (".bam", ".cram")
_FASTA = (".fa", ".fasta", ".fna")
_VCF = (".vcf", ".vcf.gz")
_TBL = (".table", ".grp", ".txt")
_BED = (".bed", ".interval_list", ".intervals")
_logger = logging.getLogger("ComfyBIO")


def _ensure_ref_indexes(exe: str, out: Path, ref: Path) -> Path:
    """Create FASTA .fai and sequence .dict once before parallel workers, staging read-only refs safely."""
    ref_path = Path(ref)
    fai_ok = Path(f"{ref_path}.fai").exists() and Path(f"{ref_path}.fai").stat().st_size > 0
    dict_p1 = ref_path.with_suffix(".dict")
    dict_p2 = Path(f"{ref_path}.dict")
    dict_ok = (dict_p1.exists() and dict_p1.stat().st_size > 0) or (dict_p2.exists() and dict_p2.stat().st_size > 0)
    if fai_ok and dict_ok:
        return ref_path

    work_ref = ref_path
    if not os.access(ref_path.parent, os.W_OK):
        ref_dir = out / "_ref"
        ref_dir.mkdir(parents=True, exist_ok=True)
        work_ref = ref_dir / ref_path.name
        if not work_ref.exists():
            try:
                os.symlink(ref_path, work_ref)
            except OSError:
                import shutil
                shutil.copyfile(ref_path, work_ref)

    ensure_fasta_index(work_ref)
    d1 = work_ref.with_suffix(".dict")
    d2 = Path(f"{work_ref}.dict")
    if not d1.exists() and not d2.exists():
        proc = run_tool(
            [exe, "CreateSequenceDictionary", "-R", str(work_ref), "-O", str(d1)],
            capture_output=True,
            text=True,
        )
        if Path(exe).is_file() and proc.returncode != 0 and not d1.exists():
            detail = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(f"gatk CreateSequenceDictionary failed for {work_ref}: {detail}")
    return work_ref


def _ensure_vcf_index(exe: str, out: Path, vcf: Path, sid: str = "") -> None:
    if vcf.name.lower().endswith(".vcf.gz"):
        if any(Path(f"{vcf}{ext}").exists() for ext in (".tbi", ".csi")) or Path(f"{vcf}.idx").exists():
            return
        run_checked_command([exe, "IndexFeatureFile", "-I", str(vcf)], out, "gatk IndexFeatureFile", sid=sid)
    elif not Path(f"{vcf}.idx").exists():
        # Plain VCF may lack .idx; create if GATK exists cleanly
        if Path(exe).is_file():
            run_checked_command([exe, "IndexFeatureFile", "-I", str(vcf)], out, "gatk IndexFeatureFile", sid=sid)


def _pair_map_from_samplesheet(sheet_raw: str) -> dict[str, str]:
    raw = resolve_repo_relative_path((sheet_raw or "").strip())
    if not raw:
        return {}
    p = Path(raw).expanduser().resolve()
    if p.is_dir():
        cands = discover_files(str(p), "sample_sheet", (".csv", ".tsv"))
        p = cands[0]
    text = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else raw
    delim = "\t" if ("\t" in text.splitlines()[0] and "," not in text.splitlines()[0]) else ","
    rows = list(csv.DictReader(text.splitlines(), delimiter=delim))
    by_patient: dict[str, dict[str, list[str]]] = {}
    direct: dict[str, str] = {}
    for row in rows:
        sid = str(row.get("sample") or "").strip()
        if not sid:
            continue
        if "normal" in row and str(row.get("normal") or "").strip():
            direct[sid] = str(row["normal"]).strip()
            continue
        grp = str(row.get("patient") or row.get("pair_id") or "").strip()
        st = str(row.get("status") or "").strip().lower()
        if grp and st in ("0", "normal", "ctrl", "control"):
            by_patient.setdefault(grp, {"normals": [], "tumors": []})["normals"].append(sid)
        elif grp and st in ("1", "tumor", "tumour", "case"):
            by_patient.setdefault(grp, {"normals": [], "tumors": []})["tumors"].append(sid)
    for grp, grp_data in by_patient.items():
        if grp_data["normals"]:
            norm_id = grp_data["normals"][0]
            for tid in grp_data["tumors"]:
                direct[tid] = norm_id
    return direct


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
        if ref is not None:
            _ensure_ref_indexes(exe, out, Path(ref))

        work_bam = Path(bam)
        has_rg = bool(extract_bam_sample_names(work_bam))
        if not has_rg:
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
        work_ref = _ensure_ref_indexes(exe, out, ref)

        def one(sample):
            sid, bam = sample
            work_bam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, bam, ref=None, need_bam_index=True)
            dest = out / f"{sid}.splitncigar.bam"
            argv = [exe, "SplitNCigarReads", "-R", str(work_ref), "-I", str(work_bam), "-O", str(dest), *extra]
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
        work_ref = _ensure_ref_indexes(exe, out, ref)
        for k in known:
            _ensure_vcf_index(exe, out, k)

        def one(sample):
            sid, bam = sample
            work_bam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, bam, ref=None, need_bam_index=True)
            tbl = out / f"{sid}.recal.table"
            argv = [exe, "BaseRecalibrator", "-R", str(work_ref), "-I", str(work_bam), "-O", str(tbl)]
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
                "pair_map_json": ("STRING", {"default": ""}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, reference_fasta, recal_table, pair_map_json="", max_parallel=1, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        check_input_format(recal_table, "recal_table", _TBL)
        samples = resolve_single_inputs(input_bam, "input_bam", _BAM)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        tables = discover_files(recal_table, "recal_table", _TBL)
        pair_map = resolve_pair_map(pair_map_json) if pair_map_json.strip() else {}
        if len(tables) not in (1, len(samples)) and not pair_map:
            raise ValueError(
                f"recal_table: expected 1 or {len(samples)} tables matching BAM samples, got {len(tables)}"
            )
        table_by_stem = {t.stem.split(".", 1)[0]: t for t in tables}
        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-R"})
        out = resolve_output_dir(output_dir, "GatkApplyBQSR")
        work_ref = _ensure_ref_indexes(exe, out, ref)

        def one(item):
            i, (sid, bam) = item
            if sid in pair_map and pair_map[sid] in table_by_stem:
                tbl = table_by_stem[pair_map[sid]]
            elif sid in table_by_stem:
                tbl = table_by_stem[sid]
            elif len(tables) == 1:
                tbl = tables[0]
            else:
                tbl = tables[i]
            work_bam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, bam, ref=None, need_bam_index=True)
            dest = out / f"{sid}.bqsr.bam"
            argv = [exe, "ApplyBQSR", "-R", str(work_ref), "-I", str(work_bam), "--bqsr-recal-file", str(tbl), "-O", str(dest), *extra]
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
        work_ref = _ensure_ref_indexes(exe, out, ref)

        def one(sample):
            sid, bam = sample
            work_bam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, bam, ref=None, need_bam_index=True)
            suffix = ".g.vcf.gz" if emit_ref_confidence != "NONE" else ".vcf.gz"
            vcf = out / f"{sid}.haplotypecaller{suffix}"
            argv = [exe, "HaplotypeCaller", "-R", str(work_ref), "-I", str(work_bam), "-O", str(vcf)]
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
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("somatic_vcf", "mutect_stats", "f1r2_tar_gz")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "tumor_bam": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "normal_bam": ("STRING", {"default": ""}),
                "normal_sample_name": ("STRING", {"default": ""}),
                "germline_resource_vcf": ("STRING", {"default": ""}),
                "panel_of_normals_vcf": ("STRING", {"default": ""}),
                "intervals_bed": ("STRING", {"default": ""}),
                "sample_sheet": ("STRING", {"default": ""}),
                "pair_map_json": ("STRING", {"default": ""}),
                "allow_shared_normal": ("BOOLEAN", {"default": False}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        tumor_bam,
        reference_fasta,
        normal_bam="",
        normal_sample_name="",
        germline_resource_vcf="",
        panel_of_normals_vcf="",
        intervals_bed="",
        sample_sheet="",
        pair_map_json="",
        allow_shared_normal=False,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(tumor_bam, "tumor_bam", _BAM)
        check_input_format(normal_bam, "normal_bam", _BAM)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        check_input_format(germline_resource_vcf, "germline_resource_vcf", _VCF)
        check_input_format(panel_of_normals_vcf, "panel_of_normals_vcf", _VCF)
        check_input_format(intervals_bed, "intervals_bed", _BED)

        tumors = resolve_single_inputs(tumor_bam, "tumor_bam", _BAM)
        normals = resolve_single_inputs(normal_bam, "normal_bam", _BAM) if str(normal_bam).strip() else []
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        germ = discover_files(germline_resource_vcf, "germline_resource_vcf", _VCF)[0] if str(germline_resource_vcf).strip() else None
        pon = discover_files(panel_of_normals_vcf, "panel_of_normals_vcf", _VCF)[0] if str(panel_of_normals_vcf).strip() else None
        intervals = discover_files(intervals_bed, "intervals_bed", _BED)[0] if str(intervals_bed).strip() else None

        pair_map = resolve_pair_map(pair_map_json) if str(pair_map_json).strip() else _pair_map_from_samplesheet(sample_sheet)
        normal_by_id = {nsid: np for nsid, np in normals}

        if normals and not pair_map:
            if len(normals) > 1 and len(normals) != len(tumors):
                raise ValueError(
                    f"normal_bam: {len(tumors)} tumor BAMs do not match {len(normals)} normal BAMs; "
                    "connect SampleSheet / pair_map_json for explicit pairing."
                )
            if len(normals) == 1 and len(tumors) > 1 and not allow_shared_normal:
                raise ValueError(
                    f"normal_bam: {len(tumors)} tumor BAMs with 1 normal BAM; "
                    "enable allow_shared_normal=True or supply SampleSheet / pair_map_json."
                )

        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-I", "-O", "-R", "-normal", "--f1r2-tar-gz"})
        out = resolve_output_dir(output_dir, "GatkMutect2")
        work_ref = _ensure_ref_indexes(exe, out, ref)
        if germ is not None:
            _ensure_vcf_index(exe, out, germ)
        if pon is not None:
            _ensure_vcf_index(exe, out, pon)

        def _match_normal(i: int, tumor_sid: str) -> tuple[str, Path] | None:
            if not normals:
                return None
            if pair_map:
                target_nsid = pair_map.get(tumor_sid)
                if not target_nsid:
                    raise ValueError(f"GatkMutect2: no paired normal defined for tumor sample {tumor_sid!r} in pair_map/sample_sheet")
                if target_nsid not in normal_by_id:
                    raise ValueError(f"GatkMutect2: mapped normal sample {target_nsid!r} not found among normal_bam inputs {sorted(normal_by_id)}")
                return target_nsid, normal_by_id[target_nsid]
            if len(normals) == 1:
                return normals[0]
            nsid, nbam = normals[i]
            if tumor_sid.split("_")[0] != nsid.split("_")[0]:
                _logger.warning(
                    "GatkMutect2 positional pairing %s <-> %s without pair_map/sample_sheet (sample prefixes differ)",
                    tumor_sid,
                    nsid,
                )
            return nsid, nbam

        def one(item):
            i, (sid, tbam) = item
            work_tbam = GatkMarkDuplicates._prepare_inputs(exe, out, sid, tbam, ref=None, need_bam_index=True)
            vcf = out / f"{sid}.mutect2.vcf.gz"
            f1r2 = out / f"{sid}.f1r2.tar.gz"
            stats_file = Path(f"{vcf}.stats")
            argv = [exe, "Mutect2", "-R", str(work_ref), "-I", str(work_tbam), "-O", str(vcf), "--f1r2-tar-gz", str(f1r2)]
            matched = _match_normal(i, sid)
            if matched is not None:
                nsid, nbam_path = matched
                work_nbam = GatkMarkDuplicates._prepare_inputs(exe, out, f"{nsid}_normal", nbam_path, ref=None, need_bam_index=True)
                sm_names = extract_bam_sample_names(work_nbam)
                normal_sm = normal_sample_name.strip() or (sm_names[0] if sm_names else "")
                if not normal_sm:
                    samtools = find_tool("samtools")
                    if samtools:
                        hdr = run_tool([samtools, "view", "-H", str(work_nbam)], capture_output=True, text=True)
                        for line in (hdr.stdout or "").splitlines():
                            if line.startswith("@RG") and "\tSM:" in line:
                                normal_sm = line.split("\tSM:", 1)[1].split("\t", 1)[0].strip()
                                break
                if not normal_sm:
                    raise ValueError(
                        f"normal_bam: unable to determine @RG SM sample tag for {work_nbam}; supply normal_sample_name"
                    )
                argv += ["-I", str(work_nbam), "-normal", normal_sm]
            if germ is not None:
                argv += ["--germline-resource", str(germ)]
            if pon is not None:
                argv += ["--panel-of-normals", str(pon)]
            if intervals is not None:
                argv += ["-L", str(intervals)]
            argv += extra
            run_checked_command(argv, out, "gatk Mutect2", sid=sid, expected=[vcf, stats_file, f1r2])
            return str(vcf), str(stats_file), str(f1r2)

        rows = run_per_sample(one, enumerate(tumors), max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


class GatkFilterMutectCalls:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Variant Calling"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("filtered_vcf", "filtering_stats_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "unfiltered_vcf": ("STRING", {"default": ""}),
                "reference_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "mutect_stats": ("STRING", {"default": ""}),
                "contamination_table": ("STRING", {"default": ""}),
                "ob_priors_tar_gz": ("STRING", {"default": ""}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        unfiltered_vcf,
        reference_fasta,
        mutect_stats="",
        contamination_table="",
        ob_priors_tar_gz="",
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(unfiltered_vcf, "unfiltered_vcf", _VCF)
        check_input_format(reference_fasta, "reference_fasta", _FASTA)
        check_input_format(mutect_stats, "mutect_stats", (".stats", ".tsv", ".txt"))
        check_input_format(contamination_table, "contamination_table", (".table", ".tsv", ".txt"))
        check_input_format(ob_priors_tar_gz, "ob_priors_tar_gz", (".tar.gz", ".gz"))

        samples = resolve_single_inputs(unfiltered_vcf, "unfiltered_vcf", _VCF)
        ref = discover_files(reference_fasta, "reference_fasta", _FASTA)[0]
        stats_list = discover_files(mutect_stats, "mutect_stats", (".stats", ".tsv", ".txt")) if str(mutect_stats).strip() else []
        contam_list = discover_files(contamination_table, "contamination_table", (".table", ".tsv", ".txt")) if str(contamination_table).strip() else []
        ob_list = discover_files(ob_priors_tar_gz, "ob_priors_tar_gz", (".tar.gz", ".gz")) if str(ob_priors_tar_gz).strip() else []

        exe = require_tool("gatk", "gatk4")
        extra = safe_extra_tokens(extra_command, {"-V", "-O", "-R", "--filtering-stats"})
        out = resolve_output_dir(output_dir, "GatkFilterMutectCalls")
        work_ref = _ensure_ref_indexes(exe, out, ref)

        def one(item):
            i, (sid, vcf) = item
            _ensure_vcf_index(exe, out, vcf, sid=sid)
            dest = out / f"{sid}.mutect2.filtered.vcf.gz"
            fstats = out / f"{sid}.filtering_stats.tsv"
            argv = [exe, "FilterMutectCalls", "-R", str(work_ref), "-V", str(vcf), "-O", str(dest), "--filtering-stats", str(fstats)]
            stats_path = stats_list[i] if i < len(stats_list) else (stats_list[0] if len(stats_list) == 1 else Path(f"{vcf}.stats"))
            if stats_path.is_file():
                argv += ["--stats", str(stats_path)]
            if contam_list:
                cpath = contam_list[i] if i < len(contam_list) else contam_list[0]
                argv += ["--contamination-table", str(cpath)]
            if ob_list:
                opath = ob_list[i] if i < len(ob_list) else ob_list[0]
                argv += ["--ob-priors", str(opath)]
            argv += extra
            run_checked_command(argv, out, "gatk FilterMutectCalls", sid=sid, expected=[dest, fstats])
            return str(dest), str(fstats)

        rows = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(2))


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
        work_ref = _ensure_ref_indexes(exe, out, ref)

        def one(sample):
            sid, vcf = sample
            _ensure_vcf_index(exe, out, vcf, sid=sid)
            dest = out / f"{sid}.gatk_filtered.vcf.gz"
            argv = [exe, "VariantFiltration", "-R", str(work_ref), "-V", str(vcf), "-O", str(dest),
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
    "GatkFilterMutectCalls": GatkFilterMutectCalls,
    "GatkVariantFiltration": GatkVariantFiltration,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "GatkMarkDuplicates": "GATK4: MarkDuplicates",
    "GatkSplitNCigarReads": "GATK4: SplitNCigarReads",
    "GatkBaseRecalibrator": "GATK4: BaseRecalibrator",
    "GatkApplyBQSR": "GATK4: ApplyBQSR",
    "GatkHaplotypeCaller": "GATK4: HaplotypeCaller",
    "GatkMutect2": "GATK4: Mutect2 Somatic Calling",
    "GatkFilterMutectCalls": "GATK4: FilterMutectCalls",
    "GatkVariantFiltration": "GATK4: VariantFiltration",
}
