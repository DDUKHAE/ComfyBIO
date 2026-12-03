"""Build BWA-MEM2 indexes and align single-end or paired-end reads to SAM.

Python packages: none
External binary: bwa-mem2
"""

import os
import shlex
import signal
import subprocess
import time
from pathlib import Path

try:
    from ..common import (
        ComfyBioInterruptedError,
        _is_interrupted,
        check_input_format,
        discover_samples,
        find_tool,
        get_default_output_root,
        record_command,
        resolve_output_dir,
        run_per_sample,
        run_tool,
        sample_name,
        scan_directory,
    )
    from ..preprocessing.fastp import _samples
except (ImportError, ValueError):
    try:
        from .common import (
            ComfyBioInterruptedError,
            _is_interrupted,
            check_input_format,
            discover_samples,
            find_tool,
            get_default_output_root,
            record_command,
            resolve_output_dir,
            run_per_sample,
            run_tool,
            sample_name,
            scan_directory,
        )
        from .fastp import _samples
    except (ImportError, ValueError):
        from nodes.common import (
            ComfyBioInterruptedError,
            _is_interrupted,
            check_input_format,
            discover_samples,
            find_tool,
            get_default_output_root,
            record_command,
            resolve_output_dir,
            run_per_sample,
            run_tool,
            sample_name,
            scan_directory,
        )
        from nodes.fastp import _samples

_PARTS = ('.0123', '.amb', '.ann', '.bwt.2bit.64', '.pac')
_FASTA = ('.fa', '.fasta', '.fna', '.fa.gz', '.fasta.gz', '.fna.gz')


def _out(value, name):
    return resolve_output_dir(value, name)


def _executable():
    exe = find_tool('bwa-mem2')
    if exe is None:
        raise RuntimeError('bwa-mem2 executable not found; install bioconda package bwa-mem2')
    return exe


def _extra(value, index=False):
    tokens = shlex.split(value)
    # -o changes the output path; -p changes the pairing of the supplied files.
    takes_value = 'p' if index else 'otkwdrycDWmABOELURHKvThI'
    skip_value = False
    for token in tokens:
        if skip_value:
            skip_value = False
            continue
        if token in ('--help', '--version'):
            raise ValueError(f'extra_command: {token!r} conflicts with managed input/output paths or pairing')
        if token.startswith('-') and not token.startswith('--'):
            for i, flag in enumerate(token[1:], 1):
                if flag in ('p' if index else 'op'):
                    raise ValueError(f'extra_command: {token!r} conflicts with managed input/output paths or pairing')
                if flag in takes_value:
                    skip_value = i == len(token) - 1
                    break
    return tokens


def _index(raw):
    p = Path(raw.strip()).expanduser().resolve()
    candidates = []
    if raw.strip():
        if p.is_dir():
            candidates = sorted(Path(str(x)[:-len('.bwt.2bit.64')]) for x in p.rglob('*.bwt.2bit.64'))
        else:
            prefix = str(p)
            for suffix in _PARTS:
                if prefix.endswith(suffix):
                    prefix = prefix[:-len(suffix)]
                    break
            candidates = [Path(prefix)]
    complete = [c for c in candidates if all(Path(str(c) + s).is_file() for s in _PARTS)]
    if len(complete) != 1:
        raise ValueError(f'indexed_reference: expected one complete BWA-MEM2 index: {raw!r}; run BwaMem2Index or select one index folder')
    return complete[0]


def _run(argv, out, label, sam=None):
    record_command(out, argv)
    if sam is None:
        proc = run_tool(argv, cwd=str(out), capture_output=True, text=True)
    else:
        with sam.open('w') as stream:
            proc = run_tool(argv, cwd=str(out), stdout=stream, stderr=-1, text=True)
    if proc.returncode:
        raise RuntimeError(f'bwa-mem2 failed (exit {proc.returncode}) for {label}: {proc.stderr}; check the reported option and extra_command')


def _kill_pgrp(proc) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        try:
            proc.terminate()
        except OSError:
            pass


def _run_piped_sorted_bam(bwa_argv, samtools_exe, bam_out: Path, threads: int, sort_memory: str, out: Path, label: str) -> None:
    sort_argv = [samtools_exe, 'sort', '-@', str(threads), '-m', str(sort_memory or '2G'), '-o', str(bam_out), '-']
    record_command(out, bwa_argv)
    record_command(out, sort_argv)
    bwa_proc = subprocess.Popen(
        bwa_argv, cwd=str(out), stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True
    )
    sort_proc = subprocess.Popen(
        sort_argv, cwd=str(out), stdin=bwa_proc.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True
    )
    if bwa_proc.stdout is not None:
        bwa_proc.stdout.close()

    while sort_proc.poll() is None or bwa_proc.poll() is None:
        if _is_interrupted():
            _kill_pgrp(bwa_proc)
            _kill_pgrp(sort_proc)
            bwa_proc.wait(timeout=3)
            sort_proc.wait(timeout=3)
            raise ComfyBioInterruptedError(f'bwa-mem2 | samtools sort interrupted for {label}')
        time.sleep(0.15)

    _, bwa_err = bwa_proc.communicate()
    _, sort_err = sort_proc.communicate()
    if bwa_proc.returncode:
        raise RuntimeError(f'bwa-mem2 failed (exit {bwa_proc.returncode}) for {label}: {bwa_err.decode(errors="replace")}')
    if sort_proc.returncode:
        raise RuntimeError(f'samtools sort failed (exit {sort_proc.returncode}) for {label}: {sort_err.decode(errors="replace")}')


class BwaMem2Index:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('indexed_reference',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'reference_fasta': ('STRING', {'default': ''})}, 'optional': {
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True})}}

    def run(self, reference_fasta, output_dir='', extra_command='', max_parallel=1):
        refs = []
        for raw in reference_fasta.split(','):
            p = Path(raw.strip()).expanduser().resolve()
            found = scan_directory(p, _FASTA) if p.is_dir() else [p]
            if not raw.strip() or not found or any(not x.is_file() or not x.name.lower().endswith(_FASTA) for x in found):
                raise ValueError(f'reference_fasta: FASTA file or directory not found: {raw!r}')
            refs.extend(found)
        samples = [discover_samples(str(p))[0] for p in refs]
        ids = [sample_name(Path(s[0])) for s in samples]
        if len(set(ids)) != len(ids):
            raise ValueError(f'reference_fasta: duplicate reference ids: {reference_fasta!r}')
        extra = _extra(extra_command, index=True)
        exe = _executable()
        out = _out(output_dir, 'BwaMem2Index')

        def one(item):
            sid, ref, _ = item
            work = out / sample_name(Path(sid))
            work.mkdir(exist_ok=True)
            if any(work.iterdir()):
                raise ValueError(f'output_dir: index already exists: {work}; choose an empty output_dir')
            prefix = work / 'genome'
            _run([exe, 'index', '-p', str(prefix), *extra, str(ref)], out, ref)
            for suffix in _PARTS:
                if not Path(str(prefix) + suffix).is_file():
                    raise RuntimeError(f'bwa-mem2: expected output missing: {prefix}{suffix}')
            return str(work)

        return (','.join(run_per_sample(one, samples, max_parallel)),)


class BwaMem2Align:
    OUTPUT_NODE = True
    CATEGORY = 'ComfyBIO/Sequence Alignment'
    FUNCTION = 'run'
    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('sam',)

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'indexed_reference': ('STRING', {'default': ''}),
                             'read1': ('STRING', {'default': ''})}, 'optional': {
            'read2': ('STRING', {'default': ''}),
            'lane_mode': (['error', 'merge', 'separate'], {'default': 'merge'}),
            'minimum_seed_length': ('INT', {'default': 19, 'min': 1, 'max': 1000000}),
            'band_width': ('INT', {'default': 100, 'min': 1, 'max': 1000000}),
            'minimum_score': ('INT', {'default': 30, 'min': 0, 'max': 1000000}),
            'threads': ('INT', {'default': 1, 'min': 1, 'max': 256}),
            'max_parallel': ('INT', {'default': 1, 'min': 1, 'max': 64}),
            'output_dir': ('STRING', {'default': ''}),
            'extra_command': ('STRING', {'default': '', 'multiline': True}),
            'output_format': (['sorted_bam', 'sam'], {'default': 'sorted_bam'}),
            'sort_memory': ('STRING', {'default': '2G'})}}

    def run(self, indexed_reference, read1, output_dir='', read2='', minimum_seed_length=19,
            band_width=100, minimum_score=30, threads=1, extra_command='', max_parallel=1,
            lane_mode='merge', output_format='sorted_bam', sort_memory='2G'):
        check_input_format(read1, 'read1', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        check_input_format(read2, 'read2', ('.fq', '.fastq', '.fq.gz', '.fastq.gz'))
        merge_dir = (
            Path(output_dir).expanduser().resolve() / '_merged_lanes'
            if str(output_dir).strip()
            else get_default_output_root() / 'BwaMem2Align_merged_lanes'
        )
        samples = _samples(read1, read2, lane_mode=lane_mode, merge_dir=merge_dir)
        indexes = [_index(raw) for raw in indexed_reference.split(',')]
        if len(indexes) not in (1, len(samples)):
            raise ValueError(f'indexed_reference: {indexed_reference!r}: expected one index or {len(samples)} indexes')
        extra = _extra(extra_command)
        exe = _executable()
        samtools_exe = find_tool('samtools') if output_format == 'sorted_bam' else None
        out = _out(output_dir, 'BwaMem2Align')

        def one(item):
            i, (sid, fwd, rev) = item
            argv = [exe, 'mem', '-t', str(threads)]
            # Preserve native dependent defaults (e.g. -A rescales default -T).
            for flag, value, default in [('-k', minimum_seed_length, 19), ('-w', band_width, 100), ('-T', minimum_score, 30)]:
                if value != default:
                    argv += [flag, str(value)]
            argv += [*extra, str(indexes[0 if len(indexes) == 1 else i]), str(fwd)]
            if rev:
                argv.append(str(rev))
            if output_format == 'sorted_bam' and samtools_exe is not None:
                dest = out / f'{sid}.sorted.bam'
                if dest.exists():
                    raise ValueError(f'output_dir: sample output already exists: {dest}; choose an empty output_dir')
                _run_piped_sorted_bam(argv, samtools_exe, dest, threads, sort_memory, out, sid)
            else:
                dest = out / f'{sid}.aligned.sam'
                if dest.exists():
                    raise ValueError(f'output_dir: sample output already exists: {dest}; choose an empty output_dir')
                _run(argv, out, sid, dest)
            if not dest.is_file() or dest.stat().st_size == 0:
                raise RuntimeError(f'bwa-mem2: expected output missing or empty: {dest}')
            return str(dest)

        return (','.join(run_per_sample(one, enumerate(samples), max_parallel)),)


NODE_CLASS_MAPPINGS = {'BwaMem2Index': BwaMem2Index, 'BwaMem2Align': BwaMem2Align}
NODE_DISPLAY_NAME_MAPPINGS = {'BwaMem2Index': 'BWA-MEM2: Build Reference Index',
                              'BwaMem2Align': 'BWA-MEM2: Align Reads'}
