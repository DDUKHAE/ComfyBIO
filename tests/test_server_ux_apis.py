"""Offline tests for ComfyBIO Phase 3 UX REST service helpers and security guards."""

from __future__ import annotations

import gzip
from pathlib import Path
import pytest

import nodes.server_apis as sa


def test_browse_path_security_blocks_traversal_and_sensitive_dirs(tmp_path: Path, monkeypatch):
    allowed_root = tmp_path / "allowed"
    allowed_root.mkdir()
    (allowed_root / "reads").mkdir()
    monkeypatch.setattr(sa, "_allowed_browse_roots", lambda: [allowed_root])

    # Valid path inside allowed root
    assert sa.validate_browse_path(str(allowed_root / "reads")) == (allowed_root / "reads").resolve()

    # Path traversal rejected
    with pytest.raises(PermissionError, match="traversal"):
        sa.validate_browse_path(str(allowed_root / ".." / "secret"))

    # Outside root rejected
    with pytest.raises(PermissionError, match="outside allowed"):
        sa.validate_browse_path("/etc/passwd")

    # Hidden dotfiles (.ssh, .env) rejected even inside root
    ssh_dir = allowed_root / ".ssh"
    ssh_dir.mkdir()
    with pytest.raises(PermissionError, match="hidden"):
        sa.validate_browse_path(str(ssh_dir))


def test_fs_list_and_scan_samples_paired_end_summary(tmp_path: Path, monkeypatch):
    root = tmp_path / "fq_root"
    root.mkdir()
    with gzip.open(root / "S1_R1.fastq.gz", "wb") as fh:
        fh.write(b"@r1\nACGT\n+\nIIII\n")
    with gzip.open(root / "S1_R2.fastq.gz", "wb") as fh:
        fh.write(b"@r2\nTGCA\n+\nIIII\n")

    monkeypatch.setattr(sa, "_allowed_browse_roots", lambda: [root])
    listing = sa.list_fs_directory(str(root), exts=".fastq.gz")
    assert len(listing["entries"]) == 2
    assert "1 paired-end" in listing["fastq_summary"]

    scanned = sa.scan_fs_samples(str(root))
    assert len(scanned["samples"]) == 1
    assert scanned["samples"][0]["sample"] == "S1"
    assert scanned["samples"][0]["fastq_2"].endswith("S1_R2.fastq.gz")


def test_workflows_envs_and_references_catalog_endpoints(tmp_path: Path):
    wf_cat = sa.list_workflows_catalog()
    assert len(wf_cat["workflows"]) == 62
    rna = sa.load_workflow_payload("nfcore_rnaseq")
    assert rna["extra"]["comfybio"]["conda_env"] == "nfcore_rnaseq"

    with pytest.raises(ValueError, match="Invalid workflow"):
        sa.load_workflow_payload("../secret")

    envs_status = sa.list_envs_status_payload()
    assert len(envs_status["envs"]) >= 53

    with pytest.raises(PermissionError, match="Confirmation name"):
        sa.remove_conda_env("nfcore_rnaseq", "wrong_confirm")

    refs = sa.list_references_payload()
    assert len(refs["references"]) >= 6
