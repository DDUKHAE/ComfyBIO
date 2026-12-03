import hashlib
import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RuntimeArtifact:
    artifact_id: str
    artifact_type: str
    path: Path
    producer_stage_id: str


def write_text_artifact(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def ensure_dir_artifact(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_project_root() -> Path:
    """Return the repository root directory."""
    if "COMFYBIO_ROOT" in os.environ:
        return Path(os.environ["COMFYBIO_ROOT"]).resolve()
    # Fallback to repository root relative to this file
    return Path(__file__).resolve().parents[4]


_REPO_DATA_PATH_RE = re.compile(r"^(?:\./)?(?:custom_nodes/[^/]+/)?(data/.+)$")


def resolve_input_path(path_str: str) -> Path:
    """Resolve an input file or directory path against the project root if relative."""
    raw = str(path_str).strip()
    p = Path(raw).expanduser()
    if p.is_absolute():
        return p.resolve()
    cwd_candidate = Path.cwd() / p
    if cwd_candidate.exists():
        return cwd_candidate.resolve()
    root = get_project_root()
    root_candidate = root / p
    if root_candidate.exists():
        return root_candidate.resolve()
    m = _REPO_DATA_PATH_RE.match(raw)
    if m:
        data_candidate = root / m.group(1)
        if data_candidate.exists() or (raw.startswith(("custom_nodes/", "./custom_nodes/")) and (root / "data").is_dir()):
            return data_candidate.resolve()
    return root_candidate.resolve()


COMMON_BIO_EXTENSIONS = {
    ".fa", ".fasta", ".fna", ".fastq", ".fq", ".gz", ".bam", ".sam", ".cram",
    ".vcf", ".bcf", ".gff", ".gtf", ".bed", ".narrowpeak", ".broadpeak",
    ".tsv", ".csv", ".txt", ".json", ".h5ad", ".sf", ".h5", ".loom",
    ".tab", ".counts", ".matrix", ".mtx", ".sh", ".html", ".log",
}


def is_probable_path(p_str: str) -> bool:
    """Determine if a string represents a file or directory path."""
    if not p_str or len(p_str) > 4096:
        return False
    # Numeric decimals like ".05" or CLI flag strings with spaces are scalars unless existing on disk.
    if p_str.startswith("."):
        if len(p_str) > 1 and p_str[1:].isdigit():
            return False
        if not ("/" in p_str or "\\" in p_str):
            return (Path.cwd() / p_str).exists() or Path(p_str).suffix.lower() in COMMON_BIO_EXTENSIONS
        return True
    if any(sep in p_str for sep in ("/", "\\")):
        if " " in p_str and not (Path.cwd() / p_str).exists() and not resolve_input_path(p_str).exists():
            return False
        return True
    p = Path(p_str)
    if p.suffix.lower() in COMMON_BIO_EXTENSIONS:
        return True
    try:
        if (Path.cwd() / p_str).exists():
            return True
        if resolve_input_path(p_str).exists():
            return True
    except Exception:
        pass
    return False


# Upper bound on the number of files hashed per directory input. Directory scans that
# reach this ceiling cannot prove the inputs are unchanged, so they force re-execution.
MAX_DIR_SCAN_FILES = 20000
HYBRID_FULL_HASH_MAX_BYTES = 50 * 1024 * 1024
HYBRID_SAMPLE_BYTES = 64 * 1024
NON_AFFECTING_KEYS = frozenset({"threads", "max_parallel"})
CACHE_META_FILES = frozenset({".comfybio_cache.json", ".comfybio_batch_state.json"})
CACHE_IGNORE_SUFFIXES = (".summary.json", ".summary.txt", ".comfybio_preview.svg", ".comfybio_preview.png")


def hybrid_file_hash(
    path: Path,
    *,
    full_threshold: int = HYBRID_FULL_HASH_MAX_BYTES,
    sample_bytes: int = HYBRID_SAMPLE_BYTES,
) -> str:
    """Return a hybrid content digest: full SHA-256 up to threshold, else size + head/mid/tail samples."""
    st = path.stat()
    size = st.st_size
    hasher = hashlib.sha256()
    hasher.update(f"size:{size}:".encode("utf-8"))
    with path.open("rb") as fh:
        if size <= full_threshold:
            while True:
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                hasher.update(chunk)
            return f"full:{hasher.hexdigest()}"
        read_len = min(sample_bytes, size)
        hasher.update(b"head:")
        fh.seek(0)
        hasher.update(fh.read(read_len))
        hasher.update(b"mid:")
        fh.seek(max(0, (size - read_len) // 2))
        hasher.update(fh.read(read_len))
        hasher.update(b"tail:")
        fh.seek(max(0, size - read_len))
        hasher.update(fh.read(read_len))
        return f"sample:{hasher.hexdigest()}"


def hybrid_dir_hash(
    path: Path,
    *,
    ignore_names: frozenset[str] = CACHE_META_FILES,
    ignore_suffixes: tuple[str, ...] = (),
    max_files: int | None = None,
) -> tuple[int, str, bool]:
    """Recursively hash files in *path* via hybrid_file_hash, returning (file_count, hexdigest, truncated)."""
    limit = MAX_DIR_SCAN_FILES if max_files is None else max_files
    hasher = hashlib.sha256()
    file_count = 0
    truncated = False
    for child in sorted(path.rglob("*")):
        if not child.is_file():
            continue
        if child.name in ignore_names or (ignore_suffixes and child.name.endswith(ignore_suffixes)):
            continue
        rel = child.relative_to(path)
        hasher.update(f"f:{rel}:{hybrid_file_hash(child)};".encode("utf-8"))
        file_count += 1
        if file_count >= limit:
            truncated = True
            break
    return file_count, hasher.hexdigest(), truncated


def compute_input_fingerprint(
    *args: Any,
    ignore_keys: tuple[str, ...] | frozenset[str] = NON_AFFECTING_KEYS,
    **kwargs: Any,
) -> str:
    """Compute a deterministic input fingerprint for ComfyUI IS_CHANGED & disk caching.

    Uses hybrid content hashing (independent of file mtime) for files and directories,
    ignoring keys in *ignore_keys* (by default ``threads`` and ``max_parallel``).
    If any referenced input file is missing or a directory scan hits MAX_DIR_SCAN_FILES,
    returns a randomized digest to force re-execution.
    """
    hasher = hashlib.sha256()
    ignored = frozenset(ignore_keys)

    def process_item(key: str, val: Any):
        if val is None:
            hasher.update(f"{key}:None;".encode("utf-8"))
            return

        if isinstance(val, (int, float, bool)):
            hasher.update(f"{key}:{type(val).__name__}:{val};".encode("utf-8"))
            return

        if isinstance(val, str):
            val_str = val.strip()
            if key in ("extra_command", "design_formula", "gene_sets", "filter_expression"):
                hasher.update(f"{key}:str:{val_str};".encode("utf-8"))
                return
            # Check if this string looks like a path or comma-separated list of paths
            tokens = [p.strip() for p in val_str.split(",") if p.strip()]
            if tokens and all(is_probable_path(t) for t in tokens):
                for p_str in tokens:
                    try:
                        resolved = (Path.cwd() / p_str).resolve() if (Path.cwd() / p_str).exists() else resolve_input_path(p_str)
                        if resolved.is_file():
                            hasher.update(f"{key}:file:{resolved.name}:{hybrid_file_hash(resolved)};".encode("utf-8"))
                        elif resolved.is_dir():
                            file_count, dhash, truncated = hybrid_dir_hash(
                                resolved,
                                ignore_names=CACHE_META_FILES,
                                ignore_suffixes=CACHE_IGNORE_SUFFIXES,
                                max_files=MAX_DIR_SCAN_FILES,
                            )
                            hasher.update(f"{key}:dir:{resolved.name}:{file_count}:{dhash};".encode("utf-8"))
                            if truncated:
                                hasher.update(
                                    f"{key}:dir_scan_truncated:{resolved}:{os.urandom(8).hex()};".encode("utf-8")
                                )
                        else:
                            # Missing file: mark non-existent to avoid false caching
                            hasher.update(f"{key}:missing:{p_str}:{os.urandom(8).hex()};".encode("utf-8"))
                    except Exception:
                        hasher.update(f"{key}:error:{p_str}:{os.urandom(8).hex()};".encode("utf-8"))
                return

            hasher.update(f"{key}:str:{val_str};".encode("utf-8"))
            return

        if isinstance(val, (list, tuple, set)):
            for i, elem in enumerate(val):
                process_item(f"{key}[{i}]", elem)
            return

        if isinstance(val, dict):
            for k, v in sorted(val.items()):
                process_item(f"{key}.{k}", v)
            return

        hasher.update(f"{key}:{repr(val)};".encode("utf-8"))

    for idx, arg in enumerate(args):
        process_item(f"arg_{idx}", arg)

    for k, v in sorted(kwargs.items()):
        if k in ignored:
            continue
        process_item(k, v)

    return hasher.hexdigest()


def _safe_rel_segment(value: str, label: str) -> str:
    seg = value.strip()
    if not seg:
        return ""
    if ".." in Path(seg).parts or "/" in seg or "\\" in seg:
        raise ValueError(f"{label}: invalid path segment {value!r}")
    return seg


def get_run_output_dir(base_dir: str | Path, node_name: str, sample_id: str = "", run_id: str = "") -> Path:
    """Construct an isolated output directory path: base / [run_id] / node_name / [sample_id]."""
    out = Path(base_dir).expanduser().resolve()
    safe_run = _safe_rel_segment(run_id, "run_id")
    safe_node = _safe_rel_segment(node_name, "node_name")
    safe_sample = _safe_rel_segment(sample_id, "sample_id")
    if safe_run:
        out = out / safe_run
    out = out / safe_node
    if safe_sample:
        out = out / safe_sample
    out.mkdir(parents=True, exist_ok=True)
    return out


def validate_artifact(
    path: Path | str,
    artifact_type: str,
    allow_empty: bool = False,
) -> tuple[bool, str]:
    """Validate that an output artifact exists and meets type-specific integrity criteria.

    Distinguishes legitimate biological empty results (e.g. 0 significant DEGs) from process failures.
    Returns (is_valid, reason).
    """
    p = Path(path).resolve()
    if not p.exists():
        return False, f"Artifact does not exist: {p}"

    if p.is_dir():
        children = list(p.iterdir())
        if not children and not allow_empty:
            return False, f"Directory artifact is empty: {p}"
        return True, "Valid directory artifact"

    size = p.stat().st_size

    if size == 0:
        if allow_empty:
            return True, f"Empty artifact allowed: {p}"
        if artifact_type == "deg_csv" or artifact_type == "deg_table":
            return False, f"DEG table is 0 bytes (missing header): {p}"
        if artifact_type == "fastq":
            return False, f"FASTQ file is 0 bytes: {p}"
        return False, f"Artifact is 0 bytes: {p}"

    # Type-specific validation
    if artifact_type in ("deg_csv", "deg_table"):
        # Check if CSV/TSV has header and validate column structure
        try:
            with open(p, "r", encoding="utf-8") as f:
                header = f.readline().strip()
            if not header:
                return False, f"DEG table has empty header: {p}"
            # Even if row count == 0 (no DEGs), having a valid header is a valid biological empty result!
            return True, "Valid DEG table artifact"
        except Exception as e:
            return False, f"Failed to parse DEG table: {e}"

    if artifact_type == "fastq":
        # Check if file has data
        return True, "Valid FASTQ artifact"

    return True, "Valid artifact"


