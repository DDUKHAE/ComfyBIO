"""Offline tests for Phase 4 container ExecutionBackend abstraction and path mount deduplication."""

from __future__ import annotations

from pathlib import Path

from bioflow.runtime.backends import (
    ApptainerBackend,
    DockerBackend,
    PodmanBackend,
    ResourceBudget,
    compute_minimal_mounts,
    generate_env_dockerfile,
    load_image_map,
    resolve_container_image,
    resolve_execution_backend,
)


def test_compute_minimal_mounts_deduplicates_nested_paths(tmp_path: Path):
    root = tmp_path / "project"
    sub = root / "fastq"
    other = tmp_path / "ref"
    sub.mkdir(parents=True)
    other.mkdir()
    fq = sub / "sample1_R1.fastq.gz"
    fq.write_text("x")

    mounts = compute_minimal_mounts([root, sub, fq, other, other])
    assert mounts == sorted([root.resolve(), other.resolve()])


def test_docker_backend_arm64_gpu_user_and_cidfile(tmp_path: Path):
    work = tmp_path / "work"
    work.mkdir()
    data = tmp_path / "data"
    data.mkdir()

    docker = DockerBackend(sys_name="Darwin", machine="arm64")
    budget = ResourceBudget(total_cpu_budget=4, max_memory_gb=16, gpu_device="0")
    argv, _, cid = docker.prepare_argv(
        "colabfold_batch",
        ["/opt/bin/colabfold_batch", str(data / "in.fasta"), str(work)],
        env_name="nfcore_proteinfold",
        cwd=work,
        io_paths=[data / "in.fasta"],
        resources=budget,
        env={"CUDA_VISIBLE_DEVICES": "0"},
    )
    assert argv[0:4] == ["docker", "run", "--rm", "--cidfile"]
    assert cid is not None and str(cid) in argv
    assert "--init" in argv
    assert "--platform" in argv and "linux/amd64" in argv
    assert "--gpus" in argv and "device=0" in argv
    assert "--cpus" in argv and "4" in argv
    assert "--memory" in argv and "16g" in argv
    assert "ghcr.io/comfybio/env-nfcore_proteinfold:v1" in argv
    assert argv[-3:] == ["colabfold_batch", str(data / "in.fasta"), str(work)]

    # Linux identity user mapping + Podman keep-id + Apptainer -B mounts
    docker_linux = DockerBackend(sys_name="Linux", machine="x86_64")
    argv_linux, _, _ = docker_linux.prepare_argv(
        "fastp", ["fastp", "-i", str(data / "r1.fq")], "", work, [data / "r1.fq"], resources={}
    )
    assert "--user" in argv_linux
    assert "quay.io/biocontainers/fastp:" in " ".join(argv_linux)

    podman = PodmanBackend(sys_name="Linux", machine="x86_64")
    argv_pod, _, cid_pod = podman.prepare_argv("salmon", ["salmon"], "nfcore_rnaseq", work, [])
    assert argv_pod[0] == "podman" and "--userns=keep-id" in argv_pod and cid_pod is not None

    app = ApptainerBackend()
    argv_app, _, cid_app = app.prepare_argv("colabfold_batch", ["colabfold_batch"], "nfcore_proteinfold", work, [], resources=budget)
    assert "exec" in argv_app and "-B" in argv_app and "--nv" in argv_app and cid_app is None


def test_image_map_and_dockerfile_generator(monkeypatch):
    imap = load_image_map()
    assert "fastp" in imap["tools"]
    assert resolve_container_image("fastp", "").startswith("quay.io/biocontainers/fastp")
    df = generate_env_dockerfile("nfcore_rnaseq")
    assert "engine/envs/nfcore_rnaseq.yaml" in df
    monkeypatch.setenv("COMFYBIO_BACKEND", "docker")
    assert resolve_execution_backend().name == "docker"
