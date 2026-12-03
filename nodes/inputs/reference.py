"""ReferenceBundle node for managing genome FASTA, GTF, indexes, DBs, and auto tx2gene derivation.

Python packages: none
External binary: samtools (optional, only when auto_faidx=True and .fai is missing)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    from ..common import (
        discover_files,
        ensure_fasta_index,
        resolve_output_dir,
        resolve_repo_relative_path,
    )
    from ..quantification.tximport import parse_gtf_to_tx2gene
except (ImportError, ValueError):
    try:
        from .common import (
            discover_files,
            ensure_fasta_index,
            resolve_output_dir,
            resolve_repo_relative_path,
        )
        from .tximport import parse_gtf_to_tx2gene
    except (ImportError, ValueError):
        from nodes.common import (
            discover_files,
            ensure_fasta_index,
            resolve_output_dir,
            resolve_repo_relative_path,
        )
        from nodes.quantification.tximport import parse_gtf_to_tx2gene

_CATALOG_PATH = Path(__file__).resolve().parents[2] / "data" / "reference_catalog.json"


def load_reference_catalog() -> list[dict[str, Any]]:
    if not _CATALOG_PATH.is_file():
        return []
    try:
        data = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
        refs = data.get("references") or []
        return [r for r in refs if isinstance(r, dict) and r.get("id")]
    except Exception:
        return []


def _preset_choices() -> list[str]:
    return ["custom"] + [str(r["id"]) for r in load_reference_catalog()]


def _resolve_optional_asset(raw: str, extensions: tuple[str, ...] | None = None, expect_dir: bool = False) -> str:
    txt = resolve_repo_relative_path((raw or "").strip())
    if not txt:
        return ""
    p = Path(txt).expanduser().resolve()
    if expect_dir:
        return str(p) if p.exists() else ""
    if p.is_file():
        return str(p)
    if p.is_dir() and extensions:
        hits = discover_files(str(p), "reference", extensions)
        return str(hits[0]) if hits else ""
    return str(p) if p.exists() else ""


class ReferenceBundle:
    """Centralize reference FASTA, GTF, transcriptome, VCF, index, DB, and derived tx2gene."""

    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Inputs"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = (
        "genome_fasta",
        "gtf_file",
        "transcriptome_fasta",
        "known_sites_vcf",
        "aligner_index_dir",
        "db_dir",
        "tx2gene_tsv",
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "preset": (_preset_choices(), {"default": "custom"}),
            },
            "optional": {
                "genome_fasta": ("STRING", {"default": ""}),
                "gtf_file": ("STRING", {"default": ""}),
                "transcriptome_fasta": ("STRING", {"default": ""}),
                "known_sites_vcf": ("STRING", {"default": ""}),
                "aligner_index_dir": ("STRING", {"default": ""}),
                "db_dir": ("STRING", {"default": ""}),
                "auto_tx2gene": ("BOOLEAN", {"default": True}),
                "auto_faidx": ("BOOLEAN", {"default": False}),
                "output_dir": ("STRING", {"default": ""}),
            },
        }

    def run(
        self,
        preset="custom",
        genome_fasta="",
        gtf_file="",
        transcriptome_fasta="",
        known_sites_vcf="",
        aligner_index_dir="",
        db_dir="",
        auto_tx2gene=True,
        auto_faidx=False,
        output_dir="",
    ):
        entry: dict[str, Any] = {}
        if preset and preset != "custom":
            for item in load_reference_catalog():
                if item.get("id") == preset:
                    entry = item
                    break

        fa = _resolve_optional_asset(genome_fasta or str(entry.get("genome_fasta") or ""), (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz"))
        gtf = _resolve_optional_asset(gtf_file or str(entry.get("gtf_file") or ""), (".gtf", ".gtf.gz", ".gff", ".gff3"))
        tx_fa = _resolve_optional_asset(transcriptome_fasta or str(entry.get("transcriptome_fasta") or ""), (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz"))
        vcf = _resolve_optional_asset(known_sites_vcf or str(entry.get("known_sites_vcf") or ""), (".vcf", ".vcf.gz", ".bcf"))
        idx_dir = _resolve_optional_asset(aligner_index_dir or str(entry.get("aligner_index_dir") or ""), expect_dir=True)
        db = _resolve_optional_asset(db_dir or str(entry.get("db_dir") or ""), expect_dir=True)

        if preset != "custom" and not any((fa, gtf, tx_fa, vcf, idx_dir, db)):
            urls = entry.get("urls") or {}
            raise FileNotFoundError(
                f"Reference preset {preset!r} has no local files installed yet. "
                f"Specify local paths or download from catalog URLs via Reference Manager: {list(urls.values())[:2]}"
            )

        out = resolve_output_dir(output_dir, "ReferenceBundle")
        if auto_faidx and fa:
            ensure_fasta_index(Path(fa))

        tx2gene_path = ""
        if auto_tx2gene and gtf:
            tx2gene_tsv = out / "tx2gene.tsv"
            annot_tsv = out / "gene_annotation.tsv"
            try:
                parse_gtf_to_tx2gene(Path(gtf), tx2gene_tsv, gene_annot_out=annot_tsv)
                tx2gene_path = str(tx2gene_tsv)
            except Exception:
                tx2gene_path = ""

        return fa, gtf, tx_fa, vcf, idx_dir, db, tx2gene_path


NODE_CLASS_MAPPINGS = {"ReferenceBundle": ReferenceBundle}
NODE_DISPLAY_NAME_MAPPINGS = {"ReferenceBundle": "Reference Bundle & tx2gene Provider"}
