#!/usr/bin/env python3
"""Run End-to-End ComfyUI API validation across ComfyBIO workflows on a remote or local server.

For each workflow ``workflows/<name>.api.json`` (or ``workflows/<name>.json`` when no ``.api.json`` exists):
  1. Launches a clean ComfyUI server (``main.py --listen 127.0.0.1 --port <port> --cpu``)
     pointing ``--output-directory`` to an isolated per-workflow output directory.
  2. Sets ``COMFYBIO_PREFER_EXISTING_ENVS=1`` and ``COMFYBIO_WORKFLOW_ENV=<name>`` (when an
     ``engine/envs/<name>.yaml`` spec exists) so existing Conda binaries are reused immediately
     and missing tools trigger automatic ``mamba env create`` from per-workflow YAML specs.
  3. Submits the unmodified workflow via ``POST /prompt``, polls ``GET /history/<prompt_id>``,
     captures ``GET /comfybio/summaries``, records wall time / RSS / error details, and updates
     ``e2e_summary.json``, ``e2e_summary.tsv``, and ``e2e_progress.log`` after every run.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
ENGINE_SRC = REPO_ROOT / "engine" / "src"
if str(ENGINE_SRC) not in sys.path:
    sys.path.insert(0, str(ENGINE_SRC))

from bioflow.runtime.command_runner import (  # noqa: E402
    DEFAULT_TOOL_ENV_MAPPINGS,
    _search_existing_envs,
    get_conda_base,
)


# Primary CLI binaries used by ComfyBIO node classes for Wave-1 vs Wave-2 ordering.
NODE_PRIMARY_TOOL: dict[str, str] = {
    "FastQC": "fastqc",
    "Fastp": "fastp",
    "Cutadapt": "cutadapt",
    "TrimGalore": "trim_galore",
    "Trimmomatic": "trimmomatic",
    "SortMeRNA": "sortmerna",
    "BBDuk": "bbduk.sh",
    "BBSplit": "bbsplit.sh",
    "BBRepair": "repair.sh",
    "UmiToolsExtract": "umi_tools",
    "UmiToolsDedup": "umi_tools",
    "AdapterRemoval": "AdapterRemoval",
    "Porechop": "porechop",
    "SeqKitStats": "seqkit",
    "WgsimSimulate": "wgsim",
    "InSilicoSeqSimulate": "iss",
    "MultiQC": "multiqc",
    "QualimapBamQC": "qualimap",
    "Mosdepth": "mosdepth",
    "RSeQCInferExperiment": "infer_experiment.py",
    "Preseq": "preseq",
    "MiRTraceQC": "mirtrace",
    "STARGenomeGenerate": "STAR",
    "STARAlignReads": "STAR",
    "HISAT2Build": "hisat2-build",
    "HISAT2Align": "hisat2",
    "BowtieBuild": "bowtie-build",
    "BowtieAlign": "bowtie",
    "Bowtie2Build": "bowtie2-build",
    "Bowtie2Align": "bowtie2",
    "BwaIndex": "bwa",
    "BwaMem": "bwa",
    "BwaMem2Index": "bwa-mem2",
    "BwaMem2Align": "bwa-mem2",
    "Minimap2Align": "minimap2",
    "LastDb": "lastdb",
    "LastAl": "lastal",
    "MafftAlign": "mafft",
    "ClustalOAlign": "clustalo",
    "SamtoolsSort": "samtools",
    "SamtoolsView": "samtools",
    "SamtoolsMarkdup": "samtools",
    "SamtoolsIndex": "samtools",
    "SamtoolsFastq": "samtools",
    "SamtoolsStats": "samtools",
    "SamtoolsConsensus": "samtools",
    "BedtoolsGenomeCoverage": "bedtools",
    "BedGraphToBigWig": "bedGraphToBigWig",
    "PicardMarkDuplicates": "picard",
    "BamtoolsFilter": "bamtools",
    "DeepToolsBamCoverage": "bamCoverage",
    "DeepToolsMatrixHeatmap": "plotHeatmap",
    "SalmonIndex": "salmon",
    "SalmonQuantReads": "salmon",
    "RSEMPrepareReference": "rsem-prepare-reference",
    "RSEMCalculateExpression": "rsem-calculate-expression",
    "KallistoIndex": "kallisto",
    "KallistoQuant": "kallisto",
    "StringTie": "stringtie",
    "Tximport": "Rscript",
    "FeatureCounts": "featureCounts",
    "MirDeep2Quant": "miRDeep2.pl",
    "MirtopQuant": "mirtop",
    "SeqClusterAnnotate": "seqcluster",
    "ArribaFusion": "arriba",
    "FusionReport": "fusion_report",
    "Suppa2Events": "suppa.py",
    "SlamdunkAll": "slamdunk",
    "RiboTishPredict": "ribotish",
    "PureClipPeak": "pureclip",
    "ParacluCluster": "paraclu",
    "DESeq2": "Rscript",
    "DESeq2SampleQC": "Rscript",
    "EdgeRDifferential": "Rscript",
    "DEXSeqExon": "Rscript",
    "GSEAPathway": "gseapy",
    "BcftoolsMpileup": "bcftools",
    "BcftoolsCall": "bcftools",
    "BcftoolsNorm": "bcftools",
    "BcftoolsStats": "bcftools",
    "BcftoolsConsensus": "bcftools",
    "GatkHaplotypeCaller": "gatk",
    "GatkMarkDuplicates": "gatk",
    "GatkSplitNCigarReads": "gatk",
    "StrelkaGermline": "configureStrelkaGermlineWorkflow.py",
    "StrelkaSomatic": "configureStrelkaSomaticWorkflow.py",
    "SnpEffAnnotate": "snpEff",
    "SnpSiftFilter": "SnpSift",
    "IvarTrim": "ivar",
    "IvarVariants": "ivar",
    "IvarConsensus": "ivar",
    "Sniffles2SV": "sniffles",
    "CuteSVCall": "cuteSV",
    "MapDamage2": "mapDamage",
    "MACS3Callpeak": "macs3",
    "SEACRCallpeak": "SEACR_1.3.sh",
    "HomerMakeTagDirectory": "makeTagDirectory",
    "HomerFindPeaks": "findPeaks",
    "HomerAnnotatePeaks": "annotatePeaks.pl",
    "BismarkGenomePreparation": "bismark_genome_preparation",
    "BismarkAlign": "bismark",
    "BismarkDeduplicate": "deduplicate_bismark",
    "BismarkMethylationExtractor": "bismark_methylation_extractor",
    "MethylDackelExtract": "MethylDackel",
    "PairtoolsParseSort": "pairtools",
    "CoolerCload": "cooler",
    "CoolerBalance": "cooler",
    "CooltoolsInsulation": "cooltools",
    "ChromosightDetect": "chromosight",
    "DanposDpos": "danpos.py",
    "CRISPresso2": "CRISPResso",
    "MageckTest": "mageck",
    "SpadesAssemble": "spades.py",
    "RnaSpadesAssemble": "rnaspades.py",
    "MetaSpadesAssemble": "metaspades.py",
    "MegahitAssemble": "megahit",
    "UnicyclerAssemble": "unicycler",
    "ShovillAssemble": "shovill",
    "FlyeAssemble": "flye",
    "HifiasmAssemble": "hifiasm",
    "RaconPolish": "racon",
    "MedakaConsensus": "medaka_consensus",
    "TrinityAssemble": "Trinity",
    "QuastQC": "quast.py",
    "BuscoAssess": "busco",
    "ProdigalPredict": "prodigal",
    "ProkkaAnnotate": "prokka",
    "BaktaAnnotate": "bakta",
    "WfmashAlign": "wfmash",
    "SeqwishInduce": "seqwish",
    "SmoothxgPolish": "smoothxg",
    "OdgiStats": "odgi",
    "Kraken2Classify": "kraken2",
    "BrackenAbundance": "bracken",
    "SylphProfile": "sylph",
    "MetaPhlAnProfile": "metaphlan",
    "HumannPathway": "humann",
    "MetaBat2Binning": "metabat2",
    "Dada2Denoise": "Rscript",
    "PhyloseqAnalyze": "Rscript",
    "BarrnaprRNA": "barrnap",
    "AmrFinderPlus": "amrfinder",
    "AbricateScreen": "abricate",
    "NextcladeClassify": "nextclade",
    "PangolinLineage": "pangolin",
    "FreyjaDemix": "freyja",
    "IqTreePhylogeny": "iqtree",
    "FastTreePhylogeny": "FastTree",
    "SourmashSketch": "sourmash",
    "SourmashCompare": "sourmash",
    "MashDist": "mash",
    "SimpleafIndex": "simpleaf",
    "SimpleafQuant": "simpleaf",
    "CellBenderRemoveBackground": "cellbender",
    "IsoQuantLongRead": "isoquant.py",
    "ColabFoldPredict": "colabfold_batch",
    "ESMFoldPredict": "esm-fold",
    "AutoDockVinaDock": "vina",
}


def _http_json(url: str, payload: dict[str, Any] | None = None, timeout: int = 30) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _wf_stem(wf_path: Path) -> str:
    name = wf_path.name
    return name[:-9] if name.endswith(".api.json") else name.removesuffix(".json")


def _load_workflow_prompt(wf_path: Path) -> dict[str, Any]:
    """Load an API prompt dict from either `.api.json` or LiteGraph UI `.json`."""
    data = json.loads(wf_path.read_text(encoding="utf-8"))
    if wf_path.name.endswith(".api.json") or "nodes" not in data:
        return data
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from nodes.registry import NODE_CLASS_MAPPINGS

    link_map = {
        link[0]: [str(link[1]), link[2]]
        for link in data.get("links", [])
    }
    prompt: dict[str, Any] = {}
    for node in data["nodes"]:
        ntype = node["type"]
        inputs: dict[str, Any] = {}
        if ntype in NODE_CLASS_MAPPINGS:
            spec = NODE_CLASS_MAPPINGS[ntype].INPUT_TYPES()
            names = [*spec.get("required", {}), *spec.get("optional", {})]
            inputs = dict(zip(names, node.get("widgets_values", [])))
        for slot in node.get("inputs", []):
            lid = slot.get("link")
            if lid is not None:
                inputs[slot["name"]] = link_map[lid]
        prompt[str(node["id"])] = {
            "class_type": ntype,
            "inputs": inputs,
            "_meta": {"title": node.get("title", ntype)},
        }
    return prompt


def _missing_tools_for_workflow(wf_path: Path, conda_base: Path | None) -> list[str]:
    prompt = _load_workflow_prompt(wf_path)
    missing = []
    seen = set()
    for node in prompt.values():
        tool = NODE_PRIMARY_TOOL.get(node.get("class_type", ""))
        if not tool or tool in seen:
            continue
        seen.add(tool)
        hit = _search_existing_envs(tool, conda_base)
        if hit is None and not shutil.which(tool):
            missing.append(tool)
    return missing


def _order_workflows(workflows: list[Path], conda_base: Path | None) -> tuple[list[tuple[Path, int, list[str]]], list[tuple[Path, int, list[str]]]]:
    wave1, wave2 = [], []
    for wf in workflows:
        n_nodes = len(_load_workflow_prompt(wf))
        missing = _missing_tools_for_workflow(wf, conda_base)
        entry = (wf, n_nodes, missing)
        if not missing:
            wave1.append(entry)
        else:
            wave2.append(entry)

    wave1.sort(key=lambda x: (x[1], x[0].name))
    wave2.sort(key=lambda x: (len(x[2]), x[1], x[0].name))
    return wave1, wave2


def _select_shard(
    queue: list[tuple[int, Path, list[str]]],
    shard_spec: str,
) -> list[tuple[int, Path, list[str]]]:
    """Deterministically partition workflows across N shards (K/N, 1-indexed) with heavy outliers first."""
    if not shard_spec:
        return queue
    k_str, n_str = shard_spec.split("/", 1)
    k, n = int(k_str), int(n_str)
    if k < 1 or k > n or n < 1:
        raise ValueError(f"Invalid --shard {shard_spec!r}; expected K/N with 1 <= K <= N")

    heavy_weights = {
        "nfcore_proteinfold": 20,
        "nfcore_bacass": 11,
        "nfcore_cutandrun": 7,
        "nfcore_bacass_longread": 6,
        "nfcore_genomeassembler": 6,
        "nfcore_genomeassembler_hifi": 5,
    }
    buckets: list[list[tuple[int, Path, list[str]]]] = [[] for _ in range(n)]
    loads = [0] * n

    prioritized = sorted(
        queue,
        key=lambda item: (-heavy_weights.get(_wf_stem(item[1]), 1), _wf_stem(item[1])),
    )
    for item in prioritized:
        w = heavy_weights.get(_wf_stem(item[1]), 1)
        idx = min(range(n), key=lambda i: (loads[i], len(buckets[i]), i))
        buckets[idx].append(item)
        loads[idx] += w

    # Run heaviest workflow first within each shard so long runs overlap concurrently across shards.
    chosen = buckets[k - 1]
    chosen.sort(key=lambda item: (-heavy_weights.get(_wf_stem(item[1]), 1), item[0], _wf_stem(item[1])))
    return chosen


def _extract_wf_conda_env(wf_path: Path) -> str:
    """Resolve workflow conda_env from embedded metadata or engine/envs/*.yaml."""
    wf_name = _wf_stem(wf_path)
    try:
        raw = json.loads(wf_path.read_text(encoding="utf-8"))
        cb = ((raw.get("extra") or {}).get("comfybio") or {}) if isinstance(raw, dict) else {}
        env_meta = str(cb.get("conda_env") or "").strip()
        if env_meta and (REPO_ROOT / "engine" / "envs" / f"{env_meta}.yaml").is_file():
            return env_meta
    except Exception:
        pass
    wf_yaml = REPO_ROOT / "engine" / "envs" / f"{wf_name}.yaml"
    if wf_yaml.is_file():
        return wf_name
    if wf_name.startswith("nfcore_"):
        base_env = "nfcore_" + wf_name.removeprefix("nfcore_").split("_", 1)[0]
        if (REPO_ROOT / "engine" / "envs" / f"{base_env}.yaml").is_file():
            return base_env
    return ""


def _merge_shards(shard_dirs: list[Path], out_dir: Path) -> None:
    """Merge per-shard e2e_summary.json outputs into one unified e2e_summary.{json,tsv}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    merged: dict[str, dict[str, Any]] = {}
    for sdir in shard_dirs:
        sfile = sdir / "e2e_summary.json"
        if sfile.is_file():
            data = json.loads(sfile.read_text(encoding="utf-8"))
            for r in data.get("results", []):
                merged[r["workflow"]] = r
        else:
            for rfile in sorted(sdir.glob("*/result.json")):
                r = json.loads(rfile.read_text(encoding="utf-8"))
                merged[r["workflow"]] = r
    ordered = {k: merged[k] for k in sorted(merged)}
    meta = {
        "merged_from": [str(d) for d in shard_dirs],
        "total_queued": len(ordered),
        "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _write_reports(out_dir, ordered, meta)
    passed = sum(1 for r in ordered.values() if r["status"] == "PASS")
    cached_hits = sum(r.get("cached_nodes", 0) for r in ordered.values())
    print(f"[merged] {passed}/{len(ordered)} PASS, cached_nodes={cached_hits} -> {out_dir}")


def _extract_error(record: dict[str, Any]) -> str:
    msgs = record.get("status", {}).get("messages", [])
    for m_type, m_data in msgs:
        if m_type == "execution_error" and isinstance(m_data, dict):
            node_id = m_data.get("node_id", "?")
            node_type = m_data.get("node_type", "?")
            exc_msg = str(m_data.get("exception_message", "")).strip()
            return f"node {node_id} ({node_type}): {exc_msg}".splitlines()[0][:300]
    return ""


def _wait_for_server(port: int, proc: subprocess.Popen, timeout: int = 180) -> bool:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/system_stats"
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            _http_json(url, timeout=5)
            return True
        except Exception:
            time.sleep(2)
    return False


def _stop_server(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
        proc.wait(timeout=5)


def _sample_tree_rss_mb(pid: int) -> float:
    try:
        import psutil  # type: ignore

        root = psutil.Process(pid)
        procs = [root] + root.children(recursive=True)
        total = 0.0
        for p in procs:
            try:
                total += p.memory_info().rss / (1024 * 1024)
            except psutil.NoSuchProcess:
                pass
        return total
    except Exception:
        return 0.0


def _write_reports(out_root: Path, results: dict[str, dict[str, Any]], meta: dict[str, Any]) -> None:
    ordered = list(results.values())
    passed = sum(1 for r in ordered if r["status"] == "PASS")
    failed = sum(1 for r in ordered if r["status"] != "PASS")
    summary_payload = {
        **meta,
        "updated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "counts": {"total_finished": len(ordered), "pass": passed, "fail": failed},
        "results": ordered,
    }
    tmp_json = out_root / "e2e_summary.json.tmp"
    tmp_json.write_text(json.dumps(summary_payload, indent=2) + "\n", encoding="utf-8")
    tmp_json.replace(out_root / "e2e_summary.json")

    lines = ["workflow\twave\tstatus\twall_seconds\tpeak_rss_mb\tmissing_tools_pre\tnodes\tsummaries\terror"]
    for r in ordered:
        err = (r.get("error") or "").replace("\t", " ").replace("\n", " ")[:240]
        pre = ",".join(r.get("missing_tools_pre") or [])
        lines.append(
            f"{r['workflow']}\t{r['wave']}\t{r['status']}\t{r['wall_seconds']}\t{r.get('peak_rss_mb', 0)}\t"
            f"{pre}\t{r.get('node_count', 0)}\t{r.get('summary_count', 0)}\t{err}"
        )
    tmp_tsv = out_root / "e2e_summary.tsv.tmp"
    tmp_tsv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp_tsv.replace(out_root / "e2e_summary.tsv")


def _log(log_path: Path, msg: str) -> None:
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {msg}\n"
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(line)
    print(line, end="", flush=True)


def run_one_workflow(
    wf_path: Path,
    wave: int,
    missing_pre: list[str],
    *,
    comfy_dir: Path,
    comfy_python: str,
    port: int,
    out_root: Path,
    timeout_s: int,
    conda_base: Path | None,
    extra_envs_dirs: str,
    create_envs: bool,
    disable_disk_cache: bool = False,
    use_prompt_env: bool = False,
) -> dict[str, Any]:
    wf_name = _wf_stem(wf_path)
    wf_dir = out_root / wf_name
    if wf_dir.exists():
        shutil.rmtree(wf_dir)
    wf_out_dir = wf_dir / "outputs"
    wf_out_dir.mkdir(parents=True, exist_ok=True)
    server_log = wf_dir / "server.log"

    env = os.environ.copy()
    env["COMFYBIO_PREFER_EXISTING_ENVS"] = "1"
    env["COMFYBIO_CREATE_ENVS"] = "1" if create_envs else "0"
    if disable_disk_cache:
        env["COMFYBIO_DISABLE_DISK_CACHE"] = "1"
    else:
        env.pop("COMFYBIO_DISABLE_DISK_CACHE", None)
    if conda_base:
        env["CONDA_PREFIX"] = str(conda_base)
        env["PATH"] = f"{conda_base / 'bin'}:{env.get('PATH', '')}"
        mamba = conda_base / "bin" / "mamba"
        conda = conda_base / "bin" / "conda"
        if mamba.is_file():
            env["CONDA_EXE"] = str(mamba)
        elif conda.is_file():
            env["CONDA_EXE"] = str(conda)
    if extra_envs_dirs:
        env["COMFYBIO_EXTRA_ENVS_DIRS"] = extra_envs_dirs

    wf_env = _extract_wf_conda_env(wf_path)
    if use_prompt_env or not wf_env:
        env.pop("COMFYBIO_WORKFLOW_ENV", None)
    else:
        env["COMFYBIO_WORKFLOW_ENV"] = wf_env

    prompt = _load_workflow_prompt(wf_path)
    node_count = len(prompt)
    cmd = [
        comfy_python,
        str(comfy_dir / "main.py"),
        "--listen",
        "127.0.0.1",
        "--port",
        str(port),
        "--cpu",
        "--output-directory",
        str(wf_out_dir),
    ]

    t0 = time.time()
    peak_rss = 0.0
    proc: subprocess.Popen | None = None
    with open(server_log, "w", encoding="utf-8") as srv_fh:
        proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            stdout=srv_fh,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    try:
        if not _wait_for_server(port, proc, timeout=180):
            return {
                "workflow": wf_name,
                "wave": wave,
                "status": "SERVER_FAILED",
                "wall_seconds": round(time.time() - t0, 2),
                "peak_rss_mb": 0.0,
                "missing_tools_pre": missing_pre,
                "node_count": node_count,
                "summary_count": 0,
                "error": f"ComfyUI failed to start on port {port}; see {server_log.name}",
            }

        prompt_payload: dict[str, Any] = {"prompt": prompt, "client_id": str(uuid.uuid4())}
        if use_prompt_env and wf_env:
            prompt_payload["extra_data"] = {"comfybio": {"conda_env": wf_env}}
        queued = _http_json(
            f"http://127.0.0.1:{port}/prompt",
            prompt_payload,
            timeout=30,
        )
        if queued.get("node_errors"):
            return {
                "workflow": wf_name,
                "wave": wave,
                "status": "VALIDATION_ERROR",
                "wall_seconds": round(time.time() - t0, 2),
                "peak_rss_mb": 0.0,
                "missing_tools_pre": missing_pre,
                "node_count": node_count,
                "summary_count": 0,
                "error": json.dumps(queued["node_errors"])[:300],
            }

        prompt_id = queued["prompt_id"]
        deadline = (time.time() + timeout_s) if timeout_s > 0 else None
        history_rec: dict[str, Any] | None = None

        while deadline is None or time.time() < deadline:
            peak_rss = max(peak_rss, _sample_tree_rss_mb(proc.pid))
            if proc.poll() is not None:
                return {
                    "workflow": wf_name,
                    "wave": wave,
                    "status": "SERVER_CRASHED",
                    "wall_seconds": round(time.time() - t0, 2),
                    "peak_rss_mb": round(peak_rss, 1),
                    "missing_tools_pre": missing_pre,
                    "node_count": node_count,
                    "summary_count": 0,
                    "error": f"ComfyUI exited unexpectedly with code {proc.returncode}",
                }
            try:
                hist = _http_json(f"http://127.0.0.1:{port}/history/{prompt_id}", timeout=15)
                if prompt_id in hist and hist[prompt_id].get("status", {}).get("completed") is not None:
                    history_rec = hist[prompt_id]
                    break
            except Exception:
                pass
            time.sleep(2.0)

        if history_rec is None:
            try:
                _http_json(f"http://127.0.0.1:{port}/interrupt", {}, timeout=5)
            except Exception:
                pass
            return {
                "workflow": wf_name,
                "wave": wave,
                "status": "TIMEOUT",
                "wall_seconds": round(time.time() - t0, 2),
                "peak_rss_mb": round(peak_rss, 1),
                "missing_tools_pre": missing_pre,
                "node_count": node_count,
                "summary_count": 0,
                "error": f"Timed out after {timeout_s}s",
            }

        summaries: dict[str, Any] = {}
        try:
            summaries = _http_json(f"http://127.0.0.1:{port}/comfybio/summaries", timeout=10)
        except Exception:
            pass

        (wf_dir / "history.json").write_text(json.dumps(history_rec, indent=2) + "\n", encoding="utf-8")
        (wf_dir / "summaries.json").write_text(json.dumps(summaries, indent=2) + "\n", encoding="utf-8")

        status_str = history_rec.get("status", {}).get("status_str", "error")
        passed = status_str == "success"
        err = "" if passed else _extract_error(history_rec)
        summary_map = summaries.get("summaries", summaries) if isinstance(summaries, dict) else {}
        cached_nodes = sum(
            1 for v in summary_map.values() if isinstance(v, dict) and v.get("status") == "CACHED"
        )
        result = {
            "workflow": wf_name,
            "wave": wave,
            "status": "PASS" if passed else "FAIL",
            "wall_seconds": round(time.time() - t0, 2),
            "peak_rss_mb": round(peak_rss, 1),
            "missing_tools_pre": missing_pre,
            "node_count": node_count,
            "summary_count": len(summary_map),
            "cached_nodes": cached_nodes,
            "conda_env": wf_env,
            "disable_disk_cache": disable_disk_cache,
            "use_prompt_env": use_prompt_env,
            "outputs_produced": len(history_rec.get("outputs", {})),
            "error": err,
        }
        (wf_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return result
    finally:
        _stop_server(proc)


def main() -> None:
    default_comfy = REPO_ROOT.parents[1] if REPO_ROOT.parent.name == "custom_nodes" else REPO_ROOT.parent / "ComfyUI"
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--comfy-dir", type=Path, default=default_comfy)
    ap.add_argument("--python", dest="comfy_python", default=sys.executable)
    ap.add_argument("--port", type=int, default=8188)
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "_runs" / "e2e_all_workflows")
    ap.add_argument("--extra-envs-dirs", default="")
    ap.add_argument("--wave", choices=("all", "1", "2"), default="all")
    ap.add_argument("--only", default="", help="Comma-separated workflow names (without .json/.api.json)")
    ap.add_argument("--exclude", default="", help="Comma-separated workflow names (without .json/.api.json) to skip")
    ap.add_argument("--timeout", type=int, default=1800, help="Per-workflow timeout in seconds (<= 0 disables timeout)")
    ap.add_argument("--no-create-envs", action="store_true")
    ap.add_argument("--disable-disk-cache", action="store_true", help="Force cold run via COMFYBIO_DISABLE_DISK_CACHE=1")
    ap.add_argument("--use-prompt-env", action="store_true", help="Bind Conda env via POST /prompt extra_data instead of COMFYBIO_WORKFLOW_ENV")
    ap.add_argument("--shard", default="", help="Partition queue into K/N shards (e.g. 1/4)")
    ap.add_argument("--merge-shards", default="", help="Comma-separated shard output directories to merge")
    ap.add_argument("--force", action="store_true", help="Rerun workflows that already passed")
    args = ap.parse_args()

    if args.merge_shards:
        shard_dirs = [Path(p.strip()).resolve() for p in args.merge_shards.split(",") if p.strip()]
        _merge_shards(shard_dirs, args.out_dir.resolve())
        return

    out_root = args.out_dir.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    log_path = out_root / "e2e_progress.log"

    if args.extra_envs_dirs:
        os.environ["COMFYBIO_EXTRA_ENVS_DIRS"] = args.extra_envs_dirs
    conda_base = get_conda_base()

    ui_wfs = sorted(p for p in (REPO_ROOT / "workflows").glob("nfcore_*.json") if not p.name.endswith(".api.json"))
    all_wfs = [p.with_suffix(".api.json") if p.with_suffix(".api.json").is_file() else p for p in ui_wfs]
    if args.only:
        selected = {_wf_stem(Path(x.strip())) for x in args.only.split(",") if x.strip()}
        all_wfs = [wf for wf in all_wfs if _wf_stem(wf) in selected]
    if args.exclude:
        excluded = {_wf_stem(Path(x.strip())) for x in args.exclude.split(",") if x.strip()}
        all_wfs = [wf for wf in all_wfs if _wf_stem(wf) not in excluded]

    wave1, wave2 = _order_workflows(all_wfs, conda_base)
    queue: list[tuple[int, Path, list[str]]] = []
    if args.wave in ("all", "1"):
        queue.extend((1, wf, m) for wf, _, m in wave1)
    if args.wave in ("all", "2"):
        queue.extend((2, wf, m) for wf, _, m in wave2)
    queue = _select_shard(queue, args.shard)

    results: dict[str, dict[str, Any]] = {}
    summary_file = out_root / "e2e_summary.json"
    only_selected = {_wf_stem(Path(x.strip())) for x in args.only.split(",") if x.strip()} if args.only else set()
    if summary_file.is_file() and not args.force:
        try:
            prev = json.loads(summary_file.read_text(encoding="utf-8"))
            for r in prev.get("results", []):
                if r.get("status") == "PASS" or (only_selected and r.get("workflow") not in only_selected):
                    results[r["workflow"]] = r
        except Exception:
            pass

    meta = {
        "pid": os.getpid(),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "comfy_dir": str(args.comfy_dir),
        "comfy_python": args.comfy_python,
        "port": args.port,
        "wave1_count": len(wave1),
        "wave2_count": len(wave2),
        "total_queued": len(queue),
    }
    _write_reports(out_root, results, meta)
    _log(log_path, f"START pid={os.getpid()} total={len(queue)} wave1={len(wave1)} wave2={len(wave2)} port={args.port}")

    for idx, (wave, wf_path, missing_pre) in enumerate(queue, start=1):
        wf_name = _wf_stem(wf_path)
        if not args.force and wf_name in results and results[wf_name].get("status") == "PASS":
            _log(log_path, f"[{idx}/{len(queue)}] SKIP {wf_name} (already PASS)")
            continue
        _log(log_path, f"[{idx}/{len(queue)}] RUN  {wf_name} (wave={wave}, missing_pre={missing_pre})")
        res = run_one_workflow(
            wf_path,
            wave,
            missing_pre,
            comfy_dir=args.comfy_dir,
            comfy_python=args.comfy_python,
            port=args.port,
            out_root=out_root,
            timeout_s=args.timeout,
            conda_base=conda_base,
            extra_envs_dirs=args.extra_envs_dirs,
            create_envs=not args.no_create_envs,
            disable_disk_cache=args.disable_disk_cache,
            use_prompt_env=args.use_prompt_env,
        )
        results[wf_name] = res
        _write_reports(out_root, results, meta)
        extra_msg = f" | {res['error']}" if res.get("error") else ""
        _log(
            log_path,
            f"[{idx}/{len(queue)}] {res['status']:4s} {wf_name} ({res['wall_seconds']}s, rss={res.get('peak_rss_mb', 0)}MB, summaries={res.get('summary_count', 0)}){extra_msg}",
        )

    meta["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _write_reports(out_root, results, meta)
    passed = sum(1 for r in results.values() if r["status"] == "PASS")
    _log(log_path, f"DONE pass={passed}/{len(results)}")


if __name__ == "__main__":
    main()
