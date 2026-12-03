"""fastp contracts and live ComfyUI/native concordance on pinned upstream data.

Run live tests with COMFYBIO_TEST_API_URL pointing at the temporary ComfyUI server.
All native and API runs use two threads. Evidence remains under pytest's basetemp.
"""

import gzip
import importlib.util
import json
import os
import re
import shutil
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from tests.official_data import fetch_official_data

MODULE = Path(__file__).resolve().parents[1] / "nodes" / "fastp.py"


@pytest.fixture(scope="module")
def fastp_module():
    spec = importlib.util.spec_from_file_location("standalone_fastp", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def reads(tmp_path):
    return tuple(fetch_official_data(f"fastp_R{i}.fq", tmp_path) for i in (1, 2))


def test_fastp_contract(fastp_module):
    cls = fastp_module.Fastp
    inputs = cls.INPUT_TYPES()
    assert set(inputs["required"]) == {"read1"}
    for key, default in (("qualified_quality_phred", 15), ("unqualified_percent_limit", 40),
                         ("length_required", 15), ("n_base_limit", 5), ("threads", 3)):
        assert inputs["optional"][key][1]["default"] == default
    assert len(cls.RETURN_TYPES) == 4 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert cls.RETURN_NAMES == ("read1", "read2", "json", "html")
    assert "IS_CHANGED" not in cls.__dict__
    assert set(fastp_module.NODE_CLASS_MAPPINGS) == {"Fastp"}


def test_missing_binary(fastp_module, reads, tmp_path, monkeypatch):
    monkeypatch.setattr(fastp_module, "find_tool", lambda name: None)
    out = tmp_path / "absent"
    with pytest.raises(RuntimeError, match="install bioconda package fastp"):
        fastp_module.Fastp().run(str(reads[0]), str(out))
    assert not out.exists()


@pytest.mark.parametrize("port,value", [("read1", ""), ("read1", "missing.fq"), ("read2", "missing.fq")])
def test_invalid_paths(fastp_module, reads, port, value):
    inputs = {"read1": str(reads[0]), port: value}
    with pytest.raises(ValueError, match=port):
        fastp_module.Fastp().run(**inputs)


@pytest.mark.parametrize("extra", ["--out1=elsewhere.fq", "-oelsewhere.fq", "--split 2", "--stdout", "--help"])
def test_managed_output_conflicts(fastp_module, reads, monkeypatch, extra):
    monkeypatch.setattr(fastp_module, "find_tool", lambda name: "/unused/fastp")
    with pytest.raises(ValueError, match="extra_command"):
        fastp_module.Fastp().run(str(reads[0]), extra_command=extra)


def test_discovery(fastp_module, reads, tmp_path):
    root = tmp_path / "mixed"
    root.mkdir()
    for name, source in (("z_R1.fq", reads[0]), ("z_R2.fq", reads[1]), ("a.fq", reads[0])):
        shutil.copyfile(source, root / name)
    (root / "ignored.bam").touch()
    found = fastp_module._samples(str(root), "")
    assert [s[0] for s in found] == ["a", "z"]
    assert found[0][2] is None and found[1][2].name == "z_R2.fq"
    found = fastp_module._samples(f"{root / 'z_R1.fq'},{root / 'a.fq'}", f"{root / 'z_R2.fq'},")
    assert [s[0] for s in found] == ["z", "a"] and found[1][2] is None
    dotted = root / "z.filtered.R1.fastq.gz"
    dotted.touch()
    assert fastp_module._samples(str(dotted), "")[0][0] == "z"
    with pytest.raises(ValueError, match="duplicate sample ids"):
        fastp_module._samples(f"{dotted},{root / 'z_R1.fq'}", "")


@pytest.mark.parametrize("returncode, message", [(1, "exit 1.*bad option"), (0, "expected output missing")])
def test_tool_failure_is_not_retried(fastp_module, reads, tmp_path, monkeypatch, returncode, message):
    calls = []
    monkeypatch.setattr(fastp_module, "find_tool", lambda name: "/unused/fastp")
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=returncode, stderr="bad option")
    monkeypatch.setattr(fastp_module, "run_tool", run)
    out = tmp_path / "failure"
    with pytest.raises(RuntimeError, match=message):
        fastp_module.Fastp().run(str(reads[0]), str(out))
    assert len(calls) == 1
    assert json.loads((out / "commands.jsonl").read_text())["argv"] == calls[0]


@pytest.mark.e2e
def test_batch_return_order_and_empty_mate(fastp_module, reads, tmp_path):
    files = []
    for sid in ("z", "a"):
        target = tmp_path / f"{sid}.fq"
        shutil.copyfile(reads[0], target)
        files.append(str(target))
    result = fastp_module.Fastp().run(",".join(files), str(tmp_path / "batch"), f"{reads[1]},",
                                     threads=2, max_parallel=2)
    assert len(result) == 4
    for port in result:
        assert len(port.split(",")) == 2
    assert [Path(p).name.split(".")[0] for p in result[0].split(",")] == ["z", "a"]
    assert result[1].split(",")[1] == ""
    for port in (result[2], result[3]):
        assert [Path(p).name.split(".")[0] for p in port.split(",")] == ["z", "a"]


@pytest.mark.e2e
def test_fastp_runs_on_upstream_paired_data(fastp_module, reads, tmp_path):
    paths = fastp_module.Fastp().run(str(reads[0]), str(tmp_path / "out"), str(reads[1]),
                                   threads=2, extra_command="--overrepresentation_analysis --thread 2")
    assert all(Path(p).is_absolute() and Path(p).stat().st_size > 0 for p in paths)
    assert json.loads(Path(paths[2]).read_text())["summary"]["before_filtering"]["total_reads"] > 0
    commands = json.loads((tmp_path / "out" / "commands.jsonl").read_text())
    assert commands["argv"][-3:] == ["--overrepresentation_analysis", "--thread", "2"]


def _api(base, route, payload=None):
    request = urllib.request.Request(base + route, data=json.dumps(payload).encode() if payload is not None else None,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def _execute(base, graph, evidence, timeout=180):
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "prompt.json").write_text(json.dumps(graph, indent=2))
    submitted = _api(base, "/prompt", {"prompt": graph})
    (evidence / "submission.json").write_text(json.dumps(submitted, indent=2))
    assert submitted.get("node_errors") == {}, submitted
    prompt_id = submitted["prompt_id"]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        history = _api(base, "/history/" + prompt_id)
        if prompt_id in history:
            result = history[prompt_id]
            (evidence / "history.json").write_text(json.dumps(result, indent=2))
            assert result["status"]["status_str"] == "success", result
            return result
        time.sleep(0.2)
    pytest.fail(f"ComfyUI prompt timed out: {prompt_id}")


def _html(path):
    text = path.read_text()
    text = re.sub(r"(<title>.*?) at .*?(</title>)", r"\1\2", text)
    return re.sub(r"<div id='footer'>.*?</div>", "<div id='footer'></div>", text, flags=re.S)


def _flatten(value, prefix=""):
    if isinstance(value, dict):
        return {k: v for key, child in value.items() for k, v in _flatten(child, prefix + "/" + key).items()}
    if isinstance(value, list):
        return {k: v for i, child in enumerate(value) for k, v in _flatten(child, prefix + f"/{i}").items()}
    return {prefix: value}


def _report(path):
    data = json.loads(path.read_text())
    del data["command"]
    return _flatten(data)


def _paths(out, sid, paired):
    return [out / f"{sid}.filtered.R1.fastq.gz", out / f"{sid}.filtered.R2.fastq.gz" if paired else None,
            out / f"{sid}.fastp.json", out / f"{sid}.fastp.html"]


def _native(module, fwd, rev, out, sid):
    out.mkdir()
    paths = _paths(out, sid, rev is not None)
    # Independent CLI construction, not the node's command builder.
    argv = [module.find_tool("fastp"), "-i", str(fwd), "-o", str(paths[0]),
            "-j", str(paths[2]), "-h", str(paths[3]), "-w", "2", "-q", "15", "-u", "40",
            "-n", "5", "-l", "15", "--cut_window_size", "4", "--cut_mean_quality", "20",
            "--overrepresentation_analysis"]
    if rev:
        argv += ["-I", str(rev), "-O", str(paths[1])]
    (out / "argv.json").write_text(json.dumps(argv, indent=2))
    proc = module.run_tool(argv, cwd=str(out), capture_output=True, text=True)
    (out / "stderr.txt").write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr
    assert all(p.is_file() for p in paths if p)
    return paths


@pytest.mark.e2e
@pytest.mark.parametrize("paired", [False, True])
def test_live_api_native_three_repeats(fastp_module, reads, tmp_path, paired):
    base = os.environ.get("COMFYBIO_TEST_API_URL")
    if not base:
        pytest.skip("Set COMFYBIO_TEST_API_URL to the temporary ComfyUI API server")
    fwd, rev = reads[0], reads[1] if paired else None
    sid = "fastp"
    baselines = [_native(fastp_module, fwd, rev, tmp_path / f"native_{i}", sid) for i in range(3)]
    reports = [_report(p[2]) for p in baselines]
    assert all(r.keys() == reports[0].keys() for r in reports)
    tolerance = {}
    for key in reports[0]:
        values = [r[key] for r in reports]
        if isinstance(values[0], (float, int)):
            tolerance[key] = max(values) - min(values)
        else:
            assert all(v == values[0] for v in values)
    out = tmp_path / "api"
    inputs = {"read1": str(fwd), "read2": str(rev) if rev else "", "output_dir": str(out),
              "threads": 2, "extra_command": "--overrepresentation_analysis"}
    _execute(base, {"1": {"class_type": "Fastp", "inputs": inputs}}, tmp_path / "evidence")
    actual = _paths(out, sid, paired)
    actual_report = _report(actual[2])
    assert actual_report.keys() == reports[0].keys()
    differences = {}
    for key, expected in reports[0].items():
        if key in tolerance:
            differences[key] = abs(actual_report[key] - expected)
            assert differences[key] <= tolerance[key], key
        else:
            assert actual_report[key] == expected, key
    for column in (0, 1):
        if actual[column] is not None:
            contents = [gzip.decompress(p[column].read_bytes()) for p in baselines]
            assert all(c == contents[0] for c in contents)
            assert gzip.decompress(actual[column].read_bytes()) == contents[0]
    assert all(_html(p[3]) == _html(baselines[0][3]) for p in baselines)
    assert _html(actual[3]) == _html(baselines[0][3])
    recorded = json.loads((out / "commands.jsonl").read_text())["argv"]
    # Compare all option/value pairs after normalizing only the output paths.
    native = json.loads((tmp_path / "native_0" / "argv.json").read_text())
    def options(argv):
        result = {}
        i = 1
        while i < len(argv):
            flag = argv[i]
            if flag == "--overrepresentation_analysis":
                result[flag] = True
                i += 1
            else:
                result[flag] = "OUTPUT" if flag in ("-o", "-O", "-j", "-h") else argv[i + 1]
                i += 2
        return result
    assert options(recorded) == options(native)
    (tmp_path / "comparison.json").write_text(json.dumps({
        "tolerance": tolerance, "differences": differences, "fastq_equal": True, "html_equal": True,
        "excluded": ["JSON /command", "HTML title timestamp", "HTML footer command/version/time", "gzip header (compare decompressed FASTQ)"],
    }, indent=2))


@pytest.mark.e2e
@pytest.mark.parametrize("mode", ["mixed_list", "paired_directory", "separate_directories"])
def test_live_api_three_node_chain(reads, tmp_path, mode):
    base = os.environ.get("COMFYBIO_TEST_API_URL")
    if not base:
        pytest.skip("Set COMFYBIO_TEST_API_URL to the temporary ComfyUI API server")
    source = tmp_path / "reads"
    source.mkdir()
    for sid in ("z", "a"):
        for i in (1, 2):
            shutil.copyfile(reads[i - 1], source / f"{sid}_R{i}.fq")
    if mode == "mixed_list":
        read1 = f"{source / 'z_R1.fq'},{source / 'a_R1.fq'}"
        read2 = f"{source / 'z_R2.fq'},"
        ids, paired = ["z", "a"], [True, False]
    elif mode == "paired_directory":
        read1, read2 = str(source), ""
        ids, paired = ["a", "z"], [True, True]
    else:
        revdir = tmp_path / "reverse"
        revdir.mkdir()
        for path in source.glob("*_R2.fq"):
            path.rename(revdir / path.name)
        read1, read2 = str(source), str(revdir)
        ids, paired = ["a", "z"], [True, True]
    graph = {}
    for i in range(1, 4):
        graph[str(i)] = {"class_type": "Fastp", "inputs": {
            "read1": read1 if i == 1 else [str(i - 1), 0],
            "read2": read2 if i == 1 else [str(i - 1), 1],
            "threads": 2, "max_parallel": 2, "output_dir": str(tmp_path / f"stage{i}")}}
    _execute(base, graph, tmp_path / "evidence")
    for i in range(1, 4):
        out = tmp_path / f"stage{i}"
        commands = [json.loads(line)["argv"] for line in (out / "commands.jsonl").read_text().splitlines()]
        assert len(commands) == len(ids)
        assert {Path(c[c.index("-o") + 1]).name.split(".")[0] for c in commands} == set(ids)
        for sid, has_mate in zip(ids, paired):
            paths = _paths(out, sid, has_mate)
            assert all(p.is_file() and p.stat().st_size > 0 for p in paths if p)
            if not has_mate:
                assert not (out / f"{sid}.filtered.R2.fastq.gz").exists()
        if i > 1:
            # Exact predecessor outputs in argv prove linked order and empty mate slots survived.
            for command in commands:
                sid = Path(command[command.index("-i") + 1]).name.split(".")[0]
                previous = _paths(tmp_path / f"stage{i - 1}", sid, paired[ids.index(sid)])
                assert command[command.index("-i") + 1] == str(previous[0])
                assert ("-I" in command) == paired[ids.index(sid)]
                if "-I" in command:
                    assert command[command.index("-I") + 1] == str(previous[1])
