import json
import re
import shutil
import subprocess
from pathlib import Path

EXPECTED_JS_MODULES = (
    "comfybio_main.js",
    "comfybio_results_modal.js",
    "comfybio_widgets.js",
    "comfybio_file_browser.js",
    "comfybio_templates.js",
    "comfybio_env_manager.js",
    "comfybio_samplesheet_editor.js",
    "comfybio_interactive_plots.js",
)


def test_web_directory_exists_and_valid():
    """Ensure WEB_DIRECTORY points to an existing directory with all modular frontend scripts."""
    root_dir = Path(__file__).resolve().parents[1]
    web_dir = root_dir / "web"
    js_dir = web_dir / "js"

    assert web_dir.is_dir(), "web/ directory does not exist"
    assert (web_dir / "css" / "comfybio.css").is_file(), "web/css/comfybio.css is missing"

    combined_parts = []
    for fname in EXPECTED_JS_MODULES:
        p = js_dir / fname
        assert p.is_file(), f"web/js/{fname} is missing"
        text = p.read_text(encoding="utf-8")
        assert '"../../scripts/' not in text, f"{fname} contains broken relative scripts import"
        assert "addDOMWidget" not in text, f"{fname} must not use forbidden addDOMWidget"
        assert "LOG_H_OPEN" not in text, f"{fname} must not contain legacy LOG_H_OPEN"
        combined_parts.append(text)

    main_text = combined_parts[0]
    assert '"../../../scripts/app.js"' in main_text
    assert '"../../../scripts/api.js"' in main_text

    js_text = "\n".join(combined_parts)
    for token in (
        "onDrawForeground",
        "drawNodeStatusHeader",
        "bindCanvasHeaderPointerEvents",
        "getHeaderRect",
        "onExecuted",
        "onConfigure",
        "comfybio.node_progress",
        "comfybio.env_progress",
        "updateProgress",
        "resolveVerticalOverlaps",
        "triggerImageDownload",
        "openNodeResultModal",
        "getPipelineNodes",
        "renderAllPlotsGallery",
        "/comfybio/preview",
        "/comfybio/preview_render",
        "buildPreviewRenderUrl",
        "buildInteractiveControlStrip",
        "stopPropagation",
        "comfybio-slider",
        "ensureSliderStyles",
        "/comfybio/multiqc_summary",
        "/comfybio/multiqc_run",
        "openMultiqcModal",
        "/comfybio/node_results",
        "/comfybio/file_preview",
        "renderNodeResultView",
        "Tool Output",
        '"REPORT"',
        'openNodeResultModal(hit, hit._resultState, "overview")',
        "getActiveWorkflowScope",
        "buildMultiqcQueryParams",
        'qs.set("scoped", "1")',
        'qs.set("strict", "1")',
        "isUnexecuted",
        "isExplicitOk",
        "n.type === detail.node_class",
        "download=1",
        "getCustomWidgets",
    ):
        assert token in js_text, f"Missing expected frontend symbol/token: {token}"


def test_example_workflows_valid_json():
    """Ensure all bundled example workflows are valid JSON and have required ComfyUI keys."""
    root_dir = Path(__file__).resolve().parents[1]
    workflows_dir = root_dir / "workflows"

    assert workflows_dir.is_dir(), "workflows/ directory does not exist"
    workflow_files = list(workflows_dir.glob("*.json"))
    assert len(workflow_files) >= 3, f"Expected at least 3 example workflows, found {len(workflow_files)}"

    for wf_path in workflow_files:
        content = json.loads(wf_path.read_text(encoding="utf-8"))
        if wf_path.name.endswith(".api.json"):
            assert isinstance(content, dict) and content
            for node_spec in content.values():
                assert "class_type" in node_spec, f"{wf_path.name} missing 'class_type'"
                assert "inputs" in node_spec, f"{wf_path.name} missing 'inputs'"
        else:
            assert "nodes" in content, f"{wf_path.name} missing 'nodes' key"
            assert "links" in content, f"{wf_path.name} missing 'links' key"
            assert isinstance(content["nodes"], list)
            assert isinstance(content["links"], list)


def test_web_js_modules_parse_as_valid_esm(tmp_path: Path):
    """Verify every web/js/*.js module parses as valid ESM and resolves relative imports."""
    js_dir = Path(__file__).resolve().parents[1] / "web" / "js"
    js_files = sorted(js_dir.glob("*.js"))
    assert len(js_files) == len(EXPECTED_JS_MODULES)

    node_bin = shutil.which("node")
    exports_map: dict[str, set[str]] = {}
    for js_path in js_files:
        text = js_path.read_text(encoding="utf-8")
        if node_bin:
            mjs_path = tmp_path / f"{js_path.name}.mjs"
            mjs_path.write_text(text, encoding="utf-8")
            proc = subprocess.run([node_bin, "--check", str(mjs_path)], capture_output=True, text=True)
            assert proc.returncode == 0, f"{js_path.name} failed ESM syntax check:\n{proc.stderr}"

        exps: set[str] = set()
        for m in re.finditer(r"export\s+(?:async\s+)?(?:function|const|let|var|class)\s+([A-Za-z0-9_$]+)", text):
            exps.add(m.group(1))
        for m in re.finditer(r"export\s*\{([^}]+)\}", text):
            for tok in m.group(1).split(","):
                clean = tok.strip().split()[-1] if tok.strip() else ""
                if clean:
                    exps.add(clean)
        exports_map[js_path.name] = exps

    for js_path in js_files:
        text = js_path.read_text(encoding="utf-8")
        for m in re.finditer(r'import\s*\{([^}]+)\}\s*from\s*["\']\./([^"\']+)["\']', text):
            target = m.group(2)
            assert target in exports_map, f"{js_path.name} imports missing module {target}"
            for raw_name in m.group(1).split(","):
                name = raw_name.strip().split(" as ")[0].strip()
                if name:
                    assert name in exports_map[target], (
                        f"{js_path.name} imports {name!r} from {target}, which does not export it"
                    )


def test_ui_ux_widget_and_advanced_controls_contracts():
    """Verify inline vector folder widget, title-bar advanced toggle, and popup Advanced drawer contracts."""
    js_dir = Path(__file__).resolve().parents[1] / "web" / "js"

    widgets_js = (js_dir / "comfybio_widgets.js").read_text(encoding="utf-8")
    assert "w.drawWidget" in widgets_js and "w.onClick" in widgets_js
    assert "_drawInlineFolderIcon" in widgets_js
    assert "w.draw =" not in widgets_js and "w.mouse =" not in widgets_js
    assert "📂" not in widgets_js

    main_js = (js_dir / "comfybio_main.js").read_text(encoding="utf-8")
    assert "let _activeNodeModal" not in main_js
    # No bare _activeNodeModal references (only getActiveNodeModal())
    bare_refs = [m.start() for m in re.finditer(r"(?<![A-Za-z0-9_])_activeNodeModal(?![A-Za-z0-9_])", main_js)]
    assert not bare_refs, f"Bare _activeNodeModal reference(s) found in comfybio_main.js at offsets {bare_refs}"
    assert "toggleNodeAdvanced" in main_js
    assert "syncAdvancedWidgetFlags" in main_js
    assert "compactNodeHeight" in main_js
    assert "hitTestBioTitleControl" in main_js

    modal_js = (js_dir / "comfybio_results_modal.js").read_text(encoding="utf-8")
    assert "Advanced" in modal_js
    assert "quickControls" in modal_js or "rawQuick" in modal_js

    plots_js = (js_dir / "comfybio_interactive_plots.js").read_text(encoding="utf-8")
    assert "item.interactive.renderer" in plots_js
