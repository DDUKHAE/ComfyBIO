Usage: paste this entire prompt into, or attach this file to, a coding agent that can run commands in the ComfyBIO repository, and send it with only the tool name written on the `Tool to build:` line at the bottom. The 24 nodes of this study share three domain environments, but each node newly built with this prompt has its own environment specification (step 1).

---

The goal of this task is to implement a bioinformatics analysis tool as a ComfyBIO custom node that can be used in ComfyUI. For the single tool named at the bottom, proceed in the order below. Do not ask the user for additional information; find and check what you need yourself.

### Task order

1. **Tool check and environment specification.** Check the tool's package name and latest version on bioconda. Create an environment specification used only by this node, `engine/envs/<tool>.yaml` (`name: <tool>`, channels conda-forge and bioconda, tool version pinned). Do not add the tool to the yaml of an existing environment. In `DEFAULT_TOOL_ENV_MAPPINGS` of `engine/src/bioflow/runtime/command_runner.py`, add `"<executable>": "<tool>"` for every executable the node calls. If an executable is already in the list, use that environment as it is, and do not create a new yaml or change the existing entry. The environment is created automatically from this specification the first time the node runs. To view the help in step 2, create it in advance with `conda env create -f engine/envs/<tool>.yaml`.
2. **Command check.** Run `<tool> --help` and the help of its subcommands to review the tool's full set of commands, and decide which commands the node will wrap. If there are several subcommands, create one node for each commonly used subcommand.
3. **Widget selection.** Options of the tool whose parameters are frequently set are added as widgets; all other options can be used through `extra_command` exactly as on the existing command line. Place `extra_command` as the last input of the node so that it appears at the bottom on screen. Widget defaults follow the tool's own defaults; do not use the settings of a particular paper as defaults. Options whose results depend on the data, such as strandedness, have no default; if no value is given, raise an error stating which value should be chosen. If the next node cannot read the tool's default output format (e.g. headerless SAM from `samtools view`), set the default output format to the format the next node reads (e.g. BAM).
4. **Node writing.** Write a single file `nodes/<tool>.py` according to "Input and output rules" and "Node specification" below. Match the format of the existing nodes in the same folder (e.g. `fastp.py`, `salmon.py`). First, search `workflows/*.json` and `tests/` for the node class name of this tool. If it exists, use that class name, the input keys, and the output port names and order unchanged, and check the form of the values that upstream and downstream nodes pass to and receive from this node.
5. **Registration.** Add the new file name (`<tool>`, without extension) to the `_MODULES` list in `nodes/registry.py`. `pytest tests/test_comfyui_integration.py` must pass.
6. **Validation.** Validate the node according to "Success criteria" below, and keep the validation code as `tests/test_standalone_<tool>.py`. Register the test data in `tests/official_data.json` with a commit-pinned URL and sha256, and download it with `fetch_official_data` in `tests/official_data.py`.
7. **Report.** When the task is finished, briefly report the following: the files created or modified, the tool version and Conda environment, the source of the test data, the tolerances, the verdict, the lines excluded from the comparison, and the upstream and downstream nodes used for the connection check and its result.

### Input and output rules

A node must run on the output of the preceding node as it is. To this end, every node follows these rules.

- **Type.** All input ports and output ports are fixed to the single type `STRING`. The only values carried by ports are file paths or folder paths. Do not pass values such as numbers, tables or images through ports; if needed, write them to a file and pass its path. Do not read file contents into memory to pass them on.
- **Input format check.** Each input port accepts only files in the format the tool requires. Leave the port type unchanged as a `STRING` holding a file path, and check the format from the file name extension (e.g. `.fastq`, `.fq`, `.fastq.gz`, `.fq.gz` for a FASTQ port). If a compression extension (`.gz`, `.bz2`) is present, also check the extension before it. If the extension does not match, raise an error before execution stating the port name, the received file and the accepted extensions. The files selected from a received folder use the same list of extensions.
- **Multiple samples.** For multiple samples, join the paths with commas (`,`) into a single string. Keep the input order unchanged. All output ports of a node have the same number of samples in the same order; if a sample has no such output (e.g. read2 for single-end data), leave an empty string in its place.
- **Input forms.** Input ports accept a file path, a folder path, and a comma-separated list of paths. When given a folder, find the files in it with the extensions this node reads, in name order. When given an index or reference folder, find the required files in it (e.g. `chrNameLength.txt` of a STAR index). Inputs that require values, such as a list of numbers (e.g. per-sample scale factors), take the path of a file containing the values, and the node reads that file. If a path is missing or empty, raise an error stating the port name and the path.
- **Sample ids.** The sample ids of the first input (FASTQ etc.) are determined by `discover_samples`. Per-sample outputs created by the node are named `<sample_id>.<content>.<extension>` (e.g. `SRR6357070.filtered.bam`, `SRR6357070.genes.results`). If the tool cannot change its output file names, write to the folder `<output folder>/<sample_id>/`. The receiving node uses the part of the file name before the first `.` as the sample id, and, for files with fixed names set by the tool, the name of the parent folder. Sample ids therefore must not contain `.`.
- **Outputs combining multiple samples.** Outputs that combine multiple samples, such as a matrix (e.g. a count matrix), are written as a single file whose column names are the sample ids unchanged. The next node must be able to match the columns to a sample information file by sample id.
- **Folder outputs.** For outputs in which several files form one set, such as an index or reference, pass the folder path. If the tool requires a prefix, the receiving node finds the prefix within the folder.
- **Port names.** Name ports after their content (e.g. `bam`, `transcriptome_bam`, `fwd_bedgraph`). If another node in the repository already has a port carrying the same content, use that name unchanged.

### Node specification (Supplementary Fig. S1A)

```python
"""<one line describing what the node does>

Python packages: none
External binary: <bioconda package name>
"""

import shlex
from pathlib import Path

try:
    from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool
except ImportError:
    from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool


class ToolName:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/<module>"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)          # output port: file path
    RETURN_NAMES = ("<output>",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                # input file path. All file inputs and outputs are STRINGs holding paths; files are not read into memory
                "<input>": ("STRING", {"default": ""}),
            },
            "optional": {
                # frequently used parameter widgets (set min and max for INT/FLOAT), and optionally supplied files such as read_2
                "<option>": ("<type>", {"default": "<tool default>"}),
                "threads": ("INT", {"default": 1, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),  # only for tools run per sample
                "extra_command": ("STRING", {"default": "", "multiline": True}),  # always the last input
            },
        }

    def run(self, <input>, <option>=..., threads=1, extra_command="", max_parallel=1, output_dir=""):
        check_input_format(<input>, "<input>", (".<ext>", ".<ext>.gz"))  # extension check, before running the tool
        samples = discover_samples(<input>)            # file, directory or comma-separated list
        executable = find_tool("<tool>")               # COMFYBIO_TOOL_PATH, Conda environment, PATH, in that order
        if executable is None:
            raise RuntimeError("<tool> executable not found; install bioconda package <pkg>")
        out = <output directory of this node>          # output_dir or ComfyUI output/<node name>

        def one(sample):
            argv = [executable, <options>, <threads flag>] + shlex.split(extra_command)
            record_command(out, argv)                  # record executed command and executable path in commands.jsonl
            proc = run_tool(argv)                      # run as an argument list, without a shell
            if proc.returncode != 0:
                raise RuntimeError(f"<tool> failed (exit {proc.returncode}) for {sample}: {proc.stderr}")
            return <output path for this sample>       # sample id in the file name to prevent overwriting

        results = run_per_sample(one, samples, max_parallel)  # input order preserved
        return (",".join(results),)


NODE_CLASS_MAPPINGS = {"ToolName": ToolName}
NODE_DISPLAY_NAME_MAPPINGS = {"ToolName": "<tool>: <what it does>"}
```

When following the specification:

- Find the tool with `find_tool` and run it with `run_tool`. Do not use `shutil.which`, `subprocess.run` or `shell=True` directly. `run_tool` puts the `bin` of the Conda environment in which the tool is installed at the front of PATH, so that programs the tool calls internally are also found in the same environment.
- If the tool is not installed, raise an error naming the bioconda package to install.
- Record the command with `record_command` before execution.
- Include the sample id in output file names, and after execution check that the expected output files exist; if they do not, raise an error.
- Do not catch errors and retry with other settings. Raise an error that states the cause and the value to change.
- Do not add dependencies outside the standard library, and do not put absolute paths in the code.
- Do not write `IS_CHANGED`. The node registry attaches to every node a value based on its inputs (parameters, and the path, size and modification time of input files).

### Success criteria

Test the implemented node by running a workflow consisting of this single node through the ComfyUI API (`/prompt`). For the execution test, use the test folder of the official GitHub repository or a dataset provided with the original paper. If neither exists, find data of the same kind in nf-core/test-datasets.

- **Reference result**: If the dataset includes expected output, use that output; otherwise, use the result of running the tool directly on the command line with the same data and the same arguments.
- **Tolerance**: Run the tool three times on the command line with the same data and the same arguments (including the number of threads), and set the tolerance to the maximum per-item difference between the repeated runs. For deterministic tools the tolerance is 0, so the output must be identical to the reference result.
- **Verdict**: The implementation is accepted as successful if every per-item difference between the node output and the reference result is within the tolerance. Exclude metadata lines that change between runs, such as run time and paths, from the comparison, and record the excluded lines.
- If the tolerance is exceeded, find the cause by comparing `commands.jsonl` with the command used on the command line to check whether the node passed the arguments to the tool unchanged; fix it and validate again.
- **Format error check**: Include in the tests a check that a file of another format (e.g. a BAM file given to a FASTQ port) raises the format error above before the tool runs.
- **Connection check**: Choose one node in the repository that produces this node's input and one node that receives this node's output, and run the workflow connecting the three nodes through the ComfyUI API. It must run to completion without any value being edited by hand, and the number of samples, their order and the sample ids must be the same across the three nodes. If the repository has a workflow that uses this node (`workflows/*.api.json`), that workflow must also run without modification. ComfyUI can report the run status as `success` even when it has skipped nodes that failed input validation and the nodes after them, so do not rely on the status alone; check that `node_errors` in the `/prompt` response is empty and that every node of the workflow produced its output files.

---

Tool to build: {tool name}
