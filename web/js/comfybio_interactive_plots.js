import { api } from "../../../scripts/api.js";

const PALETTE_COLORS = {
    okabe_ito: ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9"],
    viridis: ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"],
    rdbu: ["#2166ac", "#67a9cf", "#ef8a62", "#b2182b"],
};

function escHtml(s) {
    return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

export async function mountInteractivePlotCanvas(container, item) {
    if (!container || !item?.interactive) return;
    container.innerHTML = `<div style="padding:18px;text-align:center;color:#64748b;font-size:12px;">✨ Loading interactive plot data...</div>`;
    const kind = item.interactive.kind || item.interactive.renderer || "volcano";
    const qs = new URLSearchParams({ kind, source: item.interactive.source || "" });
    if (item.interactive.aux_source) qs.set("aux_source", item.interactive.aux_source);

    let payload;
    try {
        const resp = await api.fetchApi(`/comfybio/plot_data?${qs.toString()}`);
        if (!resp.ok) {
            container.innerHTML = `<div style="padding:18px;color:#b91c1c;font-size:12px;">Interactive plot failed: HTTP ${resp.status}</div>`;
            return;
        }
        payload = await resp.json();
    } catch (err) {
        container.innerHTML = `<div style="padding:18px;color:#b91c1c;font-size:12px;">${escHtml(err?.message || err)}</div>`;
        return;
    }

    container.innerHTML = "";
    container.style.cssText = "width:100%;height:100%;display:flex;flex-direction:column;gap:8px;box-sizing:border-box;";

    const toolbar = document.createElement("div");
    toolbar.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:4px 6px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;font-size:11.5px;";
    const searchInp = document.createElement("input");
    searchInp.type = "text";
    searchInp.placeholder = kind === "umap" ? "Color by gene or highlight IDs..." : "Pin genes/samples (e.g. TP53, MYC)...";
    searchInp.style.cssText = "flex:1;min-width:190px;padding:4px 8px;border:1px solid #cbd5e1;border-radius:5px;font-size:11.5px;";
    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.textContent = "⟲ Reset Zoom";
    resetBtn.style.cssText = "padding:4px 9px;border:1px solid #cbd5e1;border-radius:5px;background:#ffffff;cursor:pointer;font-size:11px;font-weight:600;";
    const infoSpan = document.createElement("span");
    infoSpan.style.cssText = "color:#475569;font-size:11px;";
    infoSpan.textContent = payload.downsampled
        ? `Showing ${payload.returned_points}/${payload.total_points} points (stratified)`
        : `${(payload.points || payload.genes || []).length} items`;
    toolbar.append(searchInp, resetBtn, infoSpan);

    let geneApplyBtn = null;
    if (kind === "umap") {
        geneApplyBtn = document.createElement("button");
        geneApplyBtn.type = "button";
        geneApplyBtn.textContent = "Color Gene";
        geneApplyBtn.style.cssText = "padding:4px 10px;border:none;border-radius:5px;background:#0d9488;color:#fff;cursor:pointer;font-size:11px;font-weight:600;";
        toolbar.appendChild(geneApplyBtn);
    }
    container.appendChild(toolbar);

    const canvasWrap = document.createElement("div");
    canvasWrap.style.cssText = "position:relative;flex:1;min-height:260px;border:1px solid #cbd5e1;border-radius:6px;background:#ffffff;overflow:hidden;";
    const canvas = document.createElement("canvas");
    canvas.width = 760;
    canvas.height = 400;
    canvas.style.cssText = "width:100%;height:100%;display:block;cursor:crosshair;";
    const tooltip = document.createElement("div");
    tooltip.style.cssText = "position:absolute;pointer-events:none;display:none;background:rgba(15,23,42,0.92);color:#f8fafc;padding:5px 8px;border-radius:5px;font-size:11px;line-height:1.35;z-index:20;";
    canvasWrap.append(canvas, tooltip);
    container.appendChild(canvasWrap);
    container._lastPlotPayload = payload;

    const pts = (payload.points || []).map((p) => {
        if (kind === "ma") return { ...p, x: p.log10Mean ?? 0, y: p.lfc ?? 0 };
        if (kind === "pca") return { ...p, x: p.pc1 ?? 0, y: p.pc2 ?? 0 };
        if (kind === "umap") return { ...p, x: p.x ?? 0, y: p.y ?? 0 };
        return { ...p, x: p.lfc ?? 0, y: p.neglog10p ?? 0 };
    });

    const calcBounds = () => {
        if (!pts.length) return { minX: -1, maxX: 1, minY: 0, maxY: 1 };
        let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
        for (const p of pts) {
            if (p.x < minX) minX = p.x;
            if (p.x > maxX) maxX = p.x;
            if (p.y < minY) minY = p.y;
            if (p.y > maxY) maxY = p.y;
        }
        const padX = (maxX - minX || 1) * 0.08;
        const padY = (maxY - minY || 1) * 0.08;
        return { minX: minX - padX, maxX: maxX + padX, minY: minY - padY, maxY: maxY + padY };
    };

    let view = calcBounds();
    let dragRect = null;
    let panStart = null;
    let pinnedSet = new Set();
    let exprValues = null;

    const render = () => {
        const ctx = canvas.getContext("2d");
        const w = canvas.width;
        const h = canvas.height;
        const padL = 54, padR = 20, padT = 20, padB = 38;
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, w, h);

        ctx.strokeStyle = "#cbd5e1";
        ctx.lineWidth = 1;
        ctx.strokeRect(padL, padT, w - padL - padR, h - padT - padB);

        const toPxX = (xv) => padL + ((xv - view.minX) / (view.maxX - view.minX || 1)) * (w - padL - padR);
        const toPxY = (yv) => (h - padB) - ((yv - view.minY) / (view.maxY - view.minY || 1)) * (h - padT - padB);

        if (kind === "heatmap" && Array.isArray(payload.zscores)) {
            const z = payload.zscores;
            const nR = z.length;
            const nC = (z[0] || []).length;
            if (nR && nC) {
                const cw = (w - padL - padR) / nC;
                const ch = (h - padT - padB) / nR;
                for (let r = 0; r < nR; r++) {
                    for (let c = 0; c < nC; c++) {
                        const v = Math.max(-2, Math.min(2, z[r][c]));
                        const red = v > 0 ? Math.round(220 * (v / 2) + 35) : 55;
                        const blu = v < 0 ? Math.round(220 * (-v / 2) + 35) : 55;
                        ctx.fillStyle = `rgb(${red}, 90, ${blu})`;
                        ctx.fillRect(padL + c * cw, padT + r * ch, Math.max(1, cw), Math.max(1, ch));
                    }
                }
            }
            return;
        }

        const pal = PALETTE_COLORS.okabe_ito;
        const clusterColors = new Map();
        for (let i = 0; i < pts.length; i++) {
            const p = pts[i];
            const px = toPxX(p.x);
            const py = toPxY(p.y);
            p._px = px;
            p._py = py;
            if (px < padL || px > w - padR || py < padT || py > h - padB) continue;

            let col = "#94a3b8";
            if (exprValues && i < exprValues.values.length) {
                const denom = exprValues.max - exprValues.min || 1;
                const frac = (exprValues.values[i] - exprValues.min) / denom;
                const r = Math.round(220 * frac + 30);
                const b = Math.round(200 * (1 - frac) + 40);
                col = `rgb(${r}, 65, ${b})`;
            } else if (kind === "pca" || kind === "umap") {
                const key = p.group || p.cluster || "0";
                if (!clusterColors.has(key)) clusterColors.set(key, pal[clusterColors.size % pal.length]);
                col = clusterColors.get(key);
            } else if (p.sig) {
                col = p.lfc >= 0 ? "#dc2626" : "#2563eb";
            }
            const pinned = pinnedSet.has(String(p.id).toUpperCase());
            ctx.beginPath();
            ctx.arc(px, py, pinned ? 5 : p.sig ? 3.5 : 2.5, 0, Math.PI * 2);
            ctx.fillStyle = pinned ? "#eab308" : col;
            ctx.fill();
            if (pinned) {
                ctx.strokeStyle = "#0f172a";
                ctx.lineWidth = 1.2;
                ctx.stroke();
                ctx.fillStyle = "#0f172a";
                ctx.font = "bold 11px sans-serif";
                ctx.fillText(String(p.id), px + 7, py - 4);
            }
        }

        ctx.fillStyle = "#475569";
        ctx.font = "11px monospace";
        ctx.fillText(`${view.minX.toFixed(2)}`, padL, h - 18);
        ctx.fillText(`${view.maxX.toFixed(2)}`, w - padR - 36, h - 18);
        ctx.fillText(`${view.maxY.toFixed(2)}`, 8, padT + 10);
        ctx.fillText(`${view.minY.toFixed(2)}`, 8, h - padB);

        if (dragRect) {
            ctx.strokeStyle = "#0284c7";
            ctx.fillStyle = "rgba(2,132,199,0.12)";
            ctx.fillRect(dragRect.x0, dragRect.y0, dragRect.x1 - dragRect.x0, dragRect.y1 - dragRect.y0);
            ctx.strokeRect(dragRect.x0, dragRect.y0, dragRect.x1 - dragRect.x0, dragRect.y1 - dragRect.y0);
        }
    };

    const canvasCoords = (e) => {
        const rect = canvas.getBoundingClientRect();
        return [
            ((e.clientX - rect.left) / Math.max(1, rect.width)) * canvas.width,
            ((e.clientY - rect.top) / Math.max(1, rect.height)) * canvas.height,
        ];
    };

    canvas.addEventListener("mousedown", (e) => {
        const [cx, cy] = canvasCoords(e);
        if (e.shiftKey) panStart = { cx, cy, view: { ...view } };
        else dragRect = { x0: cx, y0: cy, x1: cx, y1: cy };
    });

    canvas.addEventListener("mousemove", (e) => {
        const [cx, cy] = canvasCoords(e);
        if (panStart) {
            const w = canvas.width - 74;
            const h = canvas.height - 58;
            const dx = ((cx - panStart.cx) / w) * (panStart.view.maxX - panStart.view.minX);
            const dy = ((cy - panStart.cy) / h) * (panStart.view.maxY - panStart.view.minY);
            view = {
                minX: panStart.view.minX - dx,
                maxX: panStart.view.maxX - dx,
                minY: panStart.view.minY + dy,
                maxY: panStart.view.maxY + dy,
            };
            render();
            return;
        }
        if (dragRect) {
            dragRect.x1 = cx;
            dragRect.y1 = cy;
            render();
            return;
        }
        let best = null, bestDist = 144;
        for (const p of pts) {
            if (p._px == null) continue;
            const d2 = (p._px - cx) ** 2 + (p._py - cy) ** 2;
            if (d2 < bestDist) {
                bestDist = d2;
                best = p;
            }
        }
        if (best) {
            tooltip.style.display = "block";
            tooltip.style.left = `${Math.min(e.offsetX + 12, Math.max(10, canvasWrap.clientWidth - 190))}px`;
            tooltip.style.top = `${Math.max(6, e.offsetY - 36)}px`;
            tooltip.innerHTML = `<strong>${escHtml(best.id)}</strong><br/>x=${best.x.toFixed(3)}, y=${best.y.toFixed(3)}${best.padj != null ? `<br/>padj=${best.padj}` : ""}`;
        } else {
            tooltip.style.display = "none";
        }
    });

    canvas.addEventListener("mouseup", () => {
        panStart = null;
        if (dragRect && Math.abs(dragRect.x1 - dragRect.x0) > 12 && Math.abs(dragRect.y1 - dragRect.y0) > 12) {
            const padL = 54, padR = 20, padT = 20, padB = 38;
            const w = canvas.width - padL - padR;
            const h = canvas.height - padT - padB;
            const xMin = Math.min(dragRect.x0, dragRect.x1);
            const xMax = Math.max(dragRect.x0, dragRect.x1);
            const yMin = Math.min(dragRect.y0, dragRect.y1);
            const yMax = Math.max(dragRect.y0, dragRect.y1);
            const nx0 = view.minX + ((xMin - padL) / w) * (view.maxX - view.minX);
            const nx1 = view.minX + ((xMax - padL) / w) * (view.maxX - view.minX);
            const ny1 = view.minY + ((canvas.height - padB - yMin) / h) * (view.maxY - view.minY);
            const ny0 = view.minY + ((canvas.height - padB - yMax) / h) * (view.maxY - view.minY);
            view = { minX: nx0, maxX: nx1, minY: ny0, maxY: ny1 };
        }
        dragRect = null;
        render();
    });

    resetBtn.addEventListener("click", () => {
        view = calcBounds();
        exprValues = null;
        render();
    });

    searchInp.addEventListener("input", () => {
        pinnedSet = new Set(searchInp.value.split(",").map((x) => x.trim().toUpperCase()).filter(Boolean));
        render();
    });

    if (geneApplyBtn) {
        geneApplyBtn.addEventListener("click", async () => {
            const g = searchInp.value.trim();
            if (!g) return;
            const r = await api.fetchApi(`/comfybio/h5ad_gene?path=${encodeURIComponent(item.interactive.source)}&gene=${encodeURIComponent(g)}`);
            if (r.ok) {
                exprValues = await r.json();
                render();
            }
        });
    }

    render();
}

export function openExportFigurePopover(anchorBtn, item, plotStage) {
    if (typeof document === "undefined" || !document.body) return;
    const overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed;inset:0;z-index:10060;background:rgba(15,23,42,0.45);display:flex;align-items:center;justify-content:center;";
    const card = document.createElement("div");
    card.style.cssText = "width:380px;background:#ffffff;color:#0f172a;border-radius:10px;border:1px solid #cbd5e1;padding:16px;display:flex;flex-direction:column;gap:10px;font-family:system-ui,-apple-system,sans-serif;font-size:12.5px;";
    card.innerHTML = `<div style="font-weight:700;font-size:14px;">🎨 Export Publication Figure</div>
        <label>Format <select id="cb-exp-fmt" style="width:100%;padding:5px;"><option value="svg">SVG (Vector)</option><option value="pdf">PDF (Vector)</option><option value="png">PNG (300/600 DPI)</option></select></label>
        <label>Journal Width Preset <select id="cb-exp-preset" style="width:100%;padding:5px;"><option value="85">Nature / Bioinformatics 1-col (85 mm)</option><option value="175">2-col Full Width (175 mm)</option></select></label>
        <label>DPI <select id="cb-exp-dpi" style="width:100%;padding:5px;"><option value="300">300 DPI</option><option value="600">600 DPI</option></select></label>
        <label>Palette <select id="cb-exp-pal" style="width:100%;padding:5px;"><option value="okabe_ito">Okabe-Ito (Colorblind Safe)</option><option value="viridis">Viridis</option><option value="rdbu">RdBu Diverging</option></select></label>
        <label>Figure Title <input id="cb-exp-title" type="text" value="${escHtml(item?.title || "ComfyBIO Figure")}" style="width:100%;padding:5px;box-sizing:border-box;" /></label>
        <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px;">
            <button id="cb-exp-cancel" type="button" style="padding:6px 12px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;cursor:pointer;">Cancel</button>
            <button id="cb-exp-go" type="button" style="padding:6px 14px;border:none;border-radius:6px;background:#7c3aed;color:#fff;font-weight:600;cursor:pointer;">Export</button>
        </div>`;
    overlay.appendChild(card);
    document.body.appendChild(overlay);
    card.querySelector("#cb-exp-cancel").addEventListener("click", () => overlay.remove());
    card.querySelector("#cb-exp-go").addEventListener("click", async () => {
        const fmt = card.querySelector("#cb-exp-fmt").value;
        const width_mm = Number(card.querySelector("#cb-exp-preset").value);
        const dpi = Number(card.querySelector("#cb-exp-dpi").value);
        const palette = card.querySelector("#cb-exp-pal").value;
        const title = card.querySelector("#cb-exp-title").value;
        const canvas = plotStage?.querySelector("canvas");
        const png_data_url = fmt === "png" && canvas ? canvas.toDataURL("image/png") : "";
        const payload = {
            format: fmt,
            width_mm,
            height_mm: Math.round(width_mm * 0.72),
            dpi,
            palette,
            title,
            png_data_url,
            points: plotStage?.querySelector("div")?._lastPlotPayload?.points || [],
        };
        const resp = await api.fetchApi("/comfybio/export_figure", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        if (resp.ok) {
            const blob = await resp.blob();
            const a = document.createElement("a");
            a.href = URL.createObjectURL(blob);
            a.download = `comfybio_figure.${fmt}`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            overlay.remove();
        }
    });
}

export async function openGenomeBrowserPanel(viewerCard, trackFiles, resultData) {
    if (!viewerCard) return;
    viewerCard.innerHTML = `<div style="padding:14px;">
        <div style="font-weight:700;font-size:13px;margin-bottom:8px;">🧬 ComfyBIO Genome Track Browser (${trackFiles.length} tracks)</div>
        <div id="cb-igv-host" style="min-height:240px;border:1px solid #cbd5e1;border-radius:6px;padding:10px;background:#f8fafc;"></div>
    </div>`;
    const host = viewerCard.querySelector("#cb-igv-host");
    const tracks = trackFiles.map((f) => ({
        name: f.rel_path || f.name,
        url: `/comfybio/track_file?path=${encodeURIComponent(f.path)}`,
        path: f.path,
    }));

    // Try bundled offline IGV.js first
    if (!globalThis.igv) {
        try {
            await new Promise((resolve, reject) => {
                const s = document.createElement("script");
                s.src = "./extensions/ComfyBIO/vendor/igv.min.js";
                s.onload = resolve;
                s.onerror = reject;
                document.head.appendChild(s);
            });
        } catch (_err) {
            // graceful offline fallback below
        }
    }

    if (globalThis.igv?.createBrowser) {
        host.innerHTML = "";
        await globalThis.igv.createBrowser(host, {
            locus: "all",
            tracks: tracks.map((t) => ({ name: t.name, url: t.url })),
        });
        return;
    }

    // Graceful lightweight Range-preview fallback when igv.min.js is not bundled
    host.innerHTML = `<div style="font-size:11.5px;color:#475569;margin-bottom:8px;">ℹ️ Local <code>web/vendor/igv.min.js</code> not bundled; displaying byte-range track inspector via <code>/comfybio/track_file</code> (HTTP 206 Range ready).</div>`;
    for (const tr of tracks.slice(0, 8)) {
        const row = document.createElement("div");
        row.style.cssText = "padding:6px 10px;margin-bottom:4px;background:#ffffff;border:1px solid #cbd5e1;border-radius:5px;font-family:monospace;font-size:11px;display:flex;justify-content:space-between;align-items:center;";
        row.innerHTML = `<span>📍 ${escHtml(tr.name)}</span><a href="${escHtml(tr.url)}" target="_blank" style="color:#0284c7;text-decoration:none;font-weight:600;">Stream / 206 Range</a>`;
        host.appendChild(row);
    }
}
