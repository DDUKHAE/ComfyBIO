#!/usr/bin/env python
"""Re-derive every number cited in the manuscript and Supplementary Note S1 from the committed result files.

Each check recomputes a value from results/paper_validation and compares it with the value the manuscript
cites; TEXT lists the literal strings that must still appear in manuscript_bioinformatics.md,
supplementary_note_s1_validation.md or supplementary_table_s4_dex_genes.md (Korean versions). Exit code 1 on any mismatch.
Needs data/nf_core_rnaseq/*_1.fastq.gz for the E1 input read count.

Usage (repo root):
  python results/paper_validation/audit_manuscript_numbers.py
"""
import csv, glob, gzip, json, math, re, statistics as st
from pathlib import Path
R = Path("results/paper_validation")
G = R / "regen_rerun"  # rerun with the regenerated nodes
WALL = {m[0]: float(m[1]) for m in re.findall(r"PROGRESS (\S+): status=success wall=([\d.]+)s", (G / "progress.log").read_text())}
out = []
def chk(claim, actual, expect):
    ok = actual == expect
    out.append(("✓" if ok else "✗", claim, repr(actual), repr(expect)))

# ---------- E1 ----------
rows = list(csv.DictReader(open(G/"stability_report/concordance.tsv"), delimiter="\t"))
by = lambda m: {r["item"]: float(r["a"]) for r in rows if r["metric"] == m}
cut, uni, mul = by("cutadapt_pairs_written"), by("star_uniquely_mapped_reads"), by("star_multimapped_reads")
inp = {}
for s in cut:
    with gzip.open(f"data/nf_core_rnaseq/{s}_1.fastq.gz", "rt") as f:
        inp[s] = sum(1 for _ in f) // 4
chk("E1 input pairs per run", sorted(set(inp.values())), [50000])
chk("cutadapt 49,740–49,785", (min(cut.values()), max(cut.values())), (49740.0, 49785.0))
pc = [cut[s] / inp[s] * 100 for s in cut]
chk("cutadapt 99.48–99.57%", (round(min(pc), 2), round(max(pc), 2)), (99.48, 99.57))
chk("STAR unique 41,555–43,104", (min(uni.values()), max(uni.values())), (41555.0, 43104.0))
pu = [uni[s] / cut[s] * 100 for s in cut]
chk("STAR unique 83.54–86.60% of trimmed", (round(min(pu), 2), round(max(pu), 2)), (83.54, 86.60))
chk("STAR multi 635–720", (min(mul.values()), max(mul.values())), (635.0, 720.0))
pm = [mul[s] / cut[s] * 100 for s in cut]
chk("STAR multi 1.28–1.45%", (round(min(pm), 2), round(max(pm), 2)), (1.28, 1.45))
ec = by("rsem_expected_count")
chk("RSEM 124 genes x 4 = 496", (len({k.split(':')[1] for k in ec}), len(ec)), (124, 496))
chk("RSEM zero entries 152", sum(v == 0 for v in ec.values()), 152)
lfc = {r["item"]: r["a"] for r in rows if r["metric"] == "deseq2_log2FoldChange"}
padj = {r["item"]: r["a"] for r in rows if r["metric"] == "deseq2_padj"}
isnum = lambda x: x not in ("", "nan", "NA", "None") and not math.isnan(float(x))
chk("DESeq2 tested 96, NA 28", (sum(isnum(v) for v in lfc.values()), sum(not isnum(v) for v in lfc.values())), (96, 28))
sig = [g for g, p in padj.items() if isnum(p) and float(p) <= 0.01]
chk("padj<=0.01 genes 4, all down", (len(sig), all(float(lfc[g]) < 0 for g in sig)), (4, True))
s = json.load(open(G/"stability_report/summary.json"))["metrics"]
chk("E1 9 metrics, 1,384 items, all pass, max diff 0",
    (len(s), sum(v["items"] for v in s.values()), all(v["items"] == v["passed"] for v in s.values()), max(v["max_abs_diff"] for v in s.values())), (9, 1384, True, 0.0))
chk("E1 wall 268.0 s", round(WALL["e1_comfy"], 1), 268.0)
chk("smoke latest wall 281.4 s", round(WALL["smoke_latest"], 1), 281.4)
p = json.load(open(G/"positive_control/summary.json"))["metrics"]
fail = lambda m: p[m]["items"] - p[m]["passed"]
chk("posctl fails lfc 96 / p 60 / padj 2 / argv 10", (fail("deseq2_log2FoldChange"), fail("deseq2_pvalue"), fail("deseq2_padj"), fail("commands_argv")), (96, 60, 2, 10))
chk("posctl max diff 3.46 / 0.052 / 0.014", (round(p["deseq2_log2FoldChange"]["max_abs_diff"], 2), round(p["deseq2_pvalue"]["max_abs_diff"], 3), round(p["deseq2_padj"]["max_abs_diff"], 3)), (3.46, 0.052, 0.014))
chk("posctl cutadapt/STAR/RSEM/coverage equal", all(p[m]["items"] == p[m]["passed"] for m in p if not m.startswith(("deseq2", "commands"))), True)

# ---------- E2 ----------
w = [WALL[f"e2_round{i}"] for i in (1, 2, 3)]
chk("E2 wall 268.1–280.1 s", (round(min(w), 1), round(max(w), 1)), (268.1, 280.1))
for r in ("round1", "round2", "round3", "ui"):
    if not (G/f"reproducibility/{r}/summary.json").exists():  # ui: browser step not yet rerun
        chk(f"E2 {r}: rerun done", False, True); continue
    m = json.load(open(G/f"reproducibility/{r}/summary.json"))["metrics"]
    num = {k: v for k, v in m.items() if k != "commands_argv"}
    chk(f"E2 {r}: 1,384 items diff 0, argv", (sum(v["items"] for v in num.values()), all(v["items"] == v["passed"] for v in num.values()), (m["commands_argv"]["passed"], m["commands_argv"]["items"])),
        (1384, True, (9 if r == "round1" else 10, 10)))  # round1: bigWig record order (§3.3)
sha = dict(reversed(l.split()) for l in open(G/"workflow_sha256.txt"))
chk("SHA prefixes 74ec51ef / 663e2bc7", (sha["workflows/paper_gse110004_methods.api.json"][:8], sha["workflows/paper_gse110004_methods.json"][:8]), ("74ec51ef", "663e2bc7"))
pr = json.load(open(G/"reproducibility/png_restore.json")) if (G/"reproducibility/png_restore.json").exists() else None
if pr is None: chk("PNG restore: rerun done", False, True)
else: chk("PNG: 17 nodes, 20 links by name, 6 preview-only diffs", (pr["nodes"]["png"], pr["nodes"]["same_ids_and_types"], pr["links"]["png"], pr["links"]["same_by_name"], len(pr["widget_value_diffs"]), pr["widget_diffs_only_in_preview_nodes"]), (17, True, 20, True, 6, True))

# ---------- E3 / E3b ----------
def conc(d):
    rs = list(csv.DictReader(open(G/d/"concurrency.tsv"), delimiter="\t"))
    return (len(rs), all(r["pass"] == "True" for r in rs), sorted({(r["max_parallel"], r["peak_concurrent"]) for r in rs}))
for d in ("e3", "e3b"):
    chk(f"{d}: 12 runs, peak == N", conc(d)[:2], (12, True))
def summ(d, tag):
    return json.load(open(G/d/tag/"summary.json"))["metrics"]
par = [f"n{n}_rep{r}" for n in (2, 4, 8) for r in (1, 2, 3)]
seq = ["n1_rep2", "n1_rep3"]
frac = lambda d, t: (lambda m: (m["items"] - m["passed"]) / m["items"] * 100)(summ(d, t)["salmon_numreads"])
fp, fs = [frac("e3", t) for t in par], [frac("e3", t) for t in seq]
chk("E3 items 754,920", summ("e3", "n2_rep1")["salmon_numreads"]["items"], 754920)
chk("E3 parallel exceed 6.8–7.9%", (round(min(fp), 1), round(max(fp), 1)), (6.8, 7.9))
chk("E3 sequential exceed 6.7–7.2%", (round(min(fs), 1), round(max(fs), 1)), (6.7, 7.2))
md = lambda d, ts: [summ(d, t)["salmon_numreads"]["max_abs_diff"] for t in ts]
chk("E3 max diff seq 107.7–123.1", (round(min(md("e3", seq)), 1), round(max(md("e3", seq)), 1)), (107.7, 123.1))
chk("E3 max diff par 59.3–153.7", (round(min(md("e3", par)), 1), round(max(md("e3", par)), 1)), (59.3, 153.7))
def timing(d):
    rs = list(csv.DictReader(open(G/d/"timing.tsv"), delimiter="\t"))
    t = {n: [float(r["wall_seconds"]) for r in rs if r["max_parallel"] == n] for n in ("1", "2", "4", "8")}
    rss = [float(r["peak_rss_mb"]) / 1024 for r in rs]  # MiB -> GiB (submit_prompt.py: / 2**20)
    return [(round(st.mean(v), 1), round(st.stdev(v), 1)) for v in t.values()], (round(min(rss), 1), round(max(rss), 1))
t3, rss3 = timing("e3")
chk("E3 wall mean±sd", t3, [(1653.3, 15.2), (881.4, 14.8), (508.6, 4.2), (323.3, 2.9)])
chk("E3 peak mem 3.3–4.4 GiB", rss3, (3.3, 4.4))
t3b, rss3b = timing("e3b")
chk("E3b wall mean±sd", t3b, [(1698.4, 18.9), (884.8, 1.6), (506.6, 3.4), (325.5, 4.8)])
chk("E3/E3b peak mem 5.0 GiB", max(rss3[1], rss3b[1]), 5.0)
chk("E3b speed-up at max_parallel 8 = 5.2x", round(t3b[0][0] / t3b[3][0], 1), 5.2)
tags_b = seq + par
mb = [summ("e3b", t) for t in tags_b]
chk("E3b 11 comparisons all pass, diff 0", (len(mb), all(v["items"] == v["passed"] and (v["max_abs_diff"] in (0, 0.0, None)) for m in mb for v in m.values())), (11, True))
m0 = mb[0]
chk("E3b items numreads/tpm/counts/deseq2", (m0["salmon_numreads"]["items"], m0["salmon_tpm"]["items"], m0["gene_counts"]["items"], m0["deseq2_log2FoldChange"]["items"]), (754920, 754920, 165144, 20643))
sha_items = [m["salmon_quant_sf_identical"] for m in mb]
chk("E3b quant.sf byte-identical 88/88", (sum(v["items"] for v in sha_items), sum(v["passed"] for v in sha_items)), (88, 88))
de = list(csv.DictReader(open(G/"e3/deseq2_results_n1_rep1.csv")))
sg = [r for r in de if r["padj"] not in ("NA", "") and float(r["padj"]) < 0.05]
chk("DESeq2 ~cell+dex padj<0.05 533 (up 345)", (len(sg), sum(float(r["log2FoldChange"]) > 0 for r in sg)), (533, 345))
sym = dict(csv.reader(open(R/"parallel/gene_symbols.tsv"), delimiter="\t"))
bysym = {sym.get(r["gene_id"]): r for r in de}
exp = {"DUSP1": (2.89, "1.3e-30"), "FKBP5": (3.77, "2.8e-31"), "KLF15": (4.26, "7.7e-08"), "TSC22D3": (3.35, "3.9e-22"), "PER1": (2.56, "3.8e-06"), "ZBTB16": (5.97, "3.5e-06")}
for g, (l, pj) in exp.items():
    r = bysym[g]
    chk(f"{g} lfc/padj", (round(float(r["log2FoldChange"]), 2), f"{float(r['padj']):.1e}"), (l, pj))

# ---------- parallel_nodes ----------
pn = list(csv.DictReader(open(G/"parallel_nodes/summary.tsv"), delimiter="\t"))
chk("parallel_nodes: 15 ran, peak 1/4 all, 14 equal", (len(pn), all(r["peak_mp1"] == "1" and r["peak_mp4"] == "4" for r in pn), sum(r["outputs_equal"] == "True" for r in pn), [r["node"] for r in pn if r["outputs_equal"] != "True"]), (15, True, 14, ["STARAlignReads"]))
t1 = list(csv.DictReader(open(G/"parallel_nodes/star_threads1/check.tsv"), delimiter="\t"))
chk("STAR 1 thread all equal", all(r["all_equal"] == "True" for r in t1), True)

# ---------- perturbation (Table S1.2) and E1 bigWig ----------
Q = R / "perturbation"
vd = {r["id"]: r for r in csv.DictReader(open(Q/"verdict.tsv"), delimiter="\t")}
chk("perturbation: 7 pass", (len(vd), all(r["pass"] == "True" for r in vd.values())), (7, True))
chk("perturbation target items", {k: r["target"] for k, r in vd.items()},
    {"P1": "cutadapt_pairs_written=4/4", "P2": "star_multimapped_reads=4/4", "P2b": "star_uniquely_mapped_reads=4/4",
     "P3": "rsem_expected_count=144/496;rsem_tpm=383/496", "P4": "coverage_1kb_bins=8/8",
     "P5": "deseq2_log2FoldChange=95/124;deseq2_pvalue=96/124;deseq2_padj=96/124", "P6": "coverage_1kb_bins=8/8"})
bw = list(csv.DictReader(open(Q/"bigwig_check.tsv"), delimiter="\t"))
iv = [int(r["intervals_a"]) for r in bw]
chk("bigWig 8 files identical, 8,595–13,268 intervals",
    (len(bw), all(r["same_intervals"] == "True" and float(r["max_abs_diff"]) == 0 for r in bw), min(iv), max(iv)), (8, True, 8595, 13268))

# ---------- cited strings still in the manuscript ----------
TEXT = ["1,384", "49,740–49,785", "99.48–99.57%", "41,555–43,104", "83.54–86.60%", "635–720", "1.28–1.45%",
        "152개 항목은 0", "검정된 유전자 96개, NA 28개", "96개(최대 차이 3.46)", "p-value 60개(최대 차이 0.052)",
        "padj 2개(최대 차이 0.014)", "268.0초", "268.1–280.1초", "257.2초", "노드 17개", "링크 20개", "754,920개",
        "6.8–7.9%", "6.7–7.2%", "107.7–123.1", "59.3–153.7", "5.0 GiB", "1,698.4 ± 18.9초", "884.8 ± 1.6초", "506.6 ± 3.4초", "325.5 ± 4.8초", "5.2배",
        "165,144개", "20,643개", "88개 샘플", "533개(증가 345개)", "| DUSP1 | 2.89 | 1.3e-30 |",
        "| FKBP5 | 3.77 | 2.8e-31 |", "| KLF15 | 4.26 | 7.7e-8 |", "| TSC22D3 | 3.35 | 3.9e-22 |", "| PER1 | 2.56 | 3.8e-6 |",
        "| ZBTB16 | 5.97 | 3.5e-6 |", "8,595–13,268개", "144/496, TPM 383/496", "95/124, p-value 96/124, padj 96/124"]
# The manuscript is not distributed with the repository; without it only the result files are checked.
if Path("manuscript_bioinformatics.md").exists():
    ms = "".join(Path(f).read_text() for f in ("manuscript_bioinformatics.md", "supplementary_note_s1_validation.md", "supplementary_table_s4_dex_genes.md"))
    for t in TEXT:
        chk(f"manuscript cites {t}", t in ms, True)

for o in out:
    print("\t".join(o))
bad = sum(o[0] == "✗" for o in out)
print(bad, "mismatches of", len(out))
raise SystemExit(1 if bad else 0)
