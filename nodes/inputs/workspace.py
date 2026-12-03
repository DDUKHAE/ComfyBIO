"""ProjectWorkspace node for centralizing output isolation and CPU/RAM/JVM/GPU budgets.

Python packages: none
External binary: none
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re

try:
    from ..common import get_default_output_root, resolve_repo_relative_path
except (ImportError, ValueError):
    try:
        from .common import get_default_output_root, resolve_repo_relative_path
    except (ImportError, ValueError):
        from nodes.common import get_default_output_root, resolve_repo_relative_path


def _sanitize_segment(raw: str, default: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw or "").strip()).strip("._-")
    if not cleaned or ".." in Path(cleaned).parts:
        return default
    return cleaned


class ProjectWorkspace:
    """Configure project-isolated output directory, resource budgets, and execution backend."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Inputs"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("workspace_cfg", "run_output_dir")

    @classmethod
    def INPUT_TYPES(cls):
        default_cpus = min(os.cpu_count() or 4, 8)
        return {
            "required": {
                "project_name": ("STRING", {"default": "comfybio_project"}),
            },
            "optional": {
                "run_id": ("STRING", {"default": ""}),
                "base_output_dir": ("STRING", {"default": ""}),
                "total_cpu_budget": ("INT", {"default": default_cpus, "min": 0, "max": 512}),
                "max_memory_gb": ("INT", {"default": 16, "min": 1, "max": 2048}),
                "java_xmx_gb": ("INT", {"default": 8, "min": 0, "max": 512}),
                "gpu_device": (["auto", "cpu", "0", "1", "0,1"], {"default": "auto"}),
                "backend": (["auto", "conda", "docker", "apptainer", "podman"], {"default": "auto"}),
                "cleanup_intermediates": ("BOOLEAN", {"default": False}),
            },
        }

    def run(
        self,
        project_name="comfybio_project",
        run_id="",
        base_output_dir="",
        total_cpu_budget=8,
        max_memory_gb=16,
        java_xmx_gb=8,
        gpu_device="auto",
        backend="auto",
        cleanup_intermediates=False,
    ):
        proj = _sanitize_segment(project_name, "comfybio_project")
        raw_run = (run_id or "").strip()
        if not raw_run or raw_run.lower() == "auto":
            eff_run = datetime.now().strftime("%Y%m%d_%H%M%S")
        elif raw_run.lower() == "latest":
            eff_run = "latest"
        else:
            eff_run = _sanitize_segment(raw_run, "run")

        base_raw = resolve_repo_relative_path((base_output_dir or "").strip())
        base_path = Path(base_raw).expanduser().resolve() if base_raw else get_default_output_root().resolve()
        ws_dir = (base_path / proj / eff_run).resolve()
        ws_dir.mkdir(parents=True, exist_ok=True)

        cfg = {
            "project_name": proj,
            "run_id": eff_run,
            "base_output_dir": str(base_path),
            "run_output_dir": str(ws_dir),
            "total_cpu_budget": max(0, int(total_cpu_budget)),
            "max_memory_gb": max(1, int(max_memory_gb)),
            "java_xmx_gb": max(0, int(java_xmx_gb)),
            "gpu_device": str(gpu_device or "auto"),
            "backend": str(backend or "auto"),
            "cleanup_intermediates": bool(cleanup_intermediates),
        }
        cfg_json = json.dumps(cfg, indent=2)
        (ws_dir / ".comfybio_workspace.json").write_text(cfg_json + "\n", encoding="utf-8")
        return cfg_json, str(ws_dir)


NODE_CLASS_MAPPINGS = {"ProjectWorkspace": ProjectWorkspace}
NODE_DISPLAY_NAME_MAPPINGS = {"ProjectWorkspace": "Project Workspace & Resource Guard"}
