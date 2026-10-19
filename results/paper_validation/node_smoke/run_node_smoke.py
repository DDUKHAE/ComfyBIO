#!/usr/bin/env python
"""Execution check (L1+S) for Preseq, RSeQCInferExperiment, SamtoolsSort and SamtoolsMarkdup.

These four nodes could not run before 2026-09-23 (undefined names) and were moved to L1. This
runs each node on the E1 STAR alignments of GSE110004 and checks the output beyond existence:
  SamtoolsSort       valid BAM, same record count as the input, coordinate-sorted header
  SamtoolsMarkdup    valid BAM, same record count, duplicates flagged (not removed)
  Preseq             lc_extrap table with the expected header and at least one estimate row
  RSeQCInferExperiment  strandedness call is reverse (the library is TruSeq Stranded, as in E1)

Needs samtools, preseq and infer_experiment.py on PATH (engine/envs/bulk_rna_seq.yaml, engine/envs/preseq.yaml).

Usage (repo root):
  python results/paper_validation/node_smoke/run_node_smoke.py --e1 _runs/e1_comfy \
      --gtf data/nf_core_rnaseq/genes.gtf --work _runs/node_smoke --report results/paper_validation/node_smoke
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from nodes.preseq import Preseq  # noqa: E402
from nodes.rseqc import RSeQCInferExperiment  # noqa: E402
from nodes.samtools import SamtoolsMarkdup, SamtoolsSort  # noqa: E402

RUNS = ["SRR6357070", "SRR6357072", "SRR6357076", "SRR6357077"]


def gtf_to_bed12(gtf, bed):
    """Exons grouped by transcript_id -> BED12 (RSeQC gene model)."""
    tx = {}
    for line in gtf.read_text().splitlines():
        f = line.split("\t")
        if len(f) < 9 or f[2] != "exon":
            continue
        tid = re.search(r'transcript_id "([^"]+)"', f[8]).group(1)
        tx.setdefault(tid, {"chrom": f[0], "strand": f[6], "exons": []})["exons"].append((int(f[3]) - 1, int(f[4])))
    rows = []
    for tid, t in sorted(tx.items()):
        ex = sorted(t["exons"])
        start, end = ex[0][0], ex[-1][1]
        sizes = ",".join(str(e - s) for s, e in ex) + ","
        starts = ",".join(str(s - start) for s, _ in ex) + ","
        rows.append(f"{t['chrom']}\t{start}\t{end}\t{tid}\t0\t{t['strand']}\t{start}\t{end}\t0\t{len(ex)}\t{sizes}\t{starts}")
    bed.write_text("\n".join(rows) + "\n")
    return len(rows)


def count(bam):
    return int(subprocess.run(["samtools", "view", "-c", str(bam)], capture_output=True, text=True, check=True).stdout)


def flag_count(bam, flag):
    return int(subprocess.run(["samtools", "view", "-c", "-f", str(flag), str(bam)],
                              capture_output=True, text=True, check=True).stdout)


def header_so(bam):
    head = subprocess.run(["samtools", "view", "-H", str(bam)], capture_output=True, text=True, check=True).stdout
    m = re.search(r"^@HD.*\tSO:(\S+)", head, re.M)
    return m.group(1) if m else None


def check(name, fn):
    try:
        detail = fn()
        return {"node": name, "ran": True, **detail}
    except Exception as e:  # report, do not stop the other nodes
        return {"node": name, "ran": False, "pass": False, "error": f"{type(e).__name__}: {e}",
                "traceback": traceback.format_exc(limit=3)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--e1", required=True, type=Path)
    ap.add_argument("--gtf", required=True, type=Path)
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    args = ap.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    # regenerated STARAlignReads writes <run>/<run>.Aligned...; earlier runs wrote <run>/Aligned...
    bams = [args.e1.resolve() / "STARAlignReads" / r / f"{r}.Aligned.sortedByCoord.out.bam" for r in RUNS]
    bams = [b if b.exists() else b.with_name("Aligned.sortedByCoord.out.bam") for b in bams]
    bed = work / "genes.bed12"
    n_tx = gtf_to_bed12(args.gtf, bed)
    results = []

    for run, bam in zip(RUNS, bams):
        sorted_dir = work / "SamtoolsSort" / run
        shutil.rmtree(sorted_dir, ignore_errors=True)  # the node refuses to overwrite an existing output

        def do_sort():
            (out,) = SamtoolsSort().run(str(bam), str(sorted_dir), threads=2, sort_by="coordinate")
            n_in, n_out = count(bam), count(out)
            return {"sample": run, "output": out, "records_in": n_in, "records_out": n_out,
                    "header_SO": header_so(out), "pass": n_in == n_out and header_so(out) == "coordinate"}
        results.append(check("SamtoolsSort", do_sort))

        def do_markdup():
            out_dir = work / "SamtoolsMarkdup" / run
            shutil.rmtree(out_dir, ignore_errors=True)
            # prepare_mates: name sort + fixmate -m + coordinate sort first (STAR BAMs lack MC/ms tags)
            (out,) = SamtoolsMarkdup().run(str(bam), str(out_dir), threads=2, prepare_mates=True)
            n_in, n_out, dup = count(bam), count(out), flag_count(out, 1024)
            return {"sample": run, "output": out, "records_in": n_in, "records_out": n_out,
                    "duplicates_flagged": dup, "pass": n_in == n_out and 0 < dup < n_out}
        results.append(check("SamtoolsMarkdup", do_markdup))

        def do_preseq():
            # STAR allows introns/mate gaps up to 1 Mb; nf-core/rnaseq uses the same -seg_len for preseq
            (out,) = Preseq().run(str(bam), str(work / "Preseq" / run), paired_end="paired", seg_len=100_000_000)
            lines = [line for line in Path(out).read_text().splitlines() if line.strip()]
            header_ok = lines[0].split()[:2] == ["TOTAL_READS", "EXPECTED_DISTINCT"]
            return {"sample": run, "output": out, "rows": len(lines) - 1, "header": lines[0],
                    "pass": header_ok and len(lines) > 1}
        results.append(check("Preseq", do_preseq))

        def do_infer():
            (out,) = RSeQCInferExperiment().run(str(bam), str(bed), str(work / "RSeQC" / run))
            text = Path(out).read_text()
            fr = {m.group(1): float(m.group(2)) for m in re.finditer(r'explained by "([^"]+)":\s*([0-9.]+)', text)}
            reverse = fr.get("1+-,1-+,2++,2--", 0.0)
            forward = fr.get("1++,1--,2+-,2-+", 0.0)
            return {"sample": run, "output": out, "fractions": fr, "call": "reverse" if reverse > 0.8 else
                    ("forward" if forward > 0.8 else "unstranded/undetermined"), "pass": reverse > 0.8}
        results.append(check("RSeQCInferExperiment", do_infer))

    args.report.mkdir(parents=True, exist_ok=True)
    by_node = {}
    for r in results:
        by_node.setdefault(r["node"], []).append(r["pass"])
    summary = {"bed12_transcripts": n_tx,
               "nodes": {k: {"samples": len(v), "passed": sum(v)} for k, v in by_node.items()},
               "all_passed": all(r["pass"] for r in results), "results": results}
    (args.report / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
