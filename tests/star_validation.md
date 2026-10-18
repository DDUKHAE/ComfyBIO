STARGenomeGenerate and STARAlignReads are implemented in nodes/star.py and registered in nodes/registry.py. Existing workflow input keys and all six alignment output names/orders are preserved. Additional changed files are tests/test_standalone_star.py, tests/official_data.json and this report. No Conda environment, environment YAML, input data or runtime mapping was changed: STAR already maps to bulk_rna_seq.

Installed executable: bulk_rna_seq/bin/STAR, version 2.7.11b. Bioconda package name is star; the current recipe also reports 2.7.11b: https://bioconda.github.io/recipes/star/README.html . Complete installed help is retained in _runs/star/help.txt. STAR uses one global parameter help for runMode values; appending --help after --runMode is rejected by STAR, rather than exposing separate subcommand help. The implemented run modes are genomeGenerate and alignReads. Other modes (BAM postprocessing, liftOver, soloCellFiltering) are outside these two requested node contracts.

Widget defaults follow installed STAR help: threads=1, sjdbOverhang=100, genomeSAindexNbases=14, quantMode=-, twopassMode=None, outReadsUnmapped=None. Genome alignment output is BAM SortedByCoordinate for downstream compatibility. GeneCounts includes all three native strand count columns; the wrapper does not choose a strandedness column. Other alignment parameters are passed through extra_command. Managed file paths/run mode/widget flags cannot be replaced through extra_command. Gzipped reads automatically use gzip -cd unless readFilesCommand is supplied. Sample outputs contain sample IDs; absent optional outputs retain comma-separated empty positions. Existing explicit output directories containing an index/sample output are rejected with an instruction to choose an empty directory, preventing stale artifacts from passing output checks. The paired unmapped reverse read is saved beside the forward FASTQ; the historical six-port contract exposes only unmapped_reads_fwd.

Data are from nf-core/test-datasets, rnaseq commit cad884e7fbe5617dcd55bdd07d9ddf65b54febe4: reference/genome.fasta (yeast chr I), reference/genes.gtf, and testdata/GSE110004/SRR6357070_{1,2}.fastq.gz. Upstream STAR tree b1edc1208d91a53bf40ebae8669f71d50b994851 contains test scripts but no runnable FASTA/FASTQ fixtures. All four downloaded files have pinned raw URLs and SHA256 entries in tests/official_data.json and are fetched through fetch_official_data. The validation fixture selects the first 2,000 complete records from each mate, preserving read names and order. This transformation is implemented explicitly in the test, leaving the verified full downloads intact. The small-genome test explicitly sets genomeSAindexNbases=6; the node default remains 14.

Validation command (use the installed rna_seq_env Python/pytest, not the ComfyUI venv which lacks pytest):

```sh
COMFYBIO_TOOL_PATH=/home/ydj/miniforge3/envs/bulk_rna_seq/bin \
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 PYTHONPATH=$PWD/engine/src \
/home/ydj/miniforge3/envs/rna_seq_env/bin/python -m pytest \
  tests/test_standalone_star.py -q --basetemp=_runs/star/validation
```

Result: 14 passed, 1 xfailed (30.48 s). The xfail documents the unchanged paper workflow's absent unrelated nodes; it is not a successful workflow execution. The server ran with the requested Python, CPU, port 8190, and output directory _runs/star/comfy_output, then was stopped after validation. Evidence is retained under _runs/star/validation and _runs/star/tests.txt.

The index and each alignment case were run independently by CLI three times using two threads, followed by a single-node ComfyUI /prompt execution with identical arguments. Cases cover SE with default quantMode/twopassMode; PE with TranscriptomeSAM GeneCounts, Basic two-pass and unmapped FASTQ output. Both also pass non-widget outFilterMultimapNmax/outSAMattributes options. All index data bytes, decoded BAM alignment/header fields, SJ tables, gene counts, unmapped FASTQ bytes and stable final-log lines matched exactly. Maximum repeat difference=0; tolerance=0; node difference=0. The independently constructed native argv and recorded node argv matched after normalizing only the output directory. Each API submission had node_errors={} and all expected output files were verified.

Comparison exclusions/normalizations are explicit in tests and comparison.json:

- genomeParameters.txt: skip the first `### /...` command header and path-valued genomeDir/genomeFastaFiles/sjdbGTFfile lines. Keep other parameter lines, including `### GstrandBit`.
- Index Log.out: normalize the run directory, leading timestamps, and `empty space on disk` byte count. Compare all other log content.
- BAM: decode with samtools view -h and skip @PG and @CO user command line headers containing invocation paths; compare all other headers and every alignment field. Compressed BAM bytes are not compared.
- Log.final.out: skip Started job on, Started mapping on, Finished on and Mapping speed lines; compare all count/rate fields exactly.
- Auxiliary alignment Log.out/progress logs are not output ports and are not part of alignment-result comparison.

Connection workflow: Cutadapt -> STARAlignReads -> Cutadapt, using the STAR unmapped forward FASTQ port, executed via ComfyUI /prompt without changing linked values. Two samples supplied in z,a order retained both IDs, sample count=2 and order at the downstream node; commands and expected files were checked. A separate mixed PE/SE parallel run verified all six return ports retain z,a order and empty placeholders. GenomeGenerate's output directory was consumed directly by AlignReads; the alignment test also verifies locating an index inside its parent directory. Directory pairing and explicit mixed mate lists are covered by discovery tests.

The unchanged workflows/paper_gse110004_methods.api.json was submitted and rejected with missing_node_type for RSEMPrepareReference (node 3), before execution. The response is saved under test_existing_workflow_submiss0/unchanged_workflow_response.json. No workflow JSON was edited.

The required tests/test_comfyui_integration.py was run unchanged: 1 passed, 3 failed. Registration/workflow assertions require 18 unrelated missing classes (including SalmonIndex, RSEMPrepareReference and SamtoolsSort); the pandas compatibility test additionally fails because the available rna_seq_env pytest environment lacks pandas. Details are in _runs/star/integration.txt. Thus STAR-specific execution/concordance/connection checks pass, but whole-repository integration and the existing paper workflow remain unfulfilled. Missing tools were not stubbed and assertions were not weakened.
