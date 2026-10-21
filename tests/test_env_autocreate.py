import pytest

from bioflow.runtime import command_runner as cr


def _fake_conda(tmp_path, tool):
    """A `conda` stub whose `env create -p <prefix>` makes conda-meta and bin/<tool>."""
    conda = tmp_path / "conda"
    conda.write_text(
        "#!/bin/sh\n"
        'while [ "$1" != "-p" ]; do shift; done\n'
        f'mkdir -p "$2/conda-meta" "$2/bin" && printf "#!/bin/sh\\n" > "$2/bin/{tool}" && chmod +x "$2/bin/{tool}"\n'
    )
    conda.chmod(0o755)
    return conda


def test_missing_domain_env_is_created_on_first_use(tmp_path, monkeypatch):
    base = tmp_path / "base"
    (base / "envs").mkdir(parents=True)
    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(_fake_conda(tmp_path, "preseq")))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)

    env, path = cr.resolve_tool_environment("preseq")
    assert env == "preseq"
    assert path == str(base / "envs" / "preseq" / "bin" / "preseq")


def test_failed_creation_is_reported(tmp_path, monkeypatch):
    base = tmp_path / "base"
    (base / "envs").mkdir(parents=True)
    failing = tmp_path / "conda"
    failing.write_text("#!/bin/sh\nexit 1\n")
    failing.chmod(0o755)
    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(failing))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")

    with pytest.raises(RuntimeError, match="Creating Conda environment 'preseq'"):
        cr.resolve_tool_environment("preseq")
