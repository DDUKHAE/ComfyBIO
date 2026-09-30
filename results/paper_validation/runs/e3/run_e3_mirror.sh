#!/usr/bin/env bash
# E3 inputs from the AWS NCBI SRA open-data mirror (ENA FTP kept dropping connections, 2026-09-28).
# Same result as data/download_case_study_data.py `seqtk_pair`: full run -> read count == ENA read_count
# -> seqtk sample -s100 1,000,000 per mate -> gzip -> record-by-record pair check. Then run_e3.sh continues.
set -uo pipefail
# Env: REPO (repo root; default: four levels up from this file), CONDA_BASE (default: conda info --base),
#      SRA (sra-tools bin, default $CONDA_BASE/envs/sratools/bin), UTILS (default $CONDA_BASE/envs/bulk_rna_seq/bin).
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
CONDA_BASE="${CONDA_BASE:-$(conda info --base)}"
WORK=$REPO/_runs; D=$REPO/data/airway_gse52778_e3; T=$WORK/e3_mirror; mkdir -p "$T"
SRA="${SRA:-$CONDA_BASE/envs/sratools/bin}"; UTILS="${UTILS:-$CONDA_BASE/envs/bulk_rna_seq/bin}"
P=$WORK/logs/e3_progress.log
say() { echo "$(date '+%F %T') PROGRESS $*" | tee -a "$P"; }
RUNS=(SRR1039508 SRR1039509 SRR1039512 SRR1039513 SRR1039516 SRR1039517 SRR1039520 SRR1039521)
url() { echo "https://sra-pub-run-odp.s3.amazonaws.com/sra/$1/$1"; }

fetch() {  # resumable download, size must equal Content-Length
  local r=$1 f=$T/$1.sra exp
  exp=$(curl -sI "$(url $r)" | tr -d '\r' | awk 'tolower($1)=="content-length:"{print $2}')
  for i in $(seq 1 20); do
    [ -f "$f" ] && [ "$(stat -c %s "$f")" = "$exp" ] && break
    curl -s -L -C - --retry 10 --retry-delay 15 -o "$f" "$(url $r)"
  done
  [ "$(stat -c %s "$f" 2>/dev/null)" = "$exp" ] || { echo "FAIL size $r"; return 1; }
  "$SRA/vdb-validate" "$f" > "$T/$r.validate.log" 2>&1 || { echo "FAIL vdb-validate $r"; return 1; }
  echo "OK $r $exp"
}

# 1. downloads, 4 at a time
export -f fetch url; export T SRA
printf '%s\n' "${RUNS[@]}" | xargs -P 4 -I{} bash -c 'fetch {}' > "$T/fetch.log" 2>&1
n_ok=$(grep -c '^OK' "$T/fetch.log")
say "mirror download: $n_ok/8 .sra files complete and vdb-validate passed"
[ "$n_ok" = 8 ] || { say "STOP: mirror download incomplete (see _runs/e3_mirror/fetch.log)"; exit 1; }

# 2. per run: fasterq-dump -> ENA read count -> seqtk sample -> pair check
for r in "${RUNS[@]}"; do
  if [ -s "$D/${r}_1.fastq.gz" ] && [ -s "$D/${r}_2.fastq.gz" ] && grep -q "^$r " "$T/done.txt" 2>/dev/null; then continue; fi
  "$SRA/fasterq-dump" --split-3 --threads 8 --temp "$T/tmp" -O "$T" "$T/$r.sra" > "$T/$r.fqd.log" 2>&1 \
    || { say "STOP: fasterq-dump failed on $r"; exit 1; }
  exp=$(curl -s -m 60 "https://www.ebi.ac.uk/ena/portal/api/filereport?accession=$r&result=read_run&fields=read_count" | tail -n 1 | cut -f2)
  n1=$(( $(wc -l < "$T/${r}_1.fastq") / 4 )); n2=$(( $(wc -l < "$T/${r}_2.fastq") / 4 ))
  ns=0; [ -f "$T/$r.fastq" ] && ns=$(( $(wc -l < "$T/$r.fastq") / 4 ))   # spots with one mate only
  [ "$n1" = "$n2" ] && [ $((n1 + ns)) = "$exp" ] || { say "STOP: $r pairs R1 $n1 R2 $n2 + single $ns != ENA spots $exp"; exit 1; }
  for m in 1 2; do
    "$UTILS/seqtk" sample -s100 "$T/${r}_$m.fastq" 1000000 | gzip -c > "$D/${r}_$m.fastq.gz"
  done
  pm=$(paste <(zcat "$D/${r}_1.fastq.gz" | awk 'NR%4==1{print $1}') <(zcat "$D/${r}_2.fastq.gz" | awk 'NR%4==1{print $1}') | awk '$1==$2' | wc -l)
  [ "$pm" = 1000000 ] || { say "STOP: $r sampled pairs matched $pm"; exit 1; }
  rm -f "$T/${r}_1.fastq" "$T/${r}_2.fastq" "$T/$r.fastq"
  echo "$r $exp $n1 $ns" >> "$T/done.txt"
  say "$r: $n1 pairs + $ns single = $exp spots (= ENA), sampled 1,000,000 matched pairs"
done

# 3. lock entries for the sampled files, source recorded as the AWS mirror
python3 - "$REPO" <<'PY'
import hashlib, json, sys
from pathlib import Path
repo = Path(sys.argv[1]); lock_p = repo / "data/manifest.lock.json"; data = repo / "data"
lock = json.loads(lock_p.read_text())
for f in sorted((data / "airway_gse52778_e3").glob("SRR*_[12].fastq.gz")):
    run = f.name.split("_")[0]
    h = hashlib.sha256(f.read_bytes()).hexdigest()
    lock[str(f.relative_to(data))] = {"url": f"https://sra-pub-run-odp.s3.amazonaws.com/sra/{run}/{run}",
                                      "sha256": h, "bytes": f.stat().st_size}
lock_p.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
PY
say "mirror inputs ready: 16/16 FASTQ; handing over to run_e3.sh"
exec bash "$WORK/run_e3.sh"
