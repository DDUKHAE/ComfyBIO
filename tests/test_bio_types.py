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


def test_no_node_inputs_have_advanced_folding():
    for node_name, cls in NODE_CLASS_MAPPINGS.items():
        spec = cls.INPUT_TYPES()
        for sec in ("required", "optional"):
            for pname, pdecl in (spec.get(sec) or {}).items():
                cfg = pdecl[1] if isinstance(pdecl, tuple) and len(pdecl) > 1 and isinstance(pdecl[1], dict) else {}
                assert not cfg.get("advanced"), f"{node_name}.{sec}.{pname} must not carry advanced=True"
