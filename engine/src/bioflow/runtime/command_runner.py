import contextlib
import contextvars
import datetime
import json
import os
import shlex
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


WORKFLOW_TOOL_ENV_MAPPINGS: dict[str, str] = {
    # Preprocessing & QC
    "sortmerna": "nfcore_rnaseq",
    "bbduk.sh": "nfcore_fastqrepair",
    "bbsplit.sh": "nfcore_detaxizer",
    "repair.sh": "nfcore_fastqrepair",
    "umi_tools": "nfcore_clipseq",
    "AdapterRemoval": "nfcore_eager",
    "adapterremoval": "nfcore_eager",
    "porechop": "nfcore_nanoseq",
    "seqkit": "nfcore_genomeqc",
    "wgsim": "nfcore_readsimulator",
    "iss": "nfcore_readsimulator",
    "fastqc": "nfcore_seqinspector",
    "multiqc": "nfcore_seqinspector",
    "qualimap": "nfcore_rnaseq",
    "mosdepth": "nfcore_sarek",
    "mirtrace": "nfcore_smrnaseq",
    # Aligners & MSA
    "bowtie": "nfcore_smrnaseq",
    "bowtie-build": "nfcore_smrnaseq",
    "bwa": "nfcore_sarek",
    "minimap2": "nfcore_nanoseq",
    "lastdb": "nfcore_pairgenomealign",
    "lastal": "nfcore_pairgenomealign",
    "mafft": "nfcore_multiplesequencealign",
    "clustalo": "nfcore_multiplesequencealign",
    # BAM & Track Processing
    "picard": "nfcore_sarek",
    "bamtools": "nfcore_chipseq",
    "bamCoverage": "nfcore_atacseq",
    "computeMatrix": "nfcore_atacseq",
    "plotProfile": "nfcore_atacseq",
    "plotHeatmap": "nfcore_atacseq",
    # Quantification & Specialized RNA
    "featureCounts": "nfcore_rnaseq",
    "miRDeep2.pl": "nfcore_smrnaseq",
    "mirtop": "nfcore_smrnaseq",
    "seqcluster": "nfcore_smrnaseq",
    "arriba": "nfcore_rnafusion",
    "fusion_report": "nfcore_rnafusion",
    "suppa.py": "nfcore_rnasplice",
    "slamdunk": "nfcore_slamseq",
    "ribotish": "nfcore_riboseq",
    "pureclip": "nfcore_clipseq",
    "paraclu": "nfcore_cageseq",
    "gseapy": "nfcore_differentialabundance",
    # Variant Calling
    "bcftools": "nfcore_sarek",
    "gatk": "nfcore_sarek",
    "configureStrelkaGermlineWorkflow.py": "strelka",
    "configureStrelkaSomaticWorkflow.py": "strelka",
    "snpEff": "nfcore_sarek",
    "SnpSift": "nfcore_sarek",
    "ivar": "nfcore_viralrecon",
    "sniffles": "nfcore_nanoseq",
    "cuteSV": "nfcore_nanoseq",
    "mapDamage": "nfcore_eager",
    # Epigenomics
    "macs3": "nfcore_atacseq",
    "SEACR_1.3.sh": "nfcore_cutandrun",
    "makeTagDirectory": "nfcore_atacseq",
    "findPeaks": "nfcore_atacseq",
    "annotatePeaks.pl": "nfcore_atacseq",
    "findMotifsGenome.pl": "nfcore_atacseq",
    "bismark_genome_preparation": "nfcore_methylseq",
    "bismark": "nfcore_methylseq",
    "deduplicate_bismark": "nfcore_methylseq",
    "bismark_methylation_extractor": "nfcore_methylseq",
    "MethylDackel": "nfcore_methylseq",
    "pairtools": "nfcore_hic",
    "cooler": "nfcore_hic",
    "cooltools": "nfcore_hic",
    "chromosight": "nfcore_hic",
    "danpos.py": "nfcore_mnaseseq",
    "CRISPResso": "nfcore_crisprseq",
    "mageck": "nfcore_crisprseq",
    # Assembly & Annotation & Pangenome
    "spades.py": "nfcore_bacass",
    "rnaspades.py": "nfcore_denovotranscript",
    "metaspades.py": "nfcore_mag",
    "megahit": "nfcore_mag",
    "unicycler": "nfcore_bacass",
    "shovill": "nfcore_bacass",
    "flye": "nfcore_genomeassembler",
    "hifiasm": "nfcore_genomeassembler",
    "racon": "nfcore_genomeassembler",
    "medaka_consensus": "nfcore_genomeassembler",
    "abacas.pl": "nfcore_viralrecon",
    "Trinity": "nfcore_denovotranscript",
    "quast.py": "nfcore_genomeqc",
    "busco": "nfcore_genomeqc",
    "prodigal": "nfcore_mag",
    "prokka": "nfcore_bacass",
    "bakta": "nfcore_funcscan",
    "wfmash": "nfcore_pangenome",
    "seqwish": "nfcore_pangenome",
    "smoothxg": "nfcore_pangenome",
    "odgi": "nfcore_pangenome",
    # Metagenomics & Phylogenetics & Virology
    "kraken2": "nfcore_taxprofiler",
    "bracken": "nfcore_taxprofiler",
    "sylph": "nfcore_taxprofiler",
    "metaphlan": "nfcore_taxprofiler",
    "humann": "nfcore_funcprofiler",
    "metabat2": "nfcore_mag",
    "jgi_summarize_bam_contig_depths": "nfcore_mag",
    "barrnap": "nfcore_ampliseq",
    "ITSx": "nfcore_ampliseq",
    "amrfinder": "nfcore_funcscan",
    "abricate": "nfcore_funcscan",
    "nextclade": "nfcore_viralrecon",
    "pangolin": "nfcore_viralrecon",
    "freyja": "nfcore_viralrecon",
    "iqtree2": "nfcore_bactmap",
    "iqtree": "nfcore_bactmap",
    "FastTreeMP": "nfcore_multiplesequencealign",
    "FastTree": "nfcore_multiplesequencealign",
    "sourmash": "nfcore_kmermaid",
    "mash": "nfcore_kmermaid",
    # Single-Cell & Structural
    "simpleaf": "nfcore_scrnaseq",
    "cellbender": "nfcore_scrnaseq",
    "isoquant.py": "nfcore_isoseq",
    "isoquant": "nfcore_scnanoseq",
    "colabfold_batch": "nfcore_proteinfold",
    "esm-fold": "nfcore_proteinfold",
    "vina": "vina",
    "python": "nfcore_scrnaseq",
}

DEFAULT_TOOL_ENV_MAPPINGS: dict[str, str] = {
    **WORKFLOW_TOOL_ENV_MAPPINGS,
    "fastp": "bulk_rna_seq",
    "salmon": "bulk_rna_seq",
    "Rscript": "bulk_rna_seq",
    "STAR": "bulk_rna_seq",
    "trimmomatic": "bulk_rna_seq",
    "cutadapt": "bulk_rna_seq",
    "rsem-prepare-reference": "bulk_rna_seq",
    "rsem-calculate-expression": "bulk_rna_seq",
    "samtools": "bulk_rna_seq",
    "bedtools": "bulk_rna_seq",
    "bedGraphToBigWig": "bulk_rna_seq",
    "infer_experiment.py": "bulk_rna_seq",
    "preseq": "preseq",
    "hisat2": "rnaseq_aligners",
    "hisat2-build": "rnaseq_aligners",
    "bowtie2": "rnaseq_aligners",
    "bowtie2-build": "rnaseq_aligners",
    "bwa-mem2": "rnaseq_aligners",
    "kallisto": "rnaseq_aligners",
    "stringtie": "rnaseq_aligners",
    "trim_galore": "rnaseq_aligners",
}

PACKAGE_ENV_MAPPINGS: dict[str, str] = {
    # R / Bioconductor packages
    "bioconductor-deseq2": "bulk_rna_seq",
    "bioconductor-tximport": "bulk_rna_seq",
    "r-jsonlite": "bulk_rna_seq",
    "bioconductor-dupradar": "nfcore_rnaseq",
    "bioconductor-edger": "nfcore_differentialabundance",
    "bioconductor-dexseq": "nfcore_rnasplice",
    "bioconductor-dada2": "nfcore_ampliseq",
    "bioconductor-phyloseq": "nfcore_ampliseq",
    "bioconductor-biostrings": "nfcore_ampliseq",
    "bioconductor-summarizedexperiment": "nfcore_ampliseq",
    # Python library packages
    "scanpy": "nfcore_scrnaseq",
    "anndata": "nfcore_scrnaseq",
    "leidenalg": "nfcore_scrnaseq",
    "biopython": "nfcore_multiplesequencealign",
    "fair-esm": "nfcore_proteinfold",
}

_ACTIVE_WORKFLOW_ENV: str | None = None
_SCOPED_WORKFLOW_ENV: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_comfybio_workflow_env",
    default=None,
)


def _normalize_env_name(env_name: str | None) -> str | None:
    if not env_name:
        return None
    clean = str(env_name).strip()
    return clean or None


def set_active_workflow_env(env_name: str | None) -> None:
    """Pin tool resolution fallback to a per-workflow Conda environment (e.g. 'nfcore_rnaseq')."""
    global _ACTIVE_WORKFLOW_ENV
    _ACTIVE_WORKFLOW_ENV = _normalize_env_name(env_name)


@contextlib.contextmanager
def scoped_workflow_env(env_name: str | None):
    """Bind a per-workflow Conda environment to the current execution context without global races."""
    normalized = _normalize_env_name(env_name)
    if not normalized:
        yield
        return
    token = _SCOPED_WORKFLOW_ENV.set(normalized)
    try:
        yield
    finally:
        _SCOPED_WORKFLOW_ENV.reset(token)


def get_active_workflow_env() -> str | None:
    """Return active workflow Conda env: COMFYBIO_WORKFLOW_ENV > scoped ContextVar > module fallback."""
    env = os.environ.get("COMFYBIO_WORKFLOW_ENV", "").strip()
    if env:
        return env
    scoped = _SCOPED_WORKFLOW_ENV.get()
    if scoped:
        return scoped
    return _ACTIVE_WORKFLOW_ENV


def extract_workflow_conda_env(payload: Any) -> str | None:
    """Extract workflow metadata `extra.comfybio.conda_env` from a ComfyUI prompt payload or extra_data."""
    if not isinstance(payload, dict):
        return None
    extra_data = payload.get("extra_data") if "extra_data" in payload else payload
    if not isinstance(extra_data, dict):
        return None
    candidates = []
    extra_png = extra_data.get("extra_pnginfo")
    if isinstance(extra_png, dict):
        wf = extra_png.get("workflow")
        if isinstance(wf, dict):
            candidates.append(wf.get("extra"))
    candidates.append(extra_data)
    for holder in candidates:
        if isinstance(holder, dict):
            cb = holder.get("comfybio")
            if isinstance(cb, dict):
                env = str(cb.get("conda_env") or "").strip()
                if env:
                    return env
    return None


def get_conda_base() -> Path | None:
    """Find the base directory for conda / miniconda installation."""
    if "CONDA_PREFIX" in os.environ:
        base = Path(os.environ["CONDA_PREFIX"])
        if (base / "envs").exists():
            return base
        if base.parent.name == "envs":
            return base.parent.parent

    for candidate in [
        Path("/opt/miniconda3"),
        Path("/opt/anaconda3"),
        Path.home() / "miniforge3",
        Path.home() / "mambaforge",
        Path.home() / "miniconda3",
        Path.home() / "anaconda3",
    ]:
        if candidate.exists() and (candidate / "envs").exists():
            return candidate

    conda_which = shutil.which("conda")
    if conda_which:
        p = Path(conda_which).resolve()
        # usually .../bin/conda -> base is parent of bin
        base = p.parent.parent
        if (base / "envs").exists():
            return base

    return None


ENV_SPEC_DIR = Path(__file__).resolve().parents[3] / "envs"
# ponytail: one process-wide lock; two ComfyUI processes creating the same env at once can still race.
_ENV_CREATE_LOCK = threading.Lock()
_PREFERRED_ENV_ORDER = (
    "bulk_rna_seq",
    "parallel_smoke",
    "rnaseq_aligners",
    "epigenomics",
    "variant_analysis",
    "metagenome",
    "genome_assembly",
    "featurecounts",
    "preseq",
    "unicycler",
)


def _find_tool_in_env_dir(env_dir: Path, tool: str) -> str | None:
    if not env_dir.is_dir():
        return None
    for candidate_name in (tool, f"{tool}.py"):
        bin_path = env_dir / "bin" / candidate_name
        if bin_path.exists() and os.access(bin_path, os.X_OK):
            return str(bin_path)
    return None


def _conda_meta_package_names(env_dir: Path) -> set[str] | None:
    """Return lowercase conda package names from <env_dir>/conda-meta/*.json.

    Returns None when conda-meta has no JSON records (e.g. lightweight unit-test stub envs)
    so callers do not falsely reject stub environments.
    """
    meta_dir = env_dir / "conda-meta"
    if not meta_dir.is_dir():
        return None
    names: set[str] = set()
    try:
        with os.scandir(meta_dir) as it:
            for entry in it:
                if entry.name.endswith(".json") and entry.is_file():
                    parts = entry.name[:-5].rsplit("-", 2)
                    if len(parts) == 3:
                        names.add(parts[0].lower())
    except OSError:
        return None
    return names or None


def _env_has_package(env_dir: Path, required_pkg: str) -> bool:
    """Check if a Conda env provides *required_pkg* via conda-meta or Python dist-info."""
    req = required_pkg.strip().lower()
    if not req or req in ("r-base", "python"):
        return True
    pkg_names = _conda_meta_package_names(env_dir)
    if pkg_names is None:
        return True
    req_dash = req.replace("_", "-")
    if req in pkg_names or req_dash in pkg_names:
        return True
    lib_dir = env_dir / "lib"
    if lib_dir.is_dir():
        req_norm = req.replace("-", "_")
        for sp in lib_dir.glob("python*/site-packages"):
            try:
                with os.scandir(sp) as it:
                    for entry in it:
                        low = entry.name.lower()
                        if low.endswith(".dist-info"):
                            dist_name = low[:-10].rsplit("-", 1)[0].replace("-", "_")
                            if dist_name == req_norm:
                                return True
            except OSError:
                pass
    return False


def _parse_condarc_envs_dirs(rc_path: Path) -> list[Path]:
    """Extract `envs_dirs` entries from a .condarc file without external YAML deps."""
    if not rc_path.is_file():
        return []
    try:
        lines = rc_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []

    paths: list[Path] = []
    in_envs_dirs = False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not in_envs_dirs:
            if stripped == "envs_dirs:" or stripped.startswith("envs_dirs:"):
                after = stripped.split(":", 1)[1].strip()
                if after and not after.startswith("#") and after != "[]":
                    # Support inline bracketed YAML flow list e.g. envs_dirs: [/a, /b]
                    inner = after.split("#", 1)[0].strip()
                    if inner.startswith("[") and inner.endswith("]"):
                        for part in inner[1:-1].split(","):
                            tok = part.strip().strip("\"'")
                            if tok:
                                paths.append(Path(tok).expanduser())
                        break
                in_envs_dirs = True
            continue
        if not line[0].isspace() and not stripped.startswith("-"):
            break
        if stripped.startswith("-"):
            raw = stripped[1:].strip()
            if len(raw) >= 2 and raw[0] in ("'", '"') and raw[0] in raw[1:]:
                q = raw[0]
                raw = raw[1 : raw.index(q, 1)]
            else:
                raw = raw.split(" #", 1)[0].split("\t#", 1)[0].strip()
                if raw.startswith("#"):
                    raw = ""
            if raw:
                paths.append(Path(raw).expanduser())
    return paths


def _extra_envs_roots(conda_base: Path | None) -> list[Path]:
    """Collect existing secondary Conda environment directories from env vars and .condarc."""
    candidates: list[Path] = []
    for var_name in ("COMFYBIO_EXTRA_ENVS_DIRS", "CONDA_ENVS_PATH"):
        for raw_dir in filter(None, os.environ.get(var_name, "").split(os.pathsep)):
            candidates.append(Path(raw_dir).expanduser())

    rc_files: list[Path] = []
    condarc_env = os.environ.get("CONDARC", "").strip()
    if condarc_env:
        rc_files.append(Path(condarc_env).expanduser())
    if conda_base is not None:
        rc_files.append(conda_base / ".condarc")
    if os.environ.get("COMFYBIO_IGNORE_CONDARC", "0") != "1":
        allow_home_rc = False
        if conda_base is None:
            allow_home_rc = True
        else:
            try:
                base_res = conda_base.resolve()
                home_res = Path.home().resolve()
                allow_home_rc = base_res.is_relative_to(home_res) or base_res.is_relative_to(Path("/opt"))
            except OSError:
                allow_home_rc = False
        if allow_home_rc:
            rc_files.append(Path.home() / ".condarc")

    seen_rc: set[Path] = set()
    for rc in rc_files:
        try:
            rc_res = rc.resolve()
        except OSError:
            continue
        if rc_res in seen_rc:
            continue
        seen_rc.add(rc_res)
        candidates.extend(_parse_condarc_envs_dirs(rc_res))

    roots: list[Path] = []
    seen_roots: set[Path] = set()
    for cand in candidates:
        if not cand.is_dir():
            continue
        try:
            cand_res = cand.resolve()
        except OSError:
            continue
        if cand_res not in seen_roots:
            seen_roots.add(cand_res)
            roots.append(cand)
    return roots


def _search_existing_envs(
    tool: str,
    conda_base: Path | None,
    required_pkg: str | None = None,
) -> tuple[str, str] | None:
    envs_roots: list[Path] = []
    seen_roots: set[Path] = set()
    if conda_base and (conda_base / "envs").exists():
        primary = conda_base / "envs"
        envs_roots.append(primary)
        try:
            seen_roots.add(primary.resolve())
        except OSError:
            pass
    for p in _extra_envs_roots(conda_base):
        try:
            p_res = p.resolve()
        except OSError:
            continue
        if p_res not in seen_roots:
            seen_roots.add(p_res)
            envs_roots.append(p)

    def _hit_in(env_path: Path) -> str | None:
        hit = _find_tool_in_env_dir(env_path, tool)
        if not hit:
            return None
        if required_pkg and not _env_has_package(env_path, required_pkg):
            return None
        return hit

    # Prioritise canonical existing envs before general scan; inspect 'comfybio' last
    # because some binaries there require newer glibc than older host kernels/libs.
    for pref in _PREFERRED_ENV_ORDER:
        for root in envs_roots:
            hit = _hit_in(root / pref)
            if hit:
                return pref, hit

    deferred: list[Path] = []
    for root in envs_roots:
        for env_path in sorted(root.iterdir()):
            if not env_path.is_dir():
                continue
            if env_path.name == "comfybio":
                deferred.append(env_path)
                continue
            hit = _hit_in(env_path)
            if hit:
                return env_path.name, hit
    for env_path in deferred:
        hit = _hit_in(env_path)
        if hit:
            return env_path.name, hit
    return None


def _env_looks_installed(env_dir: Path) -> bool:
    return (env_dir / "conda-meta").is_dir() or (env_dir / "bin").is_dir()


def _emit_env_progress(env_name: str, phase: str, line: str, elapsed_s: float) -> None:
    """Publish live Conda env provisioning progress via ComfyUI PromptServer WebSocket and active node tracker."""
    payload = {
        "env_name": env_name,
        "phase": phase,
        "line": line,
        "elapsed_s": round(float(elapsed_s), 1),
    }
    try:
        from server import PromptServer  # type: ignore

        inst = getattr(PromptServer, "instance", None)
        if inst is not None:
            inst.send_sync("comfybio.env_progress", payload)
    except Exception:
        pass
    try:
        from nodes.common import _CURRENT_PROGRESS  # type: ignore

        tracker = _CURRENT_PROGRESS.get()
        if tracker is not None and hasattr(tracker, "set_status"):
            tracker.set_status(f"⏳ Installing Conda env '{env_name}' ({int(elapsed_s)}s): {line[:60]}")
    except Exception:
        pass


def ensure_env(env_name: str, conda_base: Path) -> None:
    """Create <conda_base>/envs/<env_name> from engine/envs/<env_name>.yaml if it is missing,
    as Snakemake does for a rule's conda env. Raises if creation fails.
    COMFYBIO_CREATE_ENVS=0 turns this off (offline machines, the test suite)."""
    if os.environ.get("COMFYBIO_CREATE_ENVS", "1") == "0":
        return
    prefix = conda_base / "envs" / env_name
    spec = ENV_SPEC_DIR / f"{env_name}.yaml"
    if _env_looks_installed(prefix) or not spec.exists():
        return
    with _ENV_CREATE_LOCK:
        if _env_looks_installed(prefix):
            return
        if prefix.exists():
            shutil.rmtree(prefix, ignore_errors=True)
        mamba = (
            os.environ.get("CONDA_EXE")
            if os.environ.get("CONDA_EXE", "").endswith("mamba")
            else (
                str(conda_base / "bin" / "mamba")
                if (conda_base / "bin" / "mamba").is_file()
                else shutil.which("mamba")
            )
        )
        conda = mamba or os.environ.get("CONDA_EXE") or shutil.which("conda") or str(conda_base / "bin" / "conda")
        print(f"[ComfyBIO] Creating Conda environment '{env_name}' from {spec} (first use; this can take minutes)")
        t_start = time.monotonic()
        last_emit = 0.0
        _emit_env_progress(env_name, "starting", f"Creating Conda environment from {spec.name}", 0.0)
        tail: deque[str] = deque(maxlen=12)
        proc = subprocess.Popen(
            [conda, "env", "create", "-y", "-f", str(spec), "-p", str(prefix)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        if proc.stdout is not None:
            for line in proc.stdout:
                print(line, end="", flush=True)
                stripped = line.strip()
                if stripped:
                    tail.append(stripped)
                    now = time.monotonic()
                    if now - last_emit >= 0.4:
                        last_emit = now
                        _emit_env_progress(env_name, "installing", stripped, now - t_start)
        rc = proc.wait()
        # A zero exit code alone is not trusted: a declined or interrupted solve can leave no env behind.
        if rc or not (prefix / "conda-meta").is_dir():
            if prefix.exists() and not _env_looks_installed(prefix):
                shutil.rmtree(prefix, ignore_errors=True)
            detail = ("\n" + "\n".join(tail)) if tail else ""
            _emit_env_progress(env_name, "failed", f"Failed with exit code {rc}", time.monotonic() - t_start)
            raise RuntimeError(f"Creating Conda environment '{env_name}' from {spec} failed (exit {rc}).{detail}")
        _emit_env_progress(env_name, "done", f"Environment '{env_name}' ready", time.monotonic() - t_start)


def resolve_tool_environment(
    tool: str,
    requested_env: str | None = None,
    required_pkg: str | None = None,
) -> tuple[str, str]:
    """Resolve the execution environment and executable path for a bioinformatics tool.

    Returns:
        (env_name, executable_path)

    Raises:
        EnvironmentError: If requested_env is specified but does not exist.
        FileNotFoundError: If the tool cannot be found in the specified or canonical environments.
    """
    _tool_aliases = {
        "AdapterRemoval": ("AdapterRemoval", "adapterremoval", "adapterremoval3"),
        "isoquant.py": ("isoquant.py", "isoquant"),
        "iqtree2": ("iqtree2", "iqtree", "iqtree3"),
        "FastTreeMP": ("FastTreeMP", "FastTree", "fasttree"),
    }
    tool_candidates = _tool_aliases.get(tool, (tool,))
    is_interpreter = tool in ("Rscript", "python")
    pkg_key = required_pkg.strip().lower() if (is_interpreter and required_pkg) else None
    check_pkg = pkg_key if (pkg_key and pkg_key not in ("r-base", "python")) else None

    def _find_candidates_in_env_dir(env_dir: Path) -> str | None:
        if check_pkg and not _env_has_package(env_dir, check_pkg):
            return None
        for cand in tool_candidates:
            hit = _find_tool_in_env_dir(env_dir, cand)
            if hit:
                return hit
        return None

    # Explicit override for runs that must use specific tool builds (e.g. the original
    # paper's versions in $WORK/paper_bin): COMFYBIO_TOOL_PATH is searched before any env.
    for d in filter(None, os.environ.get("COMFYBIO_TOOL_PATH", "").split(os.pathsep)):
        for cand_name in tool_candidates:
            cand = Path(d) / cand_name
            if cand.is_file() and os.access(cand, os.X_OK):
                return "COMFYBIO_TOOL_PATH", str(cand)

    conda_base = get_conda_base()

    if requested_env:
        # User/Workflow explicitly requested a specific conda environment
        if not conda_base or not (conda_base / "envs" / requested_env).exists():
            raise EnvironmentError(
                f"Requested conda environment '{requested_env}' does not exist. "
                f"Silent fallback to PATH is prohibited for reproducibility."
            )
        env_dir = conda_base / "envs" / requested_env
        for cand_name in tool_candidates:
            bin_path = env_dir / "bin" / cand_name
            if bin_path.exists() and os.access(bin_path, os.X_OK):
                return requested_env, str(bin_path)
            # Check alternative common extensions or names (e.g. spades -> spades.py)
            if (env_dir / "bin" / f"{cand_name}.py").exists():
                return requested_env, str(env_dir / "bin" / f"{cand_name}.py")
        raise FileNotFoundError(
            f"Tool '{tool}' not found in conda environment '{requested_env}' at {env_dir / 'bin'}."
        )

    prefer_existing = os.environ.get("COMFYBIO_PREFER_EXISTING_ENVS", "1") != "0"

    # Check active per-workflow Conda environment first (creates from engine/envs/<wf_env>.yaml on first run)
    workflow_env = get_active_workflow_env()
    strict_workflow_runtime = (
        tool in ("Rscript", "python")
        and bool(workflow_env)
        and (workflow_env not in ("nfcore_rnaseq", "nfcore_dualrnaseq") or required_pkg is not None)
    )
    if workflow_env and conda_base:
        if not prefer_existing or strict_workflow_runtime:
            ensure_env(workflow_env, conda_base)
        if (conda_base / "envs" / workflow_env).exists():
            hit = _find_candidates_in_env_dir(conda_base / "envs" / workflow_env)
            if hit:
                return workflow_env, hit

    # Fall back to canonical tool -> workflow/domain mapping (package-aware for interpreters)
    canonical_env = (
        PACKAGE_ENV_MAPPINGS.get(pkg_key) if pkg_key else None
    ) or DEFAULT_TOOL_ENV_MAPPINGS.get(tool)
    if canonical_env and conda_base:
        if not prefer_existing:
            ensure_env(canonical_env, conda_base)
        if (conda_base / "envs" / canonical_env).exists():
            hit = _find_candidates_in_env_dir(conda_base / "envs" / canonical_env)
            if hit:
                return canonical_env, hit

    # Search existing Conda environments (and COMFYBIO_EXTRA_ENVS_DIRS if set)
    for cand_name in tool_candidates:
        existing_hit = _search_existing_envs(cand_name, conda_base, required_pkg=check_pkg)
        if existing_hit:
            return existing_hit

    # When prefer_existing delayed creation, create workflow/canonical env only if still missing
    if prefer_existing and conda_base:
        for target_env in dict.fromkeys(e for e in (workflow_env, canonical_env) if e):
            ensure_env(target_env, conda_base)
            hit = _find_candidates_in_env_dir(conda_base / "envs" / target_env)
            if hit:
                return target_env, hit

    # Finally check system PATH as a fallback if no conda environment provided it
    for cand_name in tool_candidates:
        system_tool = shutil.which(cand_name)
        if system_tool:
            return "system_path", system_tool

    raise FileNotFoundError(
        f"Tool '{tool}' could not be resolved in any registered conda environment or system PATH."
    )


def validate_extra_command_conflicts(extra_command: str, managed_flags: set[str] | list[str]) -> list[str]:
    """Parse extra_command tokens and check for conflicts with UI-managed flags.

    Raises ValueError if a conflicting option is present.
    """
    tokens = parse_extra_command_tokens(extra_command)
    managed_set = set(managed_flags)
    for token in tokens:
        if token.startswith("-"):
            flag_name = token.split("=")[0]
            if flag_name in managed_set:
                raise ValueError(
                    f"Conflict detected: option '{flag_name}' in extra_command conflicts with UI-managed parameter."
                )
    return tokens


@dataclass(frozen=True)
class CommandRecord:
    argv: list[str]
    cwd: Path
    dry_run: bool
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    environment: str = ""
    duration_seconds: float = 0.0
    stdout_path: Path | None = None
    stderr_path: Path | None = None
    manifest_path: Path | None = None


@dataclass
class DryRunCommandRunner:
    commands: list[CommandRecord] = field(default_factory=list)

    def run(self, argv: list[str], cwd: Path, **kwargs: Any) -> CommandRecord:
        record = CommandRecord(argv=argv, cwd=cwd, dry_run=True)
        self.commands.append(record)
        try:
            self.export_manifest(cwd)
        except Exception:
            pass
        return record

    def export_manifest(self, output_dir: Path) -> tuple[Path, Path]:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        sh_path = output_dir / "run_manifest.sh"
        json_path = output_dir / "run_manifest.json"

        sh_lines = ["#!/usr/bin/env bash", "set -euo pipefail", ""]
        manifest_data = []
        for i, cmd in enumerate(self.commands, 1):
            argv_str = " ".join(shlex.quote(arg) for arg in cmd.argv)
            sh_lines.append(f"# Step {i}: CWD={cmd.cwd}")
            sh_lines.append(f"(cd {shlex.quote(str(cmd.cwd))} && {argv_str})")
            sh_lines.append("")

            manifest_data.append({
                "step": i,
                "argv": cmd.argv,
                "cwd": str(cmd.cwd),
                "dry_run": cmd.dry_run,
                "returncode": cmd.returncode,
            })

        sh_path.write_text("\n".join(sh_lines) + "\n", encoding="utf-8")
        sh_path.chmod(0o755)
        json_path.write_text(json.dumps(manifest_data, indent=2) + "\n", encoding="utf-8")
        return sh_path, json_path


@dataclass
class CondaCommandRunner:
    commands: list[CommandRecord] = field(default_factory=list)

    def run(self, argv: list[str], cwd: Path) -> CommandRecord:
        sub_env = os.environ.copy()
        sub_env["CONDA_NO_PLUGINS"] = "true"
        completed = subprocess.run(
            argv,
            check=False,
            cwd=cwd,
            capture_output=True,
            text=True,
            env=sub_env,
        )
        record = CommandRecord(
            argv=argv,
            cwd=cwd,
            dry_run=False,
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
        self.commands.append(record)
        if completed.returncode != 0:
            raise RuntimeError(
                f"Command failed with exit code {completed.returncode}: {' '.join(argv)}\n{completed.stderr}"
            )
        try:
            self.export_manifest(cwd)
        except Exception:
            pass
        return record

    def export_manifest(self, output_dir: Path) -> tuple[Path, Path]:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        sh_path = output_dir / "run_manifest.sh"
        json_path = output_dir / "run_manifest.json"

        sh_lines = ["#!/usr/bin/env bash", "set -euo pipefail", ""]
        manifest_data = []
        for i, cmd in enumerate(self.commands, 1):
            argv_str = " ".join(shlex.quote(arg) for arg in cmd.argv)
            sh_lines.append(f"# Step {i}: CWD={cmd.cwd}")
            sh_lines.append(f"(cd {shlex.quote(str(cmd.cwd))} && {argv_str})")
            sh_lines.append("")

            manifest_data.append({
                "step": i,
                "argv": cmd.argv,
                "cwd": str(cmd.cwd),
                "dry_run": cmd.dry_run,
                "returncode": cmd.returncode,
            })

        sh_path.write_text("\n".join(sh_lines) + "\n", encoding="utf-8")
        sh_path.chmod(0o755)
        json_path.write_text(json.dumps(manifest_data, indent=2) + "\n", encoding="utf-8")
        return sh_path, json_path


class BioCommandRunner:
    """High-reliability command runner for bioinformatics CLI tools.

    Provides:
    - Dynamic Conda environment resolution and isolated execution
    - Streaming execution logs directly to disk (preventing memory exhaustion)
    - Comprehensive audit manifest generation (run_manifest.json & run_manifest.sh)
    - Input & output artifact tracking
    """

    @classmethod
    def run(
        cls,
        argv: list[str],
        cwd: Path | str,
        env_name: str | None = None,
        node_type: str = "",
        node_id: str = "",
        workflow_id: str = "",
        inputs: list[str | Path] | None = None,
        outputs: list[str | Path] | None = None,
        extra_command: str = "",
        managed_flags: set[str] | list[str] | None = None,
    ) -> CommandRecord:
        cwd_path = Path(cwd).resolve()
        cwd_path.mkdir(parents=True, exist_ok=True)

        # Validate extra_command against managed flags if provided
        extra_tokens: list[str] = []
        if extra_command.strip():
            extra_tokens = validate_extra_command_conflicts(extra_command, managed_flags or set())

        full_argv = list(argv) + extra_tokens

        # Resolve executable and environment
        tool_name = Path(full_argv[0]).name
        resolved_env, exec_path = resolve_tool_environment(tool_name, env_name)
        full_argv[0] = exec_path

        # Setup environment variables for execution
        exec_env = os.environ.copy()
        exec_bin_dir = str(Path(exec_path).parent)
        exec_env["PATH"] = f"{exec_bin_dir}:{exec_env.get('PATH', '')}"
        exec_env["CONDA_NO_PLUGINS"] = "true"

        # Prepare log files
        stdout_log = cwd_path / "stdout.log"
        stderr_log = cwd_path / "stderr.log"

        # Record inputs metadata
        input_records: list[dict[str, Any]] = []
        if inputs:
            for inp in inputs:
                p = Path(inp).resolve()
                if p.exists():
                    st = p.stat()
                    input_records.append({
                        "path": str(p),
                        "exists": True,
                        "size": st.st_size,
                        "mtime_ns": st.st_mtime_ns,
                    })
                else:
                    input_records.append({"path": str(p), "exists": False})

        start_time_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        t0 = time.perf_counter()

        with open(stdout_log, "w", encoding="utf-8") as out_f, open(stderr_log, "w", encoding="utf-8") as err_f:
            proc = subprocess.run(
                full_argv,
                cwd=str(cwd_path),
                stdout=out_f,
                stderr=err_f,
                check=False,
                env=exec_env,
            )

        duration = time.perf_counter() - t0
        end_time_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        returncode = proc.returncode

        # Record outputs metadata
        output_records: list[dict[str, Any]] = []
        if outputs:
            for out in outputs:
                p = Path(out).resolve()
                if p.exists():
                    st = p.stat()
                    output_records.append({
                        "path": str(p),
                        "exists": True,
                        "size": st.st_size,
                        "mtime_ns": st.st_mtime_ns,
                    })
                else:
                    output_records.append({"path": str(p), "exists": False})

        # Generate run_manifest.json and run_manifest.sh
        manifest_data = {
            "node_type": node_type or tool_name,
            "node_id": node_id,
            "workflow_id": workflow_id,
            "environment": resolved_env,
            "executable": exec_path,
            "argv": full_argv,
            "cwd": str(cwd_path),
            "start_time": start_time_iso,
            "end_time": end_time_iso,
            "duration_seconds": round(duration, 4),
            "returncode": returncode,
            "status": "SUCCESS" if returncode == 0 else "FAILED",
            "stdout_log": str(stdout_log),
            "stderr_log": str(stderr_log),
            "inputs": input_records,
            "outputs": output_records,
        }

        manifest_json_path = cwd_path / "run_manifest.json"
        manifest_json_path.write_text(json.dumps(manifest_data, indent=2) + "\n", encoding="utf-8")

        manifest_sh_path = cwd_path / "run_manifest.sh"
        sh_lines = [
            "#!/usr/bin/env bash",
            "set -euo pipefail",
            f"# Execution manifest for {node_type or tool_name}",
            f"# Environment: {resolved_env}",
            f"export PATH={shlex.quote(exec_bin_dir)}:$PATH",
            f"cd {shlex.quote(str(cwd_path))}",
            " ".join(shlex.quote(a) for a in full_argv),
            "",
        ]
        manifest_sh_path.write_text("\n".join(sh_lines), encoding="utf-8")
        manifest_sh_path.chmod(0o755)

        record = CommandRecord(
            argv=full_argv,
            cwd=cwd_path,
            dry_run=False,
            returncode=returncode,
            environment=resolved_env,
            duration_seconds=duration,
            stdout_path=stdout_log,
            stderr_path=stderr_log,
            manifest_path=manifest_json_path,
        )

        if returncode != 0:
            # Read last 15 lines of stderr for concise and diagnostic error message
            stderr_tail = ""
            if stderr_log.exists():
                lines = stderr_log.read_text(encoding="utf-8", errors="replace").splitlines()
                stderr_tail = "\n".join(lines[-15:])
            raise RuntimeError(
                f"[{node_type or tool_name}] failed with returncode {returncode}.\n"
                f"Command: {' '.join(full_argv)}\n"
                f"Stderr tail:\n{stderr_tail}\n"
                f"Audit logs saved to: {cwd_path}"
            )

        return record


def conda_command(env_name: str, executable: str, *args: str) -> list[str]:
    return ["conda", "run", "-n", env_name, executable, *args]


def parse_extra_command_tokens(extra_command: str) -> list[str]:
    tokens: list[str] = []
    for raw_line in extra_command.splitlines() or [extra_command]:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        tokens.extend(shlex.split(line))
    return tokens


def fastp_trim_argv(env_name: str, sample, sample_output_dir, threads, extra_command="") -> list[str]:
    out = Path(sample_output_dir)
    args = ["-i", str(sample.fastq_1)]
    if sample.fastq_2 is not None:
        args += ["-I", str(sample.fastq_2)]
    args += ["--out1", str(out / "R1.fastq")]
    if sample.fastq_2 is not None:
        args += ["--out2", str(out / "R2.fastq")]
    args += ["-w", str(threads), "-j", str(out / "fastp.json"), "-h", str(out / "fastp.html")]
    return conda_command(env_name, "fastp", *args, *parse_extra_command_tokens(extra_command))

