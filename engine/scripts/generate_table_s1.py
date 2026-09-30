#!/usr/bin/env python
"""Generate supplementary_table_s1_node_catalog.md and docs/node-verification-matrix.md.

Node names, display names and categories come from the live registry. Verification tiers and
their evidence are written here by hand, because a tier states evidence that was actually
obtained; it cannot be derived from the code. A registered node missing from every tier set
fails the script, so a new node cannot slip into the table without a decision.

Usage:
  python engine/scripts/generate_table_s1.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from nodes.registry import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS  # noqa: E402

TIER_NAMES = {
    "L2": "L2 · 독립 기준선 수치 동등성 (Independent numerical concordance)",
    "L1+S": "L1+S · 실행 계약 + 출력 스모크 (Contract + output smoke)",
    "L1": "L1 · 등록 계약만 검증 (Registration contract only)",
}

E1 = "E1: native CLI (paper versions) 대비 사전 등록 허용오차, 차이 0 (results/paper_validation/stability/report)"
L2 = {
    "Cutadapt": E1 + "; 통과 read pair",
    "STARAlignReads": E1 + "; uniquely/multi-mapped read 수",
    "RSEMCalculateExpression": E1 + "; 유전자별 expected_count, TPM",
    "DESeq2": E1 + "; log2FC, p, padj. R-03: Bioconductor DESeq2 (results/paper_validation/rnaseq)",
    "BedtoolsGenomeCoverage": E1 + "; 가닥별 coverage 1 kb 구간",
    "Fastp": "R-03: native fastp (results/paper_validation/rnaseq/cli_comparison.tsv)",
    "SalmonQuantReads": "R-03: native salmon (results/paper_validation/rnaseq)",
    "Tximport": "R-03: Bioconductor tximport (results/paper_validation/rnaseq)",
    "ScanpyQC": "S-02: 독립 Scanpy 스크립트 (results/paper_validation/scrnaseq/repeat_metrics.tsv)",
    "ScanpyNormalize": "S-02: 독립 Scanpy 스크립트 (results/paper_validation/scrnaseq/repeat_metrics.tsv)",
    "ScanpyCluster": "S-02: 독립 Scanpy 스크립트 (results/paper_validation/scrnaseq/repeat_metrics.tsv)",
}
PARALLEL_NODES = "parallel_nodes: E1 입력 4 run, max_parallel 1 vs 4 모두 실행, 출력 동일 (2026-09-30)"
L1S_NOTES = {
    "RSEMPrepareReference": "E1/E2에서 실행. 출력은 직접 비교하지 않았고 하류 RSEM 결과가 native와 일치",
    "SamtoolsView": "E1/E2에서 실행. 출력은 직접 비교하지 않았고 하류 coverage가 native와 일치"
                    "; parallel_nodes 1 vs 4 출력 동일",
    "STARGenomeGenerate": "E1/E2에서 실행. 하류 STAR 정렬 통계가 native와 일치",
    "BedGraphToBigWig": "E1/E2에서 실행. bigWig 자체는 비교하지 않음; parallel_nodes 1 vs 4 출력 동일",
    "SalmonIndex": "E3/E3b에서 실행",
    "SamtoolsSort": "node_smoke: E1 STAR BAM 4개, read 수 보존·좌표 정렬 확인 (2026-09-23 코드 수정 후)"
                    "; parallel_nodes 1 vs 4 출력 동일",
    "SamtoolsMarkdup": "node_smoke: E1 STAR BAM 4개, read 수 보존·중복 표시 확인 (2026-09-23 코드 수정 후)",
    "RSeQCInferExperiment": "node_smoke: E1 STAR BAM 4개 모두 reverse 판정, 라이브러리 설정과 일치 (2026-09-23 코드 수정 후)",
    "Preseq": "node_smoke: E1 STAR BAM 4개, lc_extrap 표 형식 확인 (seg_len 옵션 추가 후 재실행; 1차는 0/4)",
    "Trimmomatic": PARALLEL_NODES,
    "HISAT2Align": PARALLEL_NODES,
    "TrimGalore": PARALLEL_NODES,
    "Bowtie2Align": PARALLEL_NODES,
    "BwaMem2Align": PARALLEL_NODES,
    "KallistoQuant": PARALLEL_NODES,
    "StringTie": "parallel_nodes: E1 STAR BAM 4개, max_parallel 1 vs 4 출력 동일 (출력 경로 충돌 수정 11e4f5c 후 재실행)",
}
L1S = set(L1S_NOTES) | {
    "BBSplit", "BcftoolsCall", "BcftoolsFilter", "BcftoolsMpileup", "BiopythonAlignmentStats",
    "BiopythonGCContent", "BiopythonPairwiseAlign", "BiopythonProtParam", "BiopythonRestrictionDigest",
    "BiopythonSeqFilter", "BiopythonSeqIOStats", "BiopythonSeqTransform", "Bowtie2Align", "Bracken",
    "BwaMem2Align", "BwaMem2Index", "CatFastq", "ClustermapHeatmap", "DESeq2SampleQC", "DupRadar", "ESMFold",
    "FastQC", "FlyeAssemble", "HISAT2Build", "HifiasmAssemble", "InferStrandedness", "KallistoQuant",
    "KaplanMeierSurvival", "Kraken2Classify", "MaPlot", "MultiQC", "OncoPrint", "PicardMarkDuplicates",
    "QualimapRNASeq", "Quast", "RSeQCGeneBodyCoverage", "SalmonQuantAlignment", "SamtoolsIndex", "SortMeRNA",
    "Spades", "StringTie", "SylphProfile", "TrimGalore", "UmiToolsExtract", "VolcanoPlot",
}
L1_NOTES = {}


def tier(name):
    if name in L2:
        return "L2", L2[name]
    if name in L1S:
        return "L1+S", L1S_NOTES.get(name, "")
    return "L1", L1_NOTES.get(name, "")


def main():
    names = sorted(NODE_CLASS_MAPPINGS)
    unknown = (set(L2) | L1S | set(L1_NOTES)) - set(names)
    if unknown:
        sys.exit(f"tier sets name nodes that are not registered: {sorted(unknown)}")
    rows, counts = [], {"L2": 0, "L1+S": 0, "L1": 0}
    for name in names:
        cls = NODE_CLASS_MAPPINGS[name]
        t, note = tier(name)
        counts[t] += 1
        kind = "Subprocess CLI Execution Wrapper" if "class_2" in cls.__module__ else (
            "In-Process Scientific Visualizer" if "plots" in cls.__module__ else "In-Process Python/Bio Library")
        rows.append(f"| `{name}` | {NODE_DISPLAY_NAME_MAPPINGS.get(name, name)} | `{getattr(cls, 'CATEGORY', '')}` "
                    f"| {kind} | {TIER_NAMES[t]} | {note} |")
    n = len(names)
    header = [
        f"# Supplementary Table S1: Catalog of ComfyBIOWMS Custom Nodes ({n} Active Registered Nodes)",
        "",
        f"Verification tiers for all {n} registered nodes (updated 2026-09-30). Each tier states the evidence "
        "actually obtained, not the node's execution class. Generated by `engine/scripts/generate_table_s1.py`.",
        "",
        f"- **L2 · 독립 기준선 수치 동등성** ({counts['L2']} nodes): the node's own output was compared numerically "
        "against an independent baseline (native CLI, Bioconductor, or an independent Scanpy script).",
        f"- **L1+S · 실행 계약 + 출력 스모크** ({counts['L1+S']} nodes): executed on real or fixture data and outputs "
        "checked for existence and format; no independent numerical baseline for the node's own output.",
        f"- **L1 · 등록 계약만 검증** ({counts['L1']} nodes): registry-wide contract test only "
        "(`tests/test_comfyui_integration.py`); execution outputs unevaluated.",
        "",
        "| Node Class Name | Display Name | Category | Functional Type | Verification Tier | Evidence / Note |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    text = "\n".join(header + rows) + "\n"
    (ROOT / "supplementary_table_s1_node_catalog.md").write_text(text, encoding="utf-8")
    (ROOT / "docs" / "node-verification-matrix.md").write_text(
        text.replace("# Supplementary Table S1: Catalog of", "# Supplementary File S4: Node Verification Matrix for"),
        encoding="utf-8")
    print(f"{n} nodes: " + ", ".join(f"{k} {v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
