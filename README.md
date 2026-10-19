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
cd ComfyBIO
python install.py
```

`install.py` creates the Conda environments from `engine/envs/*.yaml`; existing environments
are skipped. When ComfyBIO is installed through ComfyUI-Manager, the script runs automatically.
Restart ComfyUI afterwards; the nodes appear under the `ComfyBIO/...` categories.

To create only some environments, name them:

```bash
COMFYBIO_ENVS=bulk_rna_seq,preseq python install.py
```

`COMFYBIO_ENVS=none` skips environment creation.

## Conda environments

| Environment | Tools |
| :--- | :--- |
| `bulk_rna_seq` | fastp, Trimmomatic, cutadapt, STAR, RSEM, Salmon, SAMtools, BEDTools, bedGraphToBigWig, RSeQC, DESeq2, tximport |
| `rnaseq_aligners` | HISAT2, Bowtie2, BWA-MEM2, kallisto, StringTie, Trim Galore |
| `preseq` | preseq (kept separate because of a zlib conflict with SAMtools) |
| `gse110004_paper` | STAR 2.5.2a and cutadapt 1.9.1 of the GSE110004 case study; created only when named in `COMFYBIO_ENVS` |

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
([Supplementary File S2](supplementary_file_s2_node_generation_prompt.md)). Register the new
module in `nodes/registry.py` and restart ComfyUI.

## License

ComfyBIO is released under the [GNU General Public License v3.0](LICENSE), the same licence as ComfyUI.
