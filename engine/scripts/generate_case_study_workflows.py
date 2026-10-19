#!/usr/bin/env python
"""Generate the ComfyUI workflow JSON used by the Results experiments.

Widget order and port names are read from the live registry, so a node signature
change here is a regenerate away instead of a hand-edited JSON drift.

Usage:
  python engine/scripts/generate_case_study_workflows.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from nodes.registry import NODE_CLASS_MAPPINGS  # noqa: E402

PREVIEW_ANY = "PreviewAny"
PREVIEW_IMAGE = "PreviewImage"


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


def build(steps, title, benchmark=None):
    """steps: list of dicts {id, type, w={widget: value}, i={input: (src_id, out_name)}}."""
    steps_by_id = {s["id"]: s for s in steps}
    depth, order = {}, []
    for s in steps:
        d = max((depth[src] + 1 for src, _ in s.get("i", {}).values()), default=0)
        depth[s["id"]] = d
        order.append(s["id"])
    rows = {}
    nodes, links, link_id = [], [], 0
    outs = {}  # node_id -> {slot_index: [link_ids]}

    for s in steps:
        nid, ntype = s["id"], s["type"]
        d = depth[nid]
        row = rows.get(d, 0)
        rows[d] = row + 1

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
            link_id += 1
            links.append([link_id, src_id, slot, nid, len(inputs), src_types[slot]])
            outs.setdefault(src_id, {}).setdefault(slot, []).append(link_id)
            entry = {"name": in_name, "type": src_types[slot], "link": link_id}
            if in_name in names:  # widget-backed input
                entry["widget"] = {"name": in_name}
            inputs.append(entry)

        nodes.append({
            "id": nid,
            "type": ntype,
            "pos": [80 + d * 400, 80 + row * 260],
            "size": [340, 26 + 24 * max(len(values), 1)],
            "flags": {},
            "order": order.index(nid),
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

    extra = {"comfybio_case_study": title}
    if benchmark:
        extra["benchmark"] = benchmark

    return {
        "last_node_id": max(depth),
        "last_link_id": link_id,
        "version": 0.4,
        "config": {},
        "extra": extra,
        "groups": [],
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


RNA = "data/nf_core_rnaseq"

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
E3_DIR = "data/airway_gse52778_e3"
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

if __name__ == "__main__":
    for name, steps, title, benchmark in WORKFLOWS:
        graph = build(steps, title, benchmark)
        validate(graph)
        dest = ROOT / "workflows" / f"{name}.json"
        dest.write_text(json.dumps(graph, indent=2) + "\n", encoding="utf-8")
        api_dest = ROOT / "workflows" / f"{name}.api.json"
        api_dest.write_text(json.dumps(build_api(steps), indent=2) + "\n", encoding="utf-8")
        print(f"[OK] {dest.relative_to(ROOT)}  ({len(graph['nodes'])} nodes, {len(graph['links'])} links) + API format")
