"""Container and Conda execution backend abstraction for portable cross-OS execution."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import platform
import shutil
import tempfile
from typing import Any, Iterable, Optional, Protocol
import uuid

IMAGE_MAP_PATH = Path(__file__).resolve().parents[3] / "containers" / "image_map.yaml"
ENV_SPEC_DIR = Path(__file__).resolve().parents[3] / "envs"

_GPU_TOOL_HINTS = ("colabfold", "esmfold", "cellbender")


@dataclass
class ResourceBudget:
    total_cpu_budget: int = 0
    max_memory_gb: int = 0
    java_xmx_gb: int = 0
    gpu_device: str = "auto"


def _extract_budget(resources: ResourceBudget | dict[str, Any] | None) -> ResourceBudget:
    if isinstance(resources, ResourceBudget):
        return resources
    if isinstance(resources, dict):
        return ResourceBudget(
            total_cpu_budget=int(resources.get("total_cpu_budget") or 0),
            max_memory_gb=int(resources.get("max_memory_gb") or 0),
            java_xmx_gb=int(resources.get("java_xmx_gb") or 0),
            gpu_device=str(resources.get("gpu_device") or "auto"),
        )
    return ResourceBudget()


def load_image_map() -> dict[str, Any]:
    """Load container image mappings without hard-requiring PyYAML."""
    out: dict[str, Any] = {
        "workflow_image_template": "ghcr.io/comfybio/env-{env_name}:v1",
        "tools": {},
    }
    if not IMAGE_MAP_PATH.is_file():
        return out
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(IMAGE_MAP_PATH.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            return loaded
    except Exception:
        pass
    in_tools = False
    for raw in IMAGE_MAP_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line == "tools:":
            in_tools = True
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if not in_tools and k == "workflow_image_template":
                out["workflow_image_template"] = v
            elif in_tools and v:
                out["tools"][k] = v
    return out


def resolve_container_image(tool: str, env_name: str = "") -> str:
    """Resolve workflow-level image or tool-specific BioContainers image."""
    override = os.environ.get("COMFYBIO_CONTAINER_IMAGE", "").strip()
    if override:
        return override
    imap = load_image_map()
    if env_name:
        tmpl = str(imap.get("workflow_image_template") or "ghcr.io/comfybio/env-{env_name}:v1")
        return tmpl.format(env_name=env_name)
    tools = imap.get("tools") or {}
    tbase = Path(tool).name
    if tbase in tools:
        return str(tools[tbase])
    if tbase.lower() in tools:
        return str(tools[tbase.lower()])
    return f"quay.io/biocontainers/{tbase.lower()}:latest"


def compute_minimal_mounts(paths: Iterable[Path]) -> list[Path]:
    """Deduplicate file/dir paths into minimal existing parent directories for identity mounts."""
    existing_dirs: list[Path] = []
    for raw in paths:
        try:
            p = Path(raw).expanduser().resolve()
        except OSError:
            continue
        cur = p if p.is_dir() else p.parent
        while cur != cur.parent and not cur.exists():
            cur = cur.parent
        if cur.exists() and cur.is_dir() and cur != Path("/"):
            existing_dirs.append(cur)

    unique = sorted(set(existing_dirs), key=lambda d: (len(d.parts), str(d)))
    minimal: list[Path] = []
    for cand in unique:
        if any(cand == parent or cand.is_relative_to(parent) for parent in minimal):
            continue
        minimal.append(cand)
    return minimal


def _is_gpu_tool(tool: str) -> bool:
    low = Path(tool).name.lower()
    return any(h in low for h in _GPU_TOOL_HINTS)


def _needs_amd64_emulation(sys_name: Optional[str] = None, machine: Optional[str] = None) -> bool:
    sname = (sys_name or platform.system()).lower()
    arch = (machine or platform.machine()).lower()
    return sname == "darwin" or arch in ("arm64", "aarch64")


class ExecutionBackend(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def prepare_argv(
        self,
        tool: str,
        argv: list[str],
        env_name: str,
        cwd: Path,
        io_paths: list[Path],
        resources: ResourceBudget | dict[str, Any] | None = None,
        env: Optional[dict[str, str]] = None,
    ) -> tuple[list[str], dict[str, str], Optional[Path]]: ...


class CondaBackend:
    name = "conda"

    def is_available(self) -> bool:
        return shutil.which("conda") is not None or shutil.which("mamba") is not None

    def prepare_argv(
        self,
        tool: str,
        argv: list[str],
        env_name: str,
        cwd: Path,
        io_paths: list[Path],
        resources: ResourceBudget | dict[str, Any] | None = None,
        env: Optional[dict[str, str]] = None,
    ) -> tuple[list[str], dict[str, str], Optional[Path]]:
        return list(argv), dict(env or os.environ), None


class _OCIRuntimeBackend:
    runtime_bin = "docker"
    name = "docker"

    def __init__(self, sys_name: Optional[str] = None, machine: Optional[str] = None):
        self._sys_name = sys_name
        self._machine = machine

    def is_available(self) -> bool:
        return shutil.which(self.runtime_bin) is not None

    def prepare_argv(
        self,
        tool: str,
        argv: list[str],
        env_name: str,
        cwd: Path,
        io_paths: list[Path],
        resources: ResourceBudget | dict[str, Any] | None = None,
        env: Optional[dict[str, str]] = None,
    ) -> tuple[list[str], dict[str, str], Optional[Path]]:
        budget = _extract_budget(resources)
        base_env = dict(env or os.environ)
        image = resolve_container_image(tool, env_name)
        mounts = compute_minimal_mounts([cwd, *io_paths])
        cid_path = Path(tempfile.gettempdir()) / f"comfybio_{self.name}_{uuid.uuid4().hex[:12]}.cid"

        cmd: list[str] = [self.runtime_bin, "run", "--rm", "--cidfile", str(cid_path)]
        if self.runtime_bin == "docker":
            cmd.append("--init")
        if _needs_amd64_emulation(self._sys_name, self._machine):
            cmd += ["--platform", "linux/amd64"]

        eff_sys = (self._sys_name or platform.system()).lower()
        if eff_sys == "linux" and hasattr(os, "getuid"):
            if self.runtime_bin == "podman":
                cmd += ["--userns=keep-id"]
            else:
                cmd += ["--user", f"{os.getuid()}:{os.getgid()}"]

        if budget.max_memory_gb > 0:
            cmd += ["--memory", f"{budget.max_memory_gb}g"]
        if budget.total_cpu_budget > 0:
            cmd += ["--cpus", str(budget.total_cpu_budget)]

        if _is_gpu_tool(tool) and budget.gpu_device.lower() != "cpu":
            if budget.gpu_device.lower() == "auto":
                cmd += ["--gpus", "all"]
            else:
                cmd += ["--gpus", f"device={budget.gpu_device}"]

        for m in mounts:
            cmd += ["-v", f"{m}:{m}"]
        cmd += ["-w", str(Path(cwd).expanduser().resolve())]

        for env_key in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "CUDA_VISIBLE_DEVICES"):
            if env_key in base_env:
                cmd += ["-e", f"{env_key}={base_env[env_key]}"]

        inner_cmd = [Path(argv[0]).name if argv else tool, *[str(a) for a in argv[1:]]]
        cmd += [image, *inner_cmd]
        return cmd, base_env, cid_path


class DockerBackend(_OCIRuntimeBackend):
    runtime_bin = "docker"
    name = "docker"


class PodmanBackend(_OCIRuntimeBackend):
    runtime_bin = "podman"
    name = "podman"


class ApptainerBackend:
    name = "apptainer"

    def is_available(self) -> bool:
        return shutil.which("apptainer") is not None or shutil.which("singularity") is not None

    def prepare_argv(
        self,
        tool: str,
        argv: list[str],
        env_name: str,
        cwd: Path,
        io_paths: list[Path],
        resources: ResourceBudget | dict[str, Any] | None = None,
        env: Optional[dict[str, str]] = None,
    ) -> tuple[list[str], dict[str, str], Optional[Path]]:
        budget = _extract_budget(resources)
        base_env = dict(env or os.environ)
        exe = shutil.which("apptainer") or shutil.which("singularity") or "apptainer"
        image = resolve_container_image(tool, env_name)
        sif_or_uri = image if ("://" in image or Path(image).exists()) else f"docker://{image}"
        mounts = compute_minimal_mounts([cwd, *io_paths])

        cmd: list[str] = [exe, "exec", "--pwd", str(Path(cwd).expanduser().resolve())]
        for m in mounts:
            cmd += ["-B", f"{m}:{m}"]
        if _is_gpu_tool(tool) and budget.gpu_device.lower() != "cpu":
            cmd.append("--nv")
        inner_cmd = [Path(argv[0]).name if argv else tool, *[str(a) for a in argv[1:]]]
        cmd += [sif_or_uri, *inner_cmd]
        return cmd, base_env, None


def resolve_execution_backend(preferred: Optional[str] = None) -> ExecutionBackend:
    """Resolve an active ExecutionBackend honoring COMFYBIO_BACKEND / ProjectWorkspace preference."""
    env_pref = os.environ.get("COMFYBIO_BACKEND", "auto").strip().lower()
    raw_pref = (preferred or "").strip().lower()
    pref = raw_pref if (raw_pref and raw_pref != "auto") else env_pref
    backends: dict[str, ExecutionBackend] = {
        "conda": CondaBackend(),
        "docker": DockerBackend(),
        "apptainer": ApptainerBackend(),
        "podman": PodmanBackend(),
    }
    if pref in backends:
        return backends[pref]

    for cand_name in ("conda", "docker", "podman", "apptainer"):
        if backends[cand_name].is_available():
            return backends[cand_name]
    return backends["conda"]


def generate_env_dockerfile(env_name: str) -> str:
    """Generate a Micromamba-based Dockerfile from engine/envs/<env_name>.yaml."""
    return (
        "FROM mambaorg/micromamba:1.5.8\n"
        f"COPY --chown=$MAMBA_USER:$MAMBA_USER engine/envs/{env_name}.yaml /tmp/env.yaml\n"
        "RUN micromamba install -y -n base -f /tmp/env.yaml && micromamba clean --all --yes\n"
        "ENV PATH=/opt/conda/bin:$PATH\n"
    )
