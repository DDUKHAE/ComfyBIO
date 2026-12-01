#!/usr/bin/env python
"""Generate the ComfyUI workflow JSON used by the Results experiments.

Widget order and port names are read from the live registry, so a node signature
change here is a regenerate away instead of a hand-edited JSON drift.

Usage:
  python engine/scripts/generate_case_study_workflows.py
"""

import argparse
from collections import defaultdict
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from nodes.registry import NODE_CLASS_MAPPINGS  # noqa: E402

PREVIEW_ANY = "PreviewAny"
PREVIEW_IMAGE = "PreviewImage"

NODE_WIDTH = 360
COL_START_X = 80
COL_STEP_X = 500
TOP_Y = 120
VERTICAL_GAP = 100
NODE_TITLE_HEIGHT = 30
LOG_COLLAPSED_H = 52
LOG_OPEN_EXTRA_H = 160
LOG_EXPANDED_H = LOG_COLLAPSED_H + LOG_OPEN_EXTRA_H
STAGE_GROUP_COLORS = (
    "#264653",
    "#2a5c6b",
    "#2f6678",
    "#355c7d",
    "#3d5a80",
    "#48567a",
)


def _widgets(node_type):
    """(names, defaults) for every widget of a node, in ComfyUI's order."""
    spec = NODE_CLASS_MAPPINGS[node_type].INPUT_TYPES()
    names, defaults = [], []
    for section in ("required", "optional"):
        for name, decl in spec.get(section, {}).items():
            kind = decl[0]
            cfg = decl[1] if len(decl) > 1 else {}
            names.append(name)
            defaults.append(cfg.get("default", kind[0] if isinstance(kind, list) else ""))
    return names, defaults


def _outputs(node_type):
    cls = NODE_CLASS_MAPPINGS[node_type]
    return list(getattr(cls, "RETURN_NAMES", ())), list(getattr(cls, "RETURN_TYPES", ()))


def _multiline_widgets(node_type):
    spec = NODE_CLASS_MAPPINGS[node_type].INPUT_TYPES()
    multiline = set()
    for section in ("required", "optional"):
        for name, decl in spec.get(section, {}).items():
            cfg = decl[1] if len(decl) > 1 else {}
            if cfg.get("multiline", False):
                multiline.add(name)
    return multiline


def _node_heights(ntype, inputs, out_names, widget_names):
    """Return (saved_box_height, layout_footprint_height) for ComfyUI LiteGraph + Vue UI."""
    if ntype == PREVIEW_ANY:
        return 140, 160
    if ntype == PREVIEW_IMAGE:
        return 240, 260
    linked = {entry["name"] for entry in inputs}
    multiline = _multiline_widgets(ntype)
    vis_single = sum(1 for n in widget_names if n not in linked and n not in multiline)
    vis_multi = sum(1 for n in widget_names if n not in linked and n in multiline)
    slot_rows = max(len(inputs), len(out_names), 1)
    base_box_h = slot_rows * 20 + vis_single * 24 + vis_multi * 88 + 16
    base_layout_h = max(base_box_h, slot_rows * 24 + vis_single * 28 + vis_multi * 100 + 32)
    box_h = base_box_h + LOG_COLLAPSED_H
    layout_h = base_layout_h + LOG_EXPANDED_H
    return box_h, layout_h


def _stage_group_title(step_idx: int, node_types: list[str]) -> str:
    cats: list[str] = []
    for ntype in node_types:
        if ntype in (PREVIEW_ANY, PREVIEW_IMAGE):
            lbl = "Summary Preview"
        else:
            cat = getattr(NODE_CLASS_MAPPINGS.get(ntype), "CATEGORY", "")
            lbl = cat.removeprefix("ComfyBIO/").strip() or ntype
        if lbl not in cats:
            cats.append(lbl)
    if len(cats) <= 2:
        summary = " & ".join(cats)
    else:
        summary = f"{cats[0]}, {cats[1]} +{len(cats) - 2}"
    return f"Step {step_idx} \u00b7 {summary}"


def _compute_pipeline_layout(steps, layout_heights):
    """Assign left-to-right columns, crossing-minimized lane order, and aligned Y coordinates."""
    steps_by_id = {s["id"]: s for s in steps}
    template_idx = {s["id"]: idx for idx, s in enumerate(steps)}
    parents: dict[int, list[int]] = {s["id"]: [] for s in steps}
    children: dict[int, list[int]] = {s["id"]: [] for s in steps}
    for s in steps:
        nid = s["id"]
        for src_id, _ in s.get("i", {}).values():
            if src_id not in parents[nid]:
                parents[nid].append(src_id)
            if nid not in children[src_id]:
                children[src_id].append(nid)

    depth: dict[int, int] = {}
    for s in steps:
        nid = s["id"]
        depth[nid] = max((depth[p] + 1 for p in parents[nid]), default=0)

    # Place standalone root inputs/references directly beside their earliest consumer.
    for s in steps:
        nid = s["id"]
        if not parents[nid] and children[nid]:
            min_c = min(depth[c] for c in children[nid])
            if min_c > 1:
                depth[nid] = min_c - 1

    memo_reach: dict[int, set[int]] = {}

    def _reach(u: int) -> set[int]:
        if u not in memo_reach:
            seen = {u}
            for ch in children[u]:
                seen |= _reach(ch)
            memo_reach[u] = seen
        return memo_reach[u]

    max_col = max(depth.values(), default=0)
    cols: dict[int, list[int]] = defaultdict(list)
    for s in steps:
        cols[depth[s["id"]]].append(s["id"])

    cols[0].sort(key=lambda u: (len(_reach(u)), template_idx[u]))

    norm_rank: dict[int, float] = {}

    def _refresh_ranks() -> None:
        for c in range(max_col + 1):
            col_list = cols[c]
            m = max(len(col_list), 1)
            for idx, u in enumerate(col_list):
                norm_rank[u] = (idx + 0.5) / m

    _refresh_ranks()

    def _closest_parents(u: int) -> list[int]:
        ps = parents[u]
        if not ps:
            return []
        max_pcol = max(depth[p] for p in ps)
        return [p for p in ps if depth[p] == max_pcol]

    def _closest_children(u: int) -> list[int]:
        cs = children[u]
        if not cs:
            return []
        min_ccol = min(depth[ch] for ch in cs)
        return [ch for ch in cs if depth[ch] == min_ccol]

    # Sugiyama forward/backward barycenter sweeps ending on a forward pass so every
    # branch's primary spine flows straight left-to-right with leaf tails tucked below.
    for it in range(6):
        for c in range(1, max_col + 1):
            def _fwd_key(u: int) -> tuple[float, int, int, int, int]:
                cp = _closest_parents(u)
                if cp:
                    bary = sum(
                        cols[depth[p]].index(p) / max(len(cols[depth[p]]), 1)
                        for p in cp
                    ) / len(cp)
                    p_col_dist = c - depth[cp[0]]
                else:
                    bary, p_col_dist = norm_rank[u], 999
                has_child = 0 if children[u] else 1
                return (round(bary, 5), p_col_dist, has_child, -len(_reach(u)), template_idx[u])

            cols[c].sort(key=_fwd_key)
            _refresh_ranks()
        if it == 5:
            break
        for c in range(max_col - 1, -1, -1):
            def _bwd_key(u: int) -> tuple[float, int, int]:
                cc = _closest_children(u)
                if cc:
                    bary = sum(norm_rank[ch] for ch in cc) / len(cc)
                else:
                    cp = _closest_parents(u)
                    bary = sum(norm_rank[p] for p in cp) / len(cp) if cp else norm_rank[u]
                return (round(bary, 5), len(_reach(u)), template_idx[u])

            cols[c].sort(key=_bwd_key)
            _refresh_ranks()

    y_pos: dict[int, int] = {}
    for c in range(max_col + 1):
        cursor = TOP_Y
        for u in cols[c]:
            cp = _closest_parents(u)
            target = round(sum(y_pos[p] for p in cp) / len(cp)) if cp else TOP_Y
            y_pos[u] = max(cursor, target)
            cursor = y_pos[u] + layout_heights[u] + VERTICAL_GAP

    for c in range(max_col - 1, -1, -1):
        col_list = cols[c]
        for i in range(len(col_list) - 1, -1, -1):
            u = col_list[i]
            cc = _closest_children(u)
            if not cc:
                continue
            branch_children = [ch for ch in cc if children[ch]]
            if len(cc) == 1:
                target = y_pos[cc[0]]
            elif len(cc) == 2 and len(branch_children) == 2:
                target = round(sum(y_pos[ch] for ch in cc) / 2)
            else:
                target = min(y_pos[ch] for ch in cc)
            if target <= y_pos[u]:
                continue
            if i + 1 < len(col_list):
                below = col_list[i + 1]
                max_y = y_pos[below] - VERTICAL_GAP - layout_heights[u]
            else:
                max_y = target
            if max_y > y_pos[u]:
                y_pos[u] = min(target, max_y)

    visual_order: dict[int, int] = {}
    ord_idx = 0
    for c in range(max_col + 1):
        for u in cols[c]:
            visual_order[u] = ord_idx
            ord_idx += 1

    return depth, cols, y_pos, visual_order


def build(steps, title, benchmark=None, comfybio_meta=None):
    """steps: list of dicts {id, type, w={widget: value}, i={input: (src_id, out_name)}}."""
    steps_by_id = {s["id"]: s for s in steps}
    per_node_meta = {}
    box_heights: dict[int, int] = {}
    layout_heights: dict[int, int] = {}

    for s in steps:
        nid, ntype = s["id"], s["type"]
        if ntype in (PREVIEW_ANY, PREVIEW_IMAGE):
            names, defaults, out_names, out_types = [], [], [], []
        else:
            names, defaults = _widgets(ntype)
            out_names, out_types = _outputs(ntype)

        values = list(defaults)
        for k, v in s.get("w", {}).items():
            values[names.index(k)] = v

        inputs = []
        for in_name, (src_id, out_name) in s.get("i", {}).items():
            src_names, src_types = _outputs(steps_by_id[src_id]["type"])
            slot = src_names.index(out_name)
            entry = {"name": in_name, "type": src_types[slot], "link": 0}
            if in_name in names:  # widget-backed input
                entry["widget"] = {"name": in_name}
            inputs.append(entry)

        box_h, layout_h = _node_heights(ntype, inputs, out_names, names)
        box_heights[nid] = box_h
        layout_heights[nid] = layout_h
        per_node_meta[nid] = (out_names, out_types, values, inputs)

    depth, cols, y_pos, visual_order = _compute_pipeline_layout(steps, layout_heights)

    nodes, links, link_id = [], [], 0
    outs = {}  # node_id -> {slot_index: [link_ids]}

    for s in steps:
        nid, ntype = s["id"], s["type"]
        out_names, out_types, values, inputs = per_node_meta[nid]
        for idx, (in_name, (src_id, out_name)) in enumerate(s.get("i", {}).items()):
            src_names, src_types = _outputs(steps_by_id[src_id]["type"])
            slot = src_names.index(out_name)
            link_id += 1
            links.append([link_id, src_id, slot, nid, idx, src_types[slot]])
            outs.setdefault(src_id, {}).setdefault(slot, []).append(link_id)
            inputs[idx]["link"] = link_id

        nodes.append({
            "id": nid,
            "type": ntype,
            "pos": [COL_START_X + depth[nid] * COL_STEP_X, y_pos[nid]],
            "size": [NODE_WIDTH, box_heights[nid]],
            "flags": {},
            "order": visual_order[nid],
            "mode": 0,
            "inputs": inputs,
            "outputs": [
                {"name": n, "type": t, "slot_index": i, "links": []}
                for i, (n, t) in enumerate(zip(out_names, out_types))
            ],
            "properties": {"Node name for S&R": ntype},
            "widgets_values": values,
            "title": s.get("title", ntype),
        })

    by_id = {n["id"]: n for n in nodes}
    for src_id, slots in outs.items():
        for slot, lids in slots.items():
            by_id[src_id]["outputs"][slot]["links"] = lids

    groups = []
    for step_idx, c in enumerate(sorted(cols), 1):
        col_list = cols[c]
        if not col_list:
            continue
        col_x = COL_START_X + c * COL_STEP_X
        min_y = min(y_pos[u] for u in col_list)
        max_bottom = max(y_pos[u] + layout_heights[u] for u in col_list)
        groups.append({
            "id": step_idx,
            "title": _stage_group_title(step_idx, [steps_by_id[u]["type"] for u in col_list]),
            "bounding": [col_x - 36, min_y - 96, NODE_WIDTH + 72, (max_bottom - min_y) + 136],
            "color": STAGE_GROUP_COLORS[(step_idx - 1) % len(STAGE_GROUP_COLORS)],
            "font_size": 22,
            "flags": {},
        })

    extra = {"comfybio_case_study": title}
    if benchmark:
        extra["benchmark"] = benchmark
    if comfybio_meta:
        extra["comfybio"] = comfybio_meta

    return {
        "last_node_id": max(depth),
        "last_link_id": link_id,
        "version": 0.4,
        "config": {},
        "extra": extra,
        "groups": groups,
        "nodes": nodes,
        "links": links,
    }


def build_api(steps):
    """ComfyUI API (prompt) format: what POST /prompt takes and what the UI exports as 'API'."""
    steps_by_id = {s["id"]: s for s in steps}
    prompt = {}
    for s in steps:
        inputs = {}
        if s["type"] not in (PREVIEW_ANY, PREVIEW_IMAGE):
            names, defaults = _widgets(s["type"])
            inputs = dict(zip(names, defaults))
            inputs.update(s.get("w", {}))
        for in_name, (src_id, out_name) in s.get("i", {}).items():
            src_names, _ = _outputs(steps_by_id[src_id]["type"])
            inputs[in_name] = [str(src_id), src_names.index(out_name)]
        prompt[str(s["id"])] = {"class_type": s["type"], "inputs": inputs,
                                "_meta": {"title": s.get("title", s["type"])}}
    return prompt


def validate(graph):
    """Fail loudly on the mistakes a hand-written workflow JSON actually makes."""
    by_id = {n["id"]: n for n in graph["nodes"]}
    seen_output_node = False
    for n in graph["nodes"]:
        if n["type"] in (PREVIEW_ANY, PREVIEW_IMAGE):
            seen_output_node = True
            continue
        cls = NODE_CLASS_MAPPINGS[n["type"]]  # KeyError => unregistered node
        if getattr(cls, "OUTPUT_NODE", False):
            seen_output_node = True
        names, _ = _widgets(n["type"])
        assert len(n["widgets_values"]) == len(names), f"{n['type']}: widget count drift"
        required = set(cls.INPUT_TYPES().get("required", {}))
        supplied = {i["name"] for i in n["inputs"]} | {
            w for w, v in zip(names, n["widgets_values"]) if v not in ("", None)
        }
        missing = required - supplied
        assert not missing, f"{n['type']}: required input unset: {sorted(missing)}"
    assert seen_output_node, "graph has no OUTPUT_NODE; ComfyUI would execute nothing"

    for lid, src, slot, dst, dslot, ltype in graph["links"]:
        assert src in by_id and dst in by_id, f"link {lid}: dangling node"
        assert by_id[src]["outputs"][slot]["type"] == ltype, f"link {lid}: type drift"
        assert lid in by_id[src]["outputs"][slot]["links"], f"link {lid}: not registered on source"
        assert by_id[dst]["inputs"][dslot]["link"] == lid, f"link {lid}: input slot mismatch"
        assert by_id[dst]["order"] > by_id[src]["order"], f"link {lid}: not topologically ordered"

    boxes = [
        (
            n["id"],
            n["pos"][0],
            n["pos"][1] - NODE_TITLE_HEIGHT,
            n["pos"][0] + n["size"][0],
            n["pos"][1] + n["size"][1],
        )
        for n in graph["nodes"]
    ]
    for idx, (id_a, ax1, ay1, ax2, ay2) in enumerate(boxes):
        for id_b, bx1, by1, bx2, by2 in boxes[idx + 1:]:
            assert ax2 <= bx1 or bx2 <= ax1 or ay2 <= by1 or by2 <= ay1, (
                f"nodes {id_a} and {id_b} overlap: {(ax1, ay1, ax2, ay2)} vs {(bx1, by1, bx2, by2)}"
            )
    cols = {}
    for n in graph["nodes"]:
        cols.setdefault(n["pos"][0], []).append(n)
    for x, col_nodes in cols.items():
        col_nodes.sort(key=lambda item: item["pos"][1])
        for a, b in zip(col_nodes, col_nodes[1:]):
            a_extra = 0 if a["type"] in (PREVIEW_ANY, PREVIEW_IMAGE) else LOG_OPEN_EXTRA_H
            gap = b["pos"][1] - NODE_TITLE_HEIGHT - (a["pos"][1] + a["size"][1] + a_extra)
            assert gap >= 60, f"column x={x}: expanded gap {gap}px < 60px between {a['type']} and {b['type']}"

    g_boxes = []
    for g in graph.get("groups", []):
        bbox = g.get("bounding", [])
        assert len(bbox) == 4 and bbox[2] > 0 and bbox[3] > 0, f"invalid group bounding box: {g}"
        g_boxes.append((g.get("title", ""), bbox[0], bbox[1], bbox[0] + bbox[2], bbox[1] + bbox[3]))
    for idx, (ta, ax1, ay1, ax2, ay2) in enumerate(g_boxes):
        for tb, bx1, by1, bx2, by2 in g_boxes[idx + 1:]:
            assert ax2 <= bx1 or bx2 <= ax1 or ay2 <= by1 or by2 <= ay1, (
                f"stage groups {ta!r} and {tb!r} overlap"
            )


DEFAULT_DATA_ROOT = "custom_nodes/ComfyBIO/data"
RNA = f"{DEFAULT_DATA_ROOT}/nf_core_rnaseq"

# --------------------------------------------------------------------------
# Wu et al. 2018 Mol Cell (GSE110004) published Methods, GEO GSM2879618
# cutadapt -> STAR/RSEM -> DESeq2 ; STAR BAM -> BamTools-equivalent filter -> strand bedGraph -> bigWig
# Nodes keep generic defaults; every paper parameter (and thread count) is set here, in the workflow.
# --------------------------------------------------------------------------
GSE_RUNS = ["SRR6357070", "SRR6357072", "SRR6357076", "SRR6357077"]
# The STAR call rsem-calculate-expression --star makes (RSEM 1.3.0, ENCODE3 parameters).
RSEM_STAR_PARAMS = (
    "--outSAMunmapped Within --outFilterType BySJout --outSAMattributes NH HI AS NM MD "
    "--outFilterMultimapNmax 20 --outFilterMismatchNmax 999 --outFilterMismatchNoverLmax 0.04 "
    "--alignIntronMin 20 --alignIntronMax 1000000 --alignMatesGapMax 1000000 "
    "--alignSJoverhangMin 8 --alignSJDBoverhangMin 1 --sjdbScore 1 --genomeLoad NoSharedMemory"
)
PAPER_GSE110004 = [
    {"id": 1, "type": "Cutadapt", "title": "cutadapt 1.9.1 (paper parameters)",
     "w": {"read1": ",".join(f"{RNA}/{r}_1.fastq.gz" for r in GSE_RUNS),
           "read2": ",".join(f"{RNA}/{r}_2.fastq.gz" for r in GSE_RUNS),
           "adapter_r1": "AGATCGGAAGAGC", "adapter_r2": "AGATCGGAAGAGC",
           "quality_cutoff": 20, "minimum_length": 25}},
    # chrI is 230 kb: SAindexNbases = min(14, log2(230218)/2 - 1) = 8. Affects index size only.
    {"id": 2, "type": "STARGenomeGenerate", "title": "STAR index (R64-1-1 chrI)",
     "w": {"genome_fasta": f"{RNA}/genome.fasta", "gtf_file": f"{RNA}/genes.gtf",
           "sjdb_overhang": 100, "genome_sa_index_nbases": 8, "threads": 4}},
    {"id": 3, "type": "RSEMPrepareReference", "title": "RSEM reference",
     "w": {"genome_fasta": f"{RNA}/genome.fasta", "gtf_file": f"{RNA}/genes.gtf", "threads": 4}},
    {"id": 4, "type": "STARAlignReads", "title": "STAR 2.5.2a (RSEM --star parameters)",
     "w": {"quant_mode": "TranscriptomeSAM", "twopass_mode": "None",
           "out_unmapped_fastx": False, "extra_command": RSEM_STAR_PARAMS, "threads": 4},
     "i": {"star_index_dir": (2, "star_index_dir"), "reads_fwd": (1, "read1"), "reads_rev": (1, "read2")}},
    {"id": 5, "type": "RSEMCalculateExpression", "title": "RSEM 1.3.0 (--forward-prob 0)",
     "w": {"strandedness": "reverse", "paired_end": True, "threads": 4},
     "i": {"transcriptome_bam": (4, "transcriptome_bam"),
           "rsem_reference_dir": (3, "rsem_reference_dir")}},
    {"id": 6, "type": "Tximport", "title": "RSEM expected_count matrix",
     "w": {"counts_from_abundance": "no"}, "i": {"quant_files": (5, "genes_results_tsv")}},
    {"id": 7, "type": "DESeq2", "title": "DESeq2 1.12 (padj <= 0.01)",
     "w": {"sample_metadata_csv": f"{RNA}/sample_metadata.csv", "condition_col": "condition",
           "contrast_reference": "WT", "contrast_target": "RAP1_IAA_30M", "alpha": 0.01,
           "use_tximport": False},
     "i": {"count_matrix_csv": (6, "gene_counts_tsv")}},
    # BamTools -mapQuality 255 -isMapped -isMateMapped -isPaired -isProperPair -isPrimaryAlignment
    {"id": 8, "type": "SamtoolsView", "title": "BamTools-equivalent filter",
     "w": {"min_mapq": 255, "require_flags": 3, "exclude_flags": 268, "threads": 1},
     "i": {"input_bam": (4, "aligned_bam")}},
    # Reverse-stranded library: '-' is sense, '+' is antisense and is drawn negative.
    {"id": 9, "type": "BedtoolsGenomeCoverage", "title": "genomeCoverageBed -bg -split -du -scale",
     "w": {"split_strands": True, "negate_strand": "+", "split_blocks": True, "extra_command": "-du"},
     "i": {"bam_file": (8, "filtered_bam"), "scale_factors": (7, "coverage_scale_factors")}},
    {"id": 10, "type": "BedGraphToBigWig", "title": "bigWig (antisense)",
     "i": {"bedgraph_file": (9, "fwd_bedgraph"), "chrom_sizes": (2, "star_index_dir")}},
    {"id": 11, "type": "BedGraphToBigWig", "title": "bigWig (sense)",
     "i": {"bedgraph_file": (9, "rev_bedgraph"), "chrom_sizes": (2, "star_index_dir")}},
    {"id": 12, "type": PREVIEW_ANY, "title": "DESeq2 DEG summary", "i": {"source": (7, "deg_summary_json")}},
    {"id": 13, "type": PREVIEW_ANY, "title": "RSEM gene count matrix", "i": {"source": (6, "gene_counts_tsv")}},
    {"id": 14, "type": PREVIEW_ANY, "title": "cutadapt reports", "i": {"source": (1, "report")}},
    {"id": 15, "type": PREVIEW_ANY, "title": "STAR Log.final.out", "i": {"source": (4, "log_final")}},
    {"id": 16, "type": PREVIEW_ANY, "title": "Sense bigWig", "i": {"source": (11, "bigwig_file")}},
    {"id": 17, "type": PREVIEW_ANY, "title": "Antisense bigWig", "i": {"source": (10, "bigwig_file")}},
]

# --------------------------------------------------------------------------
# E3: the same Salmon quantification over 8 airway samples, run with max_parallel = 1, 2, 4, 8.
# max_parallel is overridden at submit time (submit_prompt.py --set 2.max_parallel=N).
# --------------------------------------------------------------------------
E3_DIR = f"{DEFAULT_DATA_ROOT}/airway_gse52778_e3"
E3_RUNS = ["SRR1039508", "SRR1039509", "SRR1039512", "SRR1039513",
           "SRR1039516", "SRR1039517", "SRR1039520", "SRR1039521"]
E3_AIRWAY_PARALLEL = [
    {"id": 1, "type": "SalmonIndex", "title": "Salmon index (GENCODE v19 protein coding)",
     "w": {"transcripts_fasta": f"{E3_DIR}/transcriptome.fasta.gz", "extra_command": "--gencode", "threads": 4}},
    {"id": 2, "type": "SalmonQuantReads", "title": "Salmon quant, 8 samples (max_parallel set per run)",
     "w": {"reads_fwd": ",".join(f"{E3_DIR}/{r}_1.fastq.gz" for r in E3_RUNS),
           "reads_rev": ",".join(f"{E3_DIR}/{r}_2.fastq.gz" for r in E3_RUNS),
           "strandedness": "unstranded", "threads": 2, "max_parallel": 1,
           "gc_bias": True, "seq_bias": True, "validate_mappings": True},
     "i": {"salmon_index_dir": (1, "salmon_index_dir")}},
    {"id": 3, "type": "Tximport", "title": "tximport gene matrix",
     "w": {"tx2gene_tsv": f"{E3_DIR}/tx2gene.tsv", "counts_from_abundance": "lengthScaledTPM"}, "i": {"quant_files": (2, "quant_sf")}},
    {"id": 4, "type": "DESeq2", "title": "DESeq2 ~ cell + dex",
     "w": {"sample_metadata_csv": f"{E3_DIR}/sample_metadata.csv", "condition_col": "dex",
           "contrast_reference": "untreated", "contrast_target": "dexamethasone", "covariate_cols": "cell", "alpha": 0.05, "use_tximport": False},
     "i": {"count_matrix_csv": (3, "gene_counts_tsv")}},
    {"id": 5, "type": PREVIEW_ANY, "title": "DESeq2 DEG summary", "i": {"source": (4, "deg_summary_json")}},
    {"id": 6, "type": PREVIEW_ANY, "title": "Gene count matrix", "i": {"source": (3, "gene_counts_tsv")}},
]

WORKFLOWS = [
    (
        "paper_gse110004_methods",
        PAPER_GSE110004,
        "Wu et al. 2018 (GSE110004) published Methods, reduced-input rerun",
        {
            "case_id": "E1-E2",
            "claim_level": "published_methods_rerun_reduced_input",
            "paper": "Wu et al. 2018 Mol Cell, PMID 30576656",
            "methods_source": "GEO GSM2879618 data processing",
            "paper_tool_versions": {"cutadapt": "1.9.1", "STAR": "2.5.2a", "RSEM": "1.3.0", "DESeq2": "1.12.3"},
            "source_revision": "nf-core/test-datasets rnaseq@e07c1b1",
            "runs": GSE_RUNS,
            "read_pairs_per_run": 50000,
            "reference_scope": "Saccharomyces cerevisiae chromosome I only",
            "deviations": [
                "STAR runs as its own node with the exact STAR parameters rsem-calculate-expression --star uses; RSEM then quantifies its transcriptome BAM.",
                "STAR genome BAM is coordinate-sorted (order only; alignments unchanged).",
                "genomeSAindexNbases 8 for the 230 kb chrI reference.",
                "Track scale = 1/DESeq2 sizeFactor (paper: 'normalisation factors generated by DESeq2').",
                "bedGraphToBigWig replaces wigToBigWig -clip.",
                "DESeq2 1.12.3 is not on bioconda; 1.12.4 is the closest build.",
            ],
            "limitation": "Reduced input reruns the published Methods; it does not reproduce the paper's genome-wide results.",
        },
    ),
    (
        "e3_airway_parallel",
        E3_AIRWAY_PARALLEL,
        "E3 parallel sample processing: GSE52778 airway, 8 samples",
        {
            "case_id": "E3",
            "claim_level": "parallel_execution",
            "paper": "Himes et al. 2014 PLoS ONE (GSE52778)",
            "runs": E3_RUNS,
            "read_pairs_per_run": 1000000,
            "subsampling": "seqtk sample -s100, full ENA runs (data/download_case_study_data.py e3)",
            "design": "~ cell + dex",
            "vary": "node 2 max_parallel in {1, 2, 4, 8}; threads per sample fixed at 2",
            "limitation": "Parallelism is per sample inside one batch node, not across nodes or hosts.",
        },
    ),
]

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
from nfcore_templates import NFCORE_WORKFLOWS  # noqa: E402


def _prune_disconnected_qc_steps(steps: list[dict]) -> list[dict]:
    """Drop FastQC/MultiQC islands (and orphaned PreviewAny nodes) not connected to analysis nodes."""
    kept = [dict(s) for s in steps]
    while True:
        by_id = {s["id"]: s for s in kept}
        outgoing: dict[int, list[dict]] = defaultdict(list)
        for s in kept:
            for src_ref in (s.get("i") or {}).values():
                if isinstance(src_ref, (tuple, list)) and len(src_ref) >= 1 and src_ref[0] in by_id:
                    outgoing[src_ref[0]].append(s)

        drop_ids: set[int] = set()
        for s in kept:
            stype = s.get("type")
            sid = s["id"]
            targets = outgoing.get(sid, [])
            if stype == "MultiQC":
                if not targets or all(t.get("type") == PREVIEW_ANY for t in targets):
                    drop_ids.add(sid)
            elif stype == "FastQC":
                has_in = bool(s.get("i"))
                if not has_in and (not targets or all(t.get("type") == PREVIEW_ANY for t in targets)):
                    drop_ids.add(sid)
            elif stype == PREVIEW_ANY:
                in_links = list((s.get("i") or {}).values())
                if in_links and all(
                    isinstance(ref, (tuple, list)) and len(ref) >= 1 and ref[0] not in by_id
                    for ref in in_links
                ):
                    drop_ids.add(sid)

        # Also drop PreviewAny if all its inputs are scheduled for removal in this pass.
        for s in kept:
            if s.get("type") == PREVIEW_ANY and s["id"] not in drop_ids:
                in_links = list((s.get("i") or {}).values())
                if in_links and all(
                    isinstance(ref, (tuple, list)) and len(ref) >= 1 and ref[0] in drop_ids
                    for ref in in_links
                ):
                    drop_ids.add(s["id"])

        if not drop_ids:
            break
        kept = [s for s in kept if s["id"] not in drop_ids]
    return kept


def _rewrite_data_value(val, base: str):
    if not isinstance(val, str) or "data/" not in val:
        return val
    return ",".join(
        f"{base}/{tok.strip().removeprefix('data/')}"
        if tok.strip().startswith("data/")
        else tok
        for tok in val.split(",")
    )


def _rewrite_nfcore_steps(steps, data_root: str):
    """Rewrite relative data/* inputs to data_root without mutating templates."""
    if not data_root.strip():
        return steps
    base = data_root.strip().rstrip("/")
    rewritten = []
    for step in steps:
        updated = dict(step)
        if "w" in step:
            updated["w"] = {
                k: _rewrite_data_value(v, base)
                for k, v in step["w"].items()
            }
        rewritten.append(updated)
    return rewritten


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--nfcore-data-root",
        default=os.environ.get("COMFYBIO_NFCORE_DATA_ROOT", DEFAULT_DATA_ROOT),
        help="Prefix applied to data/* inputs in generated nfcore_*.json workflows without hardcoding paths in templates.",
    )
    args = ap.parse_args()

    for name, steps, title, benchmark in WORKFLOWS:
        graph = build(steps, title, benchmark)
        validate(graph)
        dest = ROOT / "workflows" / f"{name}.json"
        dest.write_text(json.dumps(graph, indent=2) + "\n", encoding="utf-8")
        api_dest = ROOT / "workflows" / f"{name}.api.json"
        api_dest.write_text(json.dumps(build_api(steps), indent=2) + "\n", encoding="utf-8")
        print(f"[OK] {dest.relative_to(ROOT)}  ({len(graph['nodes'])} nodes, {len(graph['links'])} links) + API format")

    for name, domain, title, steps in NFCORE_WORKFLOWS:
        raw_branch = name.removeprefix("nfcore_")
        base_pipeline = raw_branch.split("_", 1)[0]
        env_name = name if (ROOT / "engine" / "envs" / f"{name}.yaml").is_file() else f"nfcore_{base_pipeline}"
        meta = {
            "nfcore_pipeline": f"nf-core/{base_pipeline}",
            "conda_env": env_name,
            "conda_env_spec": f"engine/envs/{env_name}.yaml",
            "test_dataset_branch": base_pipeline,
            "domain": domain,
            "branch": raw_branch,
        }
        rewritten_steps = _prune_disconnected_qc_steps(_rewrite_nfcore_steps(steps, args.nfcore_data_root))
        graph = build(rewritten_steps, title, comfybio_meta=meta)
        validate(graph)
        dest = ROOT / "workflows" / f"{name}.json"
        dest.write_text(json.dumps(graph, indent=2) + "\n", encoding="utf-8")
        (ROOT / "workflows" / f"{name}.api.json").unlink(missing_ok=True)
        print(f"[OK] {dest.relative_to(ROOT)}  ({len(graph['nodes'])} nodes, {len(graph['links'])} links)")


if __name__ == "__main__":
    main()
