import json
from pathlib import Path

def test_web_directory_exists_and_valid():
    """Ensure WEB_DIRECTORY points to an existing directory with valid frontend scripts."""
    root_dir = Path(__file__).resolve().parents[1]
    web_dir = root_dir / "web"
    main_js = web_dir / "js" / "comfybio_main.js"

    assert web_dir.is_dir(), "web/ directory does not exist"
    assert main_js.is_file(), "web/js/comfybio_main.js is missing"
    assert (web_dir / "css" / "comfybio.css").is_file(), "web/css/comfybio.css is missing"

    js_text = main_js.read_text(encoding="utf-8")
    assert '"../../../scripts/app.js"' in js_text
    assert '"../../../scripts/api.js"' in js_text
    assert '"../../scripts/' not in js_text
    assert 'addDOMWidget' not in js_text
    assert 'onDrawForeground' in js_text
    assert 'drawNodeStatusHeader' in js_text
    assert 'bindCanvasHeaderPointerEvents' in js_text
    assert 'getHeaderRect' in js_text
    assert 'onExecuted' in js_text
    assert 'onConfigure' in js_text
    assert 'comfybio.node_progress' in js_text
    assert 'updateProgress' in js_text
    assert 'resolveVerticalOverlaps' in js_text
    assert 'triggerImageDownload' in js_text
    assert 'openNodeResultModal' in js_text
    assert 'getPipelineNodes' in js_text
    assert 'renderAllPlotsGallery' in js_text
    assert 'LOG_H_OPEN' not in js_text
    assert '/comfybio/preview' in js_text
    assert '/comfybio/preview_render' in js_text
    assert 'buildPreviewRenderUrl' in js_text
    assert 'buildInteractiveControlStrip' in js_text
    assert 'stopPropagation' in js_text
    assert 'comfybio-slider' in js_text
    assert 'ensureSliderStyles' in js_text
    assert '/comfybio/multiqc_summary' in js_text
    assert '/comfybio/multiqc_run' in js_text
    assert 'openMultiqcModal' in js_text
    assert '/comfybio/node_results' in js_text
    assert '/comfybio/file_preview' in js_text
    assert 'renderNodeResultView' in js_text
    assert 'Tool Output' in js_text
    assert '"REPORT"' in js_text
    assert 'openNodeResultModal(hit, hit._resultState, "overview")' in js_text
    assert 'getActiveWorkflowScope' in js_text
    assert 'buildMultiqcQueryParams' in js_text
    assert 'qs.set("scoped", "1")' in js_text
    assert 'qs.set("strict", "1")' in js_text
    assert 'isUnexecuted' in js_text
    assert 'isExplicitOk' in js_text
    assert 'n.type === detail.node_class' in js_text
    assert 'download=1' in js_text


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
