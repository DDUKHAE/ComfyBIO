"""Build a local CRAN-like repo holding DESeq2 1.12.4 (Bioc 3.3) and its dependencies.

Bioconductor packages come from the Bioc 3.3 repositories. CRAN packages are the newest
version published on or before CUTOFF (Bioc 3.4 release day), taken from the CRAN archive,
because no public CRAN snapshot for 2016 exists any more.
"""
import datetime as dt
import io
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

CUTOFF = dt.date(2016, 10, 18)
CRAN = "https://cran.r-project.org/src/contrib"
BIOC = [
    "https://bioconductor.org/packages/3.3/bioc/src/contrib",
    "https://bioconductor.org/packages/3.3/data/annotation/src/contrib",
]
BASE = set("""base compiler datasets graphics grDevices grid methods parallel splines stats
stats4 tcltk tools utils R""".split())
RECOMMENDED = set("""KernSmooth MASS Matrix boot class cluster codetools foreign lattice mgcv
nlme nnet rpart spatial survival""".split())
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def parse_packages(text: str) -> dict:
    pkgs = {}
    for block in text.strip().split("\n\n"):
        fields, key = {}, None
        for line in block.splitlines():
            if line[:1].isspace() and key:
                fields[key] += " " + line.strip()
            elif ":" in line:
                key, val = line.split(":", 1)
                fields[key] = val.strip()
        if "Package" in fields:
            pkgs[fields["Package"]] = fields
    return pkgs


def deps_of(fields: dict) -> list:
    names = []
    for k in ("Depends", "Imports", "LinkingTo"):
        for item in fields.get(k, "").split(","):
            name = re.split(r"[\s(]", item.strip(), maxsplit=1)[0]
            if name and name not in BASE:
                names.append(name)
    return names


bioc = {}
for repo in BIOC:
    for name, f in parse_packages(get(repo + "/PACKAGES").decode()).items():
        bioc.setdefault(name, (repo, f))

INDEX_RE = re.compile(r'href="([^"/]+?)_([^"_]+)\.tar\.gz".*?(\d{4}-\d{2}-\d{2})')
current_index = get(CRAN + "/").decode()
current = {m.group(1): (m.group(2), m.group(3)) for m in INDEX_RE.finditer(current_index)}


def cran_pick(name: str):
    """Return (url, version) of the newest tarball dated on/before CUTOFF."""
    cands = []
    if name in current:
        v, d = current[name]
        cands.append((dt.date.fromisoformat(d), v, f"{CRAN}/{name}_{v}.tar.gz"))
    try:
        idx = get(f"{CRAN}/Archive/{name}/").decode()
        for m in INDEX_RE.finditer(idx):
            cands.append((dt.date.fromisoformat(m.group(3)), m.group(2),
                          f"{CRAN}/Archive/{name}/{m.group(1)}_{m.group(2)}.tar.gz"))
    except Exception:
        pass
    ok = [c for c in cands if c[0] <= CUTOFF]
    if not ok:
        raise SystemExit(f"no CRAN release of {name} on or before {CUTOFF}")
    d, v, url = max(ok)
    return url, v, d


def description(tarball: bytes, name: str) -> dict:
    with tarfile.open(fileobj=io.BytesIO(tarball)) as t:
        text = t.extractfile(f"{name}/DESCRIPTION").read().decode("utf-8", "replace")
    return parse_packages(text)[name]


todo, seen, rows = ["DESeq2"], set(), []
while todo:
    name = todo.pop()
    if name in seen or name in BASE or name in RECOMMENDED:
        continue
    seen.add(name)
    if name in bioc:
        repo, f = bioc[name]
        url, ver, src, date = f"{repo}/{name}_{f['Version']}.tar.gz", f["Version"], "bioc3.3", ""
        data = get(url)
    else:
        url, ver, date = cran_pick(name)
        src = "cran"
        data = get(url)
        f = description(data, name)
    (OUT / f"{name}_{ver}.tar.gz").write_bytes(data)
    rows.append(f"{name}\t{ver}\t{src}\t{date}\t{url}")
    todo.extend(deps_of(f))
    print(name, ver, src, date, flush=True)

(OUT / "SOURCES.tsv").write_text("package\tversion\tsource\tdate\turl\n" + "\n".join(sorted(rows)) + "\n")
print(f"{len(rows)} packages")
