"""Call ChIP-seq / ATAC-seq / CUT&RUN chromatin peaks with MACS3.

Python packages: none
External binary: macs3
"""

try:
    from ..common import (
        check_input_format,
        discover_files,
        require_tool,
        resolve_output_dir,
        resolve_pair_map,
        resolve_single_inputs,
        run_checked_command,
        run_per_sample,
        safe_extra_tokens,
        sample_name,
    )
except (ImportError, ValueError):
    try:
        from .common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_pair_map,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
            sample_name,
        )
    except (ImportError, ValueError):
        from nodes.common import (
            check_input_format,
            discover_files,
            require_tool,
            resolve_output_dir,
            resolve_pair_map,
            resolve_single_inputs,
            run_checked_command,
            run_per_sample,
            safe_extra_tokens,
            sample_name,
        )

_ALN = (".bam", ".sam", ".bed", ".bed.gz")


class MACS3Callpeak:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/Epigenomics"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("peaks_bed", "summits_bed", "peaks_xls")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"treatment_bam": ("STRING", {"default": ""})},
            "optional": {
                "control_bam": ("STRING", {"default": ""}),
                "pair_map_json": ("STRING", {"default": ""}),
                "genome_size": ("STRING", {"default": "hs"}),
                "format": (["AUTO", "BAM", "BAMPE", "BED", "BEDPE"], {"default": "BAMPE"}),
                "qvalue": ("FLOAT", {"default": 0.05, "min": 1e-10, "max": 1.0}),
                "broad": ("BOOLEAN", {"default": False}),
                "nomodel": ("BOOLEAN", {"default": False}),
                "keep_dup": ("STRING", {"default": "1"}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),
                "output_dir": ("STRING", {"default": ""}),
                "extra_command": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def run(
        self,
        treatment_bam,
        control_bam="",
        pair_map_json="",
        genome_size="hs",
        format="BAMPE",
        qvalue=0.05,
        broad=False,
        nomodel=False,
        keep_dup="1",
        max_parallel=1,
        output_dir="",
        extra_command="",
    ):
        check_input_format(treatment_bam, "treatment_bam", _ALN)
        check_input_format(control_bam, "control_bam", _ALN)
        samples = resolve_single_inputs(treatment_bam, "treatment_bam", _ALN)
        controls = discover_files(control_bam, "control_bam", _ALN) if control_bam.strip() else []
        pair_map = resolve_pair_map(pair_map_json) if str(pair_map_json).strip() else {}
        ctrl_by_id = {sample_name(c): c for c in controls}
        exe = require_tool("macs3", "macs3")
        extra = safe_extra_tokens(extra_command, {"-t", "-c", "-n", "--outdir"})
        out = resolve_output_dir(output_dir, "MACS3Callpeak")

        def one(item):
            i, (sid, tbam) = item
            has_pvalue = any(
                t in {"-p", "--pvalue"}
                or t.startswith("--pvalue=")
                or (t.startswith("-p") and not t.startswith("--"))
                for t in extra
            )
            argv = [
                exe, "callpeak", "-t", str(tbam), "-f", format, "-g", str(genome_size),
                "-n", sid, "--outdir", str(out), "--keep-dup", str(keep_dup),
            ]
            if not has_pvalue:
                argv += ["-q", str(qvalue)]
            if controls:
                mapped_ctrl_id = pair_map.get(sid, "").strip()
                if mapped_ctrl_id:
                    ctrl = ctrl_by_id.get(mapped_ctrl_id)
                    if ctrl is None:
                        raise ValueError(
                            f"MACS3Callpeak: pair_map_json maps {sid!r} -> {mapped_ctrl_id!r}, "
                            f"which is not among control_bam IDs {sorted(ctrl_by_id)}"
                        )
                else:
                    ctrl = controls[i] if i < len(controls) else controls[0]
                argv += ["-c", str(ctrl)]
            if broad:
                argv.append("--broad")
            if nomodel:
                argv.append("--nomodel")
            argv += extra
            peaks = out / (f"{sid}_peaks.broadPeak" if broad else f"{sid}_peaks.narrowPeak")
            summits = out / f"{sid}_summits.bed"
            xls = out / f"{sid}_peaks.xls"
            run_checked_command(argv, out, "macs3 callpeak", sid=sid, expected=[peaks, xls])
            return str(peaks), (str(summits) if summits.exists() else ""), str(xls)

        rows = run_per_sample(one, enumerate(samples), max_parallel)
        return tuple(",".join(row[i] for row in rows) for i in range(3))


NODE_CLASS_MAPPINGS = {"MACS3Callpeak": MACS3Callpeak}
NODE_DISPLAY_NAME_MAPPINGS = {"MACS3Callpeak": "MACS3: Call Chromatin Peaks"}
