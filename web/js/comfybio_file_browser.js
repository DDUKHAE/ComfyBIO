import { api } from "../../../scripts/api.js";

function escHtml(s) {
    return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

export function openFileBrowserModal({
    initialPath = "",
    bioType = "",
    exts = [],
    allowMultiple = true,
    onSelect = null,
} = {}) {
    if (typeof document === "undefined" || !document.body) return;

    const overlay = document.createElement("div");
    overlay.style.cssText =
        "position:fixed; inset:0; z-index:10050; background:rgba(15,23,42,0.58); display:flex; align-items:center; justify-content:center; padding:18px;";
    const panel = document.createElement("div");
    panel.style.cssText =
        "width:min(820px, 95vw); max-height:84vh; background:#ffffff; color:#0f172a; border-radius:12px; border:1px solid #cbd5e1; box-shadow:0 24px 60px rgba(15,23,42,0.35); display:flex; flex-direction:column; overflow:hidden; font-family:system-ui,-apple-system,sans-serif;";
    overlay.appendChild(panel);

    const header = document.createElement("div");
    header.style.cssText =
        "padding:12px 16px; background:#0f172a; color:#f8fafc; display:flex; align-items:center; justify-content:space-between; gap:10px;";
    header.innerHTML = `<div style="font-weight:700; font-size:13.5px;">📂 ComfyBIO Server File Browser ${bioType ? `<span style="background:#334155;padding:2px 7px;border-radius:999px;font-size:11px;margin-left:6px;">${escHtml(bioType)}</span>` : ""}</div>`;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.textContent = "✕";
    closeBtn.style.cssText = "background:transparent;border:none;color:#cbd5e1;font-size:16px;cursor:pointer;padding:2px 6px;";
    closeBtn.addEventListener("click", () => overlay.remove());
    header.appendChild(closeBtn);
    panel.appendChild(header);

    const rootsBar = document.createElement("div");
    rootsBar.style.cssText = "padding:8px 14px; background:#f8fafc; border-bottom:1px solid #e2e8f0; display:flex; flex-wrap:wrap; gap:6px; align-items:center;";
    panel.appendChild(rootsBar);

    const pathBar = document.createElement("div");
    pathBar.style.cssText = "padding:8px 14px; border-bottom:1px solid #e2e8f0; display:flex; align-items:center; gap:8px;";
    const upBtn = document.createElement("button");
    upBtn.type = "button";
    upBtn.textContent = "⬆ Up";
    upBtn.style.cssText = "padding:4px 10px; border-radius:6px; border:1px solid #cbd5e1; background:#ffffff; cursor:pointer; font-size:12px;";
    const curPathEl = document.createElement("input");
    curPathEl.type = "text";
    curPathEl.value = initialPath;
    curPathEl.style.cssText = "flex:1; padding:5px 9px; border:1px solid #cbd5e1; border-radius:6px; font-family:monospace; font-size:12px;";
    const goBtn = document.createElement("button");
    goBtn.type = "button";
    goBtn.textContent = "Open";
    goBtn.style.cssText = "padding:5px 12px; border-radius:6px; border:1px solid #0284c7; background:#0284c7; color:#fff; font-weight:600; cursor:pointer; font-size:12px;";
    pathBar.append(upBtn, curPathEl, goBtn);
    panel.appendChild(pathBar);

    const fastqBanner = document.createElement("div");
    fastqBanner.style.cssText = "display:none; padding:6px 14px; background:#ecfdf5; color:#065f46; border-bottom:1px solid #a7f3d0; font-size:12px; font-weight:600;";
    panel.appendChild(fastqBanner);

    const listEl = document.createElement("div");
    listEl.style.cssText = "flex:1; overflow:auto; padding:10px 14px; display:flex; flex-direction:column; gap:4px; min-height:240px;";
    panel.appendChild(listEl);

    const footer = document.createElement("div");
    footer.style.cssText = "padding:10px 14px; background:#f8fafc; border-top:1px solid #e2e8f0; display:flex; align-items:center; justify-content:space-between; gap:10px;";
    const selInfo = document.createElement("div");
    selInfo.style.cssText = "font-size:12px; color:#475569; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;";
    const btnGroup = document.createElement("div");
    btnGroup.style.cssText = "display:flex; gap:8px;";
    const useDirBtn = document.createElement("button");
    useDirBtn.type = "button";
    useDirBtn.textContent = "Select Current Folder";
    useDirBtn.style.cssText = "padding:6px 12px; border-radius:6px; border:1px solid #cbd5e1; background:#ffffff; cursor:pointer; font-size:12px; font-weight:600;";
    const confirmBtn = document.createElement("button");
    confirmBtn.type = "button";
    confirmBtn.textContent = "Use Selected";
    confirmBtn.style.cssText = "padding:6px 14px; border-radius:6px; border:none; background:#16a34a; color:#ffffff; cursor:pointer; font-size:12px; font-weight:600;";
    btnGroup.append(useDirBtn, confirmBtn);
    footer.append(selInfo, btnGroup);
    panel.appendChild(footer);

    let currentDir = initialPath || "";
    let parentDir = "";
    const selectedFiles = new Set();

    const updateFooter = () => {
        if (selectedFiles.size > 0) {
            selInfo.textContent = `${selectedFiles.size} file(s) selected`;
        } else {
            selInfo.textContent = currentDir ? `Folder: ${currentDir}` : "Choose a folder or file";
        }
    };

    const loadDir = async (dirPath) => {
        selectedFiles.clear();
        const qs = new URLSearchParams();
        if (dirPath) qs.set("path", dirPath);
        if (Array.isArray(exts) && exts.length) qs.set("exts", exts.join(","));
        const resp = await api.fetchApi(`/comfybio/fs/list?${qs.toString()}`);
        const data = await resp.json();
        listEl.innerHTML = "";
        if (!resp.ok) {
            listEl.innerHTML = `<div style="padding:16px;color:#b91c1c;">${escHtml(data.error || `HTTP ${resp.status}`)}</div>`;
            return;
        }
        currentDir = data.path || "";
        parentDir = data.parent || "";
        curPathEl.value = currentDir;
        if (data.fastq_summary) {
            fastqBanner.style.display = "block";
            fastqBanner.textContent = `🧬 ${data.fastq_summary}`;
        } else {
            fastqBanner.style.display = "none";
        }
        for (const entry of data.entries || []) {
            const row = document.createElement("div");
            row.style.cssText = "display:flex; align-items:center; justify-content:space-between; padding:6px 10px; border:1px solid #e2e8f0; border-radius:6px; cursor:pointer; font-size:12px;";
            row.innerHTML = `<span>${entry.is_dir ? "📁" : "📄"} <strong>${escHtml(entry.name)}</strong></span><span style="font-size:11px;color:#64748b;">${entry.is_dir ? escHtml(entry.bio_type) : `${(entry.size / 1024).toFixed(1)} KB · ${escHtml(entry.bio_type)}`}</span>`;
            row.addEventListener("click", () => {
                if (entry.is_dir) {
                    loadDir(entry.path);
                    return;
                }
                if (!allowMultiple) selectedFiles.clear();
                if (selectedFiles.has(entry.path)) {
                    selectedFiles.delete(entry.path);
                    row.style.background = "";
                } else {
                    selectedFiles.add(entry.path);
                    row.style.background = "#eff6ff";
                }
                updateFooter();
            });
            row.addEventListener("dblclick", () => {
                if (!entry.is_dir && onSelect) {
                    onSelect(entry.path);
                    overlay.remove();
                }
            });
            listEl.appendChild(row);
        }
        updateFooter();
    };

    upBtn.addEventListener("click", () => parentDir && loadDir(parentDir));
    goBtn.addEventListener("click", () => loadDir(curPathEl.value.trim()));
    useDirBtn.addEventListener("click", () => {
        if (currentDir && onSelect) {
            onSelect(currentDir);
            overlay.remove();
        }
    });
    confirmBtn.addEventListener("click", () => {
        const val = selectedFiles.size > 0 ? Array.from(selectedFiles).join(",") : currentDir;
        if (val && onSelect) {
            onSelect(val);
            overlay.remove();
        }
    });
    overlay.addEventListener("click", (e) => {
        if (e.target === overlay) overlay.remove();
    });

    document.body.appendChild(overlay);
    (async () => {
        try {
            const resp = await api.fetchApi("/comfybio/fs/roots");
            if (resp.ok) {
                const { roots = [] } = await resp.json();
                for (const rt of roots) {
                    const chip = document.createElement("button");
                    chip.type = "button";
                    chip.textContent = `${rt.label} (${rt.free_gb} GB free)`;
                    chip.style.cssText = "padding:3px 9px; border-radius:999px; border:1px solid #cbd5e1; background:#ffffff; cursor:pointer; font-size:11px; font-weight:600;";
                    chip.addEventListener("click", () => loadDir(rt.path));
                    rootsBar.appendChild(chip);
                }
                if (!currentDir && roots[0]) currentDir = roots[0].path;
            }
        } catch (_err) {
            // fallback cleanly
        }
        await loadDir(currentDir);
    })();
}
