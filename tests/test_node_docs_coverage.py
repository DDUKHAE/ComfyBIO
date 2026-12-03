"""Offline tests for ComfyBIO node documentation and parameter tooltip coverage."""

from __future__ import annotations

from nodes import NODE_CLASS_MAPPINGS


def test_all_nodes_have_description_and_high_tooltip_coverage():
    missing_desc: list[str] = []
    total_params = 0
    with_tooltip = 0
    missing_tooltips: list[str] = []

    for name, cls in sorted(NODE_CLASS_MAPPINGS.items()):
        desc = str(getattr(cls, "DESCRIPTION", "") or "").strip()
        if not desc:
            missing_desc.append(name)
        spec = cls.INPUT_TYPES()
        for sec in ("required", "optional"):
            for pname, pdecl in (spec.get(sec) or {}).items():
                total_params += 1
                cfg = pdecl[1] if isinstance(pdecl, tuple) and len(pdecl) > 1 and isinstance(pdecl[1], dict) else {}
                if str(cfg.get("tooltip") or "").strip():
                    with_tooltip += 1
                else:
                    missing_tooltips.append(f"{name}.{pname}")

    assert not missing_desc, f"Nodes missing DESCRIPTION: {missing_desc}"
    coverage = with_tooltip / max(total_params, 1)
    assert coverage >= 0.95, f"Tooltip coverage {coverage:.1%} < 95%; missing sample: {missing_tooltips[:10]}"
