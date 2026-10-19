"""Create the per-domain Conda environments in engine/envs/.

ComfyUI-Manager runs this file after installing the custom node; it can also be run
by hand (`python install.py`). Environments are created at <conda base>/envs/<name>,
where bioflow.runtime.command_runner looks for tools. Existing environments are left
as they are.

COMFYBIO_ENVS selects environments: a comma-separated list of names, "all" (default)
or "none". gse110004_paper (paper-version tools, linux-64 only) is created only when
named explicitly.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ENV_DIR = Path(__file__).resolve().parent / "engine" / "envs"
EXPLICIT_ONLY = {"gse110004_paper"}


def env_name(yaml_path: Path) -> str:
    for line in yaml_path.read_text().splitlines():
        if line.startswith("name:"):
            return line.split(":", 1)[1].strip()
    return yaml_path.stem


def selected(specs: dict[str, Path], choice: str) -> list[str]:
    choice = choice.strip().lower()
    if choice == "none":
        return []
    if choice in ("", "all"):
        return sorted(n for n in specs if n not in EXPLICIT_ONLY)
    names = [n.strip() for n in choice.split(",") if n.strip()]
    unknown = [n for n in names if n not in specs]
    if unknown:
        raise SystemExit(f"[ComfyBIO] Unknown environment(s) in COMFYBIO_ENVS: {', '.join(unknown)}. "
                         f"Available: {', '.join(sorted(specs))}")
    return names


def main() -> int:
    specs = {env_name(p): p for p in sorted(ENV_DIR.glob("*.yaml"))}
    names = selected(specs, os.environ.get("COMFYBIO_ENVS", "all"))
    if not names:
        return 0

    conda = shutil.which("mamba") or shutil.which("conda")
    if not conda:
        print("[ComfyBIO] conda/mamba not found; install Miniconda and rerun `python install.py`.")
        return 1
    base = Path(subprocess.run([conda, "info", "--base"], capture_output=True, text=True, check=True).stdout.strip())

    failed = []
    for name in names:
        prefix = base / "envs" / name
        if prefix.exists():
            print(f"[ComfyBIO] {name}: exists, skipped")
            continue
        print(f"[ComfyBIO] {name}: creating from {specs[name].name}")
        rc = subprocess.run([conda, "env", "create", "-f", str(specs[name]), "-p", str(prefix)]).returncode
        # A zero exit code alone is not trusted: a declined or interrupted solve can leave no env behind.
        if rc or not (prefix / "conda-meta").is_dir():
            failed.append(name)

    if failed:
        print(f"[ComfyBIO] Failed: {', '.join(failed)}. Nodes needing these tools will report them as missing.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
