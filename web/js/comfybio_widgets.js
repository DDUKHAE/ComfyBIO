import { app } from "../../../scripts/app.js";
import { openFileBrowserModal } from "./comfybio_file_browser.js";

export const BIO_TYPE_COLORS = {
    BIO_FASTQ: "#22c55e",
    BIO_ALIGNMENT: "#3b82f6",
    BIO_VCF: "#a855f7",
    BIO_FASTA: "#f59e0b",
    BIO_ANNOTATION: "#ec4899",
    BIO_INDEX: "#64748b",
    BIO_MATRIX: "#06b6d4",
    BIO_H5AD: "#e11d48",
    BIO_TRACK: "#14b8a6",
    BIO_METADATA: "#8b5cf6",
    BIO_DIR: "#94a3b8",
    BIO_WORKSPACE: "#0f172a",
};

const BIO_ALL_WIDGET_TYPES = [
    "BIO_FASTQ",
    "BIO_ALIGNMENT",
    "BIO_VCF",
    "BIO_FASTA",
    "BIO_ANNOTATION",
    "BIO_INDEX",
    "BIO_MATRIX",
    "BIO_H5AD",
    "BIO_TRACK",
    "BIO_METADATA",
    "BIO_DIR",
    "BIO_WORKSPACE",
    "BIO_FASTQ,BIO_ALIGNMENT,BIO_VCF,BIO_FASTA,BIO_ANNOTATION,BIO_INDEX,BIO_MATRIX,BIO_H5AD,BIO_TRACK,BIO_METADATA,BIO_DIR,STRING",
    "BIO_FASTQ,BIO_FASTA",
    "BIO_ALIGNMENT,BIO_ANNOTATION",
    "BIO_ALIGNMENT,BIO_MATRIX",
    "BIO_MATRIX,BIO_ANNOTATION",
    "BIO_MATRIX,BIO_METADATA",
    "BIO_DIR,BIO_MATRIX",
    "BIO_DIR,BIO_FASTA",
    "BIO_DIR,BIO_H5AD",
    "BIO_TRACK,BIO_ALIGNMENT",
    "BIO_TRACK,BIO_MATRIX",
    "BIO_H5AD,BIO_MATRIX",
    "BIO_ANNOTATION,STRING",
];

function _makeBioPathWidget(node, inputName, inputData, typeName) {
    const cfg = Array.isArray(inputData) && inputData[1] && typeof inputData[1] === "object" ? inputData[1] : {};
    const defVal = cfg.default ?? "";
    const w = node.addWidget("string", inputName, defVal, () => {}, { serialize: true, multiline: Boolean(cfg.multiline) });
    w._bioType = typeName;
    w._bioExts = Array.isArray(cfg.bio_extensions) ? cfg.bio_extensions : [];

    const origDraw = w.draw;
    const origMouse = w.mouse;

    w.draw = function (ctx, targetNode, widgetWidth, y, widgetHeight) {
        if (origDraw) origDraw.call(this, ctx, targetNode, widgetWidth, y, widgetHeight);
        if (typeName === "BIO_WORKSPACE") return;
        const btnW = 22;
        const bx = widgetWidth - btnW - 6;
        const by = y + 2;
        const bh = Math.max(14, widgetHeight - 4);
        ctx.save();
        ctx.fillStyle = "#1e293b";
        ctx.strokeStyle = BIO_TYPE_COLORS[typeName.split(",")[0]] || "#64748b";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(bx, by, btnW, bh, 4);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#f8fafc";
        ctx.font = "11px sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("📂", bx + btnW / 2, by + bh / 2);
        ctx.restore();
    };

    w.mouse = function (event, pos, targetNode) {
        if (typeName !== "BIO_WORKSPACE" && event?.type === "pointerdown" && pos && targetNode?.size) {
            const widgetWidth = targetNode.size[0];
            if (pos[0] >= widgetWidth - 32 && pos[0] <= widgetWidth - 4) {
                openFileBrowserModal({
                    initialPath: String(w.value || "").trim(),
                    bioType: typeName.split(",")[0],
                    exts: w._bioExts,
                    onSelect: (chosen) => {
                        w.value = chosen;
                        if (typeof w.callback === "function") w.callback(chosen);
                        targetNode.setDirtyCanvas?.(true, true);
                    },
                });
                return true;
            }
        }
        return origMouse ? origMouse.call(this, event, pos, targetNode) : false;
    };

    return { widget: w };
}

export function getBioCustomWidgets() {
    const handlers = {};
    for (const btype of BIO_ALL_WIDGET_TYPES) {
        handlers[btype] = (node, inputName, inputData) => _makeBioPathWidget(node, inputName, inputData, btype);
    }
    return handlers;
}

export function applyBioSocketPalette() {
    if (typeof globalThis === "undefined" || !globalThis.LGraphCanvas?.link_type_colors) return;
    Object.assign(globalThis.LGraphCanvas.link_type_colors, BIO_TYPE_COLORS);
}

export function validateBioPortTypesCompatible(srcType, dstType) {
    if (!srcType || !dstType || srcType === "*" || dstType === "*") return true;
    const srcParts = String(srcType).split(",").map((x) => x.trim()).filter(Boolean);
    const dstParts = new Set(String(dstType).split(",").map((x) => x.trim()).filter(Boolean));
    if (dstParts.has("*")) return true;
    return srcParts.some((p) => dstParts.has(p));
}

export function installBioConnectionGuard() {
    const LG = typeof globalThis !== "undefined" ? globalThis.LGraphNode : null;
    if (!LG || LG.prototype._comfybioTypeGuard) return;
    const origConnect = LG.prototype.connect;
    LG.prototype.connect = function (slot, targetNode, targetSlot) {
        try {
            const outSlot = this.outputs?.[slot];
            const inSlot = targetNode?.inputs?.[typeof targetSlot === "number" ? targetSlot : 0];
            if (outSlot?.type && inSlot?.type && String(outSlot.type).startsWith("BIO_")) {
                if (!validateBioPortTypesCompatible(outSlot.type, inSlot.type)) {
                    const msg = `Type mismatch: ${outSlot.type} cannot connect to ${inSlot.type}`;
                    app?.ui?.dialog?.show?.(msg);
                    console.warn("[ComfyBIO]", msg);
                    return null;
                }
            }
        } catch (_err) {
            // leave default behavior intact if custom check fails
        }
        return origConnect.apply(this, arguments);
    };
    LG.prototype._comfybioTypeGuard = true;
}
