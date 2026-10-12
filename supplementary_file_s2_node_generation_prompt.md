You are writing one ComfyUI custom node for ComfyBIOWMS. The node wraps one command-line bioinformatics tool. Write one Python file and nothing else.

### File layout

1. A module docstring with: one line saying what the node does, `Python packages:` (usually `none`), `External binary:` with its Bioconda package name.
2. Imports from the standard library only: `shlex`, `subprocess` (for `subprocess.PIPE` and exceptions), `pathlib.Path`. Import helpers from the shared module with this fallback:

   ```python
   try:
       from .common import discover_samples, find_tool, record_command, run_per_sample, run_tool
   except ImportError:
       from nodes.class_2.common import discover_samples, find_tool, record_command, run_per_sample, run_tool
   ```

3. One `_output_dir(node_name, custom_dir="")` function: use `custom_dir` if given, otherwise `folder_paths.get_output_directory() / node_name`, falling back to `Path.cwd() / "ComfyUI" / "output" / node_name`.
4. One node class.
5. At the end:

   ```python
   NODE_CLASS_MAPPINGS = {"<ClassName>": <ClassName>}
   NODE_DISPLAY_NAME_MAPPINGS = {"<ClassName>": "<tool>: <what it does>"}
   __all__ = ["<ClassName>", "NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
   ```

### Node class

- Class attributes: `OUTPUT_NODE = True`, `CATEGORY = "ComfyBIO/<Category>"`, `FUNCTION = "run"`, `RETURN_TYPES` and `RETURN_NAMES` as tuples.
- Every file input and output is a `STRING` port carrying a file path. Never load a FASTQ, BAM or other large file into memory. Declare each such input as `("STRING", {"default": ""})`.
- `INPUT_TYPES` returns `required` (the main input paths) and `optional` (tool options as widgets: `INT` and `FLOAT` with `min` and `max`, `BOOLEAN`, a list for enumerated choices, `STRING`).
- Always add these optional inputs: `extra_command` (`STRING`, `multiline: True`), and `max_parallel` (`INT`, default 1, min 1, max 64) if the tool runs once per sample.
- A thread-count widget is `threads` (`INT`, min 1, max 256).
- Widget defaults are the tool's own defaults. Do not put the settings of any particular paper in the defaults.
- If an option changes the result depending on the library type (for example strandedness), give it no default that silently picks one; stop with an error that says which value to choose.
- `run()` takes the same names as `INPUT_TYPES`, plus `output_dir: str = ""`.

### run()

1. Resolve inputs. For reads use `discover_samples(read1, read2)`, which accepts a file, a directory, or a comma-separated list, and returns `(sample_id, fwd, rev_or_None)`. For other files check `Path(...).is_file()` and raise `FileNotFoundError` with the label and path.
2. Find the binary with `find_tool("<binary>")`. It looks in the installed Conda environments first, then PATH, and returns `None` if the tool is not installed. If missing, raise `RuntimeError("<binary> executable not found; install bioconda package <pkg>")`. Never call `shutil.which` directly.
3. Create the output directory with `_output_dir("<ClassName>", output_dir)`. Name every output file with the sample id so samples never overwrite each other.
4. Build the command as an argument list. Never build a shell string and never use `shell=True`. Split `extra_command` with `shlex.split`.
5. Call `record_command(out, argv)` before running.
6. Run with `run_tool(argv, ...)`, which takes the same arguments as `subprocess.run` and puts the tool's own Conda `bin` directory first on PATH. Never call `subprocess.run` directly. Send the tool's report to a log file in the output directory. On a non-zero exit code raise `RuntimeError` with the tool name, exit code, sample id and stderr.
7. Check that each expected output file exists; raise `RuntimeError` if not.
8. For per-sample tools, put steps 4–7 in an inner function `one(sample)` and call `run_per_sample(one, samples, max_parallel)`. It keeps input order.
9. Return a tuple of strings. For several samples, join paths with `","`. Return `""` for an output that does not apply (for example read2 for single-end data).

### Do not

- Do not catch an error and retry with different settings. Report the cause and what to change.
- Do not add dependencies outside the standard library.
- Do not hard-code absolute paths.
- Do not write tests or registration code; they are added separately.
- Do not write `IS_CHANGED`. The registry gives every node one that fingerprints the inputs (parameters, and path, size and modification time of input files), so ComfyUI reuses the previous result when nothing changed.

### Tool to wrap

- Tool and version: {tool name and version}
- Command(s) to wrap, with the options to expose as widgets: {e.g. `seqkit stats -T -a -j <threads> <file>`}
- `<tool> --help` output: {paste here}
