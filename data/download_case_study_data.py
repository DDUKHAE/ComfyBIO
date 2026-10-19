#!/usr/bin/env python
"""Download the input data for the 5 case-study workflows.

Two sources, pick with --source:

  nfcore  (default)  nf-core/test-datasets, pinned to a commit SHA per pipeline
                     branch. Small, fast, what nf-core CI itself runs on.
  paper              The accessions from the original papers (SRA/ENA, NCBI,
                     NIST GIAB). Large, so FASTQs are stream-subsampled to
                     --max-reads.

Every URL below was resolved from the live GitHub tree API / verified with a
range request. Re-pin by bumping the SHA in NFCORE_SHA.

Usage:
    python data/download_case_study_data.py                 # all cases, nf-core
    python data/download_case_study_data.py cs2 cs4         # selected cases
    python data/download_case_study_data.py --source paper --max-reads 200000
"""

import argparse
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
LOCK = DATA_DIR / "manifest.lock.json"

# nf-core/test-datasets branch heads, resolved 2026-09-07.
NFCORE_SHA = {
    "rnaseq": "e07c1b158d1c4c9ea7978959d31e651098bec581",
    "taxprofiler": "c9601c9ed3c44e7808e4b01bf128f27d4ee46b9c",
    "sarek": "24cdbea48c4415a29f668a724ce602fef8fed813",
    "bacass": "32853ba6db10b45dce00b3986b9be39f9aaab038",
}


def nfc(branch, path):
    return f"https://raw.githubusercontent.com/nf-core/test-datasets/{NFCORE_SHA[branch]}/{path}"


# Yeast RAP1 (GSE110004) — the dataset nf-core/rnaseq's own CI runs on.
# Paired-end members only: 2x WT vs 2x RAP1_IAA_30M gives a real PCA.
_RNASEQ_SRR = {
    "SRR6357070": "WT",
    "SRR6357072": "WT",
    "SRR6357076": "RAP1_IAA_30M",
    "SRR6357077": "RAP1_IAA_30M",
}

# GSE52778 airway ASM (Himes et al. 2014) — the DESeq2 canonical dataset.
_AIRWAY_SRR = {
    "SRR1039508": "untreated", "SRR1039509": "dexamethasone",
    "SRR1039512": "untreated", "SRR1039513": "dexamethasone",
}


def _ena(srr, mate):
    """ENA fastq mirror path.

    Accessions past 6 digits get an extra subdir: the trailing digits beyond the
    first six, zero-padded to 3. ERR194147 -> ERR194/ERR194147, SRR5458066 ->
    SRR545/006/SRR5458066, SRR12324253 -> SRR123/053/SRR12324253.
    """
    digits = srr[3:]
    extra = len(digits) - 6
    sub = f"{digits[-extra:]:0>3}/" if extra > 0 else ""
    return f"https://ftp.sra.ebi.ac.uk/vol1/fastq/{srr[:6]}/{sub}{srr}/{srr}_{mate}.fastq.gz"


def _check_ena():
    assert _ena("ERR194147", 1).endswith("ERR194/ERR194147/ERR194147_1.fastq.gz")
    assert _ena("SRR5458066", 1).endswith("SRR545/006/SRR5458066/SRR5458066_1.fastq.gz")
    assert _ena("SRR12324253", 2).endswith("SRR123/053/SRR12324253/SRR12324253_2.fastq.gz")
    assert _ena("SRR1039508", 1).endswith("SRR103/008/SRR1039508/SRR1039508_1.fastq.gz")


# GSE52778 donor/treatment per run, checked against ENA sample titles (2026-09-23).
_AIRWAY8 = {
    "SRR1039508": ("N61311", "untreated"), "SRR1039509": ("N61311", "dexamethasone"),
    "SRR1039512": ("N052611", "untreated"), "SRR1039513": ("N052611", "dexamethasone"),
    "SRR1039516": ("N080611", "untreated"), "SRR1039517": ("N080611", "dexamethasone"),
    "SRR1039520": ("N061011", "untreated"), "SRR1039521": ("N061011", "dexamethasone"),
}
E3_PAIRS = 1_000_000
E3_SEED = 100


def _sra_url(srr):
    """NCBI SRA open-data mirror on AWS; one resumable .sra object per run."""
    return f"https://sra-pub-run-odp.s3.amazonaws.com/sra/{srr}/{srr}"

_E3_FILES = [
    ("https://ftp.ebi.ac.uk/pub/databases/gencode/Gencode_human/release_19/"
     "gencode.v19.pc_transcripts.fa.gz", "transcriptome.fasta.gz"),
] + [(_sra_url(srr), f"{srr}_1.fastq.gz", "sra_pair", _sra_url(srr), f"{srr}_2.fastq.gz") for srr in _AIRWAY8]


MANIFEST = {
    # ---------------------------------------------------------------- CS-1
    "cs1": {
        "dir": "nf_core_rnaseq",
        "dir_paper": "paper_airway_gse52778",
        "nfcore": [
            (nfc("rnaseq", "reference/genome.fasta"), "genome.fasta"),
            (nfc("rnaseq", "reference/genes.gtf"), "genes.gtf"),
            (nfc("rnaseq", "reference/transcriptome.fasta"), "transcriptome.fasta"),
            (nfc("rnaseq", "samplesheet/samplesheet_test.csv"), "samplesheet_test.csv"),
        ] + [
            (nfc("rnaseq", f"testdata/GSE110004/{srr}_{m}.fastq.gz"), f"{srr}_{m}.fastq.gz")
            for srr in _RNASEQ_SRR for m in (1, 2)
        ],
        "paper": [
            ("https://ftp.ebi.ac.uk/pub/databases/gencode/Gencode_human/release_19/"
             "gencode.v19.pc_transcripts.fa.gz", "transcriptome.fasta.gz"),
        ] + [
            (_ena(srr, m), f"{srr}_{m}.fastq.gz", "fastq")
            for srr in _AIRWAY_SRR for m in (1, 2)
        ],
        "metadata": ("sample_metadata.csv", _RNASEQ_SRR, _AIRWAY_SRR),
    },
    # ---------------------------------------------------------------- CS-2
    "cs2": {
        "dir": "nf_core_taxprofiler",
        "dir_paper": "paper_zymo_d6300",
        "nfcore": [
            (nfc("taxprofiler", "data/database/kraken2/testdb-kraken2.tar.gz"),
             "kraken2_db.tar.gz", "extract"),
            (nfc("taxprofiler", "data/database/bracken/testdb-bracken.tar.gz"),
             "bracken_db.tar.gz", "extract"),
            (nfc("taxprofiler", "data/database/sylph/testdb-sylph.syldb"), "sylph_db.syldb"),
            (nfc("taxprofiler", "data/fastq/ERX5474932_ERR5766176_1.fastq.gz"), "reads_R1.fastq.gz"),
            (nfc("taxprofiler", "data/fastq/ERX5474932_ERR5766176_2.fastq.gz"), "reads_R2.fastq.gz"),
        ],
        # ZymoBIOMICS D6300 mock (Nicholls et al. 2019) — the only input here
        # with a published expected composition, so the only real accuracy test.
        "paper": [
            (_ena("SRR12324253", 1), "reads_R1.fastq.gz", "fastq"),
            (_ena("SRR12324253", 2), "reads_R2.fastq.gz", "fastq"),
        ],
    },
    # ---------------------------------------------------------------- CS-3
    "cs3": {
        "dir": "nf_core_sarek",
        "dir_paper": "paper_giab_hg001",
        "nfcore": [
            (nfc("sarek", "reference/human_g1k_v37_decoy.small.fasta"), "genome.fasta"),
            (nfc("sarek", "reference/human_g1k_v37_decoy.small.fasta.fai"), "genome.fasta.fai"),
            (nfc("sarek", "testdata/tiny/normal/tiny_n_L001_R1_xxx.fastq.gz"), "sample1_R1.fastq.gz"),
            (nfc("sarek", "testdata/tiny/normal/tiny_n_L001_R2_xxx.fastq.gz"), "sample1_R2.fastq.gz"),
        ],
        # GIAB HG001 / NA12878 — NIST v4.2.1 benchmark set + the 300x PCR-free run.
        "paper": [
            # GRCh38 chr20 — same assembly as the v4.2.1 truth set, 65 MB instead of 3 GB.
            (nfc("sarek", "reference/chr20_hg38/Homo_sapiens_assembly38_chr20.fasta"),
             "genome.fasta"),
            (nfc("sarek", "reference/chr20_hg38/Homo_sapiens_assembly38_chr20.fasta.fai"),
             "genome.fasta.fai"),
            ("https://ftp.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/NA12878_HG001/"
             "NISTv4.2.1/GRCh38/HG001_GRCh38_1_22_v4.2.1_benchmark.bed", "giab_truth.bed"),
            ("https://ftp.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/NA12878_HG001/"
             "NISTv4.2.1/GRCh38/HG001_GRCh38_1_22_v4.2.1_benchmark.vcf.gz", "giab_truth.vcf.gz"),
            (_ena("ERR194147", 1), "sample1_R1.fastq.gz", "fastq"),
            (_ena("ERR194147", 2), "sample1_R2.fastq.gz", "fastq"),
        ],
    },
    # ---------------------------------------------------------------- CS-4
    "cs4": {
        "dir": "nf_core_bacass",
        "dir_paper": "paper_phix174",
        "nfcore": [
            (nfc("bacass", "ERR044595_1M_1.fastq.gz"), "reads_R1.fastq.gz"),
            (nfc("bacass", "ERR044595_1M_2.fastq.gz"), "reads_R2.fastq.gz"),
        ],
        # PhiX174 reference genome (NC_001422.1, 5,386 bp).
        # NOTE: SRR5458066 in SRA is human-skin 16S amplicon sequencing, NOT PhiX174 genomic reads.
        # The PhiX174 biological accuracy benchmark is paused pending authentic paired-end PhiX reads.
        "paper": [
            ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
             "?db=nuccore&id=NC_001422.1&rettype=fasta&retmode=text", "phix174_ref.fasta"),
            (_ena("SRR5458066", 1), "reads_R1.fastq.gz", "fastq"),
            (_ena("SRR5458066", 2), "reads_R2.fastq.gz", "fastq"),
        ],
    },
    # ---------------------------------------------------------------- CS-5
    # scVelo's pancreas endocrinogenesis E15.5 (Bastidas-Ponce et al. 2019).
    # Same file either way — the paper data *is* the test data.
    # ---------------------------------------------------------------- E3
    # GSE52778 airway, all 4 donors x untreated/Dex (the airway / DESeq2-vignette set).
    # Full .sra runs come from the NCBI SRA mirror on AWS (ENA FTP truncated), are converted with
    # fasterq-dump --split-3 and seqtk-sampled with the same seed per mate so pairs stay matched.
    # Needs sra-tools (vdb-validate, fasterq-dump) and seqtk on PATH.
    "e3": {
        "dir": "airway_gse52778_e3",
        "nfcore": _E3_FILES,
        "paper": _E3_FILES,
        "metadata_rows": ("sample_metadata.csv", "sample_id,cell,dex",
                          {srr: f"{cell},{dex}" for srr, (cell, dex) in _AIRWAY8.items()}),
        "tx2gene": "transcriptome.fasta.gz",
    },
    "cs5": {
        "dir": "Pancreas",
        "nfcore": [("https://github.com/theislab/scvelo_notebooks/raw/master/data/Pancreas/"
                    "endocrinogenesis_day15.h5ad", "endocrinogenesis_day15.h5ad")],
        "paper": [("https://github.com/theislab/scvelo_notebooks/raw/master/data/Pancreas/"
                   "endocrinogenesis_day15.h5ad", "endocrinogenesis_day15.h5ad")],
    },
}


def _fetch(url, dest, max_reads):
    """Download url to dest. mode 'fastq' streams only max_reads records."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "ComfyBIOWMS/case-study"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        if max_reads:
            kept = 0
            with gzip.open(dest, "wt") as out:
                for i, line in enumerate(gzip.GzipFile(fileobj=resp)):
                    out.write(line.decode())
                    if i % 4 == 3:
                        kept += 1
                        if kept >= max_reads:
                            break
            return kept
        expected = resp.headers.get("Content-Length")
        with open(dest, "wb") as out:
            shutil.copyfileobj(resp, out, 1 << 20)
    if expected is not None and dest.stat().st_size != int(expected):
        got = dest.stat().st_size
        dest.unlink()
        raise IOError(f"truncated download {url}: {got:,} of {int(expected):,} bytes")
    return None


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _count_reads(fastq_gz):
    gz = subprocess.Popen(["gzip", "-dc", str(fastq_gz)], stdout=subprocess.PIPE)
    lines = int(subprocess.run(["wc", "-l"], stdin=gz.stdout, capture_output=True, check=True).stdout.split()[0])
    if gz.wait() != 0:
        raise IOError(f"corrupt gzip: {fastq_gz}")
    return lines // 4


def _ena_read_count(url):
    run = url.rsplit("/", 1)[1].split("_")[0]
    api = f"https://www.ebi.ac.uk/ena/portal/api/filereport?accession={run}&result=read_run&fields=read_count"
    for attempt in range(5):  # the ENA portal answers HTTP 500 now and then
        try:
            with urllib.request.urlopen(api, timeout=60) as resp:
                return int(resp.read().decode().splitlines()[1].split("\t")[-1])
        except OSError:
            if attempt == 4:
                raise
            time.sleep(15 * (attempt + 1))


def _pairs_match(dest1, dest2):
    """Read count if both mates hold the same reads in the same order, else None."""
    n = 0
    with gzip.open(dest1, "rt") as f1, gzip.open(dest2, "rt") as f2:
        for i, (a, b) in enumerate(zip(f1, f2)):
            if i % 4 == 0:
                if a.split()[0].removesuffix("/1") != b.split()[0].removesuffix("/2"):
                    return None
                n += 1
        if f1.readline() or f2.readline():  # one mate is longer
            return None
    return n


def _fetch_resumable(url, dest, tries=20):
    """Download url to dest, resuming with Range requests until size == Content-Length."""
    head = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "ComfyBIOWMS/case-study"})
    with urllib.request.urlopen(head, timeout=60) as resp:
        expected = int(resp.headers["Content-Length"])
    for _ in range(tries):
        have = dest.stat().st_size if dest.exists() else 0
        if have == expected:
            return
        if have > expected:
            dest.unlink()
            have = 0
        req = urllib.request.Request(url, headers={"User-Agent": "ComfyBIOWMS/case-study",
                                                   "Range": f"bytes={have}-"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp, \
                    open(dest, "ab" if resp.status == 206 else "wb") as out:
                shutil.copyfileobj(resp, out, 1 << 20)
        except OSError:
            continue  # connection dropped: retry from the bytes already on disk
    raise IOError(f"{url}: {dest.stat().st_size if dest.exists() else 0:,} of {expected:,} bytes after {tries} tries")


def _count_fastq(path):
    wc = subprocess.run(["wc", "-l", str(path)], capture_output=True, check=True, text=True)
    return int(wc.stdout.split()[0]) // 4


def _sra_pair(url, dest1, dest2):
    """SRA run -> paired FASTQ -> E3_PAIRS pairs sampled with one seed per mate.

    The .sra size must equal Content-Length and pass vdb-validate. fasterq-dump --split-3 writes the
    paired mates to _1/_2 and spots with only one mate to a third file, so R1 == R2 and
    pairs + single-mate spots == ENA read_count must hold. The sampled pair is checked record by record.
    """
    run = url.rsplit("/", 1)[1]
    work = dest1.parent / f".{run}.tmp"
    work.mkdir(parents=True, exist_ok=True)
    sra = work / f"{run}.sra"
    _fetch_resumable(url, sra)
    subprocess.run(["vdb-validate", str(sra)], check=True, capture_output=True)
    subprocess.run(["fasterq-dump", "--split-3", "--threads", "8", "--temp", str(work), "-O", str(work), str(sra)],
                   check=True, capture_output=True)
    mates = [work / f"{run}_{m}.fastq" for m in (1, 2)]
    single = work / f"{run}.fastq"
    n1, n2 = (_count_fastq(m) for m in mates)
    ns = _count_fastq(single) if single.exists() else 0
    spots = _ena_read_count(url)
    if n1 != n2 or n1 + ns != spots or n1 < E3_PAIRS:
        shutil.rmtree(work)
        raise IOError(f"{run}: pairs R1 {n1:,} R2 {n2:,} + single {ns:,}, ENA reports {spots:,} spots")
    for fastq, dest in zip(mates, (dest1, dest2)):
        with open(dest, "wb") as out:
            seqtk = subprocess.Popen(["seqtk", "sample", f"-s{E3_SEED}", str(fastq), str(E3_PAIRS)],
                                     stdout=subprocess.PIPE)
            subprocess.run(["gzip", "-c"], stdin=seqtk.stdout, stdout=out, check=True)
            if seqtk.wait() != 0:
                raise RuntimeError(f"seqtk failed on {fastq}")
    shutil.rmtree(work)
    if _pairs_match(dest1, dest2) != E3_PAIRS:
        dest1.unlink()
        dest2.unlink()
        raise RuntimeError(f"sampled mates {dest1.name}/{dest2.name} are not {E3_PAIRS:,} matched pairs")
    return E3_PAIRS


def _write_tx2gene(fasta_gz, out_dir):
    """GENCODE headers ENST|ENSG|...|symbol|... -> tx2gene.tsv (salmon --gencode names) + gene_symbols.tsv."""
    tx2gene, symbols = [], {}
    with gzip.open(fasta_gz, "rt") as fh:
        for line in fh:
            if line.startswith(">"):
                f = line[1:].rstrip("\n").split("|")
                tx2gene.append(f"{f[0]}\t{f[1]}")
                symbols[f[1]] = f[5]
    (out_dir / "tx2gene.tsv").write_text("\n".join(tx2gene) + "\n", encoding="utf-8")
    (out_dir / "gene_symbols.tsv").write_text(
        "gene_id\tsymbol\n" + "".join(f"{g}\t{s}\n" for g, s in symbols.items()), encoding="utf-8")
    print(f"    wrote tx2gene.tsv ({len(tx2gene)} transcripts), gene_symbols.tsv")


def _write_metadata(case, out_dir, source):
    rows = MANIFEST[case].get("metadata_rows")
    if rows:
        name, header, mapping = rows
        (out_dir / name).write_text("\n".join([header] + [f"{k},{v}" for k, v in mapping.items()]) + "\n",
                                    encoding="utf-8")
        print(f"    wrote {name}")
        return
    spec = MANIFEST[case].get("metadata")
    if not spec:
        return
    name, nfcore_map, paper_map = spec
    mapping = nfcore_map if source == "nfcore" else paper_map
    lines = ["sample_id,condition"] + [f"{k},{v}" for k, v in mapping.items()]
    (out_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"    wrote {name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="*", default=list(MANIFEST),
                    help=f"subset of {' '.join(MANIFEST)} (default: all)")
    ap.add_argument("--source", choices=("nfcore", "paper"), default="nfcore")
    ap.add_argument("--max-reads", type=int, default=100_000,
                    help="stream-subsample paper FASTQs to N reads (0 = full file)")
    ap.add_argument("--force", action="store_true", help="re-download existing files")
    args = ap.parse_args()

    lock = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    unknown = [c for c in args.cases if c not in MANIFEST]
    if unknown:
        sys.exit(f"unknown case(s): {unknown}; pick from {list(MANIFEST)}")

    for case in args.cases:
        entry = MANIFEST[case]
        out_dir = DATA_DIR / entry.get(f"dir_{args.source}", entry["dir"])
        print(f"\n[{case}] {args.source} -> data/{out_dir.name}/")
        for item in entry[args.source]:
            url, name = item[0], item[1]
            mode = item[2] if len(item) > 2 else None
            dest = out_dir / name
            if mode == "sra_pair":
                dest2 = out_dir / item[4]
                if dest.exists() and dest2.exists() and not args.force:
                    if _pairs_match(dest, dest2) == E3_PAIRS:
                        print(f"    skip {name} + {item[4]} (exist, {E3_PAIRS:,} matched pairs)")
                        continue
                    print(f"    redo {name} + {item[4]} (mates do not pair)")
                reads = _sra_pair(url, dest, dest2)
                for u, d in ((url, dest), (item[3], dest2)):
                    lock[str(d.relative_to(DATA_DIR))] = {"url": u, "sha256": _sha256(d), "bytes": d.stat().st_size}
                    print(f"    got  {d.name}  ({d.stat().st_size:,} B, {reads:,} pairs, seed {E3_SEED})")
                LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                continue
            if dest.exists() and not args.force:
                print(f"    skip {name} (exists)")
                continue
            reads = _fetch(url, dest, args.max_reads if mode == "fastq" else 0)
            size = dest.stat().st_size
            digest = _sha256(dest)
            lock[str(dest.relative_to(DATA_DIR))] = {"url": url, "sha256": digest, "bytes": size}
            extra = f", {reads:,} reads" if reads else ""
            print(f"    got  {name}  ({size:,} B{extra})")
            if mode == "extract":
                target = dest.with_suffix("").with_suffix("")
                with tarfile.open(dest) as tf:
                    tf.extractall(target)
                dest.unlink()
                # Some tarballs carry a top-level dir, some are flat. Flatten so
                # the db path in the workflow is the same either way.
                kids = list(target.iterdir())
                if len(kids) == 1 and kids[0].is_dir():
                    for child in kids[0].iterdir():
                        child.rename(target / child.name)
                    kids[0].rmdir()
                print(f"    extracted -> {target.name}/")
        _write_metadata(case, out_dir, args.source)
        if entry.get("tx2gene"):
            _write_tx2gene(out_dir / entry["tx2gene"], out_dir)

    LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"\n[OK] recorded {len(lock)} files in data/{LOCK.name}")


if __name__ == "__main__":
    main()
