"""Offline tests for the semantic BIO_* port type system and widget registration parity."""

from __future__ import annotations

import json
from pathlib import Path

from nodes import NODE_CLASS_MAPPINGS
from nodes.bio_types import (
    BIO_ALIGNMENT,
    BIO_ALL_WIDGET_TYPES,
    BIO_ANY,
    BIO_CORE_TYPES,
    BIO_DIR,
    BIO_FASTQ,
    BIO_SEQ,
    validate_bio_connection,
)


def test_every_used_bio_input_type_is_registered_in_python_and_js():
    used: set[str] = set()
    for cls in NODE_CLASS_MAPPINGS.values():
        spec = cls.INPUT_TYPES()
        for sec in ("required", "optional"):
            for pdecl in (spec.get(sec) or {}).values():
                t = pdecl[0] if isinstance(pdecl, tuple) else pdecl
                if isinstance(t, str) and "BIO_" in t:
                    used.add(t)

    assert len(BIO_CORE_TYPES) == 12
    missing_py = used - set(BIO_ALL_WIDGET_TYPES)
    assert not missing_py, f"BIO_* types missing from BIO_ALL_WIDGET_TYPES: {missing_py}"

    widgets_js = Path("web/js/comfybio_widgets.js").read_text(encoding="utf-8")
    for btype in used:
        assert f'"{btype}"' in widgets_js, f"BIO_* type {btype!r} missing from web/js/comfybio_widgets.js"


def test_bio_connection_compatibility_rules():
    assert not validate_bio_connection(BIO_FASTQ, BIO_ALIGNMENT)
    assert validate_bio_connection(BIO_FASTQ, BIO_SEQ)
    assert validate_bio_connection(BIO_DIR, BIO_ANY)
    assert validate_bio_connection("STRING", BIO_ANY)
    assert not validate_bio_connection(BIO_FASTQ, "STRING")


def test_all_62_workflows_pass_semantic_link_type_validation():
    for wf_path in sorted(Path("workflows").glob("nfcore_*.json")):
        graph = json.loads(wf_path.read_text(encoding="utf-8"))
        by_id = {n["id"]: n for n in graph["nodes"]}
        for lid, src, sslot, dst, dslot, ltype in graph["links"]:
            src_type = by_id[src]["outputs"][sslot]["type"]
            dst_type = by_id[dst]["inputs"][dslot]["type"]
            assert src_type == ltype
            assert validate_bio_connection(src_type, dst_type), (
                f"{wf_path.name} link {lid}: incompatible {src_type} -> {dst_type}"
            )


def test_advanced_optional_flags_and_no_linked_advanced_inputs():
    deseq_opt = NODE_CLASS_MAPPINGS["DESeq2"].INPUT_TYPES()["optional"]
    expected_deseq_adv = {
        "alpha",
        "lfc_threshold",
        "fit_type",
        "covariate_cols",
        "sf_type",
        "threads",
        "use_tximport",
        "extra_command",
        "lfc_shrinkage",
        "design_formula",
        "contrasts_csv",
        "output_dir",
    }
    for pname in expected_deseq_adv:
        assert deseq_opt[pname][1].get("advanced") is True, f"DESeq2.{pname} should be advanced=True"
    for pname in ("condition_col", "contrast_reference", "contrast_target"):
        assert not deseq_opt[pname][1].get("advanced"), f"DESeq2.{pname} should remain visible (not advanced)"

    ref_opt = NODE_CLASS_MAPPINGS["ReferenceBundle"].INPUT_TYPES()["optional"]
    for pname in ("known_sites_vcf", "aligner_index_dir", "db_dir", "auto_tx2gene", "auto_faidx", "output_dir"):
        assert ref_opt[pname][1].get("advanced") is True, f"ReferenceBundle.{pname} should be advanced=True"
    for pname in ("genome_fasta", "gtf_file", "transcriptome_fasta"):
        assert not ref_opt[pname][1].get("advanced"), f"ReferenceBundle.{pname} should remain visible"

    for wf_path in sorted(Path("workflows").glob("nfcore_*.json")):
        graph = json.loads(wf_path.read_text(encoding="utf-8"))
        for node in graph["nodes"]:
            cls = NODE_CLASS_MAPPINGS.get(node["type"])
            if cls is None:
                continue
            opt = cls.INPUT_TYPES().get("optional") or {}
            for inp in node.get("inputs", []):
                if inp.get("link") is not None and inp["name"] in opt:
                    cfg = opt[inp["name"]][1] if len(opt[inp["name"]]) > 1 and isinstance(opt[inp["name"]][1], dict) else {}
                    assert not cfg.get("advanced"), (
                        f"{wf_path.name}: linked input {node['type']}.{inp['name']} must not be advanced=True"
                    )
