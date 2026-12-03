"""Tests ensuring every node exposing extra_command actually consumes it safely."""

from __future__ import annotations

import ast
import inspect
import textwrap
import pytest

from nodes import NODE_CLASS_MAPPINGS
from nodes.common import (
    _ExtraToken,
    deduplicate_argv_flags,
    parse_python_extra_kwargs,
    safe_extra_tokens,
)


def _node_exposes_extra_command(cls) -> bool:
    input_spec = cls.INPUT_TYPES() if callable(getattr(cls, "INPUT_TYPES", None)) else {}
    for bucket in ("required", "optional"):
        if "extra_command" in (input_spec.get(bucket) or {}):
            return True
    return False


def _has_discarded_extra_command(fn_src: str) -> bool:
    """Detect dummy assignments like `_unused = safe_extra_tokens(extra_command)`."""
    src = f"class _Dummy:\n{fn_src}" if fn_src[:1].isspace() else fn_src
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.startswith("_"):
                    call_text = ast.unparse(node.value)
                    if "safe_extra_tokens" in call_text and "extra_command" in call_text:
                        return True
    return False


def test_all_extra_command_nodes_actually_consume_extra_command():
    offenders: list[str] = []
    discarded: list[str] = []
    for name, cls in sorted(NODE_CLASS_MAPPINGS.items()):
        if not _node_exposes_extra_command(cls):
            continue
        fn_name = getattr(cls, "FUNCTION", "run")
        fn = getattr(cls, fn_name, None)
        assert fn is not None, f"{name} missing FUNCTION {fn_name}"
        try:
            src = inspect.getsource(fn)
            mod_src = inspect.getsource(inspect.getmodule(cls))
        except (OSError, TypeError):
            src = ""
            mod_src = ""
        if "extra_command" not in src and "extra_command" not in mod_src:
            offenders.append(name)
        elif _has_discarded_extra_command(src):
            discarded.append(name)
    assert not offenders, f"Nodes expose extra_command without referencing it: {offenders}"
    assert not discarded, f"Nodes discard safe_extra_tokens(extra_command): {discarded}"


def test_deduplicate_argv_flags_preserves_base_flags():
    argv = [
        "fastp",
        "-i",
        "in1.fq",
        "-o",
        "out1.fq",
        "-w",
        "4",
        "-i",
        "ignored_base_if_repeat?",  # plain str stays untouched!
        *safe_extra_tokens("-w 8 --qualified_quality_phred 20"),
    ]
    out = deduplicate_argv_flags(argv)
    # Non-extra base arguments stay untouched; overriding _ExtraToken `-w 8` is dropped
    assert out[:7] == ["fastp", "-i", "in1.fq", "-o", "out1.fq", "-w", "4"]
    assert "ignored_base_if_repeat?" in out
    assert "8" not in out
    assert "--qualified_quality_phred" in out
    assert "20" in out


def test_deduplicate_argv_flags_keeps_distinct_extra_flags():
    argv = [
        "tool",
        "--threads",
        "2",
        *_ExtraToken("--threads").split(),  # not valid, use safe_extra_tokens below
    ]
    argv = [
        "tool",
        "--threads",
        "2",
        *safe_extra_tokens("--threads=8 --min_len 50 --min_len 100"),
    ]
    out = deduplicate_argv_flags(argv)
    assert out == ["tool", "--threads", "2", "--min_len", "50"]


def test_parse_python_extra_kwargs_validates_types_and_keys():
    allowed = {"n_top_genes": int, "flavor": str, "inplace": bool}
    parsed = parse_python_extra_kwargs('n_top_genes=3000 flavor="seurat" inplace=false', allowed)
    assert parsed == {"n_top_genes": 3000, "flavor": "seurat", "inplace": False}

    with pytest.raises(ValueError, match="unsupported option"):
        parse_python_extra_kwargs("bad_key=1", allowed)

    with pytest.raises(ValueError, match="expected key=value"):
        parse_python_extra_kwargs("not_a_kwarg", allowed)

    with pytest.raises(ValueError, match="expected type"):
        parse_python_extra_kwargs("n_top_genes='abc'", allowed)
