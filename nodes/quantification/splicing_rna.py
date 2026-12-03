"""Specialized RNA workflows: SUPPA2 splicing, SLAM-DUNK, Ribo-TISH, PureCLIP, and Paraclu.

Python packages: none
External binary: suppa.py, slamdunk, ribotish, pureclip, paraclu
"""

from pathlib import Path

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

_GTF = (".gtf",)
_TSV = (".tsv", ".txt", ".tab")
_FASTA = (".fa", ".fasta", ".fna")
_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_BED = (".bed",)
_BAM = (".bam",)


class Suppa2Events:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("events_ioe", "psi_tsv")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "gtf_file": ("STRING", {"default": ""}),
                "tpm_expression_tsv": ("STRING", {"default": ""}),
            },
            "optional": {
                "event_types": ("STRING", {"default": "SE SS MX RI FL"}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, gtf_file, tpm_expression_tsv, event_types="SE SS MX RI FL", output_dir="", extra_command=""):
        check_input_format(gtf_file, "gtf_file", _GTF)
        check_input_format(tpm_expression_tsv, "tpm_expression_tsv", _TSV)
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0]
        expr = discover_files(tpm_expression_tsv, "tpm_expression_tsv", _TSV)[0]
        exe = require_tool("suppa.py", "suppa")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "Suppa2Events")
        prefix = out / "suppa_events"
        argv1 = [exe, "generateEvents", "-i", str(gtf), "-o", str(prefix), "-f", "ioe", "-e", *event_types.split(), *extra]
        run_checked_command(argv1, out, "suppa.py generateEvents")
        ioe_files = sorted(out.glob("suppa_events_*.ioe"))
        if not ioe_files:
            raise RuntimeError("suppa.py generateEvents produced no .ioe files")
        merged_ioe = out / "all_events.ioe"
        lines = []
        for idx, f in enumerate(ioe_files):
            for lno, line in enumerate(f.read_text(encoding="utf-8").splitlines()):
                if idx == 0 or lno > 0:
                    lines.append(line)
        merged_ioe.write_text("\n".join(lines) + "\n", encoding="utf-8")
        expr_lines = expr.read_text(encoding="utf-8", errors="replace").splitlines()
        non_empty_expr = [ln for ln in expr_lines if ln.strip() and not ln.startswith("#")]
        if len(non_empty_expr) >= 2:
            hdr_cols = non_empty_expr[0].split("\t")
            row_cols = non_empty_expr[1].split("\t")
            if len(hdr_cols) == len(row_cols) and len(hdr_cols) >= 2:
                suppa_expr = out / "suppa_expr.tsv"
                fixed_lines = ["\t".join(hdr_cols[1:])] + non_empty_expr[1:]
                suppa_expr.write_text("\n".join(fixed_lines) + "\n", encoding="utf-8")
                expr = suppa_expr
        psi_prefix = out / "suppa_psi"
        psi_tsv = out / "suppa_psi.psi"
        argv2 = [exe, "psiPerEvent", "--ioe-file", str(merged_ioe), "--expression-file", str(expr), "-o", str(psi_prefix)]
        run_checked_command(argv2, out, "suppa.py psiPerEvent", expected=[psi_tsv])
        return str(merged_ioe), str(psi_tsv)


class SlamdunkAll:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("count_tsv", "output_folder")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "genome_fasta": ("STRING", {"default": ""}),
                "utr_bed": ("STRING", {"default": ""}),
                "reads": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "trim5p": ("INT", {"default": 12, "min": 0, "max": 100}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, genome_fasta, utr_bed, reads, threads=4, trim5p=12, output_dir="", extra_command=""):
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        check_input_format(utr_bed, "utr_bed", _BED)
        check_input_format(reads, "reads", _FASTQ)
        genome = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        bed = discover_files(utr_bed, "utr_bed", _BED)[0]
        read_files = discover_files(reads, "reads", _FASTQ)
        exe = require_tool("slamdunk", "slamdunk")
        extra = safe_extra_tokens(extra_command, {"-r", "-b", "-o"})
        out = resolve_output_dir(output_dir, "SlamdunkAll")
        sdir = out / "slamdunk_out"
        sdir.mkdir(exist_ok=True)
        argv = [exe, "all", "-r", str(genome), "-b", str(bed), "-o", str(sdir),
                "-t", str(threads), "-5", str(trim5p), *extra, *[str(f) for f in read_files]]
        run_checked_command(argv, out, "slamdunk all")
        tsvs = sorted(sdir.rglob("*tcount.tsv"))
        return (",".join(str(t) for t in tsvs) if tsvs else str(sdir)), str(sdir)


class RiboTishPredict:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("predicted_orfs_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "genome_fasta": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, genome_fasta, gtf_file, threads=4, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        check_input_format(gtf_file, "gtf_file", _GTF)
        bams = discover_files(input_bam, "input_bam", _BAM)
        genome = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        gtf = discover_files(gtf_file, "gtf_file", _GTF)[0]
        exe = require_tool("ribotish", "ribotish")
        extra = safe_extra_tokens(extra_command, {"-b", "-g", "-f", "-o"})
        out = resolve_output_dir(output_dir, "RiboTishPredict")
        try:
            from ..common import ensure_bam_index, ensure_fasta_index
        except (ImportError, ValueError):
            from nodes.common import ensure_bam_index, ensure_fasta_index

        ensure_fasta_index(genome)
        for b in bams:
            ensure_bam_index(b)
        tsv = out / "ribotish_orfs.tsv"
        argv = [exe, "predict", "-b", *[str(b) for b in bams], "-g", str(gtf), "-f", str(genome),
                "-o", str(tsv), "-p", str(threads), *extra]
        run_checked_command(argv, out, "ribotish predict", expected=[tsv])
        return (str(tsv),)


class PureClipPeak:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("crosslink_sites_bed", "binding_regions_bed")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "input_bam": ("STRING", {"default": ""}),
                "bai_index": ("STRING", {"default": ""}),
                "genome_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "threads": ("INT", {"default": 4, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, input_bam, bai_index, genome_fasta, threads=4, output_dir="", extra_command=""):
        check_input_format(input_bam, "input_bam", _BAM)
        check_input_format(genome_fasta, "genome_fasta", _FASTA)
        bam = discover_files(input_bam, "input_bam", _BAM)[0]
        genome = discover_files(genome_fasta, "genome_fasta", _FASTA)[0]
        exe = require_tool("pureclip", "pureclip")
        extra = safe_extra_tokens(extra_command, {"-i", "-bai", "-g", "-o", "-or"})
        out = resolve_output_dir(output_dir, "PureClipPeak")
        try:
            from ..common import ensure_bam_index, ensure_fasta_index
        except (ImportError, ValueError):
            from nodes.common import ensure_bam_index, ensure_fasta_index

        ensure_fasta_index(genome)
        raw_bai = str(bai_index).split(",")[0].strip()
        bai_path = Path(raw_bai).expanduser().resolve() if raw_bai else ensure_bam_index(bam)
        if not bai_path.is_file():
            bai_path = ensure_bam_index(bam)
        sites = out / "pureclip_sites.bed"
        regions = out / "pureclip_regions.bed"
        argv = [exe, "-i", str(bam), "-bai", str(bai_path), "-g", str(genome),
                "-o", str(sites), "-or", str(regions), "-nt", str(threads), *extra]
        run_checked_command(argv, out, "pureclip", expected=[sites])
        return str(sites), (str(regions) if regions.exists() else "")


class ParacluCluster:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("clusters_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"ctss_bed": ("STRING", {"default": ""})},
            "optional": {
                "min_value": ("INT", {"default": 10, "min": 1, "max": 100000}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, ctss_bed, min_value=10, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(ctss_bed, "ctss_bed", (".bed", ".ctss", ".tsv"))
        samples = resolve_single_inputs(ctss_bed, "ctss_bed", (".bed", ".ctss", ".tsv"))
        exe = require_tool("paraclu", "paraclu")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "ParacluCluster")

        def one(sample):
            sid, path = sample
            input_path = path
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            first_cols = None
            for line in lines:
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    first_cols = stripped.split("\t")
                    break
            if first_cols and len(first_cols) >= 6 and first_cols[1].isdigit() and first_cols[5] in ("+", "-"):
                counts: dict[tuple[str, str, int], float] = {}
                for line in lines:
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    cols = stripped.split("\t")
                    if len(cols) < 6 or not cols[1].isdigit():
                        continue
                    chrom = cols[0]
                    pos = int(cols[1]) + 1
                    strand = cols[5] if cols[5] in ("+", "-") else "+"
                    try:
                        val = float(cols[4])
                    except ValueError:
                        val = 1.0
                    if val <= 0:
                        val = 1.0
                    key = (chrom, strand, pos)
                    counts[key] = counts.get(key, 0.0) + val
                paraclu_in = out / f"{sid}.paraclu_input.tsv"
                with paraclu_in.open("w", encoding="utf-8") as fh:
                    for (chrom, strand, pos) in sorted(counts):
                        val = counts[(chrom, strand, pos)]
                        val_str = str(int(val)) if val.is_integer() else f"{val:g}"
                        fh.write(f"{chrom}\t{strand}\t{pos}\t{val_str}\n")
                input_path = paraclu_in
            tsv = out / f"{sid}.paraclu.tsv"
            argv = [exe, str(min_value), *extra, str(input_path)]
            run_checked_command(argv, out, "paraclu", sid=sid, expected=[tsv], stdout_path=tsv)
            return str(tsv)

        return (",".join(run_per_sample(one, samples, max_parallel)),)


class BedgraphToCtss:
    """Convert strand-specific BedGraph files into 4-column Paraclu CTSS table (chrom, strand, pos, count)."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Quantification"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("ctss_tsv",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"fwd_bedgraph": ("STRING", {"default": ""})},
            "optional": {
                "rev_bedgraph": ("STRING", {"default": ""}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(self, fwd_bedgraph, rev_bedgraph="", output_dir=""):
        exts = (".bedgraph", ".bg", ".bed", ".tsv")
        check_input_format(fwd_bedgraph, "fwd_bedgraph", exts)
        fwd_files = discover_files(fwd_bedgraph, "fwd_bedgraph", exts)
        rev_files = []
        if str(rev_bedgraph).strip():
            check_input_format(rev_bedgraph, "rev_bedgraph", exts)
            rev_files = discover_files(rev_bedgraph, "rev_bedgraph", exts)

        counts: dict[tuple[str, str, int], float] = {}

        def _ingest(paths: list[Path], forced_strand: str | None) -> None:
            for fp in paths:
                fname = fp.name.lower()
                if forced_strand is None:
                    strand = "-" if (".rev." in fname or "_rev." in fname or "minus" in fname) else "+"
                else:
                    strand = forced_strand
                for line in fp.read_text(encoding="utf-8", errors="replace").splitlines():
                    s = line.strip()
                    if not s or s.startswith(("#", "track", "browser")):
                        continue
                    cols = s.split("\t")
                    if len(cols) < 4:
                        continue
                    try:
                        chrom = cols[0]
                        start = int(cols[1])
                        end = int(cols[2])
                        val = float(cols[3])
                    except ValueError:
                        continue
                    if val <= 0:
                        continue
                    # 5'-most coordinate (1-based) on forward vs reverse strand
                    pos = (start + 1) if strand == "+" else max(start + 1, end)
                    key = (chrom, strand, pos)
                    counts[key] = counts.get(key, 0.0) + val

        if rev_files:
            _ingest(fwd_files, "+")
            _ingest(rev_files, "-")
        else:
            _ingest(fwd_files, None)

        if not counts:
            raise ValueError("BedgraphToCtss: no positive BedGraph signal intervals found")

        out = resolve_output_dir(output_dir, "BedgraphToCtss")
        dest = out / "ctss_signals.tsv"
        with dest.open("w", encoding="utf-8") as fh:
            for (chrom, strand, pos) in sorted(counts):
                val = counts[(chrom, strand, pos)]
                val_str = str(int(val)) if val.is_integer() else f"{val:g}"
                fh.write(f"{chrom}\t{strand}\t{pos}\t{val_str}\n")
        return (str(dest),)


NODE_CLASS_MAPPINGS = {
    "Suppa2Events": Suppa2Events,
    "SlamdunkAll": SlamdunkAll,
    "RiboTishPredict": RiboTishPredict,
    "PureClipPeak": PureClipPeak,
    "ParacluCluster": ParacluCluster,
    "BedgraphToCtss": BedgraphToCtss,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "Suppa2Events": "SUPPA2: Alternative Splicing PSI",
    "SlamdunkAll": "SLAM-DUNK: Nascent RNA 4sU Quantification",
    "RiboTishPredict": "Ribo-TISH: Predict Ribo-seq ORFs",
    "PureClipPeak": "PureCLIP: CLIP-seq Crosslink Peak Calling",
    "ParacluCluster": "Paraclu: CAGE Tag Clustering",
    "BedgraphToCtss": "BedGraph to Paraclu CTSS Table",
}
