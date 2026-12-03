"""Pure-Python backend services backing ComfyBIO REST endpoints (Phase 3 & UX APIs)."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Optional

from bioflow.runtime import command_runner
try:
    from .bio_types import (
        BIO_ALIGNMENT,
        BIO_ANNOTATION,
        BIO_DIR,
        BIO_FASTA,
        BIO_FASTQ,
        BIO_H5AD,
        BIO_MATRIX,
        BIO_METADATA,
        BIO_TRACK,
        BIO_VCF,
    )
    from .common import discover_samples, get_default_output_root
    from .inputs.reference import load_reference_catalog
except (ImportError, ValueError):
    from nodes.bio_types import (
        BIO_ALIGNMENT,
        BIO_ANNOTATION,
        BIO_DIR,
        BIO_FASTA,
        BIO_FASTQ,
        BIO_H5AD,
        BIO_MATRIX,
        BIO_METADATA,
        BIO_TRACK,
        BIO_VCF,
    )
    from nodes.common import discover_samples, get_default_output_root
    from nodes.inputs.reference import load_reference_catalog

ROOT_DIR = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = ROOT_DIR / "workflows"
DATA_DIR = ROOT_DIR / "data"

_FORBIDDEN_DOTDIRS = frozenset({".ssh", ".gnupg", ".aws", ".kube", ".docker", ".git", ".env"})
_ENV_INSTALL_LOCK = threading.Lock()
_ACTIVE_ENV_INSTALLS: dict[str, dict[str, Any]] = {}

_EXT_BIO_MAP: list[tuple[tuple[str, ...], str]] = [
    ((".fastq.gz", ".fq.gz", ".fastq", ".fq"), BIO_FASTQ),
    ((".bam", ".sam", ".cram", ".paf"), BIO_ALIGNMENT),
    ((".vcf.gz", ".vcf", ".bcf"), BIO_VCF),
    ((".fasta.gz", ".fa.gz", ".fasta", ".fa", ".fna", ".faa", ".gfa"), BIO_FASTA),
    ((".gtf.gz", ".gtf", ".gff", ".gff3", ".bed", ".narrowPeak", ".broadPeak", ".nwk", ".treefile"), BIO_ANNOTATION),
    ((".h5ad",), BIO_H5AD),
    ((".bw", ".bigwig", ".bedgraph", ".bg", ".cool", ".mcool"), BIO_TRACK),
    ((".csv", ".tsv", ".txt", ".sf", ".rds", ".tab"), BIO_MATRIX),
]


def _classify_file_bio_type(name: str) -> str:
    low = name.lower()
    for exts, btype in _EXT_BIO_MAP:
        if any(low.endswith(ext) for ext in exts):
            return btype
    return "STRING"


def _allowed_browse_roots() -> list[Path]:
    """Return canonical resolved root directories permitted in file browser endpoints."""
    cands: list[Path] = [
        DATA_DIR,
        get_default_output_root(),
        get_default_output_root().parent / "input",
        Path.home(),
    ]
    extra = os.environ.get("COMFYBIO_BROWSE_ROOTS", "").strip()
    if extra:
        for tok in extra.split(os.pathsep):
            if tok.strip():
                cands.append(Path(tok.strip()).expanduser())
    roots: list[Path] = []
    seen: set[Path] = set()
    for c in cands:
        try:
            r = c.expanduser().resolve()
        except OSError:
            continue
        if r.exists() and r.is_dir() and r not in seen:
            seen.add(r)
            roots.append(r)
    return roots


def validate_browse_path(raw_path: str) -> Path:
    """Validate *raw_path* stays inside allowed browse roots and blocks sensitive hidden dotfiles."""
    raw = (raw_path or "").strip()
    if not raw:
        return _allowed_browse_roots()[0] if _allowed_browse_roots() else DATA_DIR
    if ".." in Path(raw).parts:
        raise PermissionError("Path traversal ('..') is forbidden")
    try:
        resolved = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise PermissionError(f"Invalid path: {exc}") from exc

    for part in resolved.parts:
        if part in _FORBIDDEN_DOTDIRS or (part.startswith(".") and part not in (".", "..")):
            # Allow ComfyBIO internal folders only under default data/output if non-sensitive? No: block hidden dotfiles uniformly!
            raise PermissionError(f"Access to hidden/restricted path component {part!r} is forbidden")

    roots = _allowed_browse_roots()
    if not any(resolved == rt or resolved.is_relative_to(rt) for rt in roots):
        raise PermissionError(f"Path {resolved} is outside allowed browse roots")
    return resolved


def get_fs_roots_payload() -> dict[str, Any]:
    out = []
    for r in _allowed_browse_roots():
        try:
            usage = shutil.disk_usage(r)
            free_gb = round(usage.free / (1024**3), 1)
            total_gb = round(usage.total / (1024**3), 1)
        except OSError:
            free_gb = total_gb = 0.0
        label = r.name or str(r)
        if r == DATA_DIR:
            label = "ComfyBIO/data"
        elif r == get_default_output_root():
            label = "ComfyUI/output"
        elif r == Path.home().resolve():
            label = f"Home ({r.name})"
        out.append({"label": label, "path": str(r), "free_gb": free_gb, "total_gb": total_gb})
    return {"roots": out}


def list_fs_directory(raw_path: str, exts: str = "", include_dirs: bool = True) -> dict[str, Any]:
    target = validate_browse_path(raw_path)
    if not target.exists():
        raise FileNotFoundError(f"Directory not found: {target}")
    if not target.is_dir():
        raise NotADirectoryError(f"Not a directory: {target}")

    ext_filter = tuple(
        ("." + x.strip().lstrip(".").lower()) for x in (exts or "").split(",") if x.strip()
    )
    dirs: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if child.name.startswith("."):
            continue
        try:
            st = child.stat()
        except OSError:
            continue
        if child.is_dir():
            if include_dirs:
                dirs.append(
                    {
                        "name": child.name,
                        "path": str(child),
                        "is_dir": True,
                        "mtime": round(st.st_mtime, 1),
                        "bio_type": BIO_DIR,
                    }
                )
        elif child.is_file():
            low = child.name.lower()
            if ext_filter and not any(low.endswith(ext) for ext in ext_filter):
                continue
            files.append(
                {
                    "name": child.name,
                    "path": str(child),
                    "is_dir": False,
                    "size": st.st_size,
                    "mtime": round(st.st_mtime, 1),
                    "bio_type": _classify_file_bio_type(child.name),
                }
            )

    fastq_summary = ""
    if any(f["bio_type"] == BIO_FASTQ for f in files):
        try:
            samples = discover_samples(str(target), lane_mode="separate")
            n_pe = sum(1 for _, _, rev in samples if rev is not None)
            n_se = sum(1 for _, _, rev in samples if rev is None)
            fastq_summary = f"{len(samples)} FASTQ sample(s) detected ({n_pe} paired-end, {n_se} single-end)"
        except Exception as exc:
            fastq_summary = str(exc)

    parent_path = str(target.parent) if any(
        target.parent == rt or target.parent.is_relative_to(rt) for rt in _allowed_browse_roots()
    ) else ""

    return {
        "path": str(target),
        "parent": parent_path,
        "entries": dirs + files,
        "fastq_summary": fastq_summary,
    }


def scan_fs_samples(raw_path: str, lane_mode: str = "merge") -> dict[str, Any]:
    target = validate_browse_path(raw_path)
    if not target.exists():
        raise FileNotFoundError(f"Directory not found: {target}")
    eff_mode = "separate" if lane_mode not in ("merge", "separate") else lane_mode
    samples = discover_samples(
        str(target),
        lane_mode=eff_mode if eff_mode == "separate" else "separate",
    )
    rows = [
        {"sample": sid, "fastq_1": str(r1), "fastq_2": str(r2) if r2 else "", "condition": "unknown"}
        for sid, r1, r2 in samples
    ]
    return {"path": str(target), "lane_mode": eff_mode, "samples": rows}


def list_workflows_catalog() -> dict[str, Any]:
    conda_base = command_runner.get_conda_base()
    items: list[dict[str, Any]] = []
    for wf_file in sorted(WORKFLOWS_DIR.glob("nfcore_*.json")):
        try:
            data = json.loads(wf_file.read_text(encoding="utf-8"))
        except Exception:
            continue
        meta = (data.get("extra") or {}).get("comfybio") or {}
        env_name = str(meta.get("conda_env") or "")
        env_ready = bool(
            conda_base
            and env_name
            and command_runner._env_looks_installed(conda_base / "envs" / env_name)
        )
        branch = str(meta.get("test_dataset_branch") or wf_file.stem.removeprefix("nfcore_"))
        data_dir = DATA_DIR / f"nf_core_{branch}"
        items.append(
            {
                "name": wf_file.stem,
                "filename": wf_file.name,
                "title": (data.get("extra") or {}).get("comfybio_case_study") or wf_file.stem,
                "domain": meta.get("domain") or "Other",
                "nfcore_pipeline": meta.get("nfcore_pipeline") or wf_file.stem,
                "node_count": len(data.get("nodes") or []),
                "link_count": len(data.get("links") or []),
                "conda_env": env_name,
                "env_ready": env_ready,
                "test_data_ready": data_dir.is_dir(),
            }
        )
    return {"workflows": items}


def load_workflow_payload(name: str) -> dict[str, Any]:
    clean = (name or "").strip()
    if not clean or "/" in clean or "\\" in clean or ".." in clean or not re.fullmatch(r"[A-Za-z0-9._-]+", clean):
        raise ValueError(f"Invalid workflow name: {name!r}")
    fname = clean if clean.endswith(".json") else f"{clean}.json"
    path = (WORKFLOWS_DIR / fname).resolve()
    if not path.is_relative_to(WORKFLOWS_DIR.resolve()) or not path.is_file():
        raise FileNotFoundError(f"Workflow not found: {fname}")
    return json.loads(path.read_text(encoding="utf-8"))


def list_envs_status_payload() -> dict[str, Any]:
    conda_base = command_runner.get_conda_base()
    spec_dir = command_runner.ENV_SPEC_DIR
    envs_out: list[dict[str, Any]] = []
    if spec_dir.is_dir():
        for spec in sorted(spec_dir.glob("*.yaml")):
            env_name = spec.stem
            env_dir = (conda_base / "envs" / env_name) if conda_base else None
            installed = bool(env_dir and command_runner._env_looks_installed(env_dir))
            active_info = _ACTIVE_ENV_INSTALLS.get(env_name)
            envs_out.append(
                {
                    "env_name": env_name,
                    "spec_file": spec.name,
                    "installed": installed,
                    "env_path": str(env_dir) if installed else "",
                    "installing": bool(active_info and active_info.get("status") == "running"),
                    "last_status": active_info.get("status") if active_info else ("ready" if installed else "not_installed"),
                }
            )
    return {
        "conda_base": str(conda_base) if conda_base else "",
        "envs": envs_out,
    }


def start_env_install_async(env_name: str) -> dict[str, Any]:
    clean = (env_name or "").strip()
    if not clean or not re.fullmatch(r"[A-Za-z0-9._-]+", clean):
        raise ValueError(f"Invalid environment name: {env_name!r}")
    spec = command_runner.ENV_SPEC_DIR / f"{clean}.yaml"
    if not spec.is_file():
        raise FileNotFoundError(f"Environment spec not found: {clean}.yaml")
    conda_base = command_runner.get_conda_base()
    if conda_base is None:
        raise RuntimeError("No Conda/Mamba installation found on this machine")

    with _ENV_INSTALL_LOCK:
        cur = _ACTIVE_ENV_INSTALLS.get(clean)
        if cur and cur.get("status") == "running":
            return {"ok": True, "env_name": clean, "status": "already_running"}
        state = {"status": "running", "started_at": time.time(), "error": ""}
        _ACTIVE_ENV_INSTALLS[clean] = state

    def _worker():
        try:
            prev = os.environ.get("COMFYBIO_CREATE_ENVS")
            os.environ["COMFYBIO_CREATE_ENVS"] = "1"
            try:
                command_runner.ensure_env(clean, conda_base)
            finally:
                if prev is None:
                    os.environ.pop("COMFYBIO_CREATE_ENVS", None)
                else:
                    os.environ["COMFYBIO_CREATE_ENVS"] = prev
            state["status"] = "done"
        except Exception as exc:
            state["status"] = "failed"
            state["error"] = str(exc)

    t = threading.Thread(target=_worker, name=f"comfybio-env-{clean}", daemon=True)
    t.start()
    return {"ok": True, "env_name": clean, "status": "started"}


def remove_conda_env(env_name: str, confirm_name: str) -> dict[str, Any]:
    clean = (env_name or "").strip()
    if not clean or not re.fullmatch(r"[A-Za-z0-9._-]+", clean):
        raise ValueError(f"Invalid env name: {env_name!r}")
    if confirm_name != clean:
        raise PermissionError("Confirmation name must match env_name exactly")
    conda_base = command_runner.get_conda_base()
    if conda_base is None:
        raise RuntimeError("No Conda installation found")
    envs_root = (conda_base / "envs").resolve()
    target = (envs_root / clean).resolve()
    if not target.is_relative_to(envs_root) or target == envs_root:
        raise PermissionError("Invalid Conda env prefix")
    if not target.exists():
        raise FileNotFoundError(f"Conda environment not installed: {clean}")
    shutil.rmtree(target)
    return {"ok": True, "removed": clean}


_REF_DL_LOCK = threading.Lock()
_ACTIVE_REF_DOWNLOADS: dict[str, dict[str, Any]] = {}


def start_reference_download(ref_id: str) -> dict[str, Any]:
    """Download a curated catalog reference dataset to data/references/<slug>/ asynchronously."""
    target_entry = None
    for r in load_reference_catalog():
        if r.get("id") == ref_id:
            target_entry = r
            break
    if target_entry is None:
        raise KeyError(f"Reference preset not found in catalog: {ref_id!r}")
    urls = {k: str(v) for k, v in (target_entry.get("urls") or {}).items() if v}
    if not urls:
        return {"ok": True, "id": ref_id, "status": "bundled_locally"}

    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", ref_id).strip("._-") or "ref"
    dest_dir = DATA_DIR / "references" / slug
    dest_dir.mkdir(parents=True, exist_ok=True)
    with _REF_DL_LOCK:
        cur = _ACTIVE_REF_DOWNLOADS.get(ref_id)
        if cur and cur.get("status") == "running":
            return {"ok": True, "id": ref_id, "status": "already_running", "dest_dir": str(dest_dir)}
        state = {"status": "running", "dest_dir": str(dest_dir), "files": {}, "error": ""}
        _ACTIVE_REF_DOWNLOADS[ref_id] = state

    def _worker():
        import urllib.request

        try:
            for key, url in urls.items():
                fname = Path(url.split("?", 1)[0]).name or f"{key}.dat"
                fpath = dest_dir / fname
                urllib.request.urlretrieve(url, fpath)
                state["files"][key] = str(fpath)
            state["status"] = "done"
        except Exception as exc:
            state["status"] = "failed"
            state["error"] = str(exc)

    threading.Thread(target=_worker, name=f"comfybio-ref-{slug}", daemon=True).start()
    return {"ok": True, "id": ref_id, "status": "started", "dest_dir": str(dest_dir)}


def list_references_payload() -> dict[str, Any]:
    refs = load_reference_catalog()
    out = []
    for r in refs:
        rec = dict(r)
        fa = str(rec.get("genome_fasta") or "").strip()
        resolved = (ROOT_DIR.parents[1] / fa) if fa.startswith("custom_nodes/ComfyBIO/") else (DATA_DIR / fa if fa else None)
        rec["local_available"] = bool(resolved and resolved.exists())
        dl_state = _ACTIVE_REF_DOWNLOADS.get(str(r.get("id") or ""))
        if dl_state:
            rec["download_state"] = dl_state
        out.append(rec)
    return {"references": out}
