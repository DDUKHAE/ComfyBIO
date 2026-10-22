"""Common utilities for bioinformatics nodes: sample discovery and batch processing."""

import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Optional, Tuple

try:
    from bioflow.runtime.command_runner import resolve_tool_environment
except ImportError:
    import sys
    sys.path.append(str(Path(__file__).resolve().parents[2] / "engine" / "src"))
    from bioflow.runtime.command_runner import resolve_tool_environment


def check_input_format(value, port, extensions):
    """Check literal files only; discovery handles directories and missing paths."""
    for raw in str(value).split(','):
        if not raw.strip():
            continue
        path = Path(raw.strip()).expanduser().resolve()
        if path.is_file() and not path.name.lower().endswith(extensions):
            raise ValueError(f'{port}: unsupported file {path}; allowed extensions: {", ".join(extensions)}')


def find_tool(name: str) -> Optional[str]:
    """Like shutil.which, but the installed Conda env comes first.

    Order: COMFYBIO_TOOL_PATH, the tool's domain env, any other env, then PATH.
    """
    try:
        return resolve_tool_environment(name)[1]
    except (FileNotFoundError, EnvironmentError):
        return None


def run_tool(argv, **kwargs):
    """subprocess.run with the tool's own bin dir first on PATH, so helpers it calls
    (e.g. RSEM -> STAR, Rscript -> R) come from the same env."""
    if argv and os.path.isabs(str(argv[0])):
        env = dict(kwargs.pop("env", None) or os.environ)
        env["PATH"] = os.path.dirname(str(argv[0])) + os.pathsep + env.get("PATH", "")
        kwargs["env"] = env
    return subprocess.run(argv, **kwargs)


def _clean_stem(filename: str) -> str:
    stem = filename
    for ext in (".fastq.gz", ".fq.gz", ".fastq", ".fq", ".bam", ".sam", ".cram"):
        if stem.lower().endswith(ext):
            stem = stem[:-len(ext)]
            break
    for sfx in ("_val_1", "_val_2", "_R1", "_R2", "_1", "_2", ".1", ".2", "-R1", "-R2"):
        if stem.endswith(sfx):
            stem = stem[:-len(sfx)]
            break
    return stem


def record_command(out_dir, argv) -> None:
    """Append the exact argv and resolved executable to <out_dir>/commands.jsonl (rerun diffing)."""
    argv = [str(a) for a in argv]
    exe = shutil.which(argv[0]) or argv[0]
    with open(Path(out_dir) / "commands.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": argv, "executable": os.path.realpath(exe)}) + "\n")


def run_per_sample(fn, samples, max_parallel: int = 1) -> list:
    """fn(sample) for every sample, at most max_parallel at once; results keep input order.

    Each call spends its time in an external tool process, so threads are enough. On the first
    failure no further sample starts; samples already running finish, then the error is raised.
    """
    samples = list(samples)
    if max_parallel <= 1 or len(samples) <= 1:
        return [fn(s) for s in samples]
    with ThreadPoolExecutor(max_workers=max_parallel) as pool:
        futures = [pool.submit(fn, s) for s in samples]
        for done in as_completed(futures):
            if done.exception() is not None:
                for f in futures:
                    f.cancel()
                raise done.exception()
        return [f.result() for f in futures]


def split_paths(value: str) -> List[Path]:
    """Batch ports carry comma-joined paths; returns them resolved, empties dropped."""
    return [Path(x.strip()).expanduser().resolve() for x in str(value).split(",") if x.strip()]


def sample_name(path: Path) -> str:
    """Sample id of a per-sample file: the part of its name before the first '.' (<sample_id>.<content>.<ext>).

    Tools that fix the output name (STAR's Aligned.*.bam) write under <sample_id>/ instead; use that folder.
    """
    if path.name.startswith("Aligned."):
        return path.parent.name
    return path.name.split(".", 1)[0]


def discover_samples(fwd_input: str, rev_input: str = "") -> List[Tuple[str, Path, Optional[Path]]]:
    """Discover sample file pairs or single files from a file path, directory path, or comma-separated paths.

    Returns:
        List of (sample_id, fwd_path, rev_path_or_None)
    """
    fwd_raw = str(fwd_input).strip()
    rev_raw = str(rev_input).strip() if rev_input else ""
    if not fwd_raw:
        raise ValueError("Input reads / file path cannot be empty")

    # 1. Comma-separated list of files or directories
    if "," in fwd_raw:
        fwds = [Path(x.strip()).expanduser().resolve() for x in fwd_raw.split(",") if x.strip()]
        revs = [Path(x.strip()).expanduser().resolve() for x in rev_raw.split(",") if x.strip()] if rev_raw else []
        if rev_raw and len(revs) != len(fwds):
            raise ValueError(f"Mismatched forward ({len(fwds)}) and reverse ({len(revs)}) file counts.")
        samples = []
        for idx, f in enumerate(fwds):
            if not f.is_file() and not f.is_dir():
                raise FileNotFoundError(f"Input path not found: {f}")
            if f.is_dir():
                sub = discover_samples(str(f), str(revs[idx]) if idx < len(revs) else "")
                samples.extend(sub)
                continue
            r = revs[idx] if idx < len(revs) else None
            if r is not None and not r.is_file():
                raise FileNotFoundError(f"Reverse mate file not found: {r}")
            stem = _clean_stem(f.name)
            samples.append((stem, f, r))
        return samples

    fwd_path = Path(fwd_raw).expanduser().resolve()
    rev_path = Path(rev_raw).expanduser().resolve() if rev_raw else None

    # 2. Single file input
    if fwd_path.is_file():
        if rev_raw:
            if not rev_path.is_file():
                raise FileNotFoundError(f"Reverse mate file not found: {rev_path}")
        stem = _clean_stem(fwd_path.name)
        return [(stem, fwd_path, rev_path)]

    # 3. Directory input
    if not fwd_path.exists():
        raise FileNotFoundError(f"Forward input file or directory not found: {fwd_path}")
    if not fwd_path.is_dir():
        raise FileNotFoundError(f"Input path is neither a file nor a directory: {fwd_path}")
    if rev_raw and not rev_path.is_dir():
        raise FileNotFoundError(f"Reverse input directory not found: {rev_path}")

    exts = (".fastq.gz", ".fq.gz", ".fastq", ".fq", ".bam", ".sam", ".cram")
    all_files = sorted([p for p in fwd_path.rglob("*") if p.is_file() and any(p.name.lower().endswith(e) for e in exts)])

    if not all_files:
        raise FileNotFoundError(f"No sequencing files (FASTQ/BAM/SAM) found in directory: {fwd_path}")

    r1_pattern = re.compile(r"^(.*?)(?:[._-](?:R1|1|val_1))([._-][^._-]+)*(\.fastq.*|\.fq.*)$", re.IGNORECASE)
    r2_pattern = re.compile(r"^(.*?)(?:[._-](?:R2|2|val_2))([._-][^._-]+)*(\.fastq.*|\.fq.*)$", re.IGNORECASE)

    r1_map = {}
    r2_map = {}
    unpaired = []

    for f in all_files:
        name = f.name
        m1 = r1_pattern.match(name)
        m2 = r2_pattern.match(name)
        if m1 and not m2:
            key = m1.group(1)
            r1_map[key] = f
        elif m2 and not m1:
            key = m2.group(1)
            r2_map[key] = f
        else:
            unpaired.append(f)

    samples = []
    for key, fwd_f in r1_map.items():
        if key in r2_map:
            samples.append((key, fwd_f, r2_map[key]))
        else:
            samples.append((key, fwd_f, None))

    unmatched_r2 = [f for k, f in r2_map.items() if k not in r1_map]
    for f in unpaired + unmatched_r2:
        stem = _clean_stem(f.name)
        samples.append((stem, f, None))

    samples.sort(key=lambda s: s[0])
    return samples
