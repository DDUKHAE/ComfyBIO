"""Structural integrity checks for engine/envs/*.yaml, tool mappings, and workflow metadata."""

import ast
import json
from pathlib import Path

import yaml

from bioflow.runtime import command_runner as cr

ROOT = Path(__file__).resolve().parents[1]

BINARY_TO_CONDA_PKG: dict[str, str] = {
    "AdapterRemoval": "adapterremoval",
    "adapterremoval": "adapterremoval",
    "CRISPResso": "crispresso2",
    "FastTree": "fasttree",
    "FastTreeMP": "fasttree",
    "ITSx": "itsx",
    "MethylDackel": "methyldackel",
    "SEACR_1.3.sh": "seacr",
    "STAR": "star",
    "SnpSift": "snpsift",
    "Trinity": "trinity",
    "abacas.pl": "abacas",
    "amrfinder": "ncbi-amrfinderplus",
    "annotatePeaks.pl": "homer",
    "bamCoverage": "deeptools",
    "bbduk.sh": "bbmap",
    "bbsplit.sh": "bbmap",
    "bedGraphToBigWig": "ucsc-bedgraphtobigwig",
    "bismark_genome_preparation": "bismark",
    "bismark_methylation_extractor": "bismark",
    "bowtie-build": "bowtie",
    "bowtie2-build": "bowtie2",
    "colabfold_batch": "colabfold",
    "computeMatrix": "deeptools",
    "configureStrelkaGermlineWorkflow.py": "strelka",
    "configureStrelkaSomaticWorkflow.py": "strelka",
    "danpos.py": "danpos",
    "deduplicate_bismark": "bismark",
    "esm-fold": "fair-esm",
    "featureCounts": "subread",
    "findMotifsGenome.pl": "homer",
    "findPeaks": "homer",
    "fusion_report": "fusion-report",
    "gatk": "gatk4",
    "hisat2-build": "hisat2",
    "infer_experiment.py": "rseqc",
    "iqtree2": "iqtree",
    "isoquant.py": "isoquant",
    "iss": "insilicoseq",
    "jgi_summarize_bam_contig_depths": "metabat2",
    "lastal": "last",
    "lastdb": "last",
    "makeTagDirectory": "homer",
    "mapDamage": "mapdamage2",
    "medaka_consensus": "medaka",
    "metaspades.py": "spades",
    "miRDeep2.pl": "mirdeep2",
    "plotHeatmap": "deeptools",
    "plotProfile": "deeptools",
    "quast.py": "quast",
    "repair.sh": "bbmap",
    "rnaspades.py": "spades",
    "rsem-calculate-expression": "rsem",
    "rsem-prepare-reference": "rsem",
    "snpEff": "snpeff",
    "spades.py": "spades",
    "suppa.py": "suppa",
    "trim_galore": "trim-galore",
    "vina": "autodock-vina",
    "wgsim": "samtools",
}


def _yaml_pkg_names(yaml_path: Path) -> set[str]:
    doc = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    pkgs: set[str] = set()
    for dep in doc.get("dependencies") or []:
        if isinstance(dep, str):
            pkgs.add(dep.split("=")[0].split(">")[0].split("<")[0].strip().lower())
    return pkgs


def test_all_env_yamls_valid_and_conflict_free():
    yaml_files = sorted(cr.ENV_SPEC_DIR.glob("*.yaml"))
    assert len(yaml_files) >= 50
    for ypath in yaml_files:
        doc = yaml.safe_load(ypath.read_text(encoding="utf-8"))
        assert isinstance(doc, dict), f"{ypath.name}: expected mapping"
        assert doc.get("name") == ypath.stem, f"{ypath.name}: name mismatch"
        assert doc.get("channels"), f"{ypath.name}: empty channels"
        deps = [d for d in (doc.get("dependencies") or []) if isinstance(d, str)]
        assert deps, f"{ypath.name}: empty dependencies"
        pkgs = _yaml_pkg_names(ypath)
        if "strelka" in pkgs:
            py_specs = [d.replace(" ", "").lower() for d in deps if d.strip().lower().startswith("python")]
            assert not any(
                s.startswith(("python>=3", "python=3", "python==3")) for s in py_specs
            ), f"{ypath.name}: strelka conflicts with Python 3 ({py_specs})"


def test_every_node_tool_and_package_is_mapped_and_backed_by_yaml():
    node_tools: list[tuple[str, str, str | None]] = []
    for py in sorted((ROOT / "nodes").rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8", errors="replace"), filename=str(py))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func.id if isinstance(node.func, ast.Name) else (
                node.func.attr if isinstance(node.func, ast.Attribute) else ""
            )
            if fn not in ("require_tool", "find_tool"):
                continue
            arg0 = node.args[0] if node.args else None
            arg1 = node.args[1] if len(node.args) > 1 else None
            for kw in node.keywords:
                if kw.arg in ("executable", "name", "tool"):
                    arg0 = kw.value
                if kw.arg in ("bioconda_pkg", "required_pkg", "requested_env"):
                    arg1 = kw.value
            t_val = arg0.value if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str) else None
            p_val = arg1.value if isinstance(arg1, ast.Constant) and isinstance(arg1.value, str) else None
            if t_val:
                node_tools.append((str(py.relative_to(ROOT)), t_val, p_val))

    assert node_tools
    for rel, tool, pkg in node_tools:
        assert tool in cr.DEFAULT_TOOL_ENV_MAPPINGS, f"{rel}: tool '{tool}' missing from DEFAULT_TOOL_ENV_MAPPINGS"
        if tool in ("Rscript", "python") and pkg and pkg not in ("r-base", "python"):
            pkg_l = pkg.lower()
            assert pkg_l in cr.PACKAGE_ENV_MAPPINGS, f"{rel}: package '{pkg}' missing from PACKAGE_ENV_MAPPINGS"
            target_env = cr.PACKAGE_ENV_MAPPINGS[pkg_l]
            spec = cr.ENV_SPEC_DIR / f"{target_env}.yaml"
            assert spec.is_file(), f"Missing YAML spec for PACKAGE_ENV_MAPPINGS[{pkg_l!r}]={target_env}"
            assert pkg_l in _yaml_pkg_names(spec), f"{spec.name} missing dependency '{pkg_l}'"

    for tool, env_name in cr.DEFAULT_TOOL_ENV_MAPPINGS.items():
        spec = cr.ENV_SPEC_DIR / f"{env_name}.yaml"
        assert spec.is_file(), f"DEFAULT_TOOL_ENV_MAPPINGS[{tool!r}]={env_name} has no YAML at {spec}"
        pkgs = _yaml_pkg_names(spec)
        if tool == "Rscript":
            assert any(p == "r-base" or p.startswith(("bioconductor-", "r-")) for p in pkgs), (
                f"{spec.name} mapped for Rscript has no R package"
            )
            continue
        expected_pkg = BINARY_TO_CONDA_PKG.get(tool, tool.lower())
        assert expected_pkg in pkgs, f"{spec.name} (mapped from tool '{tool}') missing package '{expected_pkg}'"


def test_all_workflow_conda_env_metadata_specs_exist():
    ui_files = sorted(p for p in (ROOT / "workflows").glob("*.json") if not p.name.endswith(".api.json"))
    assert ui_files
    for wf in ui_files:
        meta = json.loads(wf.read_text(encoding="utf-8")).get("extra", {}).get("comfybio", {})
        cenv = meta.get("conda_env")
        cspec = meta.get("conda_env_spec")
        if cenv:
            assert (cr.ENV_SPEC_DIR / f"{cenv}.yaml").is_file(), f"{wf.name}: missing YAML for conda_env={cenv}"
        if cspec:
            assert (ROOT / cspec).is_file(), f"{wf.name}: missing conda_env_spec={cspec}"
