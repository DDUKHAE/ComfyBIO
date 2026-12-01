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


def test_per_workflow_conda_env_is_created_on_first_use(tmp_path, monkeypatch):
    base = tmp_path / "base"
    (base / "envs").mkdir(parents=True)
    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(_fake_conda(tmp_path, "bwa-mem2")))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.setenv("COMFYBIO_WORKFLOW_ENV", "nfcore_sarek")
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)

    env, path = cr.resolve_tool_environment("bwa-mem2")
    assert env == "nfcore_sarek"
    assert path == str(base / "envs" / "nfcore_sarek" / "bin" / "bwa-mem2")


def test_existing_env_reused_before_creating_canonical_env(tmp_path, monkeypatch):
    base = tmp_path / "base"
    existing_picard = base / "envs" / "nfcore_cutandrun" / "bin" / "picard"
    existing_picard.parent.mkdir(parents=True)
    existing_picard.write_text("#!/bin/sh\nexit 0\n")
    existing_picard.chmod(0o755)
    (existing_picard.parent.parent / "conda-meta").mkdir()

    failing = tmp_path / "conda"
    failing.write_text("#!/bin/sh\necho 'should not run'\nexit 1\n")
    failing.chmod(0o755)
    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(failing))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.delenv("COMFYBIO_PREFER_EXISTING_ENVS", raising=False)
    monkeypatch.delenv("COMFYBIO_WORKFLOW_ENV", raising=False)
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)
    monkeypatch.delenv("COMFYBIO_EXTRA_ENVS_DIRS", raising=False)

    env, path = cr.resolve_tool_environment("picard")
    assert env == "nfcore_cutandrun"
    assert path == str(existing_picard)


def test_prefer_existing_zero_forces_canonical_env_creation(tmp_path, monkeypatch):
    base = tmp_path / "base"
    existing_picard = base / "envs" / "nfcore_cutandrun" / "bin" / "picard"
    existing_picard.parent.mkdir(parents=True)
    existing_picard.write_text("#!/bin/sh\nexit 0\n")
    existing_picard.chmod(0o755)

    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(_fake_conda(tmp_path, "picard")))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.setenv("COMFYBIO_PREFER_EXISTING_ENVS", "0")
    monkeypatch.delenv("COMFYBIO_WORKFLOW_ENV", raising=False)
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)
    monkeypatch.delenv("COMFYBIO_EXTRA_ENVS_DIRS", raising=False)

    env, path = cr.resolve_tool_environment("picard")
    assert env == "nfcore_sarek"
    assert path == str(base / "envs" / "nfcore_sarek" / "bin" / "picard")


def test_failed_creation_includes_solver_stderr_and_cleans_empty_prefix(tmp_path, monkeypatch):
    base = tmp_path / "base"
    (base / "envs").mkdir(parents=True)
    failing = tmp_path / "conda"
    failing.write_text(
        "#!/bin/sh\n"
        'while [ "$1" != "-p" ]; do shift; done\n'
        'mkdir -p "$2"\n'
        'echo "error    libmamba Could not solve for environment specs" >&2\n'
        "exit 1\n"
    )
    failing.chmod(0o755)
    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(failing))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)
    monkeypatch.delenv("COMFYBIO_EXTRA_ENVS_DIRS", raising=False)

    with pytest.raises(RuntimeError, match="Could not solve") as exc_info:
        cr.resolve_tool_environment("preseq")
    assert "Creating Conda environment 'preseq'" in str(exc_info.value)
    assert not (base / "envs" / "preseq").exists()


def test_strelka_maps_to_isolated_strelka_env_and_sarek_has_no_strelka():
    assert cr.WORKFLOW_TOOL_ENV_MAPPINGS["configureStrelkaGermlineWorkflow.py"] == "strelka"
    assert cr.WORKFLOW_TOOL_ENV_MAPPINGS["configureStrelkaSomaticWorkflow.py"] == "strelka"

    strelka_yaml = (cr.ENV_SPEC_DIR / "strelka.yaml").read_text(encoding="utf-8")
    assert "python=2.7" in strelka_yaml
    assert "\n  - strelka\n" in strelka_yaml

    sarek_yaml = (cr.ENV_SPEC_DIR / "nfcore_sarek.yaml").read_text(encoding="utf-8")
    assert "\n  - strelka\n" not in sarek_yaml


def test_rscript_and_python_resolve_by_required_pkg_via_conda_meta(tmp_path, monkeypatch):
    base = tmp_path / "base"
    env_specs = {
        "bulk_rna_seq": ("Rscript", ["r-base-4.5.0-0", "bioconductor-deseq2-1.50.2-0"]),
        "nfcore_ampliseq": ("Rscript", ["r-base-4.5.0-0", "bioconductor-dada2-1.38.0-0"]),
        "nfcore_differentialabundance": ("Rscript", ["r-base-4.5.0-0", "bioconductor-edger-4.10.7-0"]),
        "nfcore_rnaseq": ("Rscript", ["r-base-4.4.0-0", "bioconductor-dupradar-1.38.0-0"]),
        "nfcore_scrnaseq": ("python", ["python-3.13.0-0", "scanpy-1.12.5-0"]),
        "nfcore_proteinfold": ("python", ["python-3.10.0-0", "biopython-1.82-0", "fair-esm-2.0.0-0"]),
    }
    for env_name, (bin_name, metas) in env_specs.items():
        exe = base / "envs" / env_name / "bin" / bin_name
        exe.parent.mkdir(parents=True)
        exe.write_text("#!/bin/sh\nexit 0\n")
        exe.chmod(0o755)
        meta_dir = base / "envs" / env_name / "conda-meta"
        meta_dir.mkdir(parents=True)
        for m in metas:
            (meta_dir / f"{m}.json").write_text("{}")

    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(_fake_conda(tmp_path, "Rscript")))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.delenv("COMFYBIO_PREFER_EXISTING_ENVS", raising=False)
    monkeypatch.delenv("COMFYBIO_WORKFLOW_ENV", raising=False)
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)
    monkeypatch.delenv("COMFYBIO_EXTRA_ENVS_DIRS", raising=False)

    assert cr.resolve_tool_environment("Rscript", required_pkg="bioconductor-dada2")[0] == "nfcore_ampliseq"
    assert cr.resolve_tool_environment("Rscript", required_pkg="bioconductor-edger")[0] == "nfcore_differentialabundance"
    assert cr.resolve_tool_environment("Rscript", required_pkg="bioconductor-dupradar")[0] == "nfcore_rnaseq"
    assert cr.resolve_tool_environment("Rscript", required_pkg="bioconductor-deseq2")[0] == "bulk_rna_seq"
    # nfcore_multiplesequencealign is absent, and nfcore_scrnaseq lacks biopython -> falls through to nfcore_proteinfold
    assert cr.resolve_tool_environment("python", required_pkg="biopython")[0] == "nfcore_proteinfold"
    assert cr.resolve_tool_environment("python", required_pkg="fair-esm")[0] == "nfcore_proteinfold"
    # bioconductor-dexseq is absent in all existing envs -> creates nfcore_rnasplice on first use
    assert cr.resolve_tool_environment("Rscript", required_pkg="bioconductor-dexseq")[0] == "nfcore_rnasplice"


def test_iqtree2_alias_resolves_iqtree3(tmp_path, monkeypatch):
    base = tmp_path / "base"
    iq3 = base / "envs" / "nfcore_bactmap" / "bin" / "iqtree3"
    iq3.parent.mkdir(parents=True)
    iq3.write_text("#!/bin/sh\nexit 0\n")
    iq3.chmod(0o755)
    (base / "envs" / "nfcore_bactmap" / "conda-meta").mkdir(parents=True)

    failing = tmp_path / "conda"
    failing.write_text("#!/bin/sh\nexit 1\n")
    failing.chmod(0o755)
    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(failing))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.delenv("COMFYBIO_WORKFLOW_ENV", raising=False)
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)
    monkeypatch.delenv("COMFYBIO_EXTRA_ENVS_DIRS", raising=False)

    env, path = cr.resolve_tool_environment("iqtree2")
    assert env == "nfcore_bactmap"
    assert path == str(iq3)


def test_condarc_and_conda_envs_path_discover_extra_envs(tmp_path, monkeypatch):
    base = tmp_path / "base"
    (base / "envs").mkdir(parents=True)

    extra_root_a = tmp_path / "extra_envs_path"
    bin_next = extra_root_a / "nextclade" / "bin" / "nextclade"
    bin_next.parent.mkdir(parents=True)
    bin_next.write_text("#!/bin/sh\nexit 0\n")
    bin_next.chmod(0o755)
    (extra_root_a / "nextclade" / "conda-meta").mkdir()

    extra_root_b = tmp_path / "condarc_envs"
    bin_pang = extra_root_b / "pangolin" / "bin" / "pangolin"
    bin_pang.parent.mkdir(parents=True)
    bin_pang.write_text("#!/bin/sh\nexit 0\n")
    bin_pang.chmod(0o755)
    (extra_root_b / "pangolin" / "conda-meta").mkdir()

    failing = tmp_path / "conda"
    failing.write_text("#!/bin/sh\nexit 1\n")
    failing.chmod(0o755)

    monkeypatch.setattr(cr, "get_conda_base", lambda: base)
    monkeypatch.setenv("CONDA_EXE", str(failing))
    monkeypatch.setenv("COMFYBIO_CREATE_ENVS", "1")
    monkeypatch.delenv("COMFYBIO_WORKFLOW_ENV", raising=False)
    monkeypatch.delenv("COMFYBIO_TOOL_PATH", raising=False)
    monkeypatch.delenv("COMFYBIO_EXTRA_ENVS_DIRS", raising=False)

    # 1. CONDA_ENVS_PATH
    monkeypatch.setenv("CONDA_ENVS_PATH", str(extra_root_a))
    monkeypatch.delenv("CONDARC", raising=False)
    env_a, path_a = cr.resolve_tool_environment("nextclade")
    assert env_a == "nextclade"
    assert path_a == str(bin_next)

    # 2. $CONDARC envs_dirs YAML list
    rc_file = tmp_path / "custom.condarc"
    rc_file.write_text(
        "channels:\n  - conda-forge\nenvs_dirs:\n  - " + str(extra_root_b) + " # extra\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("CONDA_ENVS_PATH", raising=False)
    monkeypatch.setenv("CONDARC", str(rc_file))
    env_b, path_b = cr.resolve_tool_environment("pangolin")
    assert env_b == "pangolin"
    assert path_b == str(bin_pang)


def test_comfyui_prompt_handler_activates_workflow_conda_env():
    import importlib.util
    import sys
    from aiohttp import web

    mod = sys.modules.get("ComfyBIOWMS")
    if mod is None:
        spec = importlib.util.spec_from_file_location(
            "comfybio_root_test",
            str(cr.ENV_SPEC_DIR.parents[1] / "__init__.py"),
        )
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(mod)

    class _StubServer:
        def __init__(self):
            self.routes = web.RouteTableDef()
            self.handlers = []

        def add_on_prompt_handler(self, fn):
            self.handlers.append(fn)

    stub = _StubServer()
    prev = cr.get_active_workflow_env()
    try:
        mod._register_summary_route(stub)
        assert len(stub.handlers) == 1
        handler = stub.handlers[0]

        payload = {
            "prompt": {},
            "extra_data": {
                "extra_pnginfo": {
                    "workflow": {
                        "extra": {"comfybio": {"conda_env": "nfcore_atacseq"}}
                    }
                }
            },
        }
        assert handler(payload) is payload
        assert cr.get_active_workflow_env() == "nfcore_atacseq"

        plain_payload = {"prompt": {}, "extra_data": {}}
        assert handler(plain_payload) is plain_payload
        assert cr.get_active_workflow_env() is None
    finally:
        cr.set_active_workflow_env(prev)
