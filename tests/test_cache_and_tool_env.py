import os
import time

from nodes.class_2.common import find_tool, run_tool
from nodes.registry import NODE_CLASS_MAPPINGS


def test_every_node_has_input_fingerprint(tmp_path):
    assert all(hasattr(c, "IS_CHANGED") for c in NODE_CLASS_MAPPINGS.values())
    reads = tmp_path / "a.fastq.gz"
    reads.write_text("x")
    key = NODE_CLASS_MAPPINGS["Cutadapt"].IS_CHANGED
    first = key(read1=str(reads), quality_cutoff=20)
    assert key(read1=str(reads), quality_cutoff=20) == first  # unchanged -> reuse
    assert key(read1=str(reads), quality_cutoff=25) != first  # parameter changed
    time.sleep(0.01)
    reads.write_text("xy")
    assert key(read1=str(reads), quality_cutoff=20) != first  # file content changed


def test_tool_path_override_and_env_bin_on_path(tmp_path, monkeypatch):
    tool = tmp_path / "mytool"
    tool.write_text("#!/bin/sh\necho \"$PATH\"\n")
    tool.chmod(0o755)
    monkeypatch.setenv("COMFYBIO_TOOL_PATH", str(tmp_path))
    found = find_tool("mytool")
    assert found == str(tool)
    out = run_tool([found], capture_output=True, text=True).stdout
    assert out.split(os.pathsep)[0] == str(tmp_path)
