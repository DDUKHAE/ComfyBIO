#!/usr/bin/env python
"""E2-c: compare the workflow embedded in a ComfyUI-exported PNG with the saved UI-format JSON.

Links are compared by (source node, output name, target node, input name, type), not by slot index:
the ComfyUI frontend lists widget inputs as input slots too, which shifts slot numbers.

Usage:
  python results/paper_validation/reproducibility/png_check.py workflows/paper_gse110004_methods.png \
      workflows/paper_gse110004_methods.json results/paper_validation/reproducibility/png_restore.json
"""

import json
import sys
from pathlib import Path

from PIL import Image


def named_links(g):
    by = {n["id"]: n for n in g["nodes"]}
    return {(src, by[src]["outputs"][ss]["name"], dst, by[dst]["inputs"][ds]["name"], typ)
            for _, src, ss, dst, ds, typ in g["links"]}


def main():
    png, js, out = map(Path, sys.argv[1:4])
    p = json.loads(Image.open(png).info["workflow"])
    o = json.loads(js.read_text())
    pn = {n["id"]: n for n in p["nodes"]}
    on = {n["id"]: n for n in o["nodes"]}
    widget_diffs = {nid: {"type": n["type"], "json": n.get("widgets_values"), "png": pn[nid].get("widgets_values")}
                    for nid, n in on.items() if nid in pn and n.get("widgets_values") != pn[nid].get("widgets_values")}
    result = {
        "png": str(png), "json": str(js),
        "nodes": {"json": len(on), "png": len(pn),
                  "same_ids_and_types": {k: v["type"] for k, v in on.items()} == {k: v["type"] for k, v in pn.items()}},
        "links": {"json": len(o["links"]), "png": len(p["links"]),
                  "same_by_name": named_links(o) == named_links(p),
                  "same_by_slot_index": sorted(tuple(l[1:6]) for l in o["links"]) == sorted(tuple(l[1:6]) for l in p["links"])},
        "widget_value_diffs": widget_diffs,
        "widget_diffs_only_in_preview_nodes": all(d["type"] in ("PreviewAny", "PreviewImage") for d in widget_diffs.values()),
    }
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "widget_value_diffs"}, indent=2))


if __name__ == "__main__":
    main()
