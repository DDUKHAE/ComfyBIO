#!/usr/bin/env python
"""Re-derive every number cited in manuscript_bioinformatics.md from the committed result files.

Each check recomputes a value from results/paper_validation and compares it with the value the manuscript
cites; TEXT lists the literal strings that must still appear in manuscript_bioinformatics.md. Exit code 1 on any mismatch.
Needs data/nf_core_rnaseq/*_1.fastq.gz for the E1 input read count.

Usage (repo root):
  python results/paper_validation/audit_manuscript_numbers.py
"""
import csv, glob, gzip, json, math, statistics as st
from pathlib import Path
R = Path("results/paper_validation")
out = []
def chk(claim, actual, expect):
    ok = actual == expect
    out.append(("✓" if ok else "✗", claim, repr(actual), repr(expect)))

# ---------- E1 ----------
rows = list(csv.DictReader(open(R/"stability/report/concordance.tsv"), delimiter="\t"))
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
s = json.load(open(R/"stability/report/summary.json"))["metrics"]
chk("E1 9 metrics, 1,384 items, all pass, max diff 0",
    (len(s), sum(v["items"] for v in s.values()), all(v["items"] == v["passed"] for v in s.values()), max(v["max_abs_diff"] for v in s.values())), (9, 1384, True, 0.0))
h = lambda f: json.load(open(f))["wall_seconds"]
chk("E1 wall 243.7 s", round(h(R/"runs/e1_comfy.history.json"), 1), 243.7)
chk("smoke latest wall 245.7 s", round(h(R/"runs/smoke_latest.history.json"), 1), 245.7)
p = json.load(open(R/"stability/positive_control/summary.json"))["metrics"]
fail = lambda m: p[m]["items"] - p[m]["passed"]
chk("posctl fails lfc 96 / p 60 / padj 2 / argv 11", (fail("deseq2_log2FoldChange"), fail("deseq2_pvalue"), fail("deseq2_padj"), fail("commands_argv")), (96, 60, 2, 11))
chk("posctl max diff 3.46 / 0.052 / 0.014", (round(p["deseq2_log2FoldChange"]["max_abs_diff"], 2), round(p["deseq2_pvalue"]["max_abs_diff"], 3), round(p["deseq2_padj"]["max_abs_diff"], 3)), (3.46, 0.052, 0.014))
chk("posctl cutadapt/STAR/RSEM/coverage equal", all(p[m]["items"] == p[m]["passed"] for m in p if not m.startswith(("deseq2", "commands"))), True)

# ---------- E2 ----------
w = [h(R/f"runs/e2_round{i}.history.json") for i in (1, 2, 3)]
chk("E2 wall 231.6–237.7 s", (round(min(w), 1), round(max(w), 1)), (231.6, 237.7))
for r in ("round1", "round2", "round3", "ui"):
    m = json.load(open(R/f"reproducibility/{r}/summary.json"))["metrics"]
    num = {k: v for k, v in m.items() if k != "commands_argv"}
    chk(f"E2 {r}: 1,384 items diff 0, argv", (sum(v["items"] for v in num.values()), all(v["items"] == v["passed"] for v in num.values()), (m["commands_argv"]["passed"], m["commands_argv"]["items"])),
        (1384, True, (10 if r == "ui" else 11, 11)))
sha = dict(reversed(l.split()) for l in open(R/"reproducibility/workflow_sha256.txt"))
chk("SHA prefixes ad0570d9 / f71a7a48", (sha["workflows/paper_gse110004_methods.api.json"][:8], sha["workflows/paper_gse110004_methods.json"][:8]), ("ad0570d9", "f71a7a48"))
pr = json.load(open(R/"reproducibility/png_restore.json"))
chk("PNG: 17 nodes, 20 links by name, 6 preview-only diffs", (pr["nodes"]["png"], pr["nodes"]["same_ids_and_types"], pr["links"]["png"], pr["links"]["same_by_name"], len(pr["widget_value_diffs"]), pr["widget_diffs_only_in_preview_nodes"]), (17, True, 20, True, 6, True))

# ---------- E3 / E3b ----------
def conc(d):
    rs = list(csv.DictReader(open(R/d/"concurrency.tsv"), delimiter="\t"))
    return (len(rs), all(r["pass"] == "True" for r in rs), sorted({(r["max_parallel"], r["peak_concurrent"]) for r in rs}))
for d in ("parallel", "parallel_deterministic"):
    chk(f"{d}: 12 runs, peak == N", conc(d)[:2], (12, True))
def summ(d, tag):
    return json.load(open(R/d/tag/"summary.json"))["metrics"]
par = [f"n{n}_rep{r}" for n in (2, 4, 8) for r in (1, 2, 3)]
seq = ["n1_rep2", "n1_rep3"]
frac = lambda d, t: (lambda m: (m["items"] - m["passed"]) / m["items"] * 100)(summ(d, t)["salmon_numreads"])
fp, fs = [frac("parallel", t) for t in par], [frac("parallel", t) for t in seq]
chk("E3 items 754,920", summ("parallel", "n2_rep1")["salmon_numreads"]["items"], 754920)
chk("E3 parallel exceed 5.9–7.4%", (round(min(fp), 1), round(max(fp), 1)), (5.9, 7.4))
chk("E3 sequential exceed 6.2–6.8%", (round(min(fs), 1), round(max(fs), 1)), (6.2, 6.8))
md = lambda d, ts: [summ(d, t)["salmon_numreads"]["max_abs_diff"] for t in ts]
chk("E3 max diff seq 98.8–111.8", (round(min(md("parallel", seq)), 1), round(max(md("parallel", seq)), 1)), (98.8, 111.8))
chk("E3 max diff par 58.0–122.5", (round(min(md("parallel", par)), 1), round(max(md("parallel", par)), 1)), (58.0, 122.5))
def timing(d):
    rs = list(csv.DictReader(open(R/d/"timing.tsv"), delimiter="\t"))
    t = {n: [float(r["wall_seconds"]) for r in rs if r["max_parallel"] == n] for n in ("1", "2", "4", "8")}
    rss = [float(r["peak_rss_mb"]) / 1024 for r in rs]  # MiB -> GiB (submit_prompt.py: / 2**20)
    return [(round(st.mean(v), 1), round(st.stdev(v), 1)) for v in t.values()], (round(min(rss), 1), round(max(rss), 1))
t3, rss3 = timing("parallel")
chk("E3 wall mean±sd", t3, [(1543.9, 6.9), (825.2, 6.7), (462.8, 10.3), (281.6, 2.9)])
chk("E3 peak mem 3.3–4.5 GiB", rss3, (3.3, 4.5))
t3b, rss3b = timing("parallel_deterministic")
chk("E3b wall mean±sd", t3b, [(1609.4, 32.8), (874.3, 45.8), (474.7, 8.7), (286.5, 3.6)])
chk("E3/E3b peak mem 5.2 GiB (§2.8)", max(rss3[1], rss3b[1]), 5.2)
chk("E3b speed-up at max_parallel 8 = 5.6x", round(t3b[0][0] / t3b[3][0], 1), 5.6)
tags_b = seq + par
mb = [summ("parallel_deterministic", t) for t in tags_b]
chk("E3b 11 comparisons all pass, diff 0", (len(mb), all(v["items"] == v["passed"] and (v["max_abs_diff"] in (0, 0.0, None)) for m in mb for v in m.values())), (11, True))
m0 = mb[0]
chk("E3b items numreads/tpm/counts/deseq2", (m0["salmon_numreads"]["items"], m0["salmon_tpm"]["items"], m0["gene_counts"]["items"], m0["deseq2_log2FoldChange"]["items"]), (754920, 754920, 165144, 20643))
sha_items = [m["salmon_quant_sf_identical"] for m in mb]
chk("E3b quant.sf byte-identical 88/88", (sum(v["items"] for v in sha_items), sum(v["passed"] for v in sha_items)), (88, 88))
de = list(csv.DictReader(open(R/"parallel/deseq2_results_n1_rep1.csv")))
sg = [r for r in de if r["padj"] not in ("NA", "") and float(r["padj"]) < 0.05]
chk("DESeq2 ~cell+dex padj<0.05 520 (up 334)", (len(sg), sum(float(r["log2FoldChange"]) > 0 for r in sg)), (520, 334))
sym = dict(csv.reader(open(R/"parallel/gene_symbols.tsv"), delimiter="\t"))
bysym = {sym.get(r["gene_id"]): r for r in de}
exp = {"DUSP1": (2.89, "2.6e-30"), "FKBP5": (3.77, "5.6e-31"), "KLF15": (4.28, "7.8e-08"), "TSC22D3": (3.35, "7.1e-22"), "PER1": (2.56, "4.9e-06"), "ZBTB16": (5.73, "2.2e-05")}
for g, (l, pj) in exp.items():
    r = bysym[g]
    chk(f"{g} lfc/padj", (round(float(r["log2FoldChange"]), 2), f"{float(r['padj']):.1e}"), (l, pj))
la = [float(r[k].split()[0]) for r in csv.DictReader(open(R/"runs/e3b/run_windows.tsv"), delimiter="\t")
      for k in ("loadavg_before", "loadavg_after")]
chk("E3b 1-min load avg max 43.0", round(max(la), 1), 43.0)

# ---------- parallel_nodes ----------
pn = list(csv.DictReader(open(R/"parallel_nodes/summary.tsv"), delimiter="\t"))
chk("parallel_nodes: 15 ran, peak 1/4 all, 14 equal", (len(pn), all(r["peak_mp1"] == "1" and r["peak_mp4"] == "4" for r in pn), sum(r["outputs_equal"] == "True" for r in pn), [r["node"] for r in pn if r["outputs_equal"] != "True"]), (15, True, 14, ["STARAlignReads"]))
t1 = list(csv.DictReader(open(R/"parallel_nodes/star_threads1_check.tsv"), delimiter="\t"))
chk("STAR 1 thread all equal", all(r["all_equal"] == "True" for r in t1), True)

# ---------- cited strings still in the manuscript ----------
TEXT = ["1,384", "49,740–49,785", "99.48–99.57%", "41,555–43,104", "83.54–86.60%", "635–720", "1.28–1.45%",
        "152개 항목은 0", "검정된 유전자 96개, NA 28개", "243.7초", "96개(최대 차이 3.46)", "p-value 60개(최대 차이 0.052)",
        "padj 2개(최대 차이 0.014)", "231.6–237.7초", "노드 17개", "링크 20개", "754,920개",
        "5.9–7.4%", "6.2–6.8%", "98.8–111.8", "58.0–122.5", "5.2 GiB", "1,609.4 ± 32.8초", "874.3 ± 45.8초", "474.7 ± 8.7초", "286.5 ± 3.6초", "5.6배",
        "165,144개", "20,643개", "88개 샘플", "520개(증가 334개)", "| DUSP1 | 2.89 | 2.6e-30 |",
        "| FKBP5 | 3.77 | 5.6e-31 |", "| KLF15 | 4.28 | 7.8e-8 |", "| TSC22D3 | 3.35 | 7.1e-22 |", "| PER1 | 2.56 | 4.9e-6 |",
        "| ZBTB16 | 5.73 | 2.2e-5 |"]
ms = Path("manuscript_bioinformatics.md").read_text() + Path("supplementary_table_s4_dex_genes.md").read_text()
for t in TEXT:
    chk(f"manuscript cites {t}", t in ms, True)

for o in out:
    print("\t".join(o))
bad = sum(o[0] == "✗" for o in out)
print(bad, "mismatches of", len(out))
raise SystemExit(1 if bad else 0)
