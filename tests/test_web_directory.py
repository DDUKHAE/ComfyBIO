import json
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
