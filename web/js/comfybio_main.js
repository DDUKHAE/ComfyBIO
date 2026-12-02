import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";

// Stage/domain color schemes for ComfyBIO nodes
const DOMAIN_COLORS = {
    "ComfyBIO/Read Preprocessing": { color: "#1b4332", bgcolor: "#2d6a4f", groupcolor: "#081c15" },
    "ComfyBIO/Quality Control": { color: "#0f766e", bgcolor: "#115e59", groupcolor: "#042f2e" },
    "ComfyBIO/QC": { color: "#0f766e", bgcolor: "#115e59", groupcolor: "#042f2e" },
    "ComfyBIO/Sequence Alignment": { color: "#1e3a8a", bgcolor: "#1d4ed8", groupcolor: "#172554" },
    "ComfyBIO/RNA Alignment": { color: "#1e3a8a", bgcolor: "#1d4ed8", groupcolor: "#172554" },
    "ComfyBIO/DNA Alignment": { color: "#1e3a8a", bgcolor: "#1d4ed8", groupcolor: "#172554" },
    "ComfyBIO/Alignment": { color: "#1e3a8a", bgcolor: "#1d4ed8", groupcolor: "#172554" },
    "ComfyBIO/Alignment Processing": { color: "#0369a1", bgcolor: "#0284c7", groupcolor: "#0c4a6e" },
    "ComfyBIO/Quantification": { color: "#3730a3", bgcolor: "#4338ca", groupcolor: "#1e1b4b" },
    "ComfyBIO/RNA-seq": { color: "#3730a3", bgcolor: "#4338ca", groupcolor: "#1e1b4b" },
    "ComfyBIO/RNA-Seq": { color: "#3730a3", bgcolor: "#4338ca", groupcolor: "#1e1b4b" },
    "ComfyBIO/Differential Expression": { color: "#6d28d9", bgcolor: "#7c3aed", groupcolor: "#2e1065" },
    "ComfyBIO/Variant Calling": { color: "#4c1d95", bgcolor: "#6d28d9", groupcolor: "#2e1065" },
    "ComfyBIO/Epigenomics": { color: "#7e22ce", bgcolor: "#9333ea", groupcolor: "#3b0764" },
    "ComfyBIO/Genome Assembly": { color: "#92400e", bgcolor: "#b45309", groupcolor: "#451a03" },
    "ComfyBIO/Metagenomics": { color: "#14532d", bgcolor: "#15803d", groupcolor: "#052e16" },
    "ComfyBIO/Single-Cell": { color: "#881337", bgcolor: "#be123c", groupcolor: "#4c0519" },
    "ComfyBIO/Structural & Comparative": { color: "#334155", bgcolor: "#475569", groupcolor: "#0f172a" },
};

const TITLE_PILL_H = 20;
const TITLE_PILL_PAD_R = 6;
const TITLE_BAR_PROGRESS_H = 3;
const MIN_VERTICAL_GAP = 40;
const NODE_TITLE_H = 30;

let activeExecutingNodeId = null;
let _activeNodeModal = null;
let _multiqcData = null;
let _multiqcPromise = null;
let _multiqcLauncherBtn = null;
let _multiqcScopeKey = "";
let _multiqcRefreshTimer = null;

function escHtml(s) {
    return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function getPipelineNodes() {
    const nodes = app.graph?._nodes;
    if (!Array.isArray(nodes)) return [];
    return nodes
        .filter((n) => Boolean(n?._resultState))
        .slice()
        .sort((a, b) => (a.pos?.[0] ?? 0) - (b.pos?.[0] ?? 0) || (a.pos?.[1] ?? 0) - (b.pos?.[1] ?? 0));
}

function ensureMultiqcLauncher() {
    if (typeof document === "undefined" || !document.body) return;
    const rows = _multiqcData?.rows || [];
    const stages = _multiqcData?.stages || [];
    const pipeNodes = getPipelineNodes();
    const visible = rows.length > 0 || stages.length > 0 || pipeNodes.length > 0;

    if (!_multiqcLauncherBtn) {
        if (!visible) return;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.style.cssText = `
            position:fixed; right:16px; bottom:14px; z-index:9000;
            background:#0f172a; color:#f8fafc; border:1px solid #334155;
            border-radius:999px; padding:6px 13px; font-size:11.5px; font-weight:600;
            cursor:pointer; box-shadow:0 8px 24px rgba(15,23,42,0.28);
            display:inline-flex; align-items:center; gap:6px;
        `;
        btn.addEventListener("click", async () => {
            const fresh = await fetchMultiqcSummary(true);
            openMultiqcModal(fresh || _multiqcData);
        });
        document.body.appendChild(btn);
        _multiqcLauncherBtn = btn;
    }

    _multiqcLauncherBtn.style.display = visible ? "inline-flex" : "none";
    if (visible) {
        const doneCount = pipeNodes.filter((n) => n._resultState?.hasOutput).length;
        let label = "📊 Results";
        if (rows.length > 0) label = `📊 Results (${rows.length} samples)`;
        else if (doneCount > 0) label = `📊 Results (${doneCount}/${pipeNodes.length})`;
        _multiqcLauncherBtn.textContent = label;
    }
}

function getActiveWorkflowScope() {
    const nodes = getPipelineNodes();
    const classSet = new Set();
    const dirSet = new Set();
    for (const n of nodes) {
        if (n?.type) classSet.add(n.type);
        const outDir = n?._resultState?.summary?.output_dir;
        if (outDir && String(outDir).trim()) {
            dirSet.add(String(outDir).trim());
        }
    }
    const nodeClasses = Array.from(classSet).sort();
    const outputDirs = Array.from(dirSet).sort();
    return {
        nodeClasses,
        outputDirs,
        scopeKey: `${nodeClasses.join(",")}||${outputDirs.join(",")}`,
    };
}

function buildMultiqcQueryParams(scope, extraParams = {}) {
    const qs = new URLSearchParams();
    qs.set("scoped", "1");
    if (scope.nodeClasses.length > 0) {
        qs.set("nodes", scope.nodeClasses.join(","));
    }
    for (const d of scope.outputDirs) {
        qs.append("dir", d);
    }
    for (const [k, v] of Object.entries(extraParams)) {
        if (v !== undefined && v !== null) qs.set(k, String(v));
    }
    return qs.toString();
}

async function fetchMultiqcSummary(force = false) {
    const scope = getActiveWorkflowScope();
    if (!force && _multiqcData && _multiqcScopeKey === scope.scopeKey) return _multiqcData;
    if (!force && _multiqcPromise && _multiqcScopeKey === scope.scopeKey) return _multiqcPromise;
    const reqScopeKey = scope.scopeKey;
    _multiqcScopeKey = reqScopeKey;
    _multiqcPromise = (async () => {
        try {
            const qs = buildMultiqcQueryParams(scope);
            const resp = await api.fetchApi(`/comfybio/multiqc_summary?${qs}`);
            if (resp.ok) {
                const payload = await resp.json();
                if (scope.nodeClasses.length > 0 && Array.isArray(payload?.stages)) {
                    const allowed = new Set(scope.nodeClasses);
                    payload.stages = payload.stages.filter((st) => allowed.has(st.node_class));
                }
                if (scope.outputDirs.length === 0 && payload) {
                    payload.rows = [];
                    payload.stages = [];
                    payload.scan_dirs = [];
                }
                if (_multiqcScopeKey === reqScopeKey) {
                    _multiqcData = payload;
                    ensureMultiqcLauncher();
                }
            }
        } catch (_err) {
            // Summary endpoint may be absent in offline/headless unit tests.
        } finally {
            _multiqcPromise = null;
        }
        return _multiqcData;
    })();
    return _multiqcPromise;
}

function downloadMultiqcCsv() {
    const scope = getActiveWorkflowScope();
    const qs = buildMultiqcQueryParams(scope, { download: "csv", _t: Date.now() });
    const a = document.createElement("a");
    a.href = `/comfybio/multiqc_summary?${qs}`;
    a.download = "comfybio_multiqc_summary.csv";
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => a.remove(), 100);
}

async function triggerMultiqcHtmlRun(btnEl, statusEl = null, forceRun = false) {
    const existingUrl = _multiqcData?.existing_html_url;
    if (!forceRun && existingUrl) {
        window.open(existingUrl, "_blank", "noopener");
        return;
    }
    const origText = btnEl ? btnEl.textContent : "";
    if (btnEl) {
        btnEl.disabled = true;
        btnEl.textContent = "⏳ MultiQC…";
    }
    if (statusEl) {
        statusEl.textContent = "Running MultiQC across workflow outputs…";
        statusEl.style.color = "#0369a1";
    }
    try {
        const scope = getActiveWorkflowScope();
        const resp = await api.fetchApi("/comfybio/multiqc_run", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                scoped: true,
                dirs: scope.outputDirs,
                nodes: scope.nodeClasses,
            }),
        });
        const payload = await resp.json();
        if (resp.ok && payload?.ok && payload?.url) {
            if (_multiqcData) _multiqcData.existing_html_url = payload.url;
            if (statusEl) {
                statusEl.textContent = "MultiQC HTML report ready.";
                statusEl.style.color = "#15803d";
            }
            window.open(payload.url, "_blank", "noopener");
        } else {
            const msg = payload?.error || `HTTP ${resp.status}`;
            if (statusEl) {
                statusEl.textContent = `MultiQC error: ${msg}`;
                statusEl.style.color = "#b91c1c";
            }
        }
    } catch (err) {
        if (statusEl) {
            statusEl.textContent = `MultiQC request failed: ${err?.message || err}`;
            statusEl.style.color = "#b91c1c";
        }
    } finally {
        if (btnEl) {
            btnEl.disabled = false;
            btnEl.textContent = origText;
        }
    }
}

function renderMultiqcTableHTML(data, compact = true) {
    const cols = Array.isArray(data?.columns) ? data.columns : [];
    const rows = Array.isArray(data?.rows) ? data.rows : [];
    const stages = Array.isArray(data?.stages) ? data.stages : [];

    const padCell = compact ? "3px 6px" : "6px 10px";
    const fontSize = compact ? "9.5px" : "11.5px";
    const parts = [];

    if (rows.length > 0 && cols.length > 0) {
        parts.push(`<table style="width:100%; border-collapse:collapse; font-size:${fontSize}; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">`);
        parts.push("<thead><tr>");
        for (const col of cols) {
            parts.push(
                `<th style="position:sticky; top:0; background:#f1f5f9; color:#334155; font-weight:700; text-align:${col.key === "sample" ? "left" : "right"}; padding:${padCell}; border-bottom:1px solid #cbd5e1; white-space:nowrap;">${escHtml(col.label)}</th>`
            );
        }
        parts.push("</tr></thead><tbody>");
        rows.forEach((row, rIdx) => {
            const bg = rIdx % 2 === 0 ? "#ffffff" : "#f8fafc";
            parts.push(`<tr style="background:${bg};">`);
            for (const col of cols) {
                const raw = row[col.key];
                const isSample = col.key === "sample";
                if (raw === null || raw === undefined || raw === "") {
                    parts.push(`<td style="padding:${padCell}; color:#94a3b8; text-align:${isSample ? "left" : "right"}; border-bottom:1px solid #e2e8f0; white-space:nowrap;">—</td>`);
                } else if (isSample) {
                    parts.push(`<td style="padding:${padCell}; color:#0f172a; font-weight:600; text-align:left; border-bottom:1px solid #e2e8f0; white-space:nowrap;">${escHtml(raw)}</td>`);
                } else if (col.is_pct && typeof raw === "number") {
                    const pct = Math.max(0, Math.min(100, raw));
                    parts.push(
                        `<td style="padding:${padCell}; text-align:right; border-bottom:1px solid #e2e8f0; white-space:nowrap; font-family:monospace; color:#0f172a; background:linear-gradient(90deg, rgba(2,132,199,0.14) ${pct.toFixed(0)}%, transparent ${pct.toFixed(0)}%);">${raw.toFixed(1)}%</td>`
                    );
                } else {
                    parts.push(`<td style="padding:${padCell}; text-align:right; border-bottom:1px solid #e2e8f0; white-space:nowrap; font-family:monospace; color:#1e293b;">${escHtml(raw)}</td>`);
                }
            }
            parts.push("</tr>");
        });
        parts.push("</tbody></table>");
    } else if (stages.length === 0) {
        return `<div style="padding:14px; text-align:center; font-size:10.5px; color:#64748b;">No QC / alignment summary files detected yet. Run pipeline steps or reload outputs to populate MultiQC metrics.</div>`;
    }

    if (stages.length > 0 && (!compact || rows.length === 0)) {
        const shownStages = compact ? stages.slice(-6) : stages;
        if (compact) {
            parts.push(`<div style="margin-top:${rows.length ? "10px" : "0"}; display:flex; flex-direction:column; gap:4px;">`);
            parts.push(`<div style="font-size:9.5px; font-weight:700; color:#475569;">Stage Highlights (${stages.length})</div>`);
            for (const st of shownStages) {
                const hlText = Array.isArray(st.highlights) && st.highlights.length
                    ? st.highlights.map((x) => escHtml(x)).join("<br>")
                    : `<span style="color:#94a3b8">${escHtml(st.status || "OK")}</span>`;
                parts.push(
                    `<div style="padding:4px 6px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; font-size:9px; color:#1e293b;">` +
                    `<strong style="color:#0369a1;">${escHtml(st.node_class)}</strong>` +
                    `<div style="margin-top:2px; font-family:monospace;">${hlText}</div></div>`
                );
            }
            parts.push("</div>");
        } else {
            parts.push(`<div style="padding:8px 10px 10px; ${rows.length ? "border-top:1px solid #e2e8f0;" : ""} background:#fcfdff;">`);
            parts.push(`<div style="font-size:11px; font-weight:700; color:#475569; margin-bottom:6px;">Stage Highlights (${stages.length})</div>`);
            parts.push(`<div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(310px, 1fr)); gap:6px;">`);
            for (const st of shownStages) {
                const rawHls = Array.isArray(st.highlights) ? st.highlights.filter(Boolean) : [];
                let hlHtml;
                if (rawHls.length > 0) {
                    const shownLines = rawHls.slice(0, 2).map((x) => {
                        const clean = String(x).trim().replace(/^📊\s*/, "");
                        return `<div style="white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="${escHtml(clean)}">${escHtml(clean)}</div>`;
                    });
                    if (rawHls.length > 2) {
                        shownLines.push(`<div style="color:#64748b; font-size:9.5px;">+${rawHls.length - 2} more entries (open node tab to inspect all)</div>`);
                    }
                    hlHtml = shownLines.join("");
                } else {
                    hlHtml = `<span style="color:#94a3b8">${escHtml(st.status || "OK")}</span>`;
                }
                parts.push(
                    `<div style="padding:6px 9px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; font-size:10.5px; color:#1e293b; min-width:0;">` +
                    `<strong style="color:#0369a1; font-size:11px;">${escHtml(st.node_class)}</strong>` +
                    `<div style="margin-top:2px; font-family:monospace; font-size:10px; line-height:1.4;">${hlHtml}</div></div>`
                );
            }
            parts.push("</div></div>");
        }
    }

    return parts.join("");
}

function openMultiqcModal(initialData = null) {
    if (initialData) {
        _multiqcData = initialData;
        ensureMultiqcLauncher();
    }
    openNodeResultModal(null, null, "overview");
}

function withCacheBust(url, token) {
    if (!url) return "";
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}_t=${token}`;
}

function stopCanvasEvents(el) {
    if (!el) return;
    const halt = (e) => e.stopPropagation();
    el.addEventListener("mousedown", halt);
    el.addEventListener("pointerdown", halt);
    el.addEventListener("click", halt);
    el.addEventListener("wheel", halt);
}

function ensureInteractiveParams(item) {
    const controls = item?.interactive?.controls;
    if (!Array.isArray(controls) || !controls.length) return {};
    if (!item._params) {
        item._params = {};
        for (const c of controls) {
            if (c?.key !== undefined && c?.default !== undefined) {
                item._params[c.key] = c.default;
            }
        }
    }
    return item._params;
}

function buildPreviewRenderUrl(item, download = false) {
    const inter = item?.interactive;
    if (inter?.renderer && inter?.source) {
        const params = ensureInteractiveParams(item);
        const qs = new URLSearchParams();
        qs.set("renderer", inter.renderer);
        qs.set("source", inter.source);
        if (inter.aux_source) qs.set("aux_source", inter.aux_source);
        for (const [k, v] of Object.entries(params)) {
            if (v !== undefined && v !== null) qs.set(k, String(v));
        }
        if (download) qs.set("download", "1");
        return `/comfybio/preview_render?${qs.toString()}`;
    }
    if (download) {
        if (item?.download_url) return item.download_url;
        if (item?.url) {
            const sep = item.url.includes("?") ? "&" : "?";
            return `${item.url}${sep}download=1`;
        }
        if (item?.path) {
            return `/comfybio/preview?path=${encodeURIComponent(item.path)}&download=1`;
        }
        return "";
    }
    return item?.url || "";
}

function loadPreviewImage(imgEl, url) {
    if (!imgEl || !url) return;
    const seq = (imgEl._reqSeq || 0) + 1;
    imgEl._reqSeq = seq;
    const loader = new Image();
    loader.onload = () => {
        if (imgEl._reqSeq === seq) {
            imgEl.src = url;
        }
    };
    loader.onerror = () => {
        if (imgEl._reqSeq === seq && !imgEl.src) {
            imgEl.src = url;
        }
    };
    loader.src = url;
}

function formatCtrlVal(ctrl, val) {
    if (ctrl.type !== "range") return String(val ?? "");
    const num = Number(val);
    if (!Number.isFinite(num)) return String(val ?? "");
    const step = Number(ctrl.step ?? 1);
    if (step > 0 && step < 0.01) return num.toFixed(3);
    if (step > 0 && step < 1) return num.toFixed(2).replace(/0$/, "");
    return String(Math.round(num));
}

function ensureSliderStyles() {
    if (typeof document === "undefined" || document.getElementById("comfybio-slider-styles")) return;
    const style = document.createElement("style");
    style.id = "comfybio-slider-styles";
    style.textContent = `
.comfybio-slider {
  --slider-width: 100%;
  --slider-height: 6px;
  --slider-bg: rgb(82, 82, 82);
  --slider-border-radius: 999px;
  --level-color: #fff;
  --level-transition-duration: .1s;
  --icon-margin: 15px;
  --icon-color: var(--slider-bg);
  --icon-size: 25px;
  cursor: pointer;
  display: -webkit-inline-box;
  display: -ms-inline-flexbox;
  display: inline-flex;
  -webkit-box-orient: horizontal;
  -webkit-box-direction: reverse;
  -ms-flex-direction: row-reverse;
  flex-direction: row-reverse;
  -webkit-box-align: center;
  -ms-flex-align: center;
  align-items: center;
  height: 14px;
}

.comfybio-slider .volume {
  display: inline-block;
  vertical-align: top;
  margin-right: var(--icon-margin);
  color: var(--icon-color);
  width: var(--icon-size);
  height: auto;
}

.comfybio-slider .level {
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  width: var(--slider-width);
  height: var(--slider-height);
  background: var(--slider-bg);
  overflow: hidden;
  border-radius: var(--slider-border-radius);
  -webkit-transition: height var(--level-transition-duration);
  -o-transition: height var(--level-transition-duration);
  transition: height var(--level-transition-duration);
  cursor: inherit;
  margin: 0;
  padding: 0;
}

.comfybio-slider.comfybio-slider-light .level {
  border: 1px solid rgba(82, 82, 82, 0.55);
  box-sizing: border-box;
}

.comfybio-slider .level::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 0;
  height: 0;
  -webkit-box-shadow: -200px 0 0 200px var(--level-color);
  box-shadow: -200px 0 0 200px var(--level-color);
}

.comfybio-slider .level::-moz-range-thumb {
  width: 0;
  height: 0;
  border: none;
  box-shadow: -200px 0 0 200px var(--level-color);
}

.comfybio-slider:hover .level {
  height: calc(var(--slider-height) * 2);
}

.comfybio-pipe-track {
  scrollbar-width: none;
  -ms-overflow-style: none;
}

.comfybio-pipe-track::-webkit-scrollbar {
  display: none;
}
`;
    (document.head || document.documentElement).appendChild(style);
}

function buildInteractiveControlStrip(item, onParamsChanged, dark = false) {
    const controls = item?.interactive?.controls;
    if (!Array.isArray(controls) || !controls.length) return null;
    ensureSliderStyles();
    const params = ensureInteractiveParams(item);

    const wrap = document.createElement("div");
    wrap.style.cssText = dark
        ? "display:flex; flex-wrap:wrap; align-items:center; justify-content:center; gap:8px 14px; padding:8px 14px; background:#1e293b; color:#f8fafc; border:1px solid #334155; border-radius:8px; width:min(92vw, 980px); box-sizing:border-box;"
        : "display:flex; flex-wrap:wrap; align-items:center; gap:3px 8px; padding:3px 6px; background:#f8fafc; color:#334155; box-sizing:border-box; width:100%;";
    stopCanvasEvents(wrap);

    let throttleTimer = null;
    let lastEmitTs = 0;
    const triggerChange = (immediate = false) => {
        if (immediate) {
            if (throttleTimer) {
                clearTimeout(throttleTimer);
                throttleTimer = null;
            }
            lastEmitTs = Date.now();
            onParamsChanged?.();
            return;
        }
        const now = Date.now();
        const elapsed = now - lastEmitTs;
        if (elapsed >= 55) {
            lastEmitTs = now;
            onParamsChanged?.();
        } else if (!throttleTimer) {
            throttleTimer = setTimeout(() => {
                throttleTimer = null;
                lastEmitTs = Date.now();
                onParamsChanged?.();
            }, 55 - elapsed);
        }
    };

    const syncEls = [];

    for (const ctrl of controls) {
        const grp = document.createElement("div");
        grp.style.cssText = "display:inline-flex; align-items:center; gap:4px; white-space:nowrap;";

        const lbl = document.createElement("span");
        lbl.textContent = ctrl.label || ctrl.key;
        lbl.style.cssText = dark
            ? "font-size:11px; font-weight:600; color:#cbd5e1;"
            : "font-size:9px; font-weight:600; color:#475569;";
        grp.appendChild(lbl);

        if (ctrl.type === "select" && Array.isArray(ctrl.options)) {
            const sel = document.createElement("select");
            sel.style.cssText = dark
                ? "font-size:11px; background:#0f172a; color:#f8fafc; border:1px solid #475569; border-radius:4px; padding:2px 4px; cursor:pointer;"
                : "font-size:9px; background:#ffffff; color:#1e293b; border:1px solid #cbd5e1; border-radius:4px; height:17px; padding:0 3px; cursor:pointer;";
            for (const optVal of ctrl.options) {
                const o = document.createElement("option");
                o.value = String(optVal);
                o.textContent = String(optVal);
                sel.appendChild(o);
            }
            sel.value = String(params[ctrl.key] ?? ctrl.default ?? ctrl.options[0]);
            stopCanvasEvents(sel);
            sel.addEventListener("change", () => {
                params[ctrl.key] = sel.value;
                triggerChange(true);
            });
            syncEls.push(() => {
                sel.value = String(params[ctrl.key] ?? ctrl.default ?? ctrl.options[0]);
            });
            grp.appendChild(sel);
        } else {
            const sliderWrap = document.createElement("label");
            sliderWrap.className = dark ? "comfybio-slider" : "comfybio-slider comfybio-slider-light";
            sliderWrap.style.setProperty("--slider-width", dark ? "110px" : "62px");
            stopCanvasEvents(sliderWrap);

            const inp = document.createElement("input");
            inp.type = "range";
            inp.className = "level";
            inp.min = String(ctrl.min ?? 0);
            inp.max = String(ctrl.max ?? 10);
            inp.step = String(ctrl.step ?? 1);
            inp.value = String(params[ctrl.key] ?? ctrl.default ?? 0);
            stopCanvasEvents(inp);
            sliderWrap.appendChild(inp);

            const valEl = document.createElement("span");
            valEl.textContent = formatCtrlVal(ctrl, inp.value);
            valEl.style.cssText = dark
                ? "font-size:11px; font-family:monospace; color:#38bdf8; min-width:34px;"
                : "font-size:9px; font-family:monospace; font-weight:600; color:#0369a1; min-width:26px;";

            inp.addEventListener("input", () => {
                params[ctrl.key] = Number(inp.value);
                valEl.textContent = formatCtrlVal(ctrl, inp.value);
                triggerChange(false);
            });
            inp.addEventListener("change", () => {
                params[ctrl.key] = Number(inp.value);
                valEl.textContent = formatCtrlVal(ctrl, inp.value);
                triggerChange(true);
            });
            syncEls.push(() => {
                const v = params[ctrl.key] ?? ctrl.default ?? 0;
                inp.value = String(v);
                valEl.textContent = formatCtrlVal(ctrl, v);
            });
            grp.append(sliderWrap, valEl);
        }
        wrap.appendChild(grp);
    }

    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.textContent = "↺";
    resetBtn.title = "Reset parameters";
    resetBtn.style.cssText = dark
        ? "background:#334155; color:#f8fafc; border:1px solid #475569; border-radius:4px; padding:2px 8px; font-size:11px; cursor:pointer;"
        : "background:#ffffff; color:#475569; border:1px solid #cbd5e1; border-radius:4px; height:17px; padding:0 5px; font-size:9.5px; font-weight:600; cursor:pointer; margin-left:auto;";
    stopCanvasEvents(resetBtn);
    resetBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        for (const ctrl of controls) {
            params[ctrl.key] = ctrl.default;
        }
        syncEls.forEach((fn) => fn());
        triggerChange(true);
    });
    wrap.appendChild(resetBtn);
    wrap._syncFromParams = () => syncEls.forEach((fn) => fn());
    return wrap;
}

function triggerImageDownload(item) {
    if (!item) return;
    const url = buildPreviewRenderUrl(item, true);
    if (!url) return;

    const a = document.createElement("a");
    a.href = url;
    if (item.interactive) {
        a.setAttribute("download", "");
    } else {
        a.download = item.filename || "comfybio_preview.png";
    }
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => a.remove(), 100);
}

function renderAllPlotsGallery(container, nodes, onSelectPlot) {
    container.innerHTML = "";
    const entries = [];
    for (const n of nodes) {
        const prevs = n?._resultState?.previews;
        if (!Array.isArray(prevs)) continue;
        prevs.forEach((item, idx) => {
            entries.push({ node: n, idx, item });
        });
    }

    const heading = document.createElement("div");
    heading.style.cssText = "font-size:12px; font-weight:700; color:#334155; margin:12px 0 8px 0;";
    heading.textContent = `📊 All Pipeline Plots (${entries.length})`;
    container.appendChild(heading);

    if (!entries.length) {
        const empty = document.createElement("div");
        empty.style.cssText =
            "padding:14px; border:1px dashed #cbd5e1; border-radius:6px; font-size:11.5px; color:#64748b; text-align:center;";
        empty.textContent = "No generated plots yet. Execute workflow nodes to populate the gallery.";
        container.appendChild(empty);
        return;
    }

    const grid = document.createElement("div");
    grid.style.cssText = "display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:10px;";
    const token = Date.now();

    for (const { node, idx, item } of entries) {
        const card = document.createElement("div");
        card.style.cssText = `
            border:1px solid #cbd5e1; border-radius:6px; background:#ffffff;
            overflow:hidden; cursor:pointer; display:flex; flex-direction:column;
            transition:border-color 0.12s ease, box-shadow 0.12s ease;
        `;
        card.addEventListener("mouseenter", () => {
            card.style.borderColor = "#0284c7";
            card.style.boxShadow = "0 4px 12px rgba(2,132,199,0.14)";
        });
        card.addEventListener("mouseleave", () => {
            card.style.borderColor = "#cbd5e1";
            card.style.boxShadow = "none";
        });

        const top = document.createElement("div");
        top.style.cssText = `
            padding:5px 8px; background:#f8fafc; border-bottom:1px solid #e2e8f0;
            font-size:10.5px; font-weight:600; color:#1e293b;
            white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
            display:flex; align-items:center; justify-content:space-between; gap:6px;
        `;
        const lbl = document.createElement("span");
        lbl.style.cssText = "overflow:hidden; text-overflow:ellipsis;";
        const nodeTitle = node?.title || node?.type || "Node";
        lbl.textContent = `${nodeTitle} · ${item.title || item.filename || "Plot"}`;
        top.appendChild(lbl);

        if (item.interactive?.controls?.length) {
            const chip = document.createElement("span");
            chip.textContent = "🎛";
            chip.title = "Interactive sliders";
            chip.style.cssText = "font-size:10px; color:#0284c7; flex-shrink:0;";
            top.appendChild(chip);
        }

        const thumbWrap = document.createElement("div");
        thumbWrap.style.cssText =
            "height:142px; display:flex; align-items:center; justify-content:center; padding:6px; background:#ffffff;";
        const img = document.createElement("img");
        img.style.cssText = "max-width:100%; max-height:100%; object-fit:contain; display:block;";
        img.alt = item.title || "Plot thumbnail";
        img.src = withCacheBust(buildPreviewRenderUrl(item, false), token);
        thumbWrap.appendChild(img);

        card.append(top, thumbWrap);
        card.addEventListener("click", () => onSelectPlot(node, idx));
        grid.appendChild(card);
    }

    container.appendChild(grid);
}

const _nodeResultsCache = new Map();
const _filePreviewCache = new Map();

function invalidateNodeResultCaches(node) {
    if (!node) return;
    const prefix = `${node.type || ""}|${node.id ?? ""}|`;
    for (const k of Array.from(_nodeResultsCache.keys())) {
        if (k.startsWith(prefix)) _nodeResultsCache.delete(k);
    }
    _filePreviewCache.clear();
}

function getFileCategoryIcon(cat) {
    if (cat === "table") return "📊";
    if (cat === "json") return "🧾";
    if (cat === "html") return "🌐";
    if (cat === "image") return "🖼";
    if (cat === "alignment") return "🧬";
    if (cat === "track") return "📈";
    if (cat === "sequence") return "🧬";
    if (cat === "h5ad") return "🔬";
    if (cat === "archive") return "📦";
    return "📄";
}

function isRightAlignedCell(val) {
    const s = String(val ?? "").trim();
    if (!s || s === "—") return false;
    return /^[+-]?[\d,]+(?:\.\d+)?(?:e[+-]?\d+)?%?$/i.test(s);
}

function renderDataTableHTML(columns, rows, maxHeight = "260px") {
    const cols = Array.isArray(columns) ? columns : [];
    const dataRows = Array.isArray(rows) ? rows : [];
    if (!cols.length) return `<div style="padding:10px; font-size:11.5px; color:#64748b;">Empty table.</div>`;
    const parts = [
        `<div style="border:1px solid #e2e8f0; border-radius:6px; overflow:auto; ${maxHeight ? `max-height:${maxHeight};` : ""} background:#ffffff;">`,
        `<table style="width:100%; border-collapse:collapse; font-size:11.5px; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">`,
        "<thead><tr>",
    ];
    cols.forEach((col) => {
        parts.push(
            `<th style="position:sticky; top:0; z-index:1; background:#f1f5f9; color:#334155; font-weight:700; text-align:left; padding:6px 10px; border-bottom:1px solid #cbd5e1; white-space:nowrap;">${escHtml(col)}</th>`
        );
    });
    parts.push("</tr></thead><tbody>");
    if (!dataRows.length) {
        parts.push(`<tr><td colspan="${cols.length}" style="padding:12px; text-align:center; color:#64748b;">No data rows</td></tr>`);
    } else {
        dataRows.forEach((row, rIdx) => {
            const bg = rIdx % 2 === 0 ? "#ffffff" : "#f8fafc";
            parts.push(`<tr style="background:${bg};">`);
            for (let i = 0; i < cols.length; i++) {
                const raw = Array.isArray(row) ? row[i] : "";
                const right = i > 0 && isRightAlignedCell(raw);
                parts.push(
                    `<td style="padding:5px 10px; border-bottom:1px solid #e2e8f0; color:#1e293b; text-align:${right ? "right" : "left"}; font-family:${right ? "monospace" : "inherit"}; font-weight:${i === 0 ? "600" : "400"}; white-space:nowrap;">${escHtml(raw ?? "—")}</td>`
                );
            }
            parts.push("</tr>");
        });
    }
    parts.push("</tbody></table></div>");
    return parts.join("");
}

function renderFilePreviewPanel(container, preview, fileEntry = null) {
    container.innerHTML = "";
    if (!preview) {
        container.innerHTML = `<div style="padding:18px; text-align:center; color:#64748b; font-size:12px;">Select an output file above to inspect its contents.</div>`;
        return;
    }

    const dlUrl = preview.download_url || fileEntry?.download_url || "";
    const topBar = document.createElement("div");
    topBar.style.cssText =
        "display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; padding:8px 12px; background:#f1f5f9; border-bottom:1px solid #cbd5e1;";

    const leftMeta = document.createElement("div");
    leftMeta.style.cssText = "display:flex; align-items:center; gap:8px; flex-wrap:wrap; min-width:0;";
    const fnEl = document.createElement("span");
    fnEl.textContent = preview.filename || fileEntry?.name || "File Preview";
    fnEl.style.cssText = "font-size:12px; font-weight:700; color:#0f172a; font-family:monospace;";
    leftMeta.appendChild(fnEl);

    if (preview.size_human || fileEntry?.size_human) {
        const szEl = document.createElement("span");
        szEl.textContent = preview.size_human || fileEntry.size_human;
        szEl.style.cssText =
            "font-size:10.5px; color:#475569; background:#e2e8f0; padding:1px 6px; border-radius:4px;";
        leftMeta.appendChild(szEl);
    }

    const rightActions = document.createElement("div");
    rightActions.style.cssText = "display:flex; align-items:center; gap:8px;";
    if (dlUrl) {
        const dlA = document.createElement("a");
        dlA.href = dlUrl;
        dlA.download = preview.filename || fileEntry?.name || "download";
        dlA.textContent = "⬇ Download";
        dlA.style.cssText =
            "font-size:11px; font-weight:600; color:#ffffff; background:#0284c7; padding:3px 9px; border-radius:5px; text-decoration:none;";
        rightActions.appendChild(dlA);
    }
    topBar.append(leftMeta, rightActions);
    container.appendChild(topBar);

    const body = document.createElement("div");
    body.style.cssText = "padding:12px; display:flex; flex-direction:column; gap:10px; background:#ffffff;";

    if (preview.error) {
        const err = document.createElement("div");
        err.style.cssText = "color:#b91c1c; font-size:12px; padding:8px; background:#fef2f2; border:1px solid #fecaca; border-radius:6px;";
        err.textContent = `Preview error: ${preview.error}`;
        body.appendChild(err);
        container.appendChild(body);
        return;
    }

    if (preview.kind === "table") {
        const cols = Array.isArray(preview.columns) ? preview.columns : [];
        const allRows = Array.isArray(preview.rows) ? preview.rows : [];
        const ctrlRow = document.createElement("div");
        ctrlRow.style.cssText = "display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;";

        const infoEl = document.createElement("span");
        const totTxt = preview.total_rows_capped
            ? `${Number(preview.total_rows).toLocaleString()}+`
            : Number(preview.total_rows ?? allRows.length).toLocaleString();
        infoEl.textContent = `Showing ${allRows.length.toLocaleString()} of ${totTxt} rows (${cols.length} columns)`;
        infoEl.style.cssText = "font-size:11px; color:#475569;";

        const filterInput = document.createElement("input");
        filterInput.type = "search";
        filterInput.placeholder = "Filter visible rows…";
        filterInput.style.cssText =
            "font-size:11.5px; padding:4px 8px; border:1px solid #cbd5e1; border-radius:5px; width:210px; color:#0f172a;";
        stopCanvasEvents(filterInput);
        ctrlRow.append(infoEl, filterInput);
        body.appendChild(ctrlRow);

        if (Array.isArray(preview.meta_lines) && preview.meta_lines.length > 0) {
            const det = document.createElement("details");
            det.style.cssText = "font-size:11px; color:#475569; background:#f8fafc; border:1px solid #e2e8f0; border-radius:5px; padding:4px 8px;";
            const sum = document.createElement("summary");
            sum.textContent = `Header / metadata lines (${preview.meta_lines.length})`;
            sum.style.cursor = "pointer";
            const pre = document.createElement("pre");
            pre.style.cssText = "margin:6px 0 0 0; font-size:10.5px; white-space:pre-wrap; color:#334155;";
            pre.textContent = preview.meta_lines.join("\n");
            det.append(sum, pre);
            body.appendChild(det);
        }

        const tblHolder = document.createElement("div");
        tblHolder.innerHTML = renderDataTableHTML(cols, allRows, "320px");
        body.appendChild(tblHolder);

        filterInput.addEventListener("input", () => {
            const q = filterInput.value.trim().toLowerCase();
            const filtered = q
                ? allRows.filter((r) => Array.isArray(r) && r.some((c) => String(c ?? "").toLowerCase().includes(q)))
                : allRows;
            tblHolder.innerHTML = renderDataTableHTML(cols, filtered, "320px");
            infoEl.textContent = q
                ? `Filtered ${filtered.length} of ${allRows.length} loaded rows (${totTxt} total)`
                : `Showing ${allRows.length.toLocaleString()} of ${totTxt} rows (${cols.length} columns)`;
        });
    } else if (preview.kind === "json" || preview.kind === "text") {
        if (preview.note || preview.truncated) {
            const note = document.createElement("div");
            note.style.cssText = "font-size:11px; color:#0369a1; background:#f0f9ff; border:1px solid #bae6fd; padding:5px 9px; border-radius:5px;";
            note.textContent = preview.note || "Large output truncated in preview; use Download for the complete file.";
            body.appendChild(note);
        }
        const pre = document.createElement("pre");
        pre.style.cssText =
            "margin:0; padding:12px; max-height:360px; overflow:auto; border:1px solid #e2e8f0; border-radius:6px; background:#f8fafc; color:#0f172a; font-family:'Consolas','Menlo',monospace; font-size:11.5px; line-height:1.5; white-space:pre-wrap; word-break:break-word;";
        pre.textContent = preview.text || "(empty file)";
        body.appendChild(pre);
    } else if (preview.kind === "bam") {
        const statsGrid = document.createElement("div");
        statsGrid.style.cssText = "display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px;";
        const items = [
            ["Sort Order", preview.sort_order || "unknown"],
            ["References", Number(preview.n_refs || 0).toLocaleString()],
            ["Reference Length", `${Number(preview.total_ref_bp || 0).toLocaleString()} bp`],
            ["Index (.bai/.csi)", preview.has_index ? "Present" : "Missing"],
            ["Programs", (preview.programs || []).join(", ") || "—"],
            ["Read Groups", (preview.read_groups || []).join(", ") || "—"],
        ];
        for (const [k, v] of items) {
            const c = document.createElement("div");
            c.style.cssText = "padding:8px 10px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px;";
            c.innerHTML = `<div style="font-size:10px; font-weight:700; color:#64748b; text-transform:uppercase;">${escHtml(k)}</div><div style="font-size:12px; font-weight:700; color:#0f172a; margin-top:2px; word-break:break-word;">${escHtml(v)}</div>`;
            statsGrid.appendChild(c);
        }
        body.appendChild(statsGrid);
        if (Array.isArray(preview.refs) && preview.refs.length > 0) {
            const refTbl = document.createElement("div");
            refTbl.innerHTML = renderDataTableHTML(
                ["Contig / Reference", "Length (bp)"],
                preview.refs.map((r) => [r.name, Number(r.length || 0).toLocaleString()]),
                "200px"
            );
            body.appendChild(refTbl);
        }
        if (Array.isArray(preview.header_lines) && preview.header_lines.length > 0) {
            const pre = document.createElement("pre");
            pre.style.cssText =
                "margin:0; padding:10px; max-height:180px; overflow:auto; border:1px solid #e2e8f0; border-radius:6px; background:#f8fafc; color:#334155; font-family:monospace; font-size:11px;";
            pre.textContent = preview.header_lines.join("\n");
            body.appendChild(pre);
        }
    } else if (preview.kind === "bigwig") {
        const statsGrid = document.createElement("div");
        statsGrid.style.cssText = "display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:8px;";
        const items = [
            ["Version", String(preview.version ?? "—")],
            ["Zoom Levels", String(preview.zoom_levels ?? 0)],
            ["Bases Covered", Number(preview.bases_covered || 0).toLocaleString()],
            ["Min Signal", preview.min ?? "—"],
            ["Mean Signal", preview.mean ?? "—"],
            ["Max Signal", preview.max ?? "—"],
            ["Std Dev", preview.std ?? "—"],
        ];
        for (const [k, v] of items) {
            const c = document.createElement("div");
            c.style.cssText = "padding:8px 10px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px;";
            c.innerHTML = `<div style="font-size:10px; font-weight:700; color:#64748b; text-transform:uppercase;">${escHtml(k)}</div><div style="font-size:12.5px; font-weight:700; color:#0f172a; margin-top:2px; font-family:monospace;">${escHtml(v)}</div>`;
            statsGrid.appendChild(c);
        }
        body.appendChild(statsGrid);
    } else if (preview.kind === "html") {
        const box = document.createElement("div");
        box.style.cssText = "padding:20px; text-align:center; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px;";
        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.textContent = "🌐 Open Interactive HTML Report in New Tab";
        openBtn.style.cssText =
            "background:#0f766e; color:#ffffff; border:none; border-radius:6px; padding:9px 16px; font-size:12.5px; font-weight:700; cursor:pointer;";
        openBtn.addEventListener("click", () => {
            if (preview.open_url) window.open(preview.open_url, "_blank", "noopener");
        });
        box.appendChild(openBtn);
        body.appendChild(box);
    } else if (preview.kind === "image") {
        const img = document.createElement("img");
        img.src = preview.url || "";
        img.alt = preview.filename || "Output Image";
        img.style.cssText = "max-width:100%; max-height:360px; object-fit:contain; align-self:center; border:1px solid #e2e8f0; border-radius:6px;";
        body.appendChild(img);
    } else if (preview.kind === "h5ad" && preview.metadata) {
        const m = preview.metadata;
        const grid = document.createElement("div");
        grid.style.cssText = "display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px;";
        for (const [k, v] of [
            ["Cells (obs)", Number(m.n_obs || 0).toLocaleString()],
            ["Genes (var)", Number(m.n_vars || 0).toLocaleString()],
            ["Obs Columns", (m.obs_cols || []).join(", ") || "—"],
            ["Embeddings (obsm)", (m.obsm || []).join(", ") || "—"],
            ["Layers", (m.layers || []).join(", ") || "—"],
            ["Uns Keys", (m.uns || []).join(", ") || "—"],
        ]) {
            const c = document.createElement("div");
            c.style.cssText = "padding:8px 10px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px;";
            c.innerHTML = `<div style="font-size:10px; font-weight:700; color:#64748b; text-transform:uppercase;">${escHtml(k)}</div><div style="font-size:12px; font-weight:600; color:#0f172a; margin-top:2px;">${escHtml(v)}</div>`;
            grid.appendChild(c);
        }
        body.appendChild(grid);
    } else {
        const msg = document.createElement("div");
        msg.style.cssText = "padding:16px; text-align:center; color:#475569; font-size:12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px;";
        msg.textContent = preview.message || `Output file (${preview.size_human || "binary"}). Use Download to inspect externally.`;
        body.appendChild(msg);
    }

    container.appendChild(body);
}

async function renderNodeResultView(container, node, state, options = {}) {
    const { forceFetch = false, onOpenPlot = null, onOpenLog = null } = options;
    if (!container) return;

    const nodeClass = node?.type || state?.summary?.node_class || "";
    const nodeId = node?.id !== undefined && node?.id !== null ? String(node.id) : "";
    const outDir = state?.summary?.output_dir || "";
    const isUnexecuted = !outDir && (!state?.hasOutput || state?.statusKind === "idle");
    if (isUnexecuted) {
        container.innerHTML = "";
        const emptyWrap = document.createElement("div");
        emptyWrap.style.cssText =
            "flex:1; min-width:0; min-height:0; overflow-y:auto; padding:28px 20px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:10px; box-sizing:border-box; background:#ffffff; text-align:center;";
        const msg = document.createElement("div");
        msg.style.cssText = "font-size:12.5px; font-weight:600; color:#475569;";
        msg.textContent = "This node has not been executed in the current workflow yet.";
        const sub = document.createElement("div");
        sub.style.cssText = "font-size:11.5px; color:#64748b;";
        sub.textContent = "Run the workflow to generate and inspect this tool's output files.";
        emptyWrap.append(msg, sub);
        container.appendChild(emptyWrap);
        return;
    }
    const cacheKey = `${nodeClass}|${nodeId}|${outDir}|${state?.statusKind || ""}`;

    if (forceFetch) {
        _nodeResultsCache.delete(cacheKey);
        _filePreviewCache.clear();
    }

    const renderFallback = (bannerText = "") => {
        container.innerHTML = "";
        const fbWrap = document.createElement("div");
        fbWrap.style.cssText =
            "flex:1; min-width:0; min-height:0; overflow-y:auto; padding:16px; display:flex; flex-direction:column; gap:10px; box-sizing:border-box; background:#ffffff;";
        if (bannerText) {
            const note = document.createElement("div");
            note.style.cssText =
                "padding:8px 12px; background:#fffbeb; border:1px solid #fde68a; border-radius:6px; font-size:11.5px; color:#92400e;";
            note.textContent = bannerText;
            fbWrap.appendChild(note);
        }
        const hl = Array.isArray(state?.summary?.analysis_lines) ? state.summary.analysis_lines : [];
        if (hl.length) {
            const box = document.createElement("div");
            box.style.cssText = "padding:10px 12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px;";
            box.innerHTML = `<div style="font-size:11.5px; font-weight:700; color:#334155; margin-bottom:6px;">Recorded Analysis Highlights</div>` +
                hl.map((ln) => `<div style="font-size:11.5px; font-family:monospace; color:#0f172a;">${escHtml(ln)}</div>`).join("");
            fbWrap.appendChild(box);
        }
        const outs = Array.isArray(state?.summary?.outputs) ? state.summary.outputs : [];
        if (outs.length) {
            const tbl = document.createElement("div");
            tbl.innerHTML = renderDataTableHTML(
                ["Output Port", "Sample", "Count", "Metric"],
                outs.map((o) => [o.port || "", o.sample || "", String(o.count ?? 1), o.metric || "—"])
            );
            fbWrap.appendChild(tbl);
        } else if (!hl.length && onOpenLog) {
            const empty = document.createElement("div");
            empty.style.cssText = "padding:20px; text-align:center; color:#64748b; font-size:12px;";
            empty.innerHTML = `No recorded output directory found yet. `;
            const logBtn = document.createElement("button");
            logBtn.type = "button";
            logBtn.textContent = "View Execution Log";
            logBtn.style.cssText = "background:#334155; color:#fff; border:none; border-radius:5px; padding:4px 10px; font-size:11.5px; cursor:pointer; margin-left:6px;";
            logBtn.addEventListener("click", onOpenLog);
            empty.appendChild(logBtn);
            fbWrap.appendChild(empty);
        }
        container.appendChild(fbWrap);
    };

    let data = _nodeResultsCache.get(cacheKey);
    if (!data) {
        container.innerHTML = `<div style="flex:1; padding:28px; text-align:center; color:#64748b; font-size:12px; align-self:center;">⏳ Loading tool output files from disk…</div>`;
        try {
            const qs = new URLSearchParams();
            qs.set("strict", "1");
            if (nodeClass) qs.set("node_class", nodeClass);
            if (nodeId) qs.set("node_id", nodeId);
            if (outDir) qs.set("output_dir", outDir);
            const resp = await api.fetchApi(`/comfybio/node_results?${qs.toString()}`);
            if (resp.status === 404) {
                renderFallback("Restart ComfyUI once to activate full file-level output inspection (/comfybio/node_results). Showing recorded node summary below:");
                return;
            }
            if (!resp.ok) {
                renderFallback(`Could not inspect tool output files (HTTP ${resp.status}). Showing recorded summary below:`);
                return;
            }
            data = await resp.json();
            _nodeResultsCache.set(cacheKey, data);
        } catch (_err) {
            renderFallback("Could not reach /comfybio/node_results. Showing recorded summary below:");
            return;
        }
    }

    container.innerHTML = "";
    const files = Array.isArray(data.files) ? data.files : [];

    // Right detail & preview pane (always rendered; paired with left Output Files pane when files exist)
    const detailPane = document.createElement("div");
    detailPane.style.cssText =
        "flex:1; min-width:0; min-height:0; display:flex; flex-direction:column; overflow-y:auto; padding:14px; gap:12px; background:#ffffff; box-sizing:border-box;";

    // 1) Top directory strip
    const dirBar = document.createElement("div");
    dirBar.style.cssText =
        "display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; padding:6px 10px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; flex-shrink:0;";
    const dirLeft = document.createElement("div");
    dirLeft.style.cssText = "font-size:11px; color:#475569; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width:calc(100% - 100px);";
    dirLeft.innerHTML = data.output_dir
        ? `📁 <span style="font-family:monospace; color:#0f172a; font-weight:600;">${escHtml(data.output_dir)}</span>`
        : `<span style="color:#64748b;">No output directory recorded yet for this node</span>`;
    const refreshBtn = document.createElement("button");
    refreshBtn.type = "button";
    refreshBtn.textContent = "↻ Refresh";
    refreshBtn.style.cssText =
        "background:#ffffff; color:#334155; border:1px solid #cbd5e1; border-radius:5px; padding:3px 9px; font-size:11px; font-weight:600; cursor:pointer;";
    refreshBtn.addEventListener("click", () => renderNodeResultView(container, node, state, { ...options, forceFetch: true }));
    dirBar.append(dirLeft, refreshBtn);
    detailPane.appendChild(dirBar);

    // 2) KPI Cards Strip
    if (Array.isArray(data.kpis) && data.kpis.length > 0) {
        const kpiRow = document.createElement("div");
        kpiRow.style.cssText = "display:grid; grid-template-columns:repeat(auto-fit, minmax(145px, 1fr)); gap:8px; flex-shrink:0;";
        const toneColor = { ok: "#15803d", info: "#0369a1", warn: "#b45309", neutral: "#0f172a" };
        for (const kpi of data.kpis) {
            const card = document.createElement("div");
            card.style.cssText = "padding:9px 11px; background:#ffffff; border:1px solid #e2e8f0; border-radius:6px; box-shadow:0 1px 2px rgba(15,23,42,0.03);";
            const col = toneColor[kpi.tone] || "#0f172a";
            card.innerHTML =
                `<div style="font-size:10px; font-weight:700; color:#64748b; text-transform:uppercase; letter-spacing:0.02em;">${escHtml(kpi.label)}</div>` +
                `<div style="font-size:15px; font-weight:800; color:${col}; margin-top:3px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${escHtml(kpi.value)}">${escHtml(kpi.value)}</div>`;
            kpiRow.appendChild(card);
        }
        detailPane.appendChild(kpiRow);
    }

    // 3) Structured Tool Result Tables
    if (Array.isArray(data.tables) && data.tables.length > 0) {
        for (const tbl of data.tables) {
            const sec = document.createElement("div");
            sec.style.cssText = "display:flex; flex-direction:column; gap:5px; flex-shrink:0;";
            const h = document.createElement("div");
            h.style.cssText = "font-size:12px; font-weight:700; color:#1e293b;";
            h.textContent = tbl.title || "Tool Results";
            const body = document.createElement("div");
            body.innerHTML = renderDataTableHTML(tbl.columns, tbl.rows, "240px");
            sec.append(h, body);
            detailPane.appendChild(sec);
        }
    }

    // 4) Quick Plots Strip (opens interactive Plots tab)
    const prevs = Array.isArray(state?.previews) ? state.previews : [];
    if (prevs.length > 0 && onOpenPlot) {
        const pSec = document.createElement("div");
        pSec.style.cssText = "display:flex; flex-direction:column; gap:6px; flex-shrink:0;";
        const pHdr = document.createElement("div");
        pHdr.style.cssText = "font-size:12px; font-weight:700; color:#1e293b;";
        pHdr.textContent = `📊 Generated Plots (${prevs.length})`;
        const strip = document.createElement("div");
        strip.style.cssText = "display:flex; gap:8px; overflow-x:auto; padding-bottom:2px;";
        const tok = Date.now();
        prevs.forEach((item, idx) => {
            const pCard = document.createElement("button");
            pCard.type = "button";
            pCard.style.cssText =
                "flex-shrink:0; width:158px; padding:6px; background:#ffffff; border:1px solid #cbd5e1; border-radius:6px; cursor:pointer; display:flex; flex-direction:column; gap:4px; text-align:left;";
            const t = document.createElement("div");
            t.style.cssText = "font-size:10.5px; font-weight:600; color:#1e293b; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; width:100%;";
            t.textContent = item.title || item.filename || `Plot ${idx + 1}`;
            const im = document.createElement("img");
            im.src = withCacheBust(buildPreviewRenderUrl(item, false), tok);
            im.style.cssText = "width:100%; height:84px; object-fit:contain; background:#ffffff;";
            pCard.append(t, im);
            pCard.addEventListener("click", () => onOpenPlot(idx));
            strip.appendChild(pCard);
        });
        pSec.append(pHdr, strip);
        detailPane.appendChild(pSec);
    }

    if (!files.length) {
        if (!data.tables?.length) {
            renderFallback("");
            return;
        }
        container.appendChild(detailPane);
        return;
    }

    // 5) Left Vertical Output Files Pane + Right Inline Viewer
    const filesPane = document.createElement("div");
    filesPane.style.cssText =
        "width:276px; flex-shrink:0; display:flex; flex-direction:column; border-right:1px solid #e2e8f0; background:#f8fafc; overflow:hidden; box-sizing:border-box;";

    const filesTop = document.createElement("div");
    filesTop.style.cssText =
        "padding:10px 10px 8px 10px; border-bottom:1px solid #e2e8f0; display:flex; flex-direction:column; gap:7px; flex-shrink:0;";

    const filesHdrRow = document.createElement("div");
    filesHdrRow.style.cssText = "display:flex; align-items:center; justify-content:space-between; gap:6px;";
    const fileHdr = document.createElement("span");
    fileHdr.style.cssText = "font-size:12px; font-weight:700; color:#0f172a;";
    fileHdr.textContent = `📂 Output Files (${files.length})`;
    const refreshSmallBtn = document.createElement("button");
    refreshSmallBtn.type = "button";
    refreshSmallBtn.textContent = "↻";
    refreshSmallBtn.title = "Refresh file list";
    refreshSmallBtn.style.cssText =
        "background:#ffffff; color:#475569; border:1px solid #cbd5e1; border-radius:4px; padding:1px 6px; font-size:11px; font-weight:700; cursor:pointer;";
    refreshSmallBtn.addEventListener("click", () =>
        renderNodeResultView(container, node, state, { ...options, forceFetch: true })
    );
    filesHdrRow.append(fileHdr, refreshSmallBtn);

    const fileSearch = document.createElement("input");
    fileSearch.type = "search";
    fileSearch.placeholder = "Filter files…";
    fileSearch.style.cssText =
        "width:100%; font-size:11px; padding:4px 8px; border:1px solid #cbd5e1; border-radius:5px; background:#ffffff; color:#0f172a; box-sizing:border-box;";
    stopCanvasEvents(fileSearch);

    filesTop.append(filesHdrRow, fileSearch);

    const fileListEl = document.createElement("div");
    fileListEl.style.cssText =
        "flex:1; min-height:0; overflow-y:auto; padding:8px; display:flex; flex-direction:column; gap:4px;";
    filesPane.append(filesTop, fileListEl);

    const viewerCard = document.createElement("div");
    viewerCard.style.cssText =
        "border:1px solid #cbd5e1; border-radius:6px; overflow:hidden; background:#ffffff; flex-shrink:0;";
    detailPane.appendChild(viewerCard);

    container.append(filesPane, detailPane);

    let activePath = data.default_file?.path || files[0].path;
    const rowMap = new Map();

    const highlightActiveFile = () => {
        for (const [p, ref] of rowMap.entries()) {
            const on = p === activePath;
            ref.row.style.background = on ? "#e0f2fe" : "#ffffff";
            ref.row.style.borderColor = on ? "#0284c7" : "#e2e8f0";
            ref.lbl.style.color = on ? "#0369a1" : "#0f172a";
        }
    };

    const selectFile = async (entry, fromUserClick = false) => {
        activePath = entry.path;
        highlightActiveFile();
        if (fromUserClick) {
            setTimeout(() => viewerCard.scrollIntoView({ behavior: "smooth", block: "nearest" }), 0);
        }
        if (entry.path === data.default_file?.path && data.default_preview) {
            renderFilePreviewPanel(viewerCard, data.default_preview, entry);
            return;
        }
        const cached = _filePreviewCache.get(entry.path);
        if (cached) {
            renderFilePreviewPanel(viewerCard, cached, entry);
            return;
        }
        viewerCard.innerHTML = `<div style="padding:18px; text-align:center; color:#64748b; font-size:12px;">⏳ Loading ${escHtml(entry.rel_path)}…</div>`;
        try {
            const resp = await api.fetchApi(`/comfybio/file_preview?path=${encodeURIComponent(entry.path)}`);
            if (!resp.ok) {
                renderFilePreviewPanel(viewerCard, { filename: entry.name, error: `HTTP ${resp.status}` }, entry);
                return;
            }
            const pv = await resp.json();
            _filePreviewCache.set(entry.path, pv);
            if (activePath === entry.path) {
                renderFilePreviewPanel(viewerCard, pv, entry);
            }
        } catch (err) {
            renderFilePreviewPanel(viewerCard, { filename: entry.name, error: String(err?.message || err) }, entry);
        }
    };

    const renderFileList = (query = "") => {
        const q = query.trim().toLowerCase();
        const visibleFiles = q
            ? files.filter(
                  (f) =>
                      f.rel_path.toLowerCase().includes(q) ||
                      f.name.toLowerCase().includes(q) ||
                      String(f.category || "").toLowerCase().includes(q)
              )
            : files;
        rowMap.clear();
        fileListEl.innerHTML = "";

        if (!visibleFiles.length) {
            const empty = document.createElement("div");
            empty.style.cssText = "padding:14px 8px; text-align:center; font-size:11px; color:#64748b;";
            empty.textContent = "No matching files";
            fileListEl.appendChild(empty);
            return;
        }

        for (const entry of visibleFiles) {
            const row = document.createElement("button");
            row.type = "button";
            row.style.cssText =
                "width:100%; text-align:left; padding:7px 9px; border-radius:6px; border:1px solid #e2e8f0; background:#ffffff; cursor:pointer; display:flex; flex-direction:column; gap:3px; box-sizing:border-box;";

            const topRow = document.createElement("div");
            topRow.style.cssText =
                "display:flex; align-items:center; justify-content:space-between; gap:6px; width:100%; min-width:0;";

            const lbl = document.createElement("span");
            lbl.textContent = `${getFileCategoryIcon(entry.category)} ${entry.rel_path}`;
            lbl.style.cssText =
                "flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-family:monospace; font-size:11px; font-weight:600; color:#0f172a;";
            lbl.title = `${entry.rel_path} (${entry.size_human})`;
            topRow.appendChild(lbl);

            if (entry.download_url) {
                const dlA = document.createElement("a");
                dlA.href = entry.download_url;
                dlA.download = entry.name || "download";
                dlA.textContent = "⬇";
                dlA.title = `Download ${entry.name}`;
                dlA.style.cssText =
                    "flex-shrink:0; font-size:11px; font-weight:700; color:#0284c7; text-decoration:none; padding:0 3px; border-radius:3px;";
                const halt = (ev) => ev.stopPropagation();
                dlA.addEventListener("pointerdown", halt);
                dlA.addEventListener("mousedown", halt);
                dlA.addEventListener("click", halt);
                topRow.appendChild(dlA);
            }

            const subRow = document.createElement("div");
            subRow.style.cssText =
                "display:flex; align-items:center; gap:6px; flex-wrap:wrap; font-size:10px; color:#64748b;";
            const metaTxt = document.createElement("span");
            metaTxt.textContent = entry.metric ? `${entry.size_human} · ${entry.metric}` : entry.size_human;
            subRow.appendChild(metaTxt);

            if (entry.category) {
                const catPill = document.createElement("span");
                catPill.textContent = entry.category;
                catPill.style.cssText =
                    "background:#e2e8f0; color:#475569; border-radius:3px; padding:0 5px; font-size:9.5px; font-weight:600; text-transform:uppercase;";
                subRow.appendChild(catPill);
            }

            row.append(topRow, subRow);
            row.addEventListener("click", () => selectFile(entry, true));
            rowMap.set(entry.path, { row, lbl });
            fileListEl.appendChild(row);
        }
        highlightActiveFile();
    };

    fileSearch.addEventListener("input", () => renderFileList(fileSearch.value));
    renderFileList("");

    const initialEntry = files.find((f) => f.path === activePath) || files[0];
    if (initialEntry) {
        if (initialEntry.path === data.default_file?.path && data.default_preview) {
            renderFilePreviewPanel(viewerCard, data.default_preview, initialEntry);
        } else {
            selectFile(initialEntry, false);
        }
    }
}

function openNodeResultModal(initialNode = null, initialState = null, initialTab = "overview") {
    if (_activeNodeModal) _activeNodeModal.close();
    ensureSliderStyles();

    let selectedNode = initialNode;
    let selectedState = selectedNode?._resultState || initialState || null;
    let viewMode =
        !initialTab || initialTab === "overview" || !selectedNode || !selectedState
            ? "overview"
            : "node";
    let nodeTab =
        initialTab === "log" || initialTab === "plot" || initialTab === "result"
            ? initialTab
            : selectedState?.statusKind === "running" || selectedState?.isErr
            ? "log"
            : "result";
    let sidebarFilter = "all";

    const overlay = document.createElement("div");
    overlay.style.cssText = `
        position:fixed; inset:0; z-index:99999;
        background:rgba(15,23,42,0.84);
        display:flex; flex-direction:column; align-items:center; justify-content:center;
        padding:18px; gap:10px; box-sizing:border-box;
        font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
    `;

    const header = document.createElement("div");
    header.style.cssText = `
        width:min(96vw, 1360px); display:flex; align-items:center; gap:8px; flex-wrap:wrap;
        padding:10px 14px; background:#1e293b; color:#f8fafc;
        border-radius:8px; border:1px solid #334155; box-sizing:border-box;
    `;

    const titleEl = document.createElement("span");
    titleEl.style.cssText =
        "font-size:14px; font-weight:700; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width:360px;";

    const modalBadges = document.createElement("span");
    modalBadges.style.cssText = "display:inline-flex; gap:5px; align-items:center;";

    const spacer = document.createElement("span");
    spacer.style.flex = "1";

    const mkModalBtn = (label, bg = "#334155") => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = label;
        btn.style.cssText = `
            background:${bg}; color:#f8fafc; border:1px solid #475569;
            border-radius:6px; padding:5px 10px; font-size:12px; font-weight:600;
            cursor:pointer; white-space:nowrap;
        `;
        return btn;
    };

    const tabResultBtn = mkModalBtn("📄 Tool Output");
    const tabPlotBtn = mkModalBtn("📊 Plots");
    const tabLogBtn = mkModalBtn("🧾 Log");

    const prevBtn = mkModalBtn("◀");
    const countEl = document.createElement("span");
    countEl.style.cssText = "font-size:12px; color:#cbd5e1; white-space:nowrap;";
    const nextBtn = mkModalBtn("▶");
    const dlBtn = mkModalBtn("⬇ Download", "#0284c7");
    const htmlBtn = mkModalBtn("🌐 HTML", "#0f766e");
    const copyBtn = mkModalBtn("📋 Copy");
    const mqRefreshBtn = mkModalBtn("↻ Refresh");
    const mqCsvBtn = mkModalBtn("⬇ Export CSV");
    const mqHtmlBtn = mkModalBtn("🌐 MultiQC HTML", "#0284c7");
    const closeBtn = mkModalBtn("✕", "#475569");

    header.append(
        titleEl,
        modalBadges,
        tabResultBtn,
        tabPlotBtn,
        tabLogBtn,
        spacer,
        prevBtn,
        countEl,
        nextBtn,
        dlBtn,
        copyBtn,
        htmlBtn,
        mqRefreshBtn,
        mqCsvBtn,
        mqHtmlBtn,
        closeBtn
    );

    const card = document.createElement("div");
    card.style.cssText = `
        width:min(96vw, 1360px); height:min(86vh, 820px); background:#ffffff;
        border-radius:8px; box-shadow:0 24px 60px rgba(0,0,0,0.45);
        display:flex; flex-direction:column; overflow:hidden; box-sizing:border-box;
    `;

    // Top horizontal pipeline navigation bar
    const pipelineBar = document.createElement("div");
    pipelineBar.style.cssText = `
        width:100%; max-width:100%; min-width:0; overflow:hidden;
        flex-shrink:0; display:flex; align-items:center; gap:8px;
        padding:8px 12px; background:#f8fafc; border-bottom:1px solid #e2e8f0;
        box-sizing:border-box;
    `;

    const sideTop = document.createElement("div");
    sideTop.style.cssText =
        "display:flex; align-items:center; gap:6px; flex-shrink:0;";

    const overviewBtn = document.createElement("button");
    overviewBtn.type = "button";
    overviewBtn.style.cssText = `
        text-align:left; padding:6px 10px; border-radius:6px;
        border:1px solid #cbd5e1; background:#ffffff; color:#0f172a;
        font-size:12px; font-weight:700; cursor:pointer;
        display:inline-flex; align-items:center; gap:8px; white-space:nowrap;
    `;

    const filterRow = document.createElement("div");
    filterRow.style.cssText = "display:inline-flex; gap:3px;";
    const mkFilterBtn = (key, label) => {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = label;
        b.dataset.filter = key;
        b.style.cssText = `
            padding:4px 7px; border-radius:4px; border:1px solid #cbd5e1;
            background:#ffffff; color:#475569; font-size:10.5px; font-weight:600; cursor:pointer; white-space:nowrap;
        `;
        b.addEventListener("click", () => {
            sidebarFilter = key;
            renderSidebar();
        });
        return b;
    };
    const fAllBtn = mkFilterBtn("all", "All");
    const fDoneBtn = mkFilterBtn("done", "Done");
    const fPlotsBtn = mkFilterBtn("plots", "Plots");
    filterRow.append(fAllBtn, fDoneBtn, fPlotsBtn);

    const pipeDivider = document.createElement("div");
    pipeDivider.style.cssText = "width:1px; height:24px; background:#cbd5e1; flex-shrink:0;";

    sideTop.append(overviewBtn, filterRow, pipeDivider);

    const pipeTrackWrap = document.createElement("div");
    pipeTrackWrap.style.cssText =
        "flex:1; min-width:0; display:flex; align-items:center; gap:5px; overflow:hidden;";

    const mkPipeArrow = (lbl, dir, tip) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = lbl;
        btn.title = tip;
        btn.style.cssText = `
            width:26px; height:26px; border-radius:6px; border:1px solid #cbd5e1;
            background:#ffffff; color:#334155; font-size:11px; font-weight:700;
            display:none; align-items:center; justify-content:center; flex-shrink:0;
            cursor:pointer; padding:0; box-shadow:0 1px 2px rgba(15,23,42,0.06);
        `;
        btn.addEventListener("click", () => {
            const step = Math.max(220, Math.floor(nodeListEl.clientWidth * 0.65));
            nodeListEl.scrollBy({ left: dir * step, behavior: "smooth" });
        });
        return btn;
    };

    const pipeLeftBtn = mkPipeArrow("◀", -1, "Scroll pipeline left");
    const pipeRightBtn = mkPipeArrow("▶", 1, "Scroll pipeline right");

    const nodeListEl = document.createElement("div");
    nodeListEl.className = "comfybio-pipe-track";
    nodeListEl.style.cssText =
        "flex:1; min-width:0; display:flex; flex-direction:row; align-items:center; gap:4px; overflow-x:auto; overflow-y:hidden; padding:2px 0; box-sizing:border-box;";

    function updatePipeArrows() {
        const maxScroll = Math.max(0, nodeListEl.scrollWidth - nodeListEl.clientWidth);
        if (maxScroll <= 2) {
            pipeLeftBtn.style.display = "none";
            pipeRightBtn.style.display = "none";
            return;
        }
        pipeLeftBtn.style.display = "inline-flex";
        pipeRightBtn.style.display = "inline-flex";
        const atLeft = nodeListEl.scrollLeft <= 1;
        const atRight = nodeListEl.scrollLeft >= maxScroll - 1;
        pipeLeftBtn.disabled = atLeft;
        pipeLeftBtn.style.opacity = atLeft ? "0.35" : "1";
        pipeLeftBtn.style.cursor = atLeft ? "default" : "pointer";
        pipeRightBtn.disabled = atRight;
        pipeRightBtn.style.opacity = atRight ? "0.35" : "1";
        pipeRightBtn.style.cursor = atRight ? "default" : "pointer";
    }

    nodeListEl.addEventListener(
        "wheel",
        (e) => {
            e.stopPropagation();
            if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
                nodeListEl.scrollLeft += e.deltaY;
                e.preventDefault();
                updatePipeArrows();
            }
        },
        { passive: false }
    );
    nodeListEl.addEventListener("scroll", updatePipeArrows);
    pipeTrackWrap.append(pipeLeftBtn, nodeListEl, pipeRightBtn);
    pipelineBar.append(sideTop, pipeTrackWrap);

    // Main content pane below the horizontal pipeline bar
    const rightPane = document.createElement("div");
    rightPane.style.cssText = "flex:1; min-width:0; min-height:0; display:flex; flex-direction:column; overflow:hidden; background:#ffffff;";

    const overviewStage = document.createElement("div");
    overviewStage.style.cssText = "flex:1; min-height:0; display:none; flex-direction:column; padding:14px; gap:8px; overflow:auto; box-sizing:border-box;";
    const mqStatus = document.createElement("div");
    mqStatus.style.cssText = "font-size:11.5px; color:#475569; flex-shrink:0;";
    const mqTableWrap = document.createElement("div");
    mqTableWrap.style.cssText = "border:1px solid #e2e8f0; border-radius:6px; overflow-x:auto; flex-shrink:0;";
    const galleryWrap = document.createElement("div");
    overviewStage.append(mqStatus, mqTableWrap, galleryWrap);

    const resultStage = document.createElement("div");
    resultStage.style.cssText = "flex:1; min-height:0; display:none; flex-direction:row; overflow:hidden; background:#ffffff;";

    const plotStage = document.createElement("div");
    plotStage.style.cssText = `
        flex:1; min-height:0; display:none; flex-direction:column; align-items:center; justify-content:center;
        padding:12px; background:#ffffff; box-sizing:border-box;
    `;
    const plotCaption = document.createElement("div");
    plotCaption.style.cssText = "font-size:12px; font-weight:600; color:#475569; margin-bottom:6px; text-align:center;";
    const imgEl = document.createElement("img");
    imgEl.style.cssText = "max-width:100%; max-height:calc(100% - 26px); object-fit:contain; display:block;";
    plotStage.append(plotCaption, imgEl);

    const ctrlWrap = document.createElement("div");
    ctrlWrap.style.cssText = "display:none; flex-shrink:0;";

    const logPre = document.createElement("pre");
    logPre.style.cssText = `
        flex:1; min-height:0; display:none; margin:0; padding:14px 18px;
        box-sizing:border-box; overflow:auto;
        font-family:'Consolas','Menlo',monospace; font-size:12px; line-height:1.58;
        color:#1e293b; background:#f8fafc; white-space:pre-wrap; word-break:break-word;
    `;

    rightPane.append(overviewStage, resultStage, plotStage, ctrlWrap, logPre);
    card.append(pipelineBar, rightPane);
    overlay.append(header, card);

    function styleModalTab(btn, active) {
        btn.style.background = active ? "#0284c7" : "#334155";
        btn.style.borderColor = active ? "#38bdf8" : "#475569";
    }

    function reloadCurrentPlot() {
        const cur = selectedState?.previews?.[selectedState.previewIdx];
        if (!cur) return;
        loadPreviewImage(imgEl, withCacheBust(buildPreviewRenderUrl(cur, false), Date.now()));
    }

    function selectNode(n, targetTab = null, targetIdx = null) {
        if (!n?._resultState) return;
        selectedNode = n;
        selectedState = n._resultState;
        if (typeof targetIdx === "number") {
            selectedState.previewIdx = Math.max(0, Math.min(selectedState.previews.length - 1, targetIdx));
        }
        viewMode = "node";
        nodeTab =
            targetTab ||
            (selectedState.statusKind === "running" || selectedState.isErr ? "log" : "result");
        renderAll(true);
    }

    function renderSidebar() {
        const nodes = getPipelineNodes();
        const sampCount = (_multiqcData?.rows || []).length;
        const ovActive = viewMode === "overview";
        overviewBtn.style.background = ovActive ? "#e0f2fe" : "#ffffff";
        overviewBtn.style.borderColor = ovActive ? "#0284c7" : "#cbd5e1";
        overviewBtn.style.color = ovActive ? "#0369a1" : "#0f172a";
        overviewBtn.innerHTML = `<span>📑 All Results</span><span style="font-size:10.5px; color:#64748b;">${sampCount ? `${sampCount} samples` : `${nodes.length} nodes`}</span>`;

        for (const btn of [fAllBtn, fDoneBtn, fPlotsBtn]) {
            const active = sidebarFilter === btn.dataset.filter;
            btn.style.background = active ? "#0284c7" : "#ffffff";
            btn.style.color = active ? "#ffffff" : "#475569";
            btn.style.borderColor = active ? "#0284c7" : "#cbd5e1";
        }

        const prevScroll = nodeListEl.scrollLeft;
        nodeListEl.innerHTML = "";
        const filtered = nodes.filter((n) => {
            const st = n._resultState;
            if (sidebarFilter === "done") return st.hasOutput;
            if (sidebarFilter === "plots") return st.previews.length > 0;
            return true;
        });

        if (!filtered.length) {
            const empty = document.createElement("div");
            empty.style.cssText = "padding:4px 10px; font-size:11px; color:#64748b; white-space:nowrap;";
            empty.textContent = "No matching pipeline steps";
            nodeListEl.appendChild(empty);
            updatePipeArrows();
            return;
        }

        filtered.forEach((n, idx) => {
            if (idx > 0) {
                const arrow = document.createElement("span");
                arrow.textContent = "›";
                arrow.style.cssText = "color:#94a3b8; font-size:13px; flex-shrink:0; user-select:none; line-height:1;";
                nodeListEl.appendChild(arrow);
            }

            const st = n._resultState;
            const active = viewMode === "node" && n === selectedNode;
            const row = document.createElement("button");
            row.type = "button";
            const fullTitle = n.title || n.type || "Node";
            row.title = fullTitle;
            row.style.cssText = `
                flex-shrink:0; padding:5px 10px; border-radius:6px;
                border:1px solid ${active ? "#0284c7" : "#cbd5e1"};
                background:${active ? "#e0f2fe" : "#ffffff"};
                cursor:pointer; display:inline-flex; align-items:center; gap:5px;
                font-size:11.5px; color:#1e293b; box-sizing:border-box; white-space:nowrap;
            `;

            const icon =
                st.statusKind === "running"
                    ? "⏳"
                    : st.statusKind === "err"
                    ? "❌"
                    : st.statusKind === "cached"
                    ? "⚡"
                    : st.statusKind === "ok"
                    ? "✅"
                    : "○";
            const icEl = document.createElement("span");
            icEl.textContent = icon;
            icEl.style.cssText = "flex-shrink:0; font-size:11px;";

            const nameEl = document.createElement("span");
            nameEl.textContent = fullTitle;
            nameEl.style.cssText = `
                max-width:170px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
                font-weight:${active ? "700" : "500"}; color:${active ? "#0369a1" : st.hasOutput ? "#0f172a" : "#64748b"};
            `;
            row.append(icEl, nameEl);

            if (st.previews.length > 0) {
                const pTag = document.createElement("span");
                pTag.textContent = "📊";
                pTag.style.cssText = "font-size:10px; flex-shrink:0;";
                row.appendChild(pTag);
            }
            if (typeof st.summary?.duration_s === "number") {
                const dTag = document.createElement("span");
                dTag.textContent = `${st.summary.duration_s.toFixed(1)}s`;
                dTag.style.cssText = "font-size:10px; color:#64748b; font-family:monospace; flex-shrink:0;";
                row.appendChild(dTag);
            }

            row.addEventListener("click", () => selectNode(n));
            nodeListEl.appendChild(row);
            if (active && typeof row.scrollIntoView === "function" && prevScroll === 0) {
                setTimeout(() => {
                    row.scrollIntoView({ inline: "nearest", block: "nearest" });
                    updatePipeArrows();
                }, 0);
            }
        });
        if (prevScroll > 0) nodeListEl.scrollLeft = prevScroll;
        if (typeof requestAnimationFrame === "function") {
            requestAnimationFrame(updatePipeArrows);
        } else {
            updatePipeArrows();
        }
    }

    function renderBadges() {
        modalBadges.innerHTML = "";
        const pill = (lbl, bg) => {
            const s = document.createElement("span");
            s.textContent = lbl;
            s.style.cssText = `background:${bg}; color:#fff; border-radius:4px; padding:2px 7px; font-size:10.5px; font-weight:700; white-space:nowrap;`;
            return s;
        };

        if (viewMode === "overview") {
            const nodes = getPipelineNodes();
            const okN = nodes.filter((n) => n._resultState.statusKind === "ok" || n._resultState.statusKind === "cached").length;
            const runN = nodes.filter((n) => n._resultState.statusKind === "running").length;
            const errN = nodes.filter((n) => n._resultState.statusKind === "err").length;
            if (okN) modalBadges.appendChild(pill(`✅ ${okN}/${nodes.length}`, "#15803d"));
            if (runN) modalBadges.appendChild(pill(`⏳ ${runN} running`, "#0284c7"));
            if (errN) modalBadges.appendChild(pill(`❌ ${errN} error`, "#dc2626"));
            const nSamp = (_multiqcData?.rows || []).length;
            if (nSamp) modalBadges.appendChild(pill(`${nSamp} samples`, "#6d28d9"));
            return;
        }

        if (!selectedState) return;
        if (selectedState.statusKind === "running") modalBadges.appendChild(pill("⏳ RUN", "#0284c7"));
        else if (selectedState.statusKind === "err") modalBadges.appendChild(pill("❌ ERR", "#dc2626"));
        else if (selectedState.statusKind === "cached") modalBadges.appendChild(pill("⚡ CACHED", "#0369a1"));
        else if (selectedState.hasOutput) modalBadges.appendChild(pill("✅ OK", "#15803d"));

        if (typeof selectedState.summary?.duration_s === "number") {
            modalBadges.appendChild(pill(`${selectedState.summary.duration_s.toFixed(2)}s`, "#475569"));
        }
        if (typeof selectedState.summary?.sample_count === "number" && selectedState.summary.sample_count > 0) {
            const unit = selectedState.summary.sample_count === 1 ? "sample" : "samples";
            modalBadges.appendChild(pill(`${selectedState.summary.sample_count} ${unit}`, "#6d28d9"));
        }
    }

    async function renderOverviewData(forceFetch = false) {
        const scope = getActiveWorkflowScope();
        const curData =
            _multiqcScopeKey === scope.scopeKey && _multiqcData
                ? _multiqcData
                : { columns: [], rows: [], stages: [] };
        mqTableWrap.innerHTML = renderMultiqcTableHTML(curData, false);
        mqStatus.textContent = (curData.scan_dirs || []).length
            ? `Scanned ${(curData.scan_dirs || []).length} output directories · ${(curData.rows || []).length} samples`
            : "Loading workflow MultiQC summary…";
        mqHtmlBtn.textContent = curData.existing_html_url ? "🌐 Open / Re-run MultiQC HTML" : "🌐 Generate MultiQC HTML";
        renderAllPlotsGallery(galleryWrap, getPipelineNodes(), (n, idx) => selectNode(n, "plot", idx));

        const fresh = await fetchMultiqcSummary(forceFetch);
        if (fresh && _activeNodeModal?.overlay === overlay && viewMode === "overview") {
            mqTableWrap.innerHTML = renderMultiqcTableHTML(fresh, false);
            mqStatus.textContent = (fresh.scan_dirs || []).length
                ? `Scanned ${(fresh.scan_dirs || []).length} output directories · ${(fresh.rows || []).length} samples`
                : "No outputs scanned yet";
            mqStatus.style.color = "#475569";
            mqHtmlBtn.textContent = fresh.existing_html_url ? "🌐 Open / Re-run MultiQC HTML" : "🌐 Generate MultiQC HTML";
            renderBadges();
            renderSidebar();
        }
    }

    let _ctrlItem = null;
    function renderAll(forcePlotReload = true) {
        renderSidebar();
        renderBadges();

        const isOv = viewMode === "overview";
        const hasPlots = !isOv && (selectedState?.previews?.length || 0) > 0;
        const hasHtml = !isOv && (selectedState?.htmlReports?.length || 0) > 0;
        if (!isOv && nodeTab === "plot" && !hasPlots) nodeTab = "result";

        const isPlot = !isOv && nodeTab === "plot" && hasPlots;
        const isLog = !isOv && nodeTab === "log";
        const isResult = !isOv && !isPlot && !isLog;
        const multi = isPlot && selectedState.previews.length > 1;

        titleEl.textContent = isOv
            ? "📑 All Results & MultiQC Overview"
            : selectedNode?.title || selectedNode?.type || "Node Result";

        tabResultBtn.style.display = !isOv ? "inline-block" : "none";
        tabPlotBtn.style.display = !isOv && hasPlots ? "inline-block" : "none";
        tabLogBtn.style.display = !isOv ? "inline-block" : "none";
        styleModalTab(tabResultBtn, isResult);
        styleModalTab(tabPlotBtn, isPlot);
        styleModalTab(tabLogBtn, isLog);

        prevBtn.style.display = multi ? "inline-block" : "none";
        countEl.style.display = multi ? "inline-block" : "none";
        nextBtn.style.display = multi ? "inline-block" : "none";
        dlBtn.style.display = isPlot ? "inline-block" : "none";
        copyBtn.style.display = isLog ? "inline-block" : "none";
        htmlBtn.style.display = !isOv && hasHtml ? "inline-block" : "none";
        if (hasHtml) {
            htmlBtn.textContent = selectedState.htmlReports.length > 1 ? `🌐 HTML (${selectedState.htmlReports.length})` : "🌐 HTML";
            htmlBtn.title = selectedState.htmlReports.map((r) => r.title || r.path).join("\n");
        }
        mqRefreshBtn.style.display = isOv ? "inline-block" : "none";
        mqCsvBtn.style.display = isOv ? "inline-block" : "none";
        mqHtmlBtn.style.display = isOv ? "inline-block" : "none";

        overviewStage.style.display = isOv ? "flex" : "none";
        resultStage.style.display = isResult ? "flex" : "none";
        plotStage.style.display = isPlot ? "flex" : "none";
        logPre.style.display = isLog ? "block" : "none";

        if (isOv) {
            ctrlWrap.style.display = "none";
            _ctrlItem = null;
            renderOverviewData(false);
        } else if (isResult) {
            ctrlWrap.style.display = "none";
            _ctrlItem = null;
            renderNodeResultView(resultStage, selectedNode, selectedState, {
                forceFetch: false,
                onOpenPlot: (idx) => selectNode(selectedNode, "plot", idx),
                onOpenLog: () => {
                    nodeTab = "log";
                    renderAll(false);
                },
            });
        } else if (isPlot) {
            selectedState.previewIdx = Math.max(0, Math.min(selectedState.previews.length - 1, selectedState.previewIdx));
            const cur = selectedState.previews[selectedState.previewIdx];
            plotCaption.textContent = cur?.title || cur?.filename || "Plot";
            countEl.textContent = `${selectedState.previewIdx + 1} / ${selectedState.previews.length}`;
            imgEl.alt = cur?.title || "Preview";
            if (forcePlotReload) reloadCurrentPlot();
            if (_ctrlItem !== cur) {
                ctrlWrap.innerHTML = "";
                const strip = buildInteractiveControlStrip(cur, reloadCurrentPlot, true);
                if (strip) {
                    strip.style.width = "100%";
                    strip.style.maxWidth = "100%";
                    strip.style.borderRadius = "0";
                    strip.style.borderLeft = "none";
                    strip.style.borderRight = "none";
                    ctrlWrap.appendChild(strip);
                    ctrlWrap.style.display = "block";
                } else {
                    ctrlWrap.style.display = "none";
                }
                _ctrlItem = cur;
            }
        } else {
            ctrlWrap.style.display = "none";
            _ctrlItem = null;
        }

        if (isLog && selectedState) {
            const bodyText =
                selectedState.statusKind === "running"
                    ? (selectedState.progressText || selectedState.text || "")
                    : (selectedState.text || selectedState.progressText || "");
            logPre.innerHTML = bodyText
                ? textToColoredHTML(bodyText)
                : `<span style="color:#94a3b8">⏳ Waiting for execution…</span>`;
            if (selectedState.statusKind === "running") {
                logPre.scrollTop = logPre.scrollHeight;
            }
        }
    }

    function close() {
        document.removeEventListener("keydown", onKey);
        window.removeEventListener("resize", updatePipeArrows);
        overlay.remove();
        if (_activeNodeModal?.overlay === overlay) {
            _activeNodeModal = null;
        }
    }

    function onKey(ev) {
        if (ev.key === "Escape") {
            close();
        } else if (viewMode === "node" && nodeTab === "plot" && (selectedState?.previews?.length || 0) > 1) {
            if (ev.key === "ArrowLeft") {
                selectedState.previewIdx = (selectedState.previewIdx - 1 + selectedState.previews.length) % selectedState.previews.length;
                renderAll(true);
            } else if (ev.key === "ArrowRight") {
                selectedState.previewIdx = (selectedState.previewIdx + 1) % selectedState.previews.length;
                renderAll(true);
            }
        }
    }

    overviewBtn.addEventListener("click", () => {
        viewMode = "overview";
        renderAll(true);
        renderOverviewData(true);
    });
    tabResultBtn.addEventListener("click", () => {
        if (selectedNode && selectedState) {
            viewMode = "node";
            nodeTab = "result";
            renderAll(true);
        }
    });
    tabPlotBtn.addEventListener("click", () => {
        if (selectedState?.previews?.length > 0) {
            viewMode = "node";
            nodeTab = "plot";
            renderAll(true);
        }
    });
    tabLogBtn.addEventListener("click", () => {
        viewMode = "node";
        nodeTab = "log";
        renderAll(true);
    });
    prevBtn.addEventListener("click", () => {
        if ((selectedState?.previews?.length || 0) > 1) {
            selectedState.previewIdx = (selectedState.previewIdx - 1 + selectedState.previews.length) % selectedState.previews.length;
            renderAll(true);
        }
    });
    nextBtn.addEventListener("click", () => {
        if ((selectedState?.previews?.length || 0) > 1) {
            selectedState.previewIdx = (selectedState.previewIdx + 1) % selectedState.previews.length;
            renderAll(true);
        }
    });
    dlBtn.addEventListener("click", () => {
        const cur = selectedState?.previews?.[selectedState.previewIdx];
        if (cur) triggerImageDownload(cur);
    });
    htmlBtn.addEventListener("click", () => {
        if (selectedState?.htmlReports?.[0]?.url) {
            window.open(selectedState.htmlReports[0].url, "_blank", "noopener");
        }
    });
    copyBtn.addEventListener("click", async () => {
        const raw = selectedState?.text || selectedState?.progressText || "";
        if (!raw) return;
        try {
            await navigator.clipboard.writeText(raw);
            copyBtn.textContent = "✓ Copied";
            setTimeout(() => {
                copyBtn.textContent = "📋 Copy";
            }, 1200);
        } catch (_err) {
            // Clipboard may be unavailable outside HTTPS/localhost.
        }
    });
    mqRefreshBtn.addEventListener("click", () => renderOverviewData(true));
    mqCsvBtn.addEventListener("click", () => downloadMultiqcCsv());
    mqHtmlBtn.addEventListener("click", () =>
        triggerMultiqcHtmlRun(mqHtmlBtn, mqStatus, Boolean(_multiqcData?.existing_html_url))
    );
    closeBtn.addEventListener("click", () => close());
    overlay.addEventListener("click", (e) => {
        if (e.target === overlay) close();
    });

    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", updatePipeArrows);
    _activeNodeModal = {
        overlay,
        close,
        onNodeUpdated: (updatedNode, completed = false) => {
            if (completed) {
                invalidateNodeResultCaches(updatedNode);
            }
            renderSidebar();
            renderBadges();
            if (viewMode === "overview" && completed) {
                renderOverviewData(false);
            } else if (viewMode === "node" && updatedNode === selectedNode) {
                if (completed && !selectedState.isErr && nodeTab === "log") {
                    nodeTab = "result";
                }
                renderAll(true);
            }
        },
    };
    renderAll(true);
    document.body.appendChild(overlay);
    if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(updatePipeArrows);
    } else {
        updatePipeArrows();
    }
}

function resolveVerticalOverlaps(node) {
    const nodes = node?.graph?._nodes;
    if (!Array.isArray(nodes) || !node.pos || !node.size) return;

    const nx = node.pos[0];
    const ny = node.pos[1];
    const nw = node.size[0] || 360;
    const nh = node.size[1] || 120;

    const below = nodes
        .filter((other) => {
            if (!other || other === node || !other.pos || !other.size) return false;
            const ox = other.pos[0];
            const ow = other.size[0] || 360;
            return ox < nx + nw - 4 && ox + ow > nx + 4 && other.pos[1] > ny;
        })
        .sort((a, b) => a.pos[1] - b.pos[1]);

    if (!below.length) return;

    let floorY = ny + nh + MIN_VERTICAL_GAP;
    let moved = false;
    for (const other of below) {
        const minTop = floorY + NODE_TITLE_H;
        if (other.pos[1] < minTop) {
            other.pos[1] = minTop;
            moved = true;
            floorY = other.pos[1] + (other.size[1] || 120) + MIN_VERTICAL_GAP;
        } else {
            break;
        }
    }
    if (moved && node.graph?.setDirtyCanvas) {
        node.graph.setDirtyCanvas(true, true);
    }
}

function lineColor(line) {
    const t = line.trimStart();
    if (
        t.startsWith("❌") ||
        t.startsWith("ERR ") ||
        t.includes("Error") ||
        t.includes("Traceback") ||
        t.includes("Failed") ||
        t.includes("failed") ||
        t.includes("Blocked") ||
        t.includes("blocked")
    ) {
        return "#b91c1c";
    }
    if (t.startsWith("✅") || t.startsWith("OK ")) return "#15803d";
    if (t.startsWith("📊")) return "#0f766e";
    if (t.startsWith("⏳") || t.startsWith("▶") || t.startsWith("⚡") || t.startsWith("CACHED ") || t.startsWith("💰")) {
        return "#0369a1";
    }
    if (t.startsWith("⚠️") || t.startsWith("🔶") || t.startsWith("WARN")) return "#b45309";
    if (
        t.startsWith("🔎") ||
        t.startsWith("📁") ||
        t.startsWith("📂") ||
        t.startsWith("Output:") ||
        t.startsWith("🗂️") ||
        t.startsWith("📋")
    ) {
        return "#6d28d9";
    }
    if (t.startsWith("💡") || t.startsWith("⏭️")) return "#64748b";
    return "#1e293b";
}

function textToColoredHTML(text) {
    if (!text) return `<span style="color:#94a3b8">— No output —</span>`;
    return String(text)
        .split("\n")
        .map((line) => {
            const color = lineColor(line);
            const safe = line
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;");
            return `<span style="color:${color}">${safe}</span>`;
        })
        .join("\n");
}

let _tickerRafId = null;

function ensureProgressTicker() {
    if (_tickerRafId !== null || typeof requestAnimationFrame !== "function") return;
    let lastDraw = 0;
    const tick = (ts) => {
        const nodes = app.graph?._nodes;
        const hasIndeterminate = Array.isArray(nodes) && nodes.some(
            (n) => n?._resultState?.statusKind === "running" && n._resultState.progressPct == null
        );
        if (!hasIndeterminate) {
            _tickerRafId = null;
            return;
        }
        if (ts - lastDraw >= 50) {
            lastDraw = ts;
            app.graph?.setDirtyCanvas?.(true, false);
        }
        _tickerRafId = requestAnimationFrame(tick);
    };
    _tickerRafId = requestAnimationFrame(tick);
}

function getHeaderRect(node) {
    if (!node || !node.pos) return null;
    const lr = node._bioHeaderLocalRect;
    if (lr) {
        return {
            x: node.pos[0] + lr.x,
            y: node.pos[1] + lr.y,
            w: lr.w,
            h: lr.h,
        };
    }
    const titleH = globalThis.LiteGraph?.NODE_TITLE_HEIGHT || NODE_TITLE_H;
    const w = node.flags?.collapsed ? (node._collapsed_width || 160) : (node.size?.[0] || 360);
    const pillH = Math.min(TITLE_PILL_H, Math.max(14, titleH - 4));
    const fallbackW = Math.min(92, Math.max(48, Math.floor(w * 0.32)));
    return {
        x: node.pos[0] + Math.max(4, w - fallbackW - TITLE_PILL_PAD_R),
        y: node.pos[1] - titleH + (titleH - pillH) / 2,
        w: fallbackW,
        h: pillH,
    };
}

function drawRoundedRect(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.lineTo(x + w - rad, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
    ctx.lineTo(x + w, y + h - rad);
    ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
    ctx.lineTo(x + rad, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
    ctx.lineTo(x, y + rad);
    ctx.quadraticCurveTo(x, y, x + rad, y);
    ctx.closePath();
}

function drawNodeStatusHeader(node, ctx) {
    const state = node?._resultState;
    if (!state || !ctx) return;

    const titleH = globalThis.LiteGraph?.NODE_TITLE_HEIGHT || NODE_TITLE_H;
    const w = node.flags?.collapsed ? (node._collapsed_width || 160) : (node.size?.[0] || 360);
    const hovered = Boolean(node._bioHeaderHover);
    const scale = app?.canvas?.ds?.scale ?? 1;

    ctx.save();

    // Razor-thin 3px progress line along the bottom edge of the node's title bar
    const barY = -TITLE_BAR_PROGRESS_H;
    if (state.statusKind === "running") {
        ctx.fillStyle = "rgba(148, 163, 184, 0.28)";
        ctx.fillRect(0, barY, w, TITLE_BAR_PROGRESS_H);
        ctx.fillStyle = "#0284c7";
        if (typeof state.progressPct === "number") {
            const pct = Math.max(0, Math.min(100, state.progressPct));
            ctx.fillRect(0, barY, (w * pct) / 100, TITLE_BAR_PROGRESS_H);
        } else {
            ctx.save();
            ctx.beginPath();
            ctx.rect(0, barY, w, TITLE_BAR_PROGRESS_H);
            ctx.clip();
            const segW = Math.max(24, w * 0.35);
            const cycle = (Date.now() % 1100) / 1100;
            const sx = -segW + cycle * (w + segW);
            ctx.fillRect(sx, barY, segW, TITLE_BAR_PROGRESS_H);
            ctx.restore();
        }
    } else if (state.statusKind === "ok") {
        ctx.fillStyle = "#16a34a";
        ctx.fillRect(0, barY, w, TITLE_BAR_PROGRESS_H);
    } else if (state.statusKind === "cached") {
        ctx.fillStyle = "#0284c7";
        ctx.fillRect(0, barY, w, TITLE_BAR_PROGRESS_H);
    } else if (state.statusKind === "err") {
        ctx.fillStyle = "#dc2626";
        ctx.fillRect(0, barY, w, TITLE_BAR_PROGRESS_H);
    }

    // Compact clickable pill in the top-right corner inside the node title bar
    let pillBg = "rgba(30, 41, 59, 0.72)";
    let pillFg = "#cbd5e1";
    let baseText = "View";
    let fullText = "View";
    let isIdle = true;

    if (state.statusKind === "running") {
        isIdle = false;
        pillBg = "#0284c7";
        pillFg = "#ffffff";
        baseText = "⏳ RUN";
        fullText = state.progressMeta ? `⏳ RUN · ${state.progressMeta}` : baseText;
    } else if (state.statusKind === "err") {
        isIdle = false;
        pillBg = "#b91c1c";
        pillFg = "#ffffff";
        baseText = "❌ ERR";
        fullText = state.metaLabel ? `❌ ERR · ${state.metaLabel}` : baseText;
    } else if (state.statusKind === "cached") {
        isIdle = false;
        pillBg = "#0369a1";
        pillFg = "#ffffff";
        baseText = "REPORT";
        fullText = "REPORT";
    } else if (state.statusKind === "ok") {
        isIdle = false;
        pillBg = "#15803d";
        pillFg = "#ffffff";
        baseText = "REPORT";
        fullText = "REPORT";
    }

    const pillH = Math.min(TITLE_PILL_H, Math.max(14, titleH - 4));
    const pillY = -titleH + (titleH - pillH) / 2;
    const maxW = Math.min(185, Math.max(62, Math.floor(w * 0.48)));
    const padX = 8;

    let label = baseText;
    let pillW;
    if (scale >= 0.3) {
        ctx.font = "bold 10px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
        const fullW = Math.ceil(ctx.measureText(fullText).width) + padX * 2;
        const baseW = Math.ceil(ctx.measureText(baseText).width) + padX * 2;
        if (fullW <= maxW) {
            label = fullText;
            pillW = fullW;
        } else if (baseW <= maxW) {
            label = baseText;
            pillW = baseW;
        } else {
            let trimmed = baseText;
            while (trimmed.length > 2 && ctx.measureText(trimmed + "…").width + padX * 2 > maxW) {
                trimmed = trimmed.slice(0, -1);
            }
            label = trimmed + "…";
            pillW = maxW;
        }
        pillW = Math.min(maxW, Math.max(44, pillW));
    } else {
        pillW = Math.min(maxW, Math.max(44, Math.floor(w * 0.28)));
    }

    const pillX = Math.max(4, w - pillW - TITLE_PILL_PAD_R);
    node._bioHeaderLocalRect = { x: pillX, y: pillY, w: pillW, h: pillH };

    drawRoundedRect(ctx, pillX, pillY, pillW, pillH, pillH / 2);
    ctx.fillStyle = pillBg;
    ctx.fill();

    if (hovered) {
        ctx.fillStyle = isIdle ? "rgba(148, 163, 184, 0.24)" : "rgba(255, 255, 255, 0.16)";
        ctx.fill();
        ctx.strokeStyle = "#ffffffcc";
        ctx.lineWidth = 1.4;
    } else {
        ctx.strokeStyle = isIdle ? "rgba(148, 163, 184, 0.35)" : "rgba(255, 255, 255, 0.25)";
        ctx.lineWidth = 1;
    }
    ctx.stroke();

    if (scale >= 0.3) {
        ctx.fillStyle = pillFg;
        ctx.font = "bold 10px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
        ctx.textBaseline = "middle";
        ctx.textAlign = "center";
        ctx.fillText(label, pillX + pillW / 2, pillY + pillH / 2 + 0.5);
    }

    ctx.restore();
}

function eventToGraphCoords(e) {
    const canvas = app?.canvas;
    if (!canvas) return null;
    if (typeof canvas.convertEventToCanvasOffset === "function") {
        const pt = canvas.convertEventToCanvasOffset(e);
        if (pt && Number.isFinite(pt[0]) && Number.isFinite(pt[1])) {
            return [pt[0], pt[1]];
        }
    }
    const el = canvas.canvas;
    const ds = canvas.ds;
    if (!el || !ds) return null;
    const rect = el.getBoundingClientRect();
    return [
        (e.clientX - rect.left) / (ds.scale || 1) - (ds.offset?.[0] || 0),
        (e.clientY - rect.top) / (ds.scale || 1) - (ds.offset?.[1] || 0),
    ];
}

function hitTestBioHeader(gx, gy) {
    const nodes = app.graph?._nodes;
    if (!Array.isArray(nodes)) return null;
    for (let i = nodes.length - 1; i >= 0; i--) {
        const n = nodes[i];
        if (!n?._resultState) continue;
        const r = getHeaderRect(n);
        if (r && gx >= r.x && gx <= r.x + r.w && gy >= r.y && gy <= r.y + r.h) {
            return n;
        }
    }
    return null;
}

let _canvasHeaderBound = false;
function bindCanvasHeaderPointerEvents() {
    if (_canvasHeaderBound) return;
    const canvasEl = app?.canvas?.canvas;
    if (!canvasEl) {
        if (typeof setTimeout === "function") {
            setTimeout(bindCanvasHeaderPointerEvents, 250);
        }
        return;
    }
    _canvasHeaderBound = true;

    canvasEl.addEventListener(
        "pointerdown",
        (e) => {
            if (e.button !== 0 || _activeNodeModal) return;
            const pt = eventToGraphCoords(e);
            if (!pt) return;
            const hit = hitTestBioHeader(pt[0], pt[1]);
            if (!hit) return;
            e.preventDefault();
            e.stopPropagation();
            e.stopImmediatePropagation();
            openNodeResultModal(hit, hit._resultState, "overview");
        },
        { capture: true }
    );

    canvasEl.addEventListener("pointermove", (e) => {
        if (_activeNodeModal) return;
        const pt = eventToGraphCoords(e);
        const hit = pt ? hitTestBioHeader(pt[0], pt[1]) : null;
        const nodes = app.graph?._nodes || [];
        let changed = false;
        for (const n of nodes) {
            const nextHover = n === hit;
            if (Boolean(n._bioHeaderHover) !== nextHover) {
                n._bioHeaderHover = nextHover;
                changed = true;
            }
        }
        const wantedCursor = hit ? "pointer" : "";
        if (canvasEl.style.cursor !== wantedCursor) {
            canvasEl.style.cursor = wantedCursor;
        }
        if (changed) {
            app.graph?.setDirtyCanvas?.(true, false);
        }
    });
}

function attachLogPanel(node) {
    if (!node || node._logPanel) return null;

    const state = {
        hasOutput: false,
        statusKind: "idle",
        isErr: false,
        progressPct: null,
        progressMeta: "",
        metaLabel: "",
        text: "",
        progressText: "",
        summary: null,
        previews: [],
        htmlReports: [],
        previewIdx: 0,
    };
    node._resultState = state;

    const openModal = (tab = "overview") => {
        openNodeResultModal(node, state, tab);
    };

    const markDirty = () => {
        node.setDirtyCanvas?.(true, false);
        app.graph?.setDirtyCanvas?.(true, false);
    };

    node._logPanel = {
        updateProgress(detail) {
            state.hasOutput = true;
            state.statusKind = "running";
            state.isErr = false;
            state.progressPct =
                typeof detail?.percent === "number"
                    ? Math.max(0, Math.min(100, detail.percent))
                    : null;

            const parts = [];
            if (typeof detail?.total === "number" && detail.total > 0) {
                const pctText = typeof detail.percent === "number" ? ` (${detail.percent}%)` : "";
                parts.push(`${detail.completed || 0}/${detail.total}${pctText}`);
            }
            if (typeof detail?.elapsed_s === "number") {
                parts.push(`${detail.elapsed_s.toFixed(1)}s`);
            }
            state.progressMeta = parts.join(" · ");

            const lines = [];
            if (detail?.status_line) lines.push(detail.status_line);
            if (Array.isArray(detail?.lines)) lines.push(...detail.lines);
            state.progressText = lines.join("\n");

            if (state.progressPct == null) {
                ensureProgressTicker();
            }
            markDirty();
            ensureMultiqcLauncher();
            if (_activeNodeModal?.onNodeUpdated) {
                _activeNodeModal.onNodeUpdated(node, false);
            }
        },
        update(text, summary = null) {
            state.hasOutput = true;
            state.text = String(text || "");
            state.summary = summary;
            state.previews = Array.isArray(summary?.previews) ? summary.previews : [];
            state.htmlReports = Array.isArray(summary?.html_reports) ? summary.html_reports : [];
            state.previewIdx = 0;
            state.progressPct = 100;

            const st = String(summary?.status || "").toUpperCase();
            const isExplicitOk = st === "SUCCESS" || st === "CACHED";
            const isErr =
                st === "FAILED" ||
                (!isExplicitOk &&
                    Boolean(
                        text &&
                            (text.startsWith("ERR ") ||
                                text.includes("Error") ||
                                text.includes("Traceback") ||
                                text.includes("Failed") ||
                                text.includes("failed") ||
                                text.includes("Blocked") ||
                                text.includes("❌"))
                    ));
            const isCached = !isErr && (st === "CACHED" || (!st && Boolean(text && text.startsWith("CACHED "))));
            state.isErr = Boolean(isErr);
            state.statusKind = isErr ? "err" : isCached ? "cached" : "ok";

            const parts = [];
            if (typeof summary?.duration_s === "number") {
                parts.push(`${summary.duration_s.toFixed(2)}s`);
            }
            if (typeof summary?.sample_count === "number" && summary.sample_count > 0) {
                const unit = summary.sample_count === 1 ? "sample" : "samples";
                parts.push(`${summary.sample_count} ${unit}`);
            }
            state.metaLabel = parts.join(" · ");

            invalidateNodeResultCaches(node);
            markDirty();
            ensureMultiqcLauncher();
            if (_activeNodeModal?.onNodeUpdated) {
                _activeNodeModal.onNodeUpdated(node, true);
            }
        },
        setOpen: () => {},
        hasOutput: () => state.hasOutput,
        openModal,
        getState: () => ({
            statusKind: state.statusKind,
            previewIdx: state.previewIdx,
            previewCount: state.previews.length,
            htmlCount: state.htmlReports.length,
        }),
    };

    return node._logPanel;
}

function updateLogFromMessage(node, message) {
    if (!node) return;
    if (!node._logPanel) attachLogPanel(node);
    if (!node._logPanel) return;

    const summary = message?.comfybio_summary?.[0] || null;
    let text = null;
    if (message?.text !== undefined && message?.text !== null) {
        text = Array.isArray(message.text) ? message.text.join("\n") : String(message.text);
    } else if (summary) {
        text = Array.isArray(summary.lines) && summary.lines.length
            ? summary.lines.join("\n")
            : String(summary.summary_text || "");
    }

    if (text && text.trim() !== "") {
        node._logPanel.update(text, summary);
    } else if (text !== null) {
        node._logPanel.update("No output available", summary);
    }
}

function _resolveTargetNodes(detail, strictIdMatch = false) {
    if (!detail || !app.graph?._nodes) return [];
    const nodes = app.graph._nodes;
    const matchesClass = (n) => !detail.node_class || n.type === detail.node_class;
    let target = null;
    if (detail.node_id !== undefined && detail.node_id !== null && String(detail.node_id) !== "") {
        target = nodes.find((n) => String(n.id) === String(detail.node_id) && matchesClass(n)) || null;
        if (target) return [target];
        if (strictIdMatch) return [];
    }
    if (!target && activeExecutingNodeId != null) {
        const candidate = nodes.find((n) => String(n.id) === String(activeExecutingNodeId));
        if (candidate && matchesClass(candidate)) {
            return [candidate];
        }
    }
    if (strictIdMatch) return [];
    return nodes.filter((n) => detail.node_class && n.type === detail.node_class);
}

function applySummaryEventToGraph(detail, strictIdMatch = false) {
    const matches = _resolveTargetNodes(detail, strictIdMatch);
    if (!matches.length) return;
    const text = Array.isArray(detail.lines) && detail.lines.length
        ? detail.lines.join("\n")
        : String(detail.summary_text || "");
    if (!text.trim()) return;
    matches.forEach((n) => {
        if (!n._logPanel) attachLogPanel(n);
        n._logPanel?.update(text, detail);
    });
}

function applyProgressEventToGraph(detail) {
    const matches = _resolveTargetNodes(detail);
    if (!matches.length) return;
    matches.forEach((n) => {
        if (!n._logPanel) attachLogPanel(n);
        n._logPanel?.updateProgress(detail);
    });
}

app.registerExtension({
    name: "ComfyBIO.WMS",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        const category = nodeData.category || "";
        if (!category.startsWith("ComfyBIO")) return;

        for (const [prefix, theme] of Object.entries(DOMAIN_COLORS)) {
            if (category.startsWith(prefix)) {
                nodeType.prototype.color = theme.color;
                nodeType.prototype.bgcolor = theme.bgcolor;
                nodeType.prototype.groupcolor = theme.groupcolor;
                break;
            }
        }

        const onNodeCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            const r = onNodeCreated ? onNodeCreated.apply(this, arguments) : undefined;
            attachLogPanel(this);
            ensureMultiqcLauncher();
            return r;
        };

        const onDrawForeground = nodeType.prototype.onDrawForeground;
        nodeType.prototype.onDrawForeground = function (ctx) {
            if (onDrawForeground) onDrawForeground.apply(this, arguments);
            drawNodeStatusHeader(this, ctx);
        };

        const onExecuted = nodeType.prototype.onExecuted;
        nodeType.prototype.onExecuted = function (message) {
            if (onExecuted) onExecuted.apply(this, arguments);
            updateLogFromMessage(this, message);
        };

        const onConfigure = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function () {
            const r = onConfigure ? onConfigure.apply(this, arguments) : undefined;
            _multiqcScopeKey = "";
            _multiqcData = null;
            if (!this._logPanel) attachLogPanel(this);
            ensureMultiqcLauncher();
            if (typeof setTimeout === "function") {
                if (_multiqcRefreshTimer) clearTimeout(_multiqcRefreshTimer);
                _multiqcRefreshTimer = setTimeout(() => {
                    _multiqcRefreshTimer = null;
                    fetchMultiqcSummary(true);
                }, 120);
            }
            return r;
        };
    },
    async setup() {
        bindCanvasHeaderPointerEvents();
        api.addEventListener("executing", ({ detail }) => {
            activeExecutingNodeId = detail ?? null;
        });

        api.addEventListener("comfybio.node_progress", ({ detail }) => {
            applyProgressEventToGraph(detail);
        });

        api.addEventListener("comfybio.node_summary", ({ detail }) => {
            applySummaryEventToGraph(detail, false);
            fetchMultiqcSummary(true);
        });

        try {
            const resp = await api.fetchApi("/comfybio/summaries");
            if (resp.ok && app.graph?._nodes) {
                const allSummaries = await resp.json();
                Object.values(allSummaries).forEach((detail) => applySummaryEventToGraph(detail, true));
            }
        } catch (_err) {
            // Summary endpoint may not be mounted in headless unit tests.
        }
        fetchMultiqcSummary(true);
        console.log("%c[ComfyBIO]%c Bioinformatics WMS Extension Loaded", "color: #2b9348; font-weight: bold;", "color: inherit;");
    },
});
