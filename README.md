# ComfyBIO

ComfyBIO adds 24 RNA-seq analysis nodes and per-domain Conda environments to
[ComfyUI](https://github.com/Comfy-Org/ComfyUI). Each node runs a command-line tool as a
subprocess and records the executed command in `commands.jsonl`.

## Requirements

- Linux x86_64 (tested on Ubuntu 20.04)
- ComfyUI (tested with 0.37.0)
- Conda or Mamba (Miniforge recommended)

## Installation

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/DDUKHAE/ComfyBIO.git
```

Restart ComfyUI; the nodes appear under the `ComfyBIO/...` categories. The first time a node
needs a tool whose environment is missing, the environment is created from `engine/envs/<env>.yaml`
(as Snakemake does with `--use-conda`), so that first run takes a few minutes. To create the
environments beforehand instead:

```bash
cd ComfyUI/custom_nodes/ComfyBIO
for env in bulk_rna_seq rnaseq_aligners preseq; do conda env create -f engine/envs/$env.yaml; done
```

`COMFYBIO_CREATE_ENVS=0` turns automatic creation off. `gse110004_paper` is never created
automatically; it is needed only to rerun the GSE110004 case study.

## Conda environments

| Environment | Tools |
| :--- | :--- |
| `bulk_rna_seq` | fastp, Trimmomatic, cutadapt, STAR, RSEM, Salmon, SAMtools, BEDTools, bedGraphToBigWig, RSeQC, DESeq2, tximport |
| `rnaseq_aligners` | HISAT2, Bowtie2, BWA-MEM2, kallisto, StringTie, Trim Galore |
| `preseq` | preseq (kept separate because of a zlib conflict with SAMtools) |
| `gse110004_paper` | STAR 2.5.2a and cutadapt 1.9.1 of the GSE110004 case study; case study only |

Nodes look for each tool in `COMFYBIO_TOOL_PATH`, then in the tool's environment above, then in
any other Conda environment, then on the system `PATH`. Tools installed in your own environments
are therefore found as well. To use a specific build, put its directory in `COMFYBIO_TOOL_PATH`.

## Exact environments of the paper

`engine/envs/locks/` holds linux-64 lock files of the environments used in the manuscript.
They are needed only to reproduce the paper with the same package builds:

```bash
conda create -n bulk_rna_seq --file engine/envs/locks/bulk_rna_seq_linux-64.txt
```

See [`engine/envs/locks/README.md`](engine/envs/locks/README.md) for what each file was used for.

## Adding a tool

New nodes follow a common format described in the node-generation prompt
([Supplementary File S1](supplementary_file_s1_node_generation_prompt_en.md)). Register the new
module in `nodes/registry.py` and restart ComfyUI.

## License

ComfyBIO is released under the [GNU General Public License v3.0](LICENSE), the same licence as ComfyUI.
