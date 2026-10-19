#!/usr/bin/env python
"""Execution check of max_parallel on the 15 batch nodes that got it after E3 (SalmonQuantReads is E3/E3b).

Each node runs on the 4 GSE110004 runs of E1 (50,000 pairs, chrI) twice, with max_parallel = 1 and 4,
calling the node class directly (the parallel code lives in the node, not in ComfyUI). Per node:
  concurrency  peak number of samples running at once, from per-sample start/end times taken around
               the node's own run_per_sample call. Pass: 1 for max_parallel=1, 4 for max_parallel=4.
  equality     primary outputs of the two runs, per sample in order, after normalisation:
               FASTQ.gz -> decompressed text; BAM -> `samtools view` records sorted (header carries paths);
               SAM -> non-header lines sorted; text -> output root replaced by <ROOT>; others -> bytes.
Reports (cutadapt/fastp/Trim Galore logs, HISAT2 summary) hold timings and paths and are not compared.
A node whose tool is not on PATH is reported as skipped, not failed.

Usage (repo root, bulk_rna_seq env plus the tools below on PATH):
  python results/paper_validation/parallel_nodes/run_parallel_smoke.py --data data/nf_core_rnaseq \
      --work _runs/parallel_nodes --report results/paper_validation/parallel_nodes
Tools: cutadapt fastp trim_galore trimmomatic STAR hisat2 hisat2-build bowtie2 bowtie2-build bwa-mem2
       kallisto rsem-prepare-reference rsem-calculate-expression stringtie samtools bedtools bedGraphToBigWig
"""

import argparse
import gzip
import hashlib
import importlib
import json
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from nodes import common  # noqa: E402

RUNS = ["SRR6357070", "SRR6357072", "SRR6357076", "SRR6357077"]
THREADS = 2
PAR = 4


def sh(argv, cwd=None):
    subprocess.run([str(a) for a in argv], cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def setup(data, work):
    """Indexes and upstream inputs, built once and shared by both modes (not measured)."""
    s = work / "setup"
    s.mkdir(parents=True, exist_ok=True)
    fa, gtf, tx = data / "genome.fasta", data / "genes.gtf", data / "transcriptome.fasta"
    have = lambda *tools: all(shutil.which(t) for t in tools)  # noqa: E731
    idx = {"star": s / "star", "rsem": s / "rsem" / "ref", "hisat2": s / "hisat2" / "idx",
           "bowtie2": s / "bowtie2" / "idx", "bwa": s / "bwa" / "genome.fasta", "kallisto": s / "kallisto.idx"}
    steps = [
        ("STAR", idx["star"], ["STAR", "--runMode", "genomeGenerate", "--genomeDir", idx["star"], "--genomeFastaFiles", fa,
                               "--sjdbGTFfile", gtf, "--sjdbOverhang", "100", "--genomeSAindexNbases", "8",
                               "--runThreadN", "4", "--outFileNamePrefix", f"{idx['star']}/"]),
        ("rsem-prepare-reference", idx["rsem"].parent, ["rsem-prepare-reference", "--gtf", gtf, fa, idx["rsem"]]),
        ("hisat2-build", idx["hisat2"].parent, ["hisat2-build", "-q", fa, idx["hisat2"]]),
        ("bowtie2-build", idx["bowtie2"].parent, ["bowtie2-build", "-q", fa, idx["bowtie2"]]),
        ("kallisto", None, ["kallisto", "index", "-i", idx["kallisto"], tx]),
    ]
    for tool, d, argv in steps:
        done = idx["kallisto"] if tool == "kallisto" else d / ".done"
        if have(tool) and not done.exists():
            if d:
                d.mkdir(parents=True, exist_ok=True)
            sh(argv)
            if d:
                done.touch()
    if have("bwa-mem2") and not Path(f"{idx['bwa']}.bwt.2bit.64").exists():
        idx["bwa"].parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(fa, idx["bwa"])
        sh(["bwa-mem2", "index", idx["bwa"]])
    return idx


def digest(path, root):
    p = Path(path)
    h = hashlib.sha256()
    if p.name.endswith((".fastq.gz", ".fq.gz")):
        with gzip.open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    elif p.suffix == ".bam":
        out = subprocess.run(["samtools", "view", str(p)], capture_output=True, check=True).stdout
        h.update(b"\n".join(sorted(out.splitlines())))
    elif p.suffix == ".sam":
        lines = [ln for ln in p.read_bytes().splitlines() if not ln.startswith(b"@")]
        h.update(b"\n".join(sorted(lines)))
    elif p.suffix.lower() in (".bigwig", ".bw", ".h5"):
        h.update(p.read_bytes())
    else:
        h.update(p.read_bytes().replace(str(root).encode(), b"<ROOT>"))
    return h.hexdigest()


def peak(intervals):
    events = sorted([(a, 1) for a, _ in intervals] + [(b, -1) for _, b in intervals], key=lambda e: (e[0], e[1]))
    cur = best = 0
    for _, d in events:
        cur += d
        best = max(best, cur)
    return best


def run_node(mod_name, call, mode_dir, max_parallel):
    """Call the node with run_per_sample in its module wrapped to time each sample."""
    mod = importlib.import_module(mod_name)
    real, intervals = common.run_per_sample, []

    def timed_rps(fn, samples, max_parallel=1):
        def timed(sample):
            t0 = time.monotonic()
            try:
                return fn(sample)
            finally:
                intervals.append((t0, time.monotonic()))
        return real(timed, samples, max_parallel)

    orig = mod.run_per_sample
    mod.run_per_sample = timed_rps
    try:
        t0 = time.monotonic()
        out = call(mode_dir, max_parallel)
        wall = time.monotonic() - t0
    finally:
        mod.run_per_sample = orig
    return out, intervals, wall


def main():
    global THREADS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--only", default="", help="comma-separated node names")
    ap.add_argument("--threads", type=int, default=THREADS, help="threads per sample")
    args = ap.parse_args()
    THREADS = args.threads
    data, work = args.data.resolve(), args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    idx = setup(data, work)
    r1 = ",".join(str(data / f"{r}_1.fastq.gz") for r in RUNS)
    r2 = ",".join(str(data / f"{r}_2.fastq.gz") for r in RUNS)
    gtf = str(data / "genes.gtf")
    up = {}  # upstream outputs from the sequential STAR / bedtools runs

    def bigwig_call(d, mp):
        # one call per strand: the node keys samples by the name before the first '.', so fwd and rev
        # of a run in one call collide (the paper workflow has one BedGraphToBigWig per strand)
        m = importlib.import_module("nodes.ucsc_tools")
        bg = up["bedgraph"].split(",")
        outs = [m.BedGraphToBigWig().run(",".join(p for p in bg if f".{s}." in Path(p).name), str(idx["star"]),
                                         str(d), max_parallel=mp)[0] for s in ("fwd", "rev")]
        return (",".join(o for o in outs if o),)

    # name, module, class, tools, call(out_dir, max_parallel) -> tuple, output indices to compare
    nodes = [
        ("Cutadapt", "nodes.cutadapt", ["cutadapt"],
         lambda d, mp: importlib.import_module("nodes.cutadapt").Cutadapt().run(
             r1, read2=r2, output_dir=str(d), quality_cutoff=20, minimum_length=25, cores=THREADS,
             max_parallel=mp), [0, 1]),
        ("Fastp", "nodes.fastp", ["fastp"],
         lambda d, mp: importlib.import_module("nodes.fastp").Fastp().run(
             r1, str(d), r2, threads=THREADS, max_parallel=mp), [0, 1]),
        ("TrimGalore", "nodes.trim_galore", ["trim_galore", "cutadapt"],
         lambda d, mp: importlib.import_module("nodes.trim_galore").TrimGalore().run(
             r1, str(d), r2, threads=THREADS, max_parallel=mp), [0, 1]),
        ("Trimmomatic", "nodes.trimmomatic", ["trimmomatic"],
         lambda d, mp: importlib.import_module("nodes.trimmomatic").Trimmomatic().run(
             r1, read2=r2, output_dir=str(d), trimming_steps="LEADING:3 TRAILING:3 MINLEN:36", threads=THREADS,
             max_parallel=mp), [0, 1]),
        ("STARAlignReads", "nodes.star", ["STAR", "samtools"],
         lambda d, mp: importlib.import_module("nodes.star").STARAlignReads().run(
             str(idx["star"]), r1, str(d), r2, threads=THREADS, quant_mode="TranscriptomeSAM", twopass_mode="None",
             out_unmapped_fastx=False, max_parallel=mp), [0, 1]),
        ("HISAT2Align", "nodes.hisat2", ["hisat2"],
         lambda d, mp: importlib.import_module("nodes.hisat2").HISAT2Align().run(
             str(idx["hisat2"]), r1, str(d), reads_rev=r2, rna_strandness="RF", threads=THREADS,
             max_parallel=mp), [0]),
        ("Bowtie2Align", "nodes.bowtie2", ["bowtie2"],
         lambda d, mp: importlib.import_module("nodes.bowtie2").Bowtie2Align().run(
             str(idx["bowtie2"]), r1, str(d), r2, pair_orientation="fr", threads=THREADS, max_parallel=mp), [0]),
        ("BwaMem2Align", "nodes.bwa_mem2", ["bwa-mem2"],
         lambda d, mp: importlib.import_module("nodes.bwa_mem2").BwaMem2Align().run(
             str(idx["bwa"]), r1, str(d), r2, threads=THREADS, max_parallel=mp), [0]),
        ("KallistoQuant", "nodes.kallisto", ["kallisto"],
         lambda d, mp: importlib.import_module("nodes.kallisto").KallistoQuant().run(
             str(idx["kallisto"]), r1, reads_rev=r2, output_dir=str(d), strandedness="unstranded", threads=THREADS,
             max_parallel=mp), [0]),
        ("RSEMCalculateExpression", "nodes.rsem", ["rsem-calculate-expression"],
         lambda d, mp: importlib.import_module("nodes.rsem").RSEMCalculateExpression().run(
             up["tx_bam"], str(idx["rsem"].parent), str(d), strandedness="reverse", paired_end=True, threads=THREADS,
             max_parallel=mp), [0, 1]),
        ("StringTie", "nodes.stringtie", ["stringtie"],
         lambda d, mp: importlib.import_module("nodes.stringtie").StringTie().run(
             up["bam"], str(d), gtf_file=gtf, strandedness="rf", threads=THREADS, max_parallel=mp), [0, 1]),
        ("SamtoolsSort", "nodes.samtools", ["samtools"],
         lambda d, mp: importlib.import_module("nodes.samtools").SamtoolsSort().run(
             up["bam"], str(d), threads=THREADS, sort_by="name", max_parallel=mp), [0]),
        ("SamtoolsView", "nodes.samtools", ["samtools"],
         lambda d, mp: importlib.import_module("nodes.samtools").SamtoolsView().run(
             up["bam"], str(d), min_mapq=255, require_flags=3, exclude_flags=268, threads=THREADS,
             max_parallel=mp), [0]),
        ("BedtoolsGenomeCoverage", "nodes.bedtools", ["bedtools"],
         lambda d, mp: importlib.import_module("nodes.bedtools").BedtoolsGenomeCoverage().run(
             up["bam"], str(d), split_strands=True, max_parallel=mp), [0, 1]),
        ("BedGraphToBigWig", "nodes.ucsc_tools", ["bedGraphToBigWig"], bigwig_call, [0]),
    ]
    needs = {"RSEMCalculateExpression": "tx_bam", "StringTie": "bam", "SamtoolsSort": "bam", "SamtoolsView": "bam",
             "BedtoolsGenomeCoverage": "bam", "BedGraphToBigWig": "bedgraph"}
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    results = []
    for name, mod_name, tools, call, compare in nodes:
        if only and name not in only:
            continue
        missing = [t for t in tools if not shutil.which(t)]
        if missing or (name in needs and needs[name] not in up):
            reason = f"not on PATH: {missing}" if missing else f"upstream {needs[name]} missing"
            results.append({"node": name, "status": "skipped", "reason": reason})
            print(f"[skip] {name}: {reason}", flush=True)
            continue
        rec = {"node": name, "status": "ran", "modes": {}}
        try:
            outs = {}
            for mp in (1, PAR):
                d = work / name / f"max_parallel_{mp}"
                if d.exists():
                    shutil.rmtree(d)
                d.mkdir(parents=True)
                out, intervals, wall = run_node(mod_name, call, d, mp)
                outs[mp] = (d, out)
                rec["modes"][mp] = {"samples": len(intervals), "peak_concurrency": peak(intervals),
                                    "wall_seconds": round(wall, 2)}
            per_output = []
            for i in compare:
                a = [p for p in str(outs[1][1][i]).split(",") if p]
                b = [p for p in str(outs[PAR][1][i]).split(",") if p]
                names_equal = [Path(p).relative_to(outs[1][0]).as_posix() for p in a] == \
                              [Path(p).relative_to(outs[PAR][0]).as_posix() for p in b]
                equal = [digest(x, outs[1][0]) == digest(y, outs[PAR][0]) for x, y in zip(a, b)]
                per_output.append({"output_index": i, "files": len(a), "names_equal": names_equal,
                                   "files_equal": sum(equal), "all_equal": names_equal and len(a) == len(b) and all(equal)})
            rec["outputs"] = per_output
            rec["pass_concurrency"] = (rec["modes"][1]["peak_concurrency"] == 1 and
                                       rec["modes"][PAR]["peak_concurrency"] == min(PAR, len(RUNS)))
            rec["pass_equality"] = all(o["all_equal"] for o in per_output)
            rec["pass"] = rec["pass_concurrency"] and rec["pass_equality"]
            if name == "STARAlignReads":
                up["bam"], up["tx_bam"] = outs[1][1][0], outs[1][1][1]
            if name == "BedtoolsGenomeCoverage":
                up["bedgraph"] = ",".join(filter(None, [outs[1][1][0], outs[1][1][1]]))
        except Exception as e:  # report and go on to the next node
            rec.update(status="error", error=f"{type(e).__name__}: {e}", **{"pass": False})
        results.append(rec)
        print(f"[{'PASS' if rec.get('pass') else 'FAIL'}] {name} "
              f"{ {k: v['peak_concurrency'] for k, v in rec.get('modes', {}).items()} } {rec.get('error', '')}", flush=True)

    versions = {}
    for t in ("cutadapt", "fastp", "trim_galore", "trimmomatic", "STAR", "hisat2", "bowtie2", "bwa-mem2", "kallisto",
              "rsem-calculate-expression", "stringtie", "samtools", "bedtools"):
        if shutil.which(t):
            p = subprocess.run([t, "--version"], capture_output=True, text=True)
            versions[t] = ((p.stdout or p.stderr).strip().splitlines() or [""])[0][:120]
    ran = [r for r in results if r["status"] != "skipped"]
    summary = {"runs": RUNS, "threads_per_sample": THREADS, "only": sorted(only), "max_parallel": [1, PAR], "host": platform.platform(),
               "nproc": __import__("os").cpu_count(), "versions": versions,
               "ran": len(ran), "passed": sum(bool(r.get("pass")) for r in ran),
               "skipped": [r["node"] for r in results if r["status"] == "skipped"], "results": results}
    args.report.mkdir(parents=True, exist_ok=True)
    (args.report / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    rows = ["node\tstatus\tpeak_mp1\tpeak_mp4\twall_mp1\twall_mp4\toutputs_equal\tpass"]
    for r in results:
        m = r.get("modes", {})
        rows.append("\t".join(str(x) for x in (
            r["node"], r["status"], m.get(1, {}).get("peak_concurrency", ""), m.get(PAR, {}).get("peak_concurrency", ""),
            m.get(1, {}).get("wall_seconds", ""), m.get(PAR, {}).get("wall_seconds", ""),
            r.get("pass_equality", ""), r.get("pass", ""))))
    (args.report / "summary.tsv").write_text("\n".join(rows) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
