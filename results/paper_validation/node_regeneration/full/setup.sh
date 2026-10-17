#!/usr/bin/env bash
# Build an isolated workspace for regenerating every node with the Supp. File S2 prompt:
# a copy of the experiment ComfyUI with this repo (no .git, docs, results or node modules) in custom_nodes.
# Usage (repo root, Linux server): bash results/paper_validation/node_regeneration/full/setup.sh <workspace>
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../../../.." && pwd)
KIT=$REPO/results/paper_validation/node_regeneration/full
WS=$1
[ -e "$WS" ] && { echo "$WS already exists" >&2; exit 1; }
mkdir -p "$WS"
cp -a "$REPO/_runs/ComfyUI" "$WS/ComfyUI"
rm -rf "$WS/ComfyUI/custom_nodes/ComfyBIOWMS"
D=$WS/ComfyUI/custom_nodes/ComfyBioWMS
rsync -a --exclude .git --exclude _runs --exclude /ComfyUI --exclude /docs --exclude /results \
  --exclude __pycache__ --exclude '/data/*/' --exclude '*.docx' --exclude /sra_fallback "$REPO/" "$D/"
for d in "$REPO"/data/*/; do ln -s "$d" "$D/data/$(basename "$d")"; done  # inputs, read only
cut -f1 "$KIT/modules.tsv" | while read -r m; do rm "$D/nodes/$m.py"; done
rm -f "$D/nodes/macs3.py" "$D/tests/test_standalone_macs3.py"
# Start from an empty module list; step 5 of the prompt adds each new file.
python3 - "$D/nodes/registry.py" <<'EOF'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
p.write_text(re.sub(r"_MODULES = \[.*?\]", "_MODULES = []", p.read_text(), count=1, flags=re.S))
EOF
(cd "$D" && git init -q && git add -A && git -c user.name=regen -c user.email=regen@localhost commit -qm "baseline: node modules removed")
echo "workspace: $D"
