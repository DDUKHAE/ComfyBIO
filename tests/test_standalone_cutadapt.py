"""Cutadapt contracts and live API/CLI comparison using pinned upstream paired reads.

Set COMFYBIO_TEST_API_URL to a temporary server to enable live API tests.
"""

import gzip
import json
import os
import re
import shutil
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
from nodes.bio_types import is_bio_or_string_type

from nodes import cutadapt
from tests.official_data import fetch_official_data
from tests.test_standalone_fastp import _api, _execute


@pytest.fixture
def reads(tmp_path):
    return [fetch_official_data(f"cutadapt_R{i}.fastq", tmp_path) for i in (1, 2)]


def test_contract():
    cls = cutadapt.Cutadapt
    assert len(cls.RETURN_TYPES) == 3 and all(is_bio_or_string_type(t) for t in cls.RETURN_TYPES)
    assert cls.RETURN_NAMES == ("read1", "read2", "report")
    for key, value in (("adapter_r1", ""), ("adapter_r2", ""), ("quality_cutoff", 0),
                       ("minimum_length", 0), ("cores", 1), ("error_rate", 0.1), ("overlap", 3)):
        assert cls.INPUT_TYPES()["optional"][key][1]["default"] == value
    assert "IS_CHANGED" not in Path(cutadapt.__file__).read_text()


@pytest.mark.parametrize("port,value", [("read1", ""), ("read1", "absent.fq"), ("read2", "absent.fq")])
def test_bad_paths(reads, port, value):
    with pytest.raises(ValueError, match=port):
        cutadapt.Cutadapt().run(**{"read1": str(reads[0]), port: value})


def test_missing_tool(reads, monkeypatch):
    monkeypatch.setattr(cutadapt, "find_tool", lambda _: None)
    with pytest.raises(RuntimeError, match="install bioconda package cutadapt"):
        cutadapt.Cutadapt().run(str(reads[0]))


@pytest.mark.parametrize("extra", ["--output=elsewhere.fq", "-oelsewhere.fq", "-p mate.fq", "--interleaved", "--fasta", "--help"])
def test_managed_outputs(reads, extra):
    with pytest.raises(ValueError, match="extra_command"):
        cutadapt.Cutadapt().run(str(reads[0]), extra_command=extra)


@pytest.mark.parametrize("code,message", [(1, "exit 1.*bad adapter"), (0, "expected output missing")])
def test_failure_no_retry(reads, tmp_path, monkeypatch, code, message):
    calls = []
    def run(argv, **kwargs):
        if argv[-1] == "--help":
            return SimpleNamespace(returncode=0, stdout="--cores CORES", stderr="")
        calls.append(argv)
        return SimpleNamespace(returncode=code, stderr="bad adapter")
    monkeypatch.setattr(cutadapt, "run_tool", run)
    with pytest.raises(RuntimeError, match=message):
        cutadapt.Cutadapt().run(str(reads[0]), output_dir=str(tmp_path / "out"))
    assert len(calls) == 1
    assert json.loads((tmp_path / "out/commands.jsonl").read_text())["argv"] == calls[0]


def test_batch_order_empty_mate_and_passthrough(reads, tmp_path):
    first = tmp_path / "z.fastq"
    second = tmp_path / "a.fastq"
    shutil.copyfile(reads[0], first)
    shutil.copyfile(reads[0], second)
    result = cutadapt.Cutadapt().run(f"{first},{second}", f"{reads[1]},", cores=2,
                                     extra_command="-g ^TT --trim-n", max_parallel=2,
                                     output_dir=str(tmp_path / "out"))
    assert all(len(port.split(",")) == 2 for port in result)
    assert result[1].split(",")[1] == ""
    for port in (result[0], result[2]):
        assert [Path(p).name.split(".")[0] for p in port.split(",")] == ["z", "a"]
    for line in (tmp_path / "out/commands.jsonl").read_text().splitlines():
        argv = json.loads(line)["argv"]
        assert argv[argv.index("-g"):argv.index("-g") + 3] == ["-g", "^TT", "--trim-n"]


def _paths(out, paired, sid="cutadapt"):
    return [out / f"{sid}.trimmed.R1.fastq.gz",
            out / f"{sid}.trimmed.R2.fastq.gz" if paired else None,
            out / f"{sid}.cutadapt.txt"]


def _report(path):
    excluded, kept = [], []
    for line in path.read_text().splitlines():
        if line.startswith("Command line parameters:") or re.match(r"^(Finished in|Time:)", line):
            excluded.append(line)
        else:
            kept.append(line)
    return kept, excluded


def _native(reads, out, paired):
    out.mkdir()
    paths = _paths(out, paired)
    argv = [cutadapt.find_tool("cutadapt"), "-j", "2", "-q", "10", "-m", "5", "-e", "0.1", "-O", "3",
            "-o", str(paths[0]), "-a", "TTAGACATAT"]
    if paired:
        argv += ["-p", str(paths[1]), "-A", "TTAGACATAT"]
    argv += ["--trim-n", str(reads[0])] + ([str(reads[1])] if paired else [])
    (out / "argv.json").write_text(json.dumps(argv, indent=2))
    with paths[2].open("w") as stream:
        proc = cutadapt.run_tool(argv, stdout=stream, stderr=-1, text=True, cwd=str(out))
    assert proc.returncode == 0, proc.stderr
    return paths


@pytest.mark.parametrize("paired", [False, True])
def test_live_single_node_three_native_repeats(reads, tmp_path, paired):
    base = os.environ.get("COMFYBIO_TEST_API_URL")
    if not base:
        pytest.skip("Set COMFYBIO_TEST_API_URL")
    baselines = [_native(reads, tmp_path / f"native{i}", paired) for i in range(3)]
    # All report fields and every FASTQ record are deterministic across the three runs.
    reports = [_report(p[2]) for p in baselines]
    assert reports[0][0] == reports[1][0] == reports[2][0]
    out = tmp_path / "api"
    _execute(base, {"1": {"class_type": "Cutadapt", "inputs": {
        "read1": str(reads[0]), "read2": str(reads[1]) if paired else "",
        "adapter_r1": "TTAGACATAT", "adapter_r2": "TTAGACATAT" if paired else "",
        "quality_cutoff": 10, "minimum_length": 5, "cores": 2,
        "extra_command": "--trim-n", "output_dir": str(out)}}}, tmp_path / "evidence")
    actual = _paths(out, paired)
    assert _report(actual[2])[0] == reports[0][0]
    for i in (0, 1) if paired else (0,):
        values = [gzip.decompress(p[i].read_bytes()) for p in baselines]
        assert values[0] == values[1] == values[2] == gzip.decompress(actual[i].read_bytes())
    recorded = json.loads((out / "commands.jsonl").read_text())["argv"]
    native = json.loads((tmp_path / "native0/argv.json").read_text())
    normalized = list(recorded)
    for flag in ("-o", "-p") if paired else ("-o",):
        normalized[normalized.index(flag) + 1] = native[native.index(flag) + 1]
    assert normalized == native
    (tmp_path / "comparison.json").write_text(json.dumps({
        "maximum_repeat_difference": 0, "tolerance": 0, "node_difference": 0,
        "excluded_report_lines": [r[1] for r in reports] + [_report(actual[2])[1]],
        "excluded_binary_metadata": "gzip headers; compare decompressed FASTQ records",
        "normalized_argv_equal": True}, indent=2))


@pytest.mark.parametrize("mode", ["mixed_list", "paired_directory", "separate_directories"])
def test_live_fastp_cutadapt_fastp_chain(reads, tmp_path, mode):
    base = os.environ.get("COMFYBIO_TEST_API_URL")
    if not base:
        pytest.skip("Set COMFYBIO_TEST_API_URL")
    source = tmp_path / "reads"
    source.mkdir()
    for sid in ("z", "a"):
        for i in (1, 2):
            shutil.copyfile(reads[i - 1], source / f"{sid}_R{i}.fq")
    if mode == "mixed_list":
        first = f"{source / 'z_R1.fq'},{source / 'a_R1.fq'}"
        second = f"{source / 'z_R2.fq'},"
        ids, paired = ["z", "a"], [True, False]
    elif mode == "paired_directory":
        first, second = str(source), ""
        ids, paired = ["a", "z"], [True, True]
    else:
        reverse = tmp_path / "reverse"
        reverse.mkdir()
        for p in source.glob("*_R2.fq"):
            p.rename(reverse / p.name)
        first, second = str(source), str(reverse)
        ids, paired = ["a", "z"], [True, True]
    graph = {}
    for i, cls in enumerate(("Fastp", "Cutadapt", "Fastp"), 1):
        inputs = {"read1": first if i == 1 else [str(i-1), 0],
                  "read2": second if i == 1 else [str(i-1), 1],
                  "output_dir": str(tmp_path / f"stage{i}"), "max_parallel": 2}
        inputs.update({"cores": 2} if cls == "Cutadapt" else {"threads": 2, "length_required": 0})
        graph[str(i)] = {"class_type": cls, "inputs": inputs}
    result = _execute(base, graph, tmp_path / "evidence", timeout=1800)
    previews = {nid for nid, node in graph.items() if node['class_type'] == 'PreviewAny'}
    assert set(result['outputs']) == previews
    for i in (1, 2, 3):
        out = tmp_path / f"stage{i}"
        commands = [json.loads(line)["argv"] for line in (out / "commands.jsonl").read_text().splitlines()]
        assert len(commands) == 2
        assert {Path(c[c.index("-o")+1]).name.split(".")[0] for c in commands} == set(ids)
        for sid, mate in zip(ids, paired):
            outputs = _paths(out, mate, sid) if i == 2 else [
                out / f"{sid}.filtered.R1.fastq.gz", out / f"{sid}.filtered.R2.fastq.gz" if mate else None,
                out / f"{sid}.fastp.json", out / f"{sid}.fastp.html"]
            assert all(p.is_file() for p in outputs if p)
        if i > 1:
            for command in commands:
                fwd = command[-2] if i == 2 and "-p" in command else command[-1] if i == 2 else command[command.index("-i")+1]
                sid = Path(fwd).name.split(".")[0]
                suffix = "filtered" if i == 2 else "trimmed"
                assert fwd == str(tmp_path / f"stage{i-1}/{sid}.{suffix}.R1.fastq.gz")
                assert ("-p" in command if i == 2 else "-I" in command) == paired[ids.index(sid)]
                if paired[ids.index(sid)]:
                    rev = command[-1] if i == 2 else command[command.index("-I")+1]
                    assert rev == str(tmp_path / f"stage{i-1}/{sid}.{suffix}.R2.fastq.gz")


def test_live_existing_workflow(tmp_path):
    base = os.environ.get("COMFYBIO_TEST_API_URL")
    if not base:
        pytest.skip("Set COMFYBIO_TEST_API_URL")
    wf = Path("workflows/paper_gse110004_methods.api.json")
    if not wf.is_file():
        pytest.skip("Archival paper workflow removed in 62-workflow release")
    graph = json.loads(wf.read_text())
    available = _api(base, "/object_info")
    missing = sorted({n["class_type"] for n in graph.values()} - available.keys())
    if missing:
        try:
            response = _api(base, "/prompt", {"prompt": graph})
        except urllib.error.HTTPError as error:
            response = json.load(error)
        (tmp_path / "workflow_blockers.json").write_text(json.dumps({
            "missing_classes": missing, "submission": response}, indent=2))
        assert response.get("error") or response.get("node_errors"), response
        pytest.skip("Existing workflow requires absent nodes: " + ", ".join(missing))
    _execute(base, graph, tmp_path / "evidence")


def test_live_official_expected_outputs(reads, tmp_path):
    base = os.environ.get("COMFYBIO_TEST_API_URL")
    if not base:
        pytest.skip("Set COMFYBIO_TEST_API_URL")
    expected = [fetch_official_data(f"cutadapt_expected_R{i}.fastq", tmp_path).read_bytes() for i in (1, 2)]
    reports = []
    for i in range(3):
        out = tmp_path / f"native{i}"
        out.mkdir()
        paths = _paths(out, True)
        argv = [cutadapt.find_tool("cutadapt"), "-j", "2", "-a", "TTAGACATAT", "-m", "14", "-q", "10",
                "-o", str(paths[0]), "-p", str(paths[1]), str(reads[0]), str(reads[1])]
        (out / "argv.json").write_text(json.dumps(argv, indent=2))
        with paths[2].open("w") as stream:
            proc = cutadapt.run_tool(argv, stdout=stream, stderr=-1, text=True)
        assert proc.returncode == 0, proc.stderr
        assert [gzip.decompress(p.read_bytes()) for p in paths[:2]] == expected
        reports.append(_report(paths[2]))
    assert reports[0][0] == reports[1][0] == reports[2][0]
    out = tmp_path / "api"
    _execute(base, {"1": {"class_type": "Cutadapt", "inputs": {
        "read1": str(reads[0]), "read2": str(reads[1]), "adapter_r1": "TTAGACATAT",
        "minimum_length": 14, "quality_cutoff": 10, "cores": 2,
        "output_dir": str(out)}}}, tmp_path / "evidence")
    actual = _paths(out, True)
    assert [gzip.decompress(p.read_bytes()) for p in actual[:2]] == expected
    assert _report(actual[2])[0] == reports[0][0]
    (tmp_path / "comparison.json").write_text(json.dumps({
        "reference": "upstream tests/cut/paired.m14.{1,2}.fastq",
        "maximum_repeat_difference": 0, "tolerance": 0, "node_difference": 0,
        "excluded_report_lines": [r[1] for r in reports] + [_report(actual[2])[1]],
        "excluded_binary_metadata": "gzip headers; compare decompressed FASTQ records"}, indent=2))


@pytest.mark.parametrize('help_text,threaded', [('-q QUALITY -o FILE', False), ('-j CORES, --cores CORES', True)])
def test_cores_only_when_supported(tmp_path, monkeypatch, help_text, threaded):
    read = tmp_path / 'sample.fastq'
    read.write_text('@r\nACGT\n+\nIIII\n')
    calls = []
    monkeypatch.setattr(cutadapt, 'find_tool', lambda _: 'cutadapt')
    def run(argv, **kwargs):
        calls.append(argv)
        if argv[-1] == '--help':
            return SimpleNamespace(returncode=0, stdout=help_text, stderr='')
        Path(argv[argv.index('-o') + 1]).write_bytes(b'output')
        kwargs['stdout'].write('report\n')
        return SimpleNamespace(returncode=0, stderr='')
    monkeypatch.setattr(cutadapt, 'run_tool', run)
    cutadapt.Cutadapt().run(str(read), cores=4, quality_cutoff=20, minimum_length=25,
                            adapter_r1='AGATCGGAAGAGC', output_dir=str(tmp_path / 'out'))
    assert calls[0] == ['cutadapt', '--help']
    argv = calls[1]
    assert ('-j' in argv) is threaded
    if threaded:
        assert argv[argv.index('-j') + 1] == '4'
    for flag, value in [('-q', '20'), ('-m', '25'), ('-a', 'AGATCGGAAGAGC')]:
        assert argv[argv.index(flag) + 1] == value


def test_help_failure_does_not_trim(tmp_path, monkeypatch):
    read = tmp_path / 'sample.fastq'
    read.touch()
    monkeypatch.setattr(cutadapt, 'find_tool', lambda _: 'cutadapt')
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=1, stderr='broken installation')
    monkeypatch.setattr(cutadapt, 'run_tool', run)
    with pytest.raises(RuntimeError, match='cutadapt --help failed.*broken installation'):
        cutadapt.Cutadapt().run(str(read), output_dir=str(tmp_path / 'out'))
    assert calls == [['cutadapt', '--help']]
