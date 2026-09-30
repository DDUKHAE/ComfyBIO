"""Tracked files must not carry machine-specific absolute paths (/home/<user>, /Users/<user>).

Results use the placeholders <REPO>, <COMFYUI>, <CONDA>, <HOME>; scripts take paths from environment
variables with defaults derived at run time (results/paper_validation/runs/deviations.md §14).
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATTERN = re.compile(r"/home/[A-Za-z]|/Users/[A-Za-z]")
ALLOWED = ("docs/review-remediation-guideline.md",)  # prose that quotes such paths on purpose
ALLOWED_DIRS = ("tests/",)  # tests contain literal example paths


def _tracked_files():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [p for p in out.stdout.decode("utf-8").split("\0") if p]


def test_no_absolute_user_paths_in_tracked_files():
    hits = []
    for rel in _tracked_files():
        if rel in ALLOWED or rel.startswith(ALLOWED_DIRS):
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:8192]:  # binary
            continue
        text = data.decode("utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            if PATTERN.search(line):
                hits.append(f"{rel}:{n}: {line.strip()[:120]}")
    assert not hits, "absolute user paths in tracked files:\n" + "\n".join(hits[:50])
