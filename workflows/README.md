# Workflows

Workflows used in the manuscript. Each is provided in ComfyUI UI format (`*.json`, load it in the
editor) and API format (`*.api.json`, submit it to the `/prompt` endpoint).

| File | Use |
| :--- | :--- |
| `paper_gse110004_methods.json` | Published Methods of GSE110004 (Wu et al., 2018) on reduced input (4 runs × 50,000 read pairs, chromosome I); E1 and E2 |
| `e3_airway_parallel.json` | Salmon quantification of 8 GSE52778 runs with `max_parallel` = 1, 2, 4 or 8; E3 |
| `paper_gse110004_methods.png` | PNG exported from the ComfyUI editor with the GSE110004 workflow embedded; drop it onto the canvas to restore the graph |

Input data: `python data/download_case_study_data.py`. SHA-256 of the workflow files used in the
experiments: `results/paper_validation/regen_rerun/workflow_sha256.txt`.

The JSON files are generated from the node registry, which also checks for missing required inputs,
widget-count mismatches, broken links and port-type mismatches. After changing a node, regenerate
them rather than editing the JSON by hand:

```bash
python engine/scripts/generate_case_study_workflows.py
```
