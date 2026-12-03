import { api } from "../../../scripts/api.js";

function escHtml(s) {
    return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

let _activeLogEl = null;

export function handleEnvProgressEvent(detail) {
    if (!_activeLogEl || !detail) return;
    const row = document.createElement("div");
    row.textContent = `[${detail.env_name}] (${detail.elapsed_s ?? 0}s) ${detail.line || detail.phase}`;
    _activeLogEl.appendChild(row);
    _activeLogEl.scrollTop = _activeLogEl.scrollHeight;
}

export async function openEnvManagerModal() {
    if (typeof document === "undefined" || !document.body) return;
    const resp = await api.fetchApi("/comfybio/envs/status");
    const data = resp.ok ? await resp.json() : { envs: [] };

    const overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed; inset:0; z-index:10030; background:rgba(15,23,42,0.58); display:flex; align-items:center; justify-content:center; padding:18px;";
    const panel = document.createElement("div");
    panel.style.cssText = "width:min(880px, 95vw); max-height:85vh; background:#ffffff; color:#0f172a; border-radius:12px; border:1px solid #cbd5e1; display:flex; flex-direction:column; overflow:hidden; font-family:system-ui,-apple-system,sans-serif;";
    overlay.appendChild(panel);

    const header = document.createElement("div");
    header.style.cssText = "padding:12px 16px; background:#0f172a; color:#f8fafc; display:flex; align-items:center; justify-content:space-between;";
    header.innerHTML = `<div style="font-weight:700; font-size:14px;">📦 Conda Environments (${(data.envs || []).length} specs)</div>`;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.textContent = "✕";
    closeBtn.style.cssText = "background:transparent;border:none;color:#cbd5e1;font-size:16px;cursor:pointer;";
    closeBtn.addEventListener("click", () => {
        _activeLogEl = null;
        overlay.remove();
    });
    header.appendChild(closeBtn);
    panel.appendChild(header);

    const tableWrap = document.createElement("div");
    tableWrap.style.cssText = "flex:1; overflow:auto; padding:12px 14px;";
    panel.appendChild(tableWrap);

    const logBox = document.createElement("div");
    logBox.style.cssText = "height:120px; overflow:auto; padding:8px 12px; background:#0f172a; color:#e2e8f0; font-family:monospace; font-size:11px; border-top:1px solid #334155;";
    logBox.textContent = "Environment installer logs appear here during Conda creation.";
    _activeLogEl = logBox;
    panel.appendChild(logBox);

    const renderRows = (envs) => {
        tableWrap.innerHTML = "";
        for (const item of envs) {
            const row = document.createElement("div");
            row.style.cssText = "display:flex; align-items:center; justify-content:space-between; padding:6px 10px; border-bottom:1px solid #e2e8f0; font-size:12px; gap:10px;";
            const badge = item.installed
                ? `<span style="background:#dcfce7;color:#166534;padding:1px 8px;border-radius:999px;font-size:11px;">Ready</span>`
                : `<span style="background:#f1f5f9;color:#475569;padding:1px 8px;border-radius:999px;font-size:11px;">Not Installed</span>`;
            const left = document.createElement("div");
            left.innerHTML = `<strong>${escHtml(item.env_name)}</strong> ${badge}`;
            const right = document.createElement("div");
            if (!item.installed) {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.textContent = "Install";
                btn.style.cssText = "padding:3px 10px; border-radius:6px; border:none; background:#0284c7; color:#fff; cursor:pointer; font-size:11px;";
                btn.addEventListener("click", async () => {
                    btn.disabled = true;
                    btn.textContent = "Running...";
                    await api.fetchApi("/comfybio/envs/install", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ env_name: item.env_name }),
                    });
                });
                right.appendChild(btn);
            } else {
                const rmBtn = document.createElement("button");
                rmBtn.type = "button";
                rmBtn.textContent = "Remove";
                rmBtn.style.cssText = "padding:3px 10px; border-radius:6px; border:1px solid #fca5a5; background:#fef2f2; color:#b91c1c; cursor:pointer; font-size:11px;";
                rmBtn.addEventListener("click", async () => {
                    const typed = globalThis.prompt?.(`Type '${item.env_name}' to remove this Conda env:`, "");
                    if (typed === item.env_name) {
                        await api.fetchApi(`/comfybio/envs/${encodeURIComponent(item.env_name)}`, {
                            method: "DELETE",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ confirm_name: typed }),
                        });
                        const fresh = await (await api.fetchApi("/comfybio/envs/status")).json();
                        renderRows(fresh.envs || []);
                    }
                });
                right.appendChild(rmBtn);
            }
            row.append(left, right);
            tableWrap.appendChild(row);
        }
    };

    renderRows(data.envs || []);
    overlay.addEventListener("click", (e) => {
        if (e.target === overlay) {
            _activeLogEl = null;
            overlay.remove();
        }
    });
    document.body.appendChild(overlay);
}
