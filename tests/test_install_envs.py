import importlib.util
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("comfybio_install", Path(__file__).resolve().parent.parent / "install.py")
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


def run_main(monkeypatch, tmp_path, choice, existing=(), fail=()):
    (tmp_path / "envs").mkdir()
    for name in existing:
        (tmp_path / "envs" / name).mkdir()
    created = []

    def fake_run(cmd, **kwargs):
        if cmd[1:3] == ["info", "--base"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=f"{tmp_path}\n")
        name = Path(cmd[cmd.index("-p") + 1]).name
        created.append(name)
        return subprocess.CompletedProcess(cmd, 1 if name in fail else 0)

    monkeypatch.setenv("COMFYBIO_ENVS", choice)
    monkeypatch.setattr(install.shutil, "which", lambda exe: f"/usr/bin/{exe}" if exe == "conda" else None)
    monkeypatch.setattr(install.subprocess, "run", fake_run)
    return install.main(), created


def test_every_yaml_has_a_unique_name():
    names = [install.env_name(p) for p in install.ENV_DIR.glob("*.yaml")]
    assert len(names) == len(set(names)) and "bulk_rna_seq" in names


def test_all_skips_existing_and_paper_env(monkeypatch, tmp_path):
    code, created = run_main(monkeypatch, tmp_path, "all", existing=["bulk_rna_seq"])
    assert code == 0
    assert "bulk_rna_seq" not in created and "gse110004_paper" not in created
    assert "rnaseq_aligners" in created


def test_explicit_list_and_failure_is_reported(monkeypatch, tmp_path):
    code, created = run_main(monkeypatch, tmp_path, "preseq,gse110004_paper", fail=["preseq"])
    assert created == ["preseq", "gse110004_paper"]
    assert code == 1


def test_none_and_unknown(monkeypatch, tmp_path):
    assert run_main(monkeypatch, tmp_path, "none") == (0, [])
    with pytest.raises(SystemExit):
        install.selected({"preseq": Path("x")}, "nope")
