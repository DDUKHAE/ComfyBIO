import { api } from "../../../scripts/api.js";

function parseCsvRows(text) {
    return String(text || "")
        .split(/\r?\n/)
        .map((ln) => ln.trim())
        .filter(Boolean)
        .map((ln) => ln.split(",").map((c) => c.trim()));
}

export function openSampleSheetEditorModal(node, targetWidget) {
    if (typeof document === "undefined" || !document.body) return;
    const rawText = String(targetWidget?.value || "");
    const parsed = parseCsvRows(rawText);
    let headers = parsed.length ? parsed[0] : ["sample", "fastq_1", "fastq_2", "condition", "batch"];
    let rows = parsed.length > 1 ? parsed.slice(1) : [];

    const overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed; inset:0; z-index:10040; background:rgba(15,23,42,0.58); display:flex; align-items:center; justify-content:center; padding:18px;";
    const panel = document.createElement("div");
    panel.style.cssText = "width:min(960px, 95vw); max-height:86vh; background:#ffffff; color:#0f172a; border-radius:12px; border:1px solid #cbd5e1; display:flex; flex-direction:column; overflow:hidden; font-family:system-ui,-apple-system,sans-serif;";
    overlay.appendChild(panel);

    const header = document.createElement("div");
    header.style.cssText = "padding:12px 16px; background:#0f172a; color:#f8fafc; display:flex; align-items:center; justify-content:space-between;";
    header.innerHTML = `<div style="font-weight:700; font-size:14px;">📝 ComfyBIO SampleSheet Editor</div>`;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.textContent = "✕";
    closeBtn.style.cssText = "background:transparent;border:none;color:#cbd5e1;font-size:16px;cursor:pointer;";
    closeBtn.addEventListener("click", () => overlay.remove());
    header.appendChild(closeBtn);
    panel.appendChild(header);

    const scanBar = document.createElement("div");
    scanBar.style.cssText = "padding:8px 14px; background:#f8fafc; border-bottom:1px solid #e2e8f0; display:flex; gap:8px; align-items:center;";
    const dirInput = document.createElement("input");
    dirInput.type = "text";
    dirInput.placeholder = "FASTQ directory to auto-scan...";
    dirInput.style.cssText = "flex:1; padding:5px 9px; border:1px solid #cbd5e1; border-radius:6px; font-family:monospace; font-size:12px;";
    const scanBtn = document.createElement("button");
    scanBtn.type = "button";
    scanBtn.textContent = "Scan FASTQ Directory";
    scanBtn.style.cssText = "padding:5px 12px; border-radius:6px; border:none; background:#0284c7; color:#fff; font-weight:600; cursor:pointer; font-size:12px;";
    const addRowBtn = document.createElement("button");
    addRowBtn.type = "button";
    addRowBtn.textContent = "+ Add Row";
    addRowBtn.style.cssText = "padding:5px 10px; border-radius:6px; border:1px solid #cbd5e1; background:#fff; cursor:pointer; font-size:12px;";
    scanBar.append(dirInput, scanBtn, addRowBtn);
    panel.appendChild(scanBar);

    const warnBanner = document.createElement("div");
    warnBanner.style.cssText = "padding:6px 14px; background:#fefce8; color:#854d0e; font-size:11.5px; border-bottom:1px solid #fef08a;";
    panel.appendChild(warnBanner);

    const tableWrap = document.createElement("div");
    tableWrap.style.cssText = "flex:1; overflow:auto; padding:12px 14px;";
    panel.appendChild(tableWrap);

    const validateRows = () => {
        const seen = new Set();
        const warns = [];
        const condCounts = {};
        for (const r of rows) {
            const sid = (r[0] || "").trim();
            if (!sid) warns.push("Empty sample ID");
            if (seen.has(sid)) warns.push(`Duplicate sample ID: ${sid}`);
            seen.add(sid);
            if (/[.,\s]/.test(sid)) warns.push(`Sample ID '${sid}' contains '.', ',' or space`);
            const c = r[headers.indexOf("condition")] || "";
            if (c) condCounts[c] = (condCounts[c] || 0) + 1;
        }
        for (const [k, v] of Object.entries(condCounts)) {
            if (v < 2) warns.push(`Condition '${k}' has < 2 replicates (${v})`);
        }
        warnBanner.textContent = warns.length ? `⚠️ ${warns.join(" | ")}` : `✅ Valid sheet (${rows.length} samples)`;
    };

    const renderTable = () => {
        tableWrap.innerHTML = "";
        const tbl = document.createElement("table");
        tbl.style.cssText = "width:100%; border-collapse:collapse; font-size:12px;";
        const thead = document.createElement("thead");
        const htr = document.createElement("tr");
        for (const h of headers) {
            const th = document.createElement("th");
            th.textContent = h;
            th.style.cssText = "text-align:left; padding:6px; background:#f1f5f9; border:1px solid #cbd5e1;";
            htr.appendChild(th);
        }
        htr.appendChild(document.createElement("th"));
        thead.appendChild(htr);
        tbl.appendChild(thead);

        const tbody = document.createElement("tbody");
        rows.forEach((r, rIdx) => {
            const tr = document.createElement("tr");
            headers.forEach((_, cIdx) => {
                const td = document.createElement("td");
                td.style.cssText = "padding:3px; border:1px solid #e2e8f0;";
                const inp = document.createElement("input");
                inp.type = "text";
                inp.value = r[cIdx] ?? "";
                inp.style.cssText = "width:100%; box-sizing:border-box; border:none; padding:4px; font-size:11.5px; font-family:monospace;";
                inp.addEventListener("input", () => {
                    rows[rIdx][cIdx] = inp.value.trim();
                    validateRows();
                });
                td.appendChild(inp);
                tr.appendChild(td);
            });
            const delTd = document.createElement("td");
            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.textContent = "🗑";
            delBtn.addEventListener("click", () => {
                rows.splice(rIdx, 1);
                renderTable();
            });
            delTd.appendChild(delBtn);
            tr.appendChild(delTd);
            tbody.appendChild(tr);
        });
        tbl.appendChild(tbody);
        tableWrap.appendChild(tbl);
        validateRows();
    };

    scanBtn.addEventListener("click", async () => {
        const resp = await api.fetchApi(`/comfybio/fs/scan_samples?path=${encodeURIComponent(dirInput.value.trim())}`);
        if (resp.ok) {
            const { samples = [] } = await resp.json();
            headers = ["sample", "fastq_1", "fastq_2", "condition", "batch"];
            rows = samples.map((s) => [s.sample, s.fastq_1, s.fastq_2 || "", s.condition || "unknown", "batch1"]);
            renderTable();
        }
    });
    addRowBtn.addEventListener("click", () => {
        rows.push(new Array(headers.length).fill(""));
        renderTable();
    });

    const footer = document.createElement("div");
    footer.style.cssText = "padding:10px 14px; background:#f8fafc; border-top:1px solid #e2e8f0; display:flex; justify-content:flex-end; gap:8px;";
    const applyBtn = document.createElement("button");
    applyBtn.type = "button";
    applyBtn.textContent = "Apply to SampleSheet Node";
    applyBtn.style.cssText = "padding:6px 14px; border-radius:6px; border:none; background:#16a34a; color:#fff; font-weight:600; cursor:pointer;";
    applyBtn.addEventListener("click", () => {
        const csvOut = [headers.join(","), ...rows.map((r) => headers.map((_, i) => r[i] || "").join(","))].join("\n");
        if (targetWidget) {
            targetWidget.value = csvOut;
            if (typeof targetWidget.callback === "function") targetWidget.callback(csvOut);
            node?.setDirtyCanvas?.(true, true);
        }
        overlay.remove();
    });
    footer.appendChild(applyBtn);
    panel.appendChild(footer);
    document.body.appendChild(overlay);
    renderTable();
}
