"""Adapter trimming, contaminant splitting, and FASTQ repair using BBTools.

Python packages: none
External binary: bbduk.sh, bbsplit.sh, repair.sh (bioconda package bbmap)
"""

from pathlib import Path

try:
    from ..common import (
        check_input_format,
        discover_files,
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
            discover_files,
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
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_paired_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
        )

_FASTQ = (".fastq", ".fq", ".fastq.gz", ".fq.gz")
_FASTA = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")


class BBDuk:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "stats_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"read1": ("STRING", {"default": ""})},
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "ref_fasta": ("STRING", {"default": ""}),
                "k": ("INT", {"default": 23, "min": 7, "max": 31}),
                "mink": ("INT", {"default": 11, "min": 0, "max": 31}),
                "hdist": ("INT", {"default": 1, "min": 0, "max": 5}),
                "qtrim": (["rl", "r", "l", "f"], {"default": "rl"}),
                "trimq": ("INT", {"default": 10, "min": 0, "max": 45}),
                "minlen": ("INT", {"default": 25, "min": 0, "max": 10000}),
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
        ref_fasta="",
        k=23,
        mink=11,
        hdist=1,
        qtrim="rl",
        trimq=10,
        minlen=25,
        threads=4,
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        check_input_format(ref_fasta, "ref_fasta", _FASTA)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        refs = discover_files(ref_fasta, "ref_fasta", _FASTA) if ref_fasta.strip() else []
        exe = require_tool("bbduk.sh", "bbmap")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BBDuk")

        def one(sample):
            sid, fwd, rev = sample
            o1 = out / f"{sid}.bbduk.R1.fastq.gz"
            o2 = (out / f"{sid}.bbduk.R2.fastq.gz") if rev else None
            stats = out / f"{sid}.bbduk.stats.txt"
            argv = [exe, f"in={fwd}", f"out={o1}", f"stats={stats}", f"k={k}", f"mink={mink}", f"hdist={hdist}",
                    f"qtrim={qtrim}", f"trimq={trimq}", f"minlen={minlen}", f"threads={threads}"]
            if rev:
                argv += [f"in2={rev}", f"out2={o2}"]
            if refs:
                argv.append(f"ref={','.join(map(str, refs))}")
            argv += extra
            run_checked_command(argv, out, "bbduk.sh", sid=sid, expected=[o1, o2, stats])
            return str(o1), (str(o2) if o2 else ""), str(stats)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


class BBSplit:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("clean_read1", "clean_read2", "refstats_txt")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
                "ref_fasta": ("STRING", {"default": ""}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "threads": ("INT", {"default": 4, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, ref_fasta, read2="", threads=4, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        check_input_format(ref_fasta, "ref_fasta", _FASTA)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        refs = discover_files(ref_fasta, "ref_fasta", _FASTA)
        exe = require_tool("bbsplit.sh", "bbmap")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BBSplit")

        def one(sample):
            sid, fwd, rev = sample
            work = out / sid
            work.mkdir(parents=True, exist_ok=True)
            o1 = work / f"{sid}.clean.R1.fastq.gz"
            o2 = (work / f"{sid}.clean.R2.fastq.gz") if rev else None
            stats = work / f"{sid}.refstats.txt"
            argv = [exe, f"in1={fwd}", f"ref={','.join(map(str, refs))}", f"outu1={o1}",
                    f"basename={work / f'{sid}.%.fq.gz'}", f"refstats={stats}", f"threads={threads}"]
            if rev:
                argv += [f"in2={rev}", f"outu2={o2}"]
            argv += extra
            run_checked_command(argv, out, "bbsplit.sh", sid=sid, expected=[o1, o2, stats], cwd=work)
            return str(o1), (str(o2) if o2 else ""), str(stats)

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


class BBRepair:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Read Preprocessing"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("read1", "read2", "singletons")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "read1": ("STRING", {"default": ""}),
            },
            "optional": {
                "read2": ("STRING", {"default": ""}),
                "repair_order": ("BOOLEAN", {"default": True}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(self, read1, read2="", repair_order=True, max_parallel=1, output_dir="", extra_command=""):
        check_input_format(read1, "read1", _FASTQ)
        check_input_format(read2, "read2", _FASTQ)
        samples = resolve_paired_inputs(read1, read2, "read1", "read2", _FASTQ)
        exe = require_tool("repair.sh", "bbmap")
        extra = safe_extra_tokens(extra_command)
        out = resolve_output_dir(output_dir, "BBRepair")

        def _read_lines_resilient(src: Path) -> tuple[list[str], bool]:
            had_truncation = False
            raw = src.read_bytes()
            if src.name.lower().endswith(".gz"):
                import zlib

                dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
                chunks = []
                for pos in range(0, len(raw), 65536):
                    try:
                        chunks.append(dec.decompress(raw[pos : pos + 65536]))
                    except zlib.error:
                        had_truncation = True
                        break
                try:
                    chunks.append(dec.flush())
                except zlib.error:
                    had_truncation = True
                if not dec.eof:
                    had_truncation = True
                text = b"".join(chunks).decode("utf-8", errors="replace")
            else:
                text = raw.decode("utf-8", errors="replace")
            return text.splitlines(), had_truncation

        def _maybe_sanitize_fastq(src: Path, dest: Path) -> Path:
            lines, had_truncation = _read_lines_resilient(src)
            needs_clean = had_truncation or (len(lines) % 4 != 0)
            if not needs_clean:
                for idx in range(0, len(lines), 4):
                    h, s, p, q = lines[idx : idx + 4]
                    if not h.startswith("@") or not p.startswith("+") or not s or len(s) != len(q):
                        needs_clean = True
                        break
            if not needs_clean:
                return src
            clean: list[str] = []
            i = 0
            n = len(lines)
            while i < n:
                ln = lines[i].strip()
                if not ln or not ln.startswith("@"):
                    i += 1
                    continue
                if i + 3 < n:
                    seq = lines[i + 1].strip()
                    plus = lines[i + 2].strip()
                    qual = lines[i + 3].strip()
                    if plus.startswith("+") and seq and len(seq) == len(qual):
                        clean.extend((ln, seq, plus, qual))
                        i += 4
                        continue
                i += 1
            dest.write_text("\n".join(clean) + ("\n" if clean else ""), encoding="utf-8")
            return dest

        def one(sample):
            sid, fwd, rev = sample
            if rev is None:
                raise ValueError(f"read2: BBRepair requires paired-end reads for {sid}")
            clean_fwd = _maybe_sanitize_fastq(fwd, out / f"{sid}.preclean.R1.fastq")
            clean_rev = _maybe_sanitize_fastq(rev, out / f"{sid}.preclean.R2.fastq")
            o1 = out / f"{sid}.repaired.R1.fastq.gz"
            o2 = out / f"{sid}.repaired.R2.fastq.gz"
            singletons = out / f"{sid}.singletons.fastq.gz"
            argv = [exe, f"in1={clean_fwd}", f"in2={clean_rev}", f"out1={o1}", f"out2={o2}",
                    f"outs={singletons}", f"repair={'t' if repair_order else 'f'}"]
            if not any(tok.startswith("tossbrokenreads=") for tok in extra):
                argv.append("tossbrokenreads=t")
            if not any(tok.startswith("-Xmx") for tok in extra):
                argv.append("-Xmx4g")
            argv += extra
            run_checked_command(argv, out, "repair.sh", sid=sid, expected=[o1, o2])
            return str(o1), str(o2), (str(singletons) if singletons.exists() else "")

        rows = run_per_sample(one, samples, max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


NODE_CLASS_MAPPINGS = {"BBDuk": BBDuk, "BBSplit": BBSplit, "BBRepair": BBRepair}
NODE_DISPLAY_NAME_MAPPINGS = {
    "BBDuk": "BBTools BBDuk: Adapter & Quality Trim",
    "BBSplit": "BBTools BBSplit: Contaminant Split",
    "BBRepair": "BBTools Repair: Fix Paired FASTQ",
}
