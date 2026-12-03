"""ComfyBIO: High-Throughput Bioinformatics Workflow Management System for ComfyUI.

This module exposes the root entry point for ComfyUI custom nodes discovery,
including node class mappings, display names, execution summary endpoint,
and web frontend directory.
"""

import asyncio
import logging
import mimetypes
import re
import sys
from pathlib import Path
from typing import Any, Optional

_ROOT_DIR = Path(__file__).resolve().parent
_ENGINE_SRC = _ROOT_DIR / "engine" / "src"

if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))
if str(_ENGINE_SRC) not in sys.path:
    sys.path.insert(0, str(_ENGINE_SRC))

try:
    from .nodes import compat  # noqa: F401
except Exception:
    try:
        import nodes.compat  # noqa: F401
    except Exception:
        pass

logger = logging.getLogger("ComfyBIO")

try:
    from .nodes.common import get_default_output_root
    from .nodes.bio_types import BIO_ALL_WIDGET_TYPES, BIO_TYPE_METADATA
    from .nodes.multiqc_summary import _collect_scoped_scan_dirs, build_multiqc_summary, run_multiqc_html_report
    from .nodes.preview_plots import INTERACTIVE_RENDERERS, build_preview_url, render_interactive_preview
    from .nodes.result_inspector import inspect_node_results, preview_output_file, resolve_node_output_dir
    from .nodes.server_apis import (
        get_fs_roots_payload,
        list_envs_status_payload,
        list_fs_directory,
        list_references_payload,
        list_workflows_catalog,
        load_workflow_payload,
        remove_conda_env,
        scan_fs_samples,
        start_env_install_async,
        start_reference_download,
    )
    from .nodes.interactive_data import (
        build_plot_data,
        export_publication_figure,
        parse_http_range_header,
        query_h5ad_gene_expression,
    )
    from .nodes.registry import (
        LAST_NODE_SUMMARIES,
        NODE_CLASS_MAPPINGS,
        NODE_DISPLAY_NAME_MAPPINGS,
        STAGE_MODULES,
    )
except (ImportError, ValueError):
    from nodes.common import get_default_output_root
    from nodes.bio_types import BIO_ALL_WIDGET_TYPES, BIO_TYPE_METADATA
    from nodes.multiqc_summary import _collect_scoped_scan_dirs, build_multiqc_summary, run_multiqc_html_report
    from nodes.preview_plots import INTERACTIVE_RENDERERS, build_preview_url, render_interactive_preview
    from nodes.result_inspector import inspect_node_results, preview_output_file, resolve_node_output_dir
    from nodes.server_apis import (
        get_fs_roots_payload,
        list_envs_status_payload,
        list_fs_directory,
        list_references_payload,
        list_workflows_catalog,
        load_workflow_payload,
        remove_conda_env,
        scan_fs_samples,
        start_env_install_async,
        start_reference_download,
    )
    from nodes.interactive_data import (
        build_plot_data,
        export_publication_figure,
        parse_http_range_header,
        query_h5ad_gene_expression,
    )
    from nodes.registry import (
        LAST_NODE_SUMMARIES,
        NODE_CLASS_MAPPINGS,
        NODE_DISPLAY_NAME_MAPPINGS,
        STAGE_MODULES,
    )

try:
    from bioflow.runtime.command_runner import extract_workflow_conda_env, set_active_workflow_env
except Exception:
    extract_workflow_conda_env = None  # type: ignore[assignment]
    set_active_workflow_env = None  # type: ignore[assignment]

WEB_DIRECTORY = "./web"

_ALLOWED_PREVIEW_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg", ".html", ".htm"})
_ALLOWED_DATA_SOURCE_EXTS = frozenset({".csv", ".tsv", ".txt", ".json", ".summary", ".h5ad"})
_ALLOWED_TRACK_EXTS = frozenset({
    ".bam", ".bai", ".cram", ".crai", ".bw", ".bigwig",
    ".bedgraph", ".bg", ".bed", ".narrowpeak", ".broadpeak",
    ".vcf", ".vcf.gz", ".tbi", ".csi", ".gtf", ".gff3", ".fa", ".fasta", ".fai",
})


def _is_authorized_track_target(target: Path) -> bool:
    name_low = target.name.lower()
    if not any(name_low.endswith(ext) for ext in _ALLOWED_TRACK_EXTS):
        return False
    if _is_authorized_output_file(target):
        return True
    try:
        from .nodes.server_apis import validate_browse_path
    except (ImportError, ValueError):
        from nodes.server_apis import validate_browse_path
    try:
        validate_browse_path(str(target))
        return True
    except Exception:
        return False
_PREVIEW_MIME_FALLBACK = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".html": "text/html",
    ".htm": "text/html",
}


def _in_default_output_root(target: Path) -> bool:
    try:
        out_root = get_default_output_root().resolve()
        return target.is_relative_to(out_root)
    except Exception:
        return False


def _path_matches(raw_rec: str, target: Path) -> bool:
    if not raw_rec:
        return False
    if raw_rec == str(target):
        return True
    try:
        return Path(raw_rec).expanduser().resolve() == target
    except OSError:
        return False


def _is_authorized_preview_target(target: Path) -> bool:
    """Return True only if target has an allowed extension and sits under output root or recorded previews."""
    if target.suffix.lower() not in _ALLOWED_PREVIEW_EXTS:
        return False
    if _in_default_output_root(target):
        return True

    for summary in LAST_NODE_SUMMARIES.values():
        if not isinstance(summary, dict):
            continue
        for key in ("previews", "html_reports"):
            for item in summary.get(key) or ():
                if isinstance(item, dict) and _path_matches(str(item.get("path") or ""), target):
                    return True
    return False


def _is_authorized_data_source(target: Path) -> bool:
    """Return True only if data table sits under output root or is listed in recorded interactive previews."""
    if target.suffix.lower() not in _ALLOWED_DATA_SOURCE_EXTS:
        return False
    if _in_default_output_root(target):
        return True

    for summary in LAST_NODE_SUMMARIES.values():
        if not isinstance(summary, dict):
            continue
        for item in summary.get("previews") or ():
            if not isinstance(item, dict):
                continue
            inter = item.get("interactive")
            if not isinstance(inter, dict):
                continue
            for tok in str(inter.get("source") or "").split(","):
                if _path_matches(tok.strip(), target):
                    return True
            aux = str(inter.get("aux_source") or "").strip()
            if aux and _path_matches(aux, target):
                return True
    return False


def _authorized_summary_roots() -> tuple[list[Path], list[Path]]:
    """Collect allowed output directories and explicit output file paths recorded in LAST_NODE_SUMMARIES."""
    dirs: list[Path] = []
    exact_files: list[Path] = []
    try:
        out_root = get_default_output_root().resolve()
    except Exception:
        out_root = None

    for summary in LAST_NODE_SUMMARIES.values():
        if not isinstance(summary, dict):
            continue
        node_cls = str(summary.get("node_class") or "")
        raw_dir = str(summary.get("output_dir") or "").strip()
        if raw_dir:
            try:
                resolved_dir = resolve_node_output_dir(node_cls, summary, out_root)
                if resolved_dir is not None:
                    dirs.append(resolved_dir)
                cand = Path(raw_dir).expanduser().resolve()
                if cand.is_dir():
                    dirs.append(cand)
            except (OSError, RuntimeError, ValueError):
                pass
        for item in summary.get("outputs") or ():
            if not isinstance(item, dict):
                continue
            for raw_p in item.get("paths") or ():
                try:
                    rp = Path(str(raw_p)).expanduser().resolve()
                except (OSError, RuntimeError, ValueError):
                    continue
                if rp.is_dir():
                    dirs.append(rp)
                elif rp.exists():
                    exact_files.append(rp)
                    dirs.append(rp.parent)
    return dirs, exact_files


def _is_authorized_output_dir(target: Path) -> bool:
    """Return True if *target* is a non-hidden directory inside output root or recorded summaries."""
    if not target.is_dir() or target.name.startswith("."):
        return False
    try:
        out_root = get_default_output_root().resolve()
        if target != out_root and target.is_relative_to(out_root):
            return True
    except Exception:
        pass
    allowed_dirs, _ = _authorized_summary_roots()
    return any(target == d or target.is_relative_to(d) for d in allowed_dirs)


def _is_authorized_output_file(target: Path) -> bool:
    """Return True if *target* is a non-dotfile inside output root or recorded node outputs."""
    if target.name.startswith(".") or target.name == "commands.jsonl":
        return False
    if _in_default_output_root(target):
        try:
            rel_parts = target.relative_to(get_default_output_root().resolve()).parts
            if any(part.startswith(".") for part in rel_parts):
                return False
        except Exception:
            pass
        return True
    allowed_dirs, exact_files = _authorized_summary_roots()
    if any(target == fp for fp in exact_files):
        return True
    for d in allowed_dirs:
        if target.is_relative_to(d):
            if any(part.startswith(".") for part in target.relative_to(d).parts):
                return False
            return True
    return False


def _resolve_allowed_preview_path(raw_path: str) -> Optional[Path]:
    """Validate and resolve a preview/report path; return None on traversal or disallowed files."""
    if not raw_path or not isinstance(raw_path, str):
        return None
    try:
        target = Path(raw_path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if not _is_authorized_preview_target(target):
        return None
    if not target.is_file():
        return None
    return target


def _clean_download_name(target: Path) -> str:
    name = target.name
    for suf in (".comfybio_preview.svg", ".comfybio_preview.png"):
        if name.endswith(suf):
            name = name[: -len(suf)] + Path(suf).suffix
            break
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    return sanitized or "preview"


def _extract_workflow_conda_env(payload: Any) -> Optional[str]:
    """Extract workflow metadata `extra.comfybio.conda_env` from a ComfyUI prompt payload."""
    if callable(extract_workflow_conda_env):
        return extract_workflow_conda_env(payload)
    return None


def _register_summary_route(server_instance=None) -> None:
    """Expose /comfybio/summaries, /comfybio/preview, and /comfybio/preview_render on PromptServer."""
    try:
        from aiohttp import web  # type: ignore

        inst = server_instance
        if inst is None:
            from server import PromptServer  # type: ignore

            inst = getattr(PromptServer, "instance", None)
        if inst is None or getattr(inst, "_comfybio_routes_registered", False):
            return

        @inst.routes.get("/comfybio/summaries")
        async def _get_summaries(_request):
            return web.json_response(LAST_NODE_SUMMARIES)

        @inst.routes.get("/comfybio/preview")
        async def _get_preview(request):
            raw_path = (request.query.get("path") or "").strip()
            if not raw_path:
                return web.Response(status=400, text="Missing 'path' query parameter")
            try:
                target = Path(raw_path).expanduser().resolve()
            except (OSError, RuntimeError, ValueError):
                return web.Response(status=403, text="Invalid preview path")
            if not _is_authorized_preview_target(target):
                return web.Response(status=403, text="Forbidden preview path")
            if not target.is_file():
                return web.Response(status=404, text="Preview file not found")

            ext = target.suffix.lower()
            ctype = _PREVIEW_MIME_FALLBACK.get(ext) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            headers = {"Cache-Control": "no-store"}
            if (request.query.get("download") or "").strip().lower() in ("1", "true", "yes"):
                headers["Content-Disposition"] = f'attachment; filename="{_clean_download_name(target)}"'
            return web.Response(body=target.read_bytes(), content_type=ctype, headers=headers)

        @inst.routes.get("/comfybio/preview_render")
        async def _get_preview_render(request):
            renderer = (request.query.get("renderer") or "").strip().lower()
            if renderer not in INTERACTIVE_RENDERERS:
                return web.Response(status=400, text="Invalid or missing renderer")

            raw_source = (request.query.get("source") or "").strip()
            src_tokens = [tok.strip() for tok in raw_source.split(",") if tok.strip()]
            if not src_tokens:
                return web.Response(status=400, text="Missing 'source' query parameter")

            src_paths: list[Path] = []
            for tok in src_tokens[:6]:
                try:
                    sp = Path(tok).expanduser().resolve()
                except (OSError, RuntimeError, ValueError):
                    return web.Response(status=403, text="Invalid source path")
                if not _is_authorized_data_source(sp):
                    return web.Response(status=403, text="Forbidden source path")
                if not sp.is_file():
                    return web.Response(status=404, text="Source file not found")
                src_paths.append(sp)

            raw_aux = (request.query.get("aux_source") or "").strip()
            aux_path: Optional[Path] = None
            if raw_aux:
                try:
                    ap = Path(raw_aux).expanduser().resolve()
                except (OSError, RuntimeError, ValueError):
                    return web.Response(status=403, text="Invalid aux_source path")
                if not _is_authorized_data_source(ap):
                    return web.Response(status=403, text="Forbidden aux_source path")
                if not ap.is_file():
                    return web.Response(status=404, text="aux_source file not found")
                aux_path = ap

            try:
                svg_text, dl_name = render_interactive_preview(
                    renderer, src_paths, aux_path, dict(request.query)
                )
            except ValueError as exc:
                return web.Response(status=422, text=str(exc))

            headers = {"Cache-Control": "no-store"}
            if (request.query.get("download") or "").strip().lower() in ("1", "true", "yes"):
                safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", dl_name).strip("._-") or "chart.svg"
                headers["Content-Disposition"] = f'attachment; filename="{safe_name}"'
            return web.Response(body=svg_text.encode("utf-8"), content_type="image/svg+xml", headers=headers)

        def _validate_scoped_dirs(raw_dirs: list[Any]) -> tuple[list[Path], Optional[Any]]:
            valid: list[Path] = []
            for raw_d in raw_dirs:
                d_str = str(raw_d or "").strip()
                if not d_str:
                    continue
                try:
                    cand = Path(d_str).expanduser().resolve()
                except (OSError, RuntimeError, ValueError):
                    return [], web.json_response({"ok": False, "error": "Invalid dir path"}, status=403)
                if cand.is_dir():
                    if not _is_authorized_output_dir(cand):
                        return [], web.json_response({"ok": False, "error": "Forbidden dir path"}, status=403)
                    valid.append(cand)
                elif not _in_default_output_root(cand):
                    return [], web.json_response({"ok": False, "error": "Forbidden dir path"}, status=403)
            return valid, None

        @inst.routes.get("/comfybio/multiqc_summary")
        async def _get_multiqc_summary(request):
            out_root = get_default_output_root()
            scoped = (request.query.get("scoped") or "").strip().lower() in ("1", "true", "yes")
            scoped_nodes = [x.strip() for x in (request.query.get("nodes") or "").split(",") if x.strip()]
            raw_dirs = (
                list(request.query.getall("dir", []))
                if hasattr(request.query, "getall")
                else ([request.query.get("dir")] if request.query.get("dir") else [])
            )
            valid_dirs, err_resp = _validate_scoped_dirs(raw_dirs)
            if err_resp is not None:
                return err_resp
            data = build_multiqc_summary(
                dict(LAST_NODE_SUMMARIES),
                out_root,
                scoped=scoped,
                scoped_dirs=valid_dirs,
                scoped_node_classes=scoped_nodes,
            )
            if (request.query.get("download") or "").strip().lower() == "csv":
                return web.Response(
                    text=data["csv_text"],
                    content_type="text/csv",
                    headers={
                        "Cache-Control": "no-store",
                        "Content-Disposition": 'attachment; filename="comfybio_multiqc_summary.csv"',
                    },
                )
            return web.json_response(data, headers={"Cache-Control": "no-store"})

        @inst.routes.post("/comfybio/multiqc_run")
        async def _post_multiqc_run(request):
            out_root = get_default_output_root()
            try:
                body = await request.json()
            except Exception:
                body = {}

            if isinstance(body, dict) and body.get("scoped"):
                raw_dirs = body.get("dirs") if isinstance(body.get("dirs"), list) else []
                scoped_nodes = {
                    str(x).strip()
                    for x in (body.get("nodes") if isinstance(body.get("nodes"), list) else [])
                    if str(x).strip()
                }
                valid_dirs, err_resp = _validate_scoped_dirs(raw_dirs)
                if err_resp is not None:
                    return err_resp
                scan_dirs = _collect_scoped_scan_dirs(valid_dirs, scoped_nodes, out_root)
                if not scan_dirs:
                    return web.json_response(
                        {"ok": False, "error": "No executed output directories available for the active workflow"},
                        status=400,
                    )
            else:
                snapshot = dict(LAST_NODE_SUMMARIES)
                data = build_multiqc_summary(snapshot, out_root)
                allowed_recorded = {
                    Path(str(s.get("output_dir"))).expanduser().resolve()
                    for s in snapshot.values()
                    if isinstance(s, dict) and s.get("output_dir")
                }
                scan_dirs = []
                for raw_dir in data.get("scan_dirs") or ():
                    try:
                        cand = Path(raw_dir).expanduser().resolve()
                    except OSError:
                        continue
                    if cand.is_dir() and (_in_default_output_root(cand) or cand in allowed_recorded):
                        scan_dirs.append(cand)
                if not scan_dirs:
                    return web.json_response(
                        {"ok": False, "error": "No valid output directories available for MultiQC"},
                        status=400,
                    )
            try:
                report_path = await asyncio.to_thread(run_multiqc_html_report, scan_dirs, out_root)
            except Exception as exc:
                return web.json_response({"ok": False, "error": str(exc)}, status=500)
            return web.json_response(
                {"ok": True, "path": str(report_path), "url": build_preview_url(report_path)},
                headers={"Cache-Control": "no-store"},
            )

        @inst.routes.get("/comfybio/node_results")
        async def _get_node_results(request):
            node_class = (request.query.get("node_class") or "").strip()
            node_id = (request.query.get("node_id") or "").strip()
            explicit_dir = (request.query.get("output_dir") or "").strip()
            strict = (request.query.get("strict") or "").strip().lower() in ("1", "true", "yes")
            if not node_class and not explicit_dir:
                return web.json_response({"error": "Missing node_class parameter"}, status=400)

            summary = None
            if node_id:
                for cand in LAST_NODE_SUMMARIES.values():
                    if not isinstance(cand, dict):
                        continue
                    if str(cand.get("node_id") or "") == node_id and (
                        not node_class or cand.get("node_class") == node_class
                    ):
                        summary = cand
                        break
            if not strict and summary is None and node_class:
                cand = LAST_NODE_SUMMARIES.get(node_class)
                if isinstance(cand, dict):
                    summary = cand
                else:
                    for cand in reversed(list(LAST_NODE_SUMMARIES.values())):
                        if isinstance(cand, dict) and cand.get("node_class") == node_class:
                            summary = cand
                            break

            if explicit_dir:
                try:
                    exp_path = Path(explicit_dir).expanduser().resolve()
                except (OSError, RuntimeError, ValueError):
                    return web.json_response({"error": "Invalid output_dir path"}, status=403)
                if not _is_authorized_output_dir(exp_path):
                    return web.json_response({"error": "Forbidden output_dir path"}, status=403)

            payload = inspect_node_results(
                node_class,
                summary,
                get_default_output_root(),
                explicit_dir=explicit_dir,
                allow_latest_fallback=not strict,
            )
            return web.json_response(payload, headers={"Cache-Control": "no-store"})

        @inst.routes.get("/comfybio/file_preview")
        async def _get_file_preview(request):
            raw_path = (request.query.get("path") or "").strip()
            if not raw_path:
                return web.Response(status=400, text="Missing 'path' query parameter")
            try:
                target = Path(raw_path).expanduser().resolve()
            except (OSError, RuntimeError, ValueError):
                return web.Response(status=403, text="Invalid file path")
            if not _is_authorized_output_file(target):
                return web.Response(status=403, text="Forbidden file path")
            if not target.is_file():
                return web.Response(status=404, text="File not found")

            if (request.query.get("download") or "").strip().lower() in ("1", "true", "yes"):
                safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", target.name).strip("._-") or "download"
                ctype = (
                    _PREVIEW_MIME_FALLBACK.get(target.suffix.lower())
                    or mimetypes.guess_type(str(target))[0]
                    or "application/octet-stream"
                )
                headers = {
                    "Cache-Control": "no-store",
                    "Content-Disposition": f'attachment; filename="{safe_name}"',
                }
                if target.stat().st_size <= 25 * 1024 * 1024:
                    return web.Response(body=target.read_bytes(), content_type=ctype, headers=headers)
                return web.FileResponse(target, headers=headers)

            raw_max = (request.query.get("max_rows") or "100").strip()
            try:
                max_rows = int(raw_max)
            except ValueError:
                max_rows = 100
            payload = preview_output_file(target, max_rows=max_rows)
            return web.json_response(payload, headers={"Cache-Control": "no-store"})

        @inst.routes.get("/comfybio/bio_types")
        async def _get_bio_types(_request):
            return web.json_response(
                {"types": BIO_TYPE_METADATA, "widget_types": list(BIO_ALL_WIDGET_TYPES)},
                headers={"Cache-Control": "no-store"},
            )

        @inst.routes.get("/comfybio/fs/roots")
        async def _get_fs_roots(_request):
            return web.json_response(get_fs_roots_payload(), headers={"Cache-Control": "no-store"})

        @inst.routes.get("/comfybio/fs/list")
        async def _get_fs_list(request):
            raw_path = (request.query.get("path") or "").strip()
            exts = (request.query.get("exts") or "").strip()
            include_dirs = (request.query.get("include_dirs") or "1").strip().lower() not in ("0", "false", "no")
            try:
                payload = list_fs_directory(raw_path, exts=exts, include_dirs=include_dirs)
                return web.json_response(payload, headers={"Cache-Control": "no-store"})
            except PermissionError as exc:
                return web.json_response({"error": str(exc)}, status=403)
            except (FileNotFoundError, NotADirectoryError) as exc:
                return web.json_response({"error": str(exc)}, status=404)
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=400)

        @inst.routes.get("/comfybio/fs/scan_samples")
        async def _get_fs_scan_samples(request):
            raw_path = (request.query.get("path") or "").strip()
            lane_mode = (request.query.get("lane_mode") or "merge").strip()
            try:
                payload = scan_fs_samples(raw_path, lane_mode=lane_mode)
                return web.json_response(payload, headers={"Cache-Control": "no-store"})
            except PermissionError as exc:
                return web.json_response({"error": str(exc)}, status=403)
            except FileNotFoundError as exc:
                return web.json_response({"error": str(exc)}, status=404)
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=400)

        @inst.routes.get("/comfybio/workflows")
        async def _get_workflows(_request):
            return web.json_response(list_workflows_catalog(), headers={"Cache-Control": "no-store"})

        @inst.routes.get("/comfybio/workflows/{name}")
        async def _get_workflow_item(request):
            name = request.match_info.get("name", "")
            try:
                return web.json_response(load_workflow_payload(name), headers={"Cache-Control": "no-store"})
            except ValueError as exc:
                return web.json_response({"error": str(exc)}, status=400)
            except FileNotFoundError as exc:
                return web.json_response({"error": str(exc)}, status=404)

        @inst.routes.get("/comfybio/envs/status")
        async def _get_envs_status(_request):
            return web.json_response(list_envs_status_payload(), headers={"Cache-Control": "no-store"})

        @inst.routes.post("/comfybio/envs/install")
        async def _post_envs_install(request):
            try:
                body = await request.json()
            except Exception:
                body = {}
            env_name = str(body.get("env_name") or "").strip() if isinstance(body, dict) else ""
            try:
                return web.json_response(start_env_install_async(env_name), headers={"Cache-Control": "no-store"})
            except FileNotFoundError as exc:
                return web.json_response({"error": str(exc)}, status=404)
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=400)

        @inst.routes.delete("/comfybio/envs/{env_name}")
        async def _delete_env(request):
            env_name = request.match_info.get("env_name", "")
            try:
                body = await request.json()
            except Exception:
                body = {}
            confirm_name = (
                str(body.get("confirm_name") or "") if isinstance(body, dict) else ""
            ) or (request.query.get("confirm_name") or "")
            try:
                return web.json_response(remove_conda_env(env_name, confirm_name))
            except PermissionError as exc:
                return web.json_response({"error": str(exc)}, status=403)
            except FileNotFoundError as exc:
                return web.json_response({"error": str(exc)}, status=404)
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=400)

        @inst.routes.get("/comfybio/references")
        async def _get_references(_request):
            return web.json_response(list_references_payload(), headers={"Cache-Control": "no-store"})

        @inst.routes.post("/comfybio/references/download")
        async def _post_references_download(request):
            try:
                body = await request.json()
            except Exception:
                body = {}
            ref_id = str(body.get("id") or "").strip() if isinstance(body, dict) else ""
            try:
                return web.json_response(start_reference_download(ref_id), headers={"Cache-Control": "no-store"})
            except KeyError as exc:
                return web.json_response({"error": str(exc)}, status=404)
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=400)

        @inst.routes.get("/comfybio/plot_data")
        async def _get_plot_data(request):
            kind = (request.query.get("kind") or "").strip().lower()
            raw_source = (request.query.get("source") or "").strip()
            raw_aux = (request.query.get("aux_source") or "").strip()
            try:
                limit = int(request.query.get("limit") or "50000")
            except ValueError:
                limit = 50000
            if not kind or not raw_source:
                return web.json_response({"error": "Missing kind or source"}, status=400)
            try:
                src = Path(raw_source.split(",")[0].strip()).expanduser().resolve()
            except (OSError, RuntimeError, ValueError):
                return web.json_response({"error": "Invalid source path"}, status=403)
            if not _is_authorized_data_source(src):
                return web.json_response({"error": "Forbidden source path"}, status=403)
            if not src.is_file():
                return web.json_response({"error": "Source file not found"}, status=404)
            aux_path = None
            if raw_aux:
                try:
                    ap = Path(raw_aux).expanduser().resolve()
                    if _is_authorized_data_source(ap) and ap.is_file():
                        aux_path = ap
                except Exception:
                    pass
            try:
                payload = await asyncio.to_thread(build_plot_data, kind, src, aux_path, limit)
                return web.json_response(payload, headers={"Cache-Control": "no-store"})
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=422)

        @inst.routes.get("/comfybio/h5ad_gene")
        async def _get_h5ad_gene(request):
            raw_path = (request.query.get("path") or "").strip()
            gene = (request.query.get("gene") or "").strip()
            if not raw_path or not gene:
                return web.json_response({"error": "Missing path or gene"}, status=400)
            try:
                src = Path(raw_path).expanduser().resolve()
            except (OSError, RuntimeError, ValueError):
                return web.json_response({"error": "Invalid path"}, status=403)
            if not (_is_authorized_data_source(src) or _is_authorized_output_file(src)):
                return web.json_response({"error": "Forbidden path"}, status=403)
            if not src.is_file():
                return web.json_response({"error": "H5AD file not found"}, status=404)
            try:
                payload = await asyncio.to_thread(query_h5ad_gene_expression, src, gene)
                return web.json_response(payload, headers={"Cache-Control": "no-store"})
            except KeyError as exc:
                return web.json_response({"error": str(exc)}, status=404)
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=422)

        async def _serve_track_file(request, head_only: bool = False):
            raw_path = (request.query.get("path") or "").strip()
            if not raw_path:
                return web.Response(status=400, text="Missing 'path' query parameter")
            try:
                target = Path(raw_path).expanduser().resolve()
            except (OSError, RuntimeError, ValueError):
                return web.Response(status=403, text="Invalid track path")
            if not _is_authorized_track_target(target):
                return web.Response(status=403, text="Forbidden track path")
            if not target.is_file():
                return web.Response(status=404, text="Track file not found")

            total_size = target.stat().st_size
            range_hdr = request.headers.get("Range")
            base_headers = {
                "Accept-Ranges": "bytes",
                "Cache-Control": "no-store",
            }
            if range_hdr:
                try:
                    start, end = parse_http_range_header(range_hdr, total_size)
                except ValueError as exc:
                    return web.Response(
                        status=416,
                        text=str(exc),
                        headers={**base_headers, "Content-Range": f"bytes */{total_size}"},
                    )
                length = (end - start) + 1
                headers = {
                    **base_headers,
                    "Content-Range": f"bytes {start}-{end}/{total_size}",
                    "Content-Length": str(length),
                }
                if head_only:
                    return web.Response(status=206, headers=headers)
                with target.open("rb") as fh:
                    fh.seek(start)
                    chunk = fh.read(length)
                return web.Response(status=206, body=chunk, content_type="application/octet-stream", headers=headers)

            headers = {**base_headers, "Content-Length": str(total_size)}
            if head_only:
                return web.Response(status=200, headers=headers)
            if total_size <= 25 * 1024 * 1024:
                return web.Response(status=200, body=target.read_bytes(), content_type="application/octet-stream", headers=headers)
            return web.FileResponse(target, headers=headers)

        @inst.routes.get("/comfybio/track_file")
        async def _get_track_file(request):
            return await _serve_track_file(request, head_only=(request.method == "HEAD"))

        @inst.routes.post("/comfybio/export_figure")
        async def _post_export_figure(request):
            try:
                body = await request.json()
            except Exception:
                body = {}
            if not isinstance(body, dict):
                return web.json_response({"error": "Invalid JSON body"}, status=400)
            try:
                raw_bytes, mime, fname = await asyncio.to_thread(export_publication_figure, body)
                return web.Response(
                    body=raw_bytes,
                    content_type=mime,
                    headers={
                        "Cache-Control": "no-store",
                        "Content-Disposition": f'attachment; filename="{fname}"',
                    },
                )
            except Exception as exc:
                return web.json_response({"error": str(exc)}, status=400)

        if callable(getattr(inst, "add_on_prompt_handler", None)) and callable(set_active_workflow_env):
            # Prompt-time fallback; active execution nodes further isolate per-prompt Conda envs via
            # PromptServer.prompt_queue lookup + ContextVar scoping so queued runs do not race.
            def _on_prompt_conda_env(json_data):
                try:
                    set_active_workflow_env(_extract_workflow_conda_env(json_data))
                except Exception as exc:
                    logger.debug("ComfyBIO workflow Conda env extraction skipped: %s", exc)
                return json_data

            inst.add_on_prompt_handler(_on_prompt_conda_env)

        inst._comfybio_routes_registered = True
    except Exception as exc:
        logger.warning("ComfyBIO route registration failed: %s", exc, exc_info=True)


_register_summary_route()

__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "WEB_DIRECTORY",
]

try:
    total_nodes = len(NODE_CLASS_MAPPINGS)
    total_stages = len(STAGE_MODULES)
    print(f"\033[32m[ComfyBIO]\033[0m Loaded {total_nodes} bioinformatics nodes across {total_stages} analysis stages.")
except Exception as e:
    logger.warning("ComfyBIO node count logging error: %s", e)
