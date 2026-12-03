"""ComfyBIO custom-node package organized by analysis stage."""
import sys
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parents[1]
_ENGINE_SRC = _ROOT_DIR / "engine" / "src"

if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))
if str(_ENGINE_SRC) not in sys.path:
    sys.path.insert(0, str(_ENGINE_SRC))

STAGE_PACKAGES = (
    "inputs",
    "preprocessing",
    "qc",
    "alignment",
    "bam_processing",
    "quantification",
    "differential_expression",
    "variant_calling",
    "epigenomics",
    "assembly",
    "metagenomics",
    "single_cell",
    "structural_biology",
    "visualization",
)

# Expose stage subpackages directly on nodes.__path__ so legacy imports such as
# `from nodes import fastp` continue to resolve without duplicating files.
_NODES_DIR = Path(__file__).resolve().parent
for _stage in STAGE_PACKAGES:
    _stage_dir = str(_NODES_DIR / _stage)
    if _stage_dir not in __path__:
        __path__.append(_stage_dir)

from .registry import (
    NODE_CLASS_MAPPINGS,
    NODE_DISPLAY_NAME_MAPPINGS,
)

__all__ = [
    "STAGE_PACKAGES",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
]
