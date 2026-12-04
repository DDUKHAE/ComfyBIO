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

function _drawInlineFolderIcon(ctx, cx, cy, strokeColor, fillColor) {
    // 11x8.5 px crisp vector folder path centered at (cx, cy)
    const x = cx - 5.5;
    const y = cy - 4.25;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x + 1, y + 1.5);
    ctx.lineTo(x + 1, y + 7.5);
    ctx.quadraticCurveTo(x + 1, y + 8.5, x + 2, y + 8.5);
    ctx.lineTo(x + 10, y + 8.5);
    ctx.quadraticCurveTo(x + 11, y + 8.5, x + 11, y + 7.5);
    ctx.lineTo(x + 11, y + 3);
    ctx.quadraticCurveTo(x + 11, y + 2, x + 10, y + 2);
    ctx.lineTo(x + 5.6, y + 2);
    ctx.lineTo(x + 4.3, y + 0.5);
    ctx.lineTo(x + 2, y + 0.5);
    ctx.quadraticCurveTo(x + 1, y + 0.5, x + 1, y + 1.5);
    ctx.closePath();
    if (fillColor) {
        ctx.fillStyle = fillColor;
        ctx.fill();
    }
    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = 1.2;
    ctx.lineJoin = "round";
    ctx.stroke();
    ctx.restore();
}

function _makeBioPathWidget(node, inputName, inputData, typeName) {
    const cfg = Array.isArray(inputData) && inputData[1] && typeof inputData[1] === "object" ? inputData[1] : {};
    const defVal = cfg.default ?? "";
    const w = node.addWidget("string", inputName, defVal, () => {}, {
        serialize: true,
        multiline: Boolean(cfg.multiline),
        advanced: Boolean(cfg.advanced),
    });
    w.advanced = Boolean(cfg.advanced);
    w._bioType = typeName;
    w._bioExts = Array.isArray(cfg.bio_extensions) ? cfg.bio_extensions : [];

    const origDrawWidget = w.drawWidget;
    const origOnClick = w.onClick;

    w.drawWidget = function (ctx, options = {}) {
        const width = options.width ?? this.width ?? node.size?.[0] ?? 240;
        const showText = options.showText ?? true;
        const showFolder = typeName !== "BIO_WORKSPACE" && !this.computedDisabled && showText && width >= 120;
        if (typeof this.drawWidgetShape === "function" && typeof this.drawTruncatingText === "function") {
            ctx.save();
            this.drawWidgetShape(ctx, options);
            if (showText) {
                this.drawTruncatingText({
                    ctx,
                    width,
                    leftPadding: 0,
                    rightPadding: showFolder ? 18 : 0,
                });
            }
            if (showFolder) {
                const h = this.height || 20;
                const y = this.y || 0;
                const divX = width - 38;
                ctx.beginPath();
                ctx.moveTo(divX, y + 4);
                ctx.lineTo(divX, y + h - 4);
                ctx.strokeStyle = "rgba(148, 163, 184, 0.28)";
                ctx.lineWidth = 1;
                ctx.stroke();
                _drawInlineFolderIcon(
                    ctx,
                    width - 26.5,
                    y + h * 0.5,
                    "#cbd5e1",
                    "rgba(148, 163, 184, 0.16)"
                );
            }
            ctx.restore();
        } else if (origDrawWidget) {
            origDrawWidget.call(this, ctx, options);
        }
    };

    w.onClick = function (options) {
        const ev = options?.e;
        const targetNode = options?.node || node;
        const widgetWidth = this.width || targetNode?.size?.[0] || 0;
        const localX =
            ev && Number.isFinite(ev.canvasX) && targetNode?.pos
                ? ev.canvasX - targetNode.pos[0]
                : -1;
        if (
            typeName !== "BIO_WORKSPACE" &&
            !this.computedDisabled &&
            widgetWidth >= 120 &&
            localX >= widgetWidth - 38 &&
            localX <= widgetWidth - 12
        ) {
            openFileBrowserModal({
                initialPath: String(this.value || "").trim(),
                bioType: typeName.split(",")[0],
                exts: this._bioExts,
                onSelect: (chosen) => {
                    if (typeof this.setValue === "function") {
                        this.setValue(chosen, options);
                    } else {
                        this.value = chosen;
                        if (typeof this.callback === "function") this.callback(chosen);
                    }
                    targetNode?.setDirtyCanvas?.(true, true);
                },
            });
            return;
        }
        if (origOnClick) {
            return origOnClick.call(this, options);
        }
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
