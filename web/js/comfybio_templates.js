import { api } from "../../../scripts/api.js";
import { app } from "../../../scripts/app.js";

function escHtml(s) {
    return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

let _envBannerEl = null;

export async function checkMissingWorkflowEnvBanner() {
    if (typeof document === "undefined" || !document.body) return;
    const meta = app?.graph?.extra?.comfybio;
    const envName = meta?.conda_env;
    if (!envName) {
        if (_envBannerEl) _envBannerEl.remove();
        _envBannerEl = null;
        return;
    }
    try {
        const resp = await api.fetchApi("/comfybio/envs/status");
        if (!resp.ok) return;
        const { envs = [] } = await resp.json();
        const hit = envs.find((e) => e.env_name === envName);
        if (!hit || hit.installed) {
            if (_envBannerEl) _envBannerEl.remove();
            _envBannerEl = null;
            return;
        }
        if (!_envBannerEl) {
            _envBannerEl = document.createElement("div");
            _envBannerEl.style.cssText =
                "position:fixed; top:12px; left:50%; transform:translateX(-50%); z-index:9200; background:#fffbeb; color:#92400e; border:1px solid #fcd34d; border-radius:10px; padding:8px 14px; font-size:12px; display:flex; align-items:center; gap:10px; box-shadow:0 8px 24px rgba(0,0,0,0.14);";
            document.body.appendChild(_envBannerEl);
        }
        _envBannerEl.innerHTML = `<span>⚠️ This workflow uses Conda env <code>${escHtml(envName)}</code> (not installed yet).</span>`;
        const instBtn = document.createElement("button");
        instBtn.type = "button";
        instBtn.textContent = "Install Now";
        instBtn.style.cssText = "padding:4px 10px; border-radius:6px; border:none; background:#d97706; color:#fff; font-weight:600; cursor:pointer;";
        instBtn.addEventListener("click", async () => {
            instBtn.disabled = true;
            instBtn.textContent = "Installing...";
            await api.fetchApi("/comfybio/envs/install", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ env_name: envName }),
            });
        });
        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.textContent = "✕";
        closeBtn.style.cssText = "background:transparent; border:none; color:#92400e; cursor:pointer;";
        closeBtn.addEventListener("click", () => {
            _envBannerEl?.remove();
            _envBannerEl = null;
        });
        _envBannerEl.append(instBtn, closeBtn);
    } catch (_err) {
        // non-fatal
    }
}

export async function openTemplatesGalleryModal() {
    if (typeof document === "undefined" || !document.body) return;
    const resp = await api.fetchApi("/comfybio/workflows");
    const data = resp.ok ? await resp.json() : { workflows: [] };
    const workflows = data.workflows || [];

    const overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed; inset:0; z-index:10020; background:rgba(15,23,42,0.58); display:flex; align-items:center; justify-content:center; padding:18px;";
    const panel = document.createElement("div");
    panel.style.cssText = "width:min(1040px, 95vw); max-height:86vh; background:#ffffff; color:#0f172a; border-radius:12px; border:1px solid #cbd5e1; display:flex; flex-direction:column; overflow:hidden; font-family:system-ui,-apple-system,sans-serif;";
    overlay.appendChild(panel);

    const header = document.createElement("div");
    header.style.cssText = "padding:12px 16px; background:#0f172a; color:#f8fafc; display:flex; align-items:center; justify-content:space-between; gap:10px;";
    header.innerHTML = `<div style="font-weight:700; font-size:14px;">🧬 nf-core Workflow Template Gallery (${workflows.length})</div>`;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.textContent = "✕";
    closeBtn.style.cssText = "background:transparent;border:none;color:#cbd5e1;font-size:16px;cursor:pointer;";
    closeBtn.addEventListener("click", () => overlay.remove());
    header.appendChild(closeBtn);
    panel.appendChild(header);

    const filterRow = document.createElement("div");
    filterRow.style.cssText = "padding:10px 14px; background:#f8fafc; border-bottom:1px solid #e2e8f0; display:flex; flex-wrap:wrap; gap:8px; align-items:center;";
    const searchInput = document.createElement("input");
    searchInput.type = "search";
    searchInput.placeholder = "Search workflows (e.g. rnaseq, sarek, single-cell, crispr)...";
    searchInput.style.cssText = "flex:1; min-width:220px; padding:6px 10px; border:1px solid #cbd5e1; border-radius:6px; font-size:12px;";
    const domains = ["All", ...Array.from(new Set(workflows.map((w) => w.domain))).sort()];
    let activeDomain = "All";
    const domainWrap = document.createElement("div");
    domainWrap.style.cssText = "display:flex; flex-wrap:wrap; gap:4px;";
    filterRow.append(searchInput, domainWrap);
    panel.appendChild(filterRow);

    const grid = document.createElement("div");
    grid.style.cssText = "flex:1; overflow:auto; padding:14px; display:grid; grid-template-columns:repeat(auto-fill, minmax(290px, 1fr)); gap:10px;";
    panel.appendChild(grid);

    const renderCards = () => {
        const q = searchInput.value.trim().toLowerCase();
        grid.innerHTML = "";
        for (const wf of workflows) {
            if (activeDomain !== "All" && wf.domain !== activeDomain) continue;
            if (q && !`${wf.name} ${wf.title} ${wf.domain}`.toLowerCase().includes(q)) continue;
            const card = document.createElement("div");
            card.style.cssText = "border:1px solid #cbd5e1; border-radius:10px; padding:11px 12px; display:flex; flex-direction:column; gap:6px; background:#ffffff; cursor:pointer;";
            const envBadge = wf.env_ready
                ? `<span style="background:#dcfce7;color:#166534;padding:1px 6px;border-radius:999px;font-size:10.5px;">Env Ready ✅</span>`
                : `<span style="background:#fef3c7;color:#92400e;padding:1px 6px;border-radius:999px;font-size:10.5px;">Needs Install ⚠️</span>`;
            const dataBadge = wf.test_data_ready
                ? `<span style="background:#e0f2fe;color:#075985;padding:1px 6px;border-radius:999px;font-size:10.5px;">Test Data</span>`
                : "";
            card.innerHTML = `
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                    <strong style="font-size:12.5px;">${escHtml(wf.name)}</strong>
                    <span style="font-size:10.5px;color:#475569;">${wf.node_count} nodes</span>
                </div>
                <div style="font-size:11px;color:#475569;line-height:1.35;">${escHtml(wf.title)}</div>
                <div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:auto;padding-top:4px;">${envBadge} ${dataBadge}</div>
            `;
            card.addEventListener("click", async () => {
                const r2 = await api.fetchApi(`/comfybio/workflows/${encodeURIComponent(wf.name)}`);
                if (r2.ok) {
                    const wfJson = await r2.json();
                    await app.loadGraphData?.(wfJson);
                    overlay.remove();
                    checkMissingWorkflowEnvBanner();
                }
            });
            grid.appendChild(card);
        }
    };

    for (const dom of domains) {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.textContent = dom;
        pill.style.cssText = "padding:3px 9px; border-radius:999px; border:1px solid #cbd5e1; background:#ffffff; cursor:pointer; font-size:11px; font-weight:600;";
        pill.addEventListener("click", () => {
            activeDomain = dom;
            renderCards();
        });
        domainWrap.appendChild(pill);
    }

    searchInput.addEventListener("input", renderCards);
    overlay.addEventListener("click", (e) => {
        if (e.target === overlay) overlay.remove();
    });
    document.body.appendChild(overlay);
    renderCards();
}
