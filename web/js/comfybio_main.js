import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";

// Stage/domain color schemes for ComfyBIO nodes (12 analysis + 2 auxiliary modules)
const DOMAIN_COLORS = {
    "ComfyBIO/Inputs": { color: "#1e293b", bgcolor: "#334155", groupcolor: "#0f172a" },
    "ComfyBIO/Read Preprocessing": { color: "#1b4332", bgcolor: "#2d6a4f", groupcolor: "#081c15" },
    "ComfyBIO/Quality Control": { color: "#0f766e", bgcolor: "#115e59", groupcolor: "#042f2e" },
    "ComfyBIO/Sequence Alignment": { color: "#1e3a8a", bgcolor: "#1d4ed8", groupcolor: "#172554" },
    "ComfyBIO/Alignment Processing": { color: "#0369a1", bgcolor: "#0284c7", groupcolor: "#0c4a6e" },
    "ComfyBIO/Quantification": { color: "#3730a3", bgcolor: "#4338ca", groupcolor: "#1e1b4b" },
    "ComfyBIO/Differential Expression": { color: "#6d28d9", bgcolor: "#7c3aed", groupcolor: "#2e1065" },
    "ComfyBIO/Variant Calling": { color: "#4c1d95", bgcolor: "#6d28d9", groupcolor: "#2e1065" },
    "ComfyBIO/Epigenomics": { color: "#7e22ce", bgcolor: "#9333ea", groupcolor: "#3b0764" },
    "ComfyBIO/Genome Assembly": { color: "#92400e", bgcolor: "#b45309", groupcolor: "#451a03" },
    "ComfyBIO/Metagenomics": { color: "#14532d", bgcolor: "#15803d", groupcolor: "#052e16" },
    "ComfyBIO/Single-Cell": { color: "#881337", bgcolor: "#be123c", groupcolor: "#4c0519" },
    "ComfyBIO/Structural & Comparative": { color: "#334155", bgcolor: "#475569", groupcolor: "#0f172a" },
    "ComfyBIO/Visualization": { color: "#0f766e", bgcolor: "#0d9488", groupcolor: "#134e4a" },
};

const TITLE_PILL_H = 20;
const TITLE_PILL_PAD_R = 6;
const TITLE_BAR_PROGRESS_H = 3;
const MIN_VERTICAL_GAP = 40;
const NODE_TITLE_H = 30;

import {
    getActiveNodeModal,
    resetMultiqcState,
    getPipelineNodes,
    ensureMultiqcLauncher,
    fetchMultiqcSummary,
    openMultiqcModal,
    invalidateNodeResultCaches,
    openNodeResultModal,
    textToColoredHTML,
} from "./comfybio_results_modal.js";
import {
    applyBioSocketPalette,
    getBioCustomWidgets,
    installBioConnectionGuard,
} from "./comfybio_widgets.js";
import { checkMissingWorkflowEnvBanner } from "./comfybio_templates.js";
import { handleEnvProgressEvent } from "./comfybio_env_manager.js";
import { openSampleSheetEditorModal } from "./comfybio_samplesheet_editor.js";

let activeExecutingNodeId = null;
let _multiqcRefreshTimer = null;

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

function getAdvancedToggleRect(node) {
    if (!node || !node.pos || !node._bioAdvLocalRect) return null;
    const lr = node._bioAdvLocalRect;
    return {
        x: node.pos[0] + lr.x,
        y: node.pos[1] + lr.y,
        w: lr.w,
        h: lr.h,
    };
}

function syncAdvancedWidgetFlags(node, nodeData) {
    if (!node || !Array.isArray(node.widgets)) return;
    const optSpec = nodeData?.input?.optional || {};
    const linkedNames = new Set(
        (node.inputs || [])
            .filter((inp) => inp && inp.link !== null && inp.link !== undefined)
            .map((inp) => inp.name)
    );
    for (const w of node.widgets) {
        if (!w) continue;
        const specEntry = optSpec[w.name];
        const specCfg = Array.isArray(specEntry) && specEntry[1] && typeof specEntry[1] === "object" ? specEntry[1] : null;
        const isAdv = Boolean(w.advanced || w.options?.advanced || specCfg?.advanced);
        if (linkedNames.has(w.name)) {
            w.advanced = false;
        } else if (isAdv) {
            w.advanced = true;
        }
    }
}

function compactNodeHeight(node) {
    if (!node || node.showAdvanced || node.flags?.collapsed) return;
    if (typeof node.computeSize !== "function" || typeof node.setSize !== "function") return;
    const sz = node.computeSize();
    if (Array.isArray(sz) && Number.isFinite(sz[1])) {
        node.setSize([Math.max(node.size?.[0] || 0, sz[0]), sz[1]]);
    }
}

function toggleNodeAdvanced(node) {
    if (!node || !node.hasAdvancedWidgets?.()) return;
    if (typeof node.toggleAdvanced === "function" && node.graph) {
        node.toggleAdvanced();
    } else {
        node.showAdvanced = !node.showAdvanced;
    }
    if (!node.showAdvanced) {
        compactNodeHeight(node);
    } else {
        resolveVerticalOverlaps(node);
    }
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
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

    const showAdvBtn = !node.flags?.collapsed && Boolean(node.hasAdvancedWidgets?.());
    if (showAdvBtn) {
        const advW = pillH;
        const advX = pillX - advW - 4;
        if (advX >= 60) {
            node._bioAdvLocalRect = { x: advX, y: pillY, w: advW, h: pillH };
            const advOpen = Boolean(node.showAdvanced);
            const advHover = Boolean(node._bioAdvHover);
            drawRoundedRect(ctx, advX, pillY, advW, pillH, pillH / 2);
            ctx.fillStyle = advOpen ? "rgba(56, 189, 248, 0.28)" : "rgba(30, 41, 59, 0.65)";
            ctx.fill();
            if (advHover) {
                ctx.fillStyle = "rgba(255, 255, 255, 0.16)";
                ctx.fill();
                ctx.strokeStyle = "#ffffffcc";
                ctx.lineWidth = 1.4;
            } else {
                ctx.strokeStyle = advOpen ? "#38bdf8" : "rgba(148, 163, 184, 0.35)";
                ctx.lineWidth = 1;
            }
            ctx.stroke();
            if (scale >= 0.3) {
                ctx.fillStyle = advOpen ? "#f8fafc" : "#cbd5e1";
                ctx.font = "11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
                ctx.textBaseline = "middle";
                ctx.textAlign = "center";
                ctx.fillText("⚙", advX + advW / 2, pillY + pillH / 2 + 0.5);
            }
        } else {
            node._bioAdvLocalRect = null;
        }
    } else {
        node._bioAdvLocalRect = null;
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

function hitTestBioTitleControl(gx, gy) {
    const nodes = app.graph?._nodes;
    if (!Array.isArray(nodes)) return null;
    for (let i = nodes.length - 1; i >= 0; i--) {
        const n = nodes[i];
        if (!n?._resultState) continue;
        const r = getHeaderRect(n);
        if (r && gx >= r.x && gx <= r.x + r.w && gy >= r.y && gy <= r.y + r.h) {
            return { node: n, kind: "report" };
        }
        const ar = getAdvancedToggleRect(n);
        if (ar && gx >= ar.x && gx <= ar.x + ar.w && gy >= ar.y && gy <= ar.y + ar.h) {
            return { node: n, kind: "advanced" };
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
            if (e.button !== 0 || getActiveNodeModal()) return;
            const pt = eventToGraphCoords(e);
            if (!pt) return;
            const ctrlHit = hitTestBioTitleControl(pt[0], pt[1]);
            if (!ctrlHit) return;
            e.preventDefault();
            e.stopPropagation();
            e.stopImmediatePropagation();
            if (ctrlHit.kind === "advanced") {
                toggleNodeAdvanced(ctrlHit.node);
                return;
            }
            const hit = ctrlHit.node;
            openNodeResultModal(hit, hit._resultState, "overview");
        },
        { capture: true }
    );

    canvasEl.addEventListener("pointermove", (e) => {
        if (getActiveNodeModal()) return;
        const pt = eventToGraphCoords(e);
        const ctrlHit = pt ? hitTestBioTitleControl(pt[0], pt[1]) : null;
        const nodes = app.graph?._nodes || [];
        let changed = false;
        for (const n of nodes) {
            const nextHeaderHover = ctrlHit?.kind === "report" && ctrlHit.node === n;
            const nextAdvHover = ctrlHit?.kind === "advanced" && ctrlHit.node === n;
            if (Boolean(n._bioHeaderHover) !== nextHeaderHover) {
                n._bioHeaderHover = nextHeaderHover;
                changed = true;
            }
            if (Boolean(n._bioAdvHover) !== nextAdvHover) {
                n._bioAdvHover = nextAdvHover;
                changed = true;
            }
        }
        const wantedCursor = ctrlHit ? "pointer" : "";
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
            const activeModal = getActiveNodeModal();
            if (activeModal?.onNodeUpdated) {
                activeModal.onNodeUpdated(node, false);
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
            const activeModal = getActiveNodeModal();
            if (activeModal?.onNodeUpdated) {
                activeModal.onNodeUpdated(node, true);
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
    getCustomWidgets() {
        return getBioCustomWidgets();
    },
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
            if (nodeData.name === "SampleSheet" && typeof this.addWidget === "function") {
                const sheetW = (this.widgets || []).find((w) => w.name === "samplesheet_csv");
                this.addWidget("button", "📝 Edit Sheet", null, () => openSampleSheetEditorModal(this, sheetW), { serialize: false });
            }
            syncAdvancedWidgetFlags(this, nodeData);
            if (this.hasAdvancedWidgets?.()) compactNodeHeight(this);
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
            checkMissingWorkflowEnvBanner();
            const r = onConfigure ? onConfigure.apply(this, arguments) : undefined;
            resetMultiqcState();
            if (!this._logPanel) attachLogPanel(this);
            syncAdvancedWidgetFlags(this, nodeData);
            if (this.hasAdvancedWidgets?.()) compactNodeHeight(this);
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
        applyBioSocketPalette();
        installBioConnectionGuard();
        bindCanvasHeaderPointerEvents();
        ensureMultiqcLauncher();
        api.addEventListener("comfybio.env_progress", ({ detail }) => {
            handleEnvProgressEvent(detail);
        });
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
