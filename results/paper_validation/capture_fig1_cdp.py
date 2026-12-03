#!/usr/bin/env python3
"""Minimal stdlib Chrome DevTools Protocol client for clean ComfyBIO UI captures."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import socket
import struct
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path


CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
]


def _find_chrome() -> str:
    env_bin = os.environ.get("CHROME_BIN", "").strip()
    if env_bin:
        return env_bin
    for cand in CHROME_CANDIDATES:
        if cand.startswith("/") and Path(cand).is_file():
            return cand
    raise RuntimeError("Google Chrome binary not found for CDP capture")


class _CDPClient:
    """Tiny RFC6455 localhost WebSocket client for headless Chrome CDP."""

    def __init__(self, ws_url: str) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        self._sock = socket.create_connection((host, port), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
        self._sock.sendall(req)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake closed unexpectedly")
            buf += chunk
        header = buf.split(b"\r\n\r\n", 1)[0].decode("latin1")
        if " 101 " not in header.splitlines()[0]:
            raise RuntimeError(f"WebSocket upgrade rejected: {header.splitlines()[0]}")
        self._extra = buf.split(b"\r\n\r\n", 1)[1]
        self._msg_id = 0

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass

    def _recv_exact(self, n: int) -> bytes:
        chunks = [self._extra] if self._extra else []
        self._extra = b""
        got = sum(len(c) for c in chunks)
        while got < n:
            more = self._sock.recv(max(4096, n - got))
            if not more:
                raise EOFError("WebSocket EOF")
            chunks.append(more)
            got += len(more)
        data = b"".join(chunks)
        if len(data) > n:
            self._extra = data[n:]
            data = data[:n]
        return data

    def _send_frame(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        length = len(payload)
        header = bytearray([0x81])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _recv_frame(self) -> tuple[int, bytes]:
        b1, b2 = self._recv_exact(2)
        opcode = b1 & 0x0F
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(8))[0]
        if b2 & 0x80:
            _ = self._recv_exact(4)
        payload = self._recv_exact(length) if length else b""
        return opcode, payload

    def call(self, method: str, params: dict | None = None) -> dict:
        self._msg_id += 1
        mid = self._msg_id
        self._send_frame(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            opcode, payload = self._recv_frame()
            if opcode == 0x8:
                raise EOFError("WebSocket closed")
            if opcode == 0x9:
                # Pong ignored on short loopback reads
                continue
            if opcode != 0x1:
                continue
            msg = json.loads(payload.decode("utf-8"))
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"CDP error for {method}: {msg['error']}")
                return msg.get("result", {})

    def eval_js(self, expr: str, await_promise: bool = False):
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expr,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:18888")
    ap.add_argument("--workflow", type=Path, default=Path("workflows/nfcore_rnaseq.json"))
    ap.add_argument("--out-a", type=Path, default=Path("figures/source/fig1a_rnaseq_workflow.png"))
    ap.add_argument("--out-b", type=Path, default=Path("figures/source/fig1b_all_results_modal.png"))
    ap.add_argument("--cdp-port", type=int, default=9229)
    args = ap.parse_args()

    chrome = _find_chrome()
    wf_json = json.loads(args.workflow.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as prof_dir:
        proc = subprocess.Popen(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                f"--user-data-dir={prof_dir}",
                f"--remote-debugging-port={args.cdp_port}",
                "--window-size=1600,900",
                "--force-device-scale-factor=2",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            ws_url = ""
            deadline = time.time() + 20
            while time.time() < deadline:
                try:
                    targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{args.cdp_port}/json/list", timeout=2).read())
                    for t in targets:
                        if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                            ws_url = t["webSocketDebuggerUrl"]
                            break
                    if ws_url:
                        break
                except Exception:
                    time.sleep(0.3)
            if not ws_url:
                raise RuntimeError("Failed to connect to headless Chrome CDP target")

            cdp = _CDPClient(ws_url)
            cdp.call("Page.enable")
            cdp.call("Runtime.enable")
            cdp.call(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1760, "height": 1020, "deviceScaleFactor": 2, "mobile": False},
            )
            cdp.call("Page.navigate", {"url": args.url})

            # Wait until ComfyUI LiteGraph canvas and ComfyBIO extension badges finish loading.
            ready = False
            for _ in range(60):
                ready = bool(
                    cdp.eval_js(
                        "Boolean(window.app && window.app.graph && window.app.canvas && typeof window.app.loadGraphData === 'function')"
                    )
                )
                if ready:
                    break
                time.sleep(0.5)
            if not ready:
                raise RuntimeError("ComfyUI window.app did not initialize in headless Chrome")

            # Load nfcore_rnaseq workflow and compact its geometry for Figure 1A.
            wf_literal = json.dumps(wf_json)
            panel_a_info = cdp.eval_js(
                f"""(async () => {{
                    const wf = {wf_literal};
                    await window.app.loadGraphData(wf);
                    await new Promise(r => setTimeout(r, 900));
                    const g = window.app.graph;
                    const c = window.app.canvas;
                    c.show_info = false;
                    // Compact column X spacing & node sizes (trim empty bottom drawer space)
                    const tightX = {{80: 40, 580: 515, 1080: 990, 1580: 1465}};
                    for (const n of g._nodes || []) {{
                        if (n.pos && tightX[n.pos[0]] !== undefined) {{
                            n.pos[0] = tightX[n.pos[0]];
                        }}
                        if (typeof n.computeSize === 'function') {{
                            const cs = n.computeSize();
                            n.size[0] = Math.max(350, n.size[0] || 360);
                            n.size[1] = Math.max(cs[1] + 6, 92);
                        }}
                    }}
                    // Align stacked columns cleanly with tight gap
                    for (const colX of [40]) {{
                        const col = (g._nodes || []).filter(n => Math.abs(n.pos[0] - colX) < 5).sort((a,b) => a.pos[1] - b.pos[1]);
                        if (col.length >= 1) col[0].pos[1] = 110;
                        if (col.length === 2) col[1].pos[1] = col[0].pos[1] + col[0].size[1] + 54;
                    }}
                    // Center single-node columns vertically along the spine
                    const col1 = (g._nodes || []).filter(n => Math.abs(n.pos[0] - 40) < 5);
                    const totalMinY = Math.min(...col1.map(n => n.pos[1]));
                    const totalMaxY = Math.max(...col1.map(n => n.pos[1] + n.size[1]));
                    for (const midX of [515, 990, 1465]) {{
                        const m = (g._nodes || []).filter(n => Math.abs(n.pos[0] - midX) < 5);
                        if (m.length === 1) {{
                            m[0].pos[1] = Math.round((totalMinY + totalMaxY) / 2 - m[0].size[1] / 2) - 40;
                        }}
                    }}
                    // Recompute tight bounding box for every stage group around its enclosed nodes with room for Step title + ComfyBIO pill
                    const xs = Array.from(new Set((g._nodes || []).map(n => n.pos[0]))).sort((a,b) => a-b);
                    (g._groups || []).forEach((grp, idx) => {{
                        const colX = xs[idx];
                        const members = (g._nodes || []).filter(n => Math.abs(n.pos[0] - colX) < 5);
                        if (!members.length) return;
                        const minY = Math.min(...members.map(n => n.pos[1] - 78));
                        const maxY = Math.max(...members.map(n => n.pos[1] + n.size[1] + 14));
                        const maxW = Math.max(...members.map(n => n.size[0]));
                        grp.pos = [colX - 18, minY];
                        grp.size = [Math.max(maxW + 36, 415), maxY - minY];
                    }});
                    // Hide all floating HUD bars/sidebars that do not wrap the LiteGraph <canvas>
                    const mainCanvas = c.canvas;
                    const hiddenHud = [];
                    document.querySelectorAll('body *').forEach(el => {{
                        if (el === mainCanvas || el.contains(mainCanvas) || el.tagName === 'STYLE' || el.tagName === 'SCRIPT') return;
                        const st = getComputedStyle(el);
                        if (st.position === 'fixed' || st.position === 'absolute') {{
                            hiddenHud.push([el, el.style.visibility]);
                            el.style.visibility = 'hidden';
                        }}
                    }});
                    window._comfybioHiddenHud = hiddenHud;
                    g.setDirtyCanvas(true, true);
                    await new Promise(r => setTimeout(r, 300));
                    let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9;
                    for (const grp of g._groups || []) {{
                        minX = Math.min(minX, grp.pos[0]);
                        minY = Math.min(minY, grp.pos[1]);
                        maxX = Math.max(maxX, grp.pos[0] + grp.size[0]);
                        maxY = Math.max(maxY, grp.pos[1] + grp.size[1]);
                    }}
                    const vw = 1760, vh = 920;
                    const scale = Math.min((vw - 36) / (maxX - minX), (vh - 28) / (maxY - minY));
                    c.ds.scale = scale;
                    c.ds.offset[0] = (vw / scale - (maxX - minX)) / 2 - minX;
                    c.ds.offset[1] = (vh / scale - (maxY - minY)) / 2 - minY;
                    c.draw(true, true);
                    await new Promise(r => setTimeout(r, 500));
                    const pxLeft = Math.max(0, Math.floor((minX + c.ds.offset[0]) * scale - 12));
                    const pxTop = Math.max(0, Math.floor((minY + c.ds.offset[1]) * scale - 12));
                    const pxW = Math.min(vw - pxLeft, Math.ceil((maxX - minX) * scale + 24));
                    const pxH = Math.min(vh - pxTop, Math.ceil((maxY - minY) * scale + 24));
                    return {{nodes: (g._nodes || []).length, scale, clip: [pxLeft, pxTop, pxW, pxH]}};
                }})()""",
                await_promise=True,
            )
            print("Panel A framed:", panel_a_info)

            clip_x, clip_y, clip_w, clip_h = panel_a_info["clip"]
            shot_a = cdp.call(
                "Page.captureScreenshot",
                {
                    "format": "png",
                    "clip": {"x": clip_x, "y": clip_y, "width": clip_w, "height": clip_h, "scale": 1},
                },
            )
            args.out_a.parent.mkdir(parents=True, exist_ok=True)
            args.out_a.write_bytes(base64.b64decode(shot_a["data"]))
            print(f"Saved Panel A: {args.out_a} (clip {clip_w}x{clip_h} @2x)")

            # Trigger node summary hydration and click View pill to open All Results & MultiQC Overview modal
            modal_info = cdp.eval_js(
                r"""(async () => {
                    const g = window.app.graph;
                    const resp = await fetch('/comfybio/summaries');
                    const sums = await resp.json();
                    const nodes = g._nodes || [];
                    for (const n of nodes) {
                        const key = `${n.type}#${n.id}`;
                        const alt = sums[key] || sums[n.type];
                        if (alt && n._resultState) {
                            n._resultState.summary = alt;
                            n._resultState.previews = alt.previews || [];
                            n._resultState.htmlReports = alt.html_reports || [];
                            n._resultState.statusKind = alt.status === 'CACHED' ? 'cached' : (alt.status === 'SUCCESS' ? 'ok' : 'idle');
                            n._resultState.hasOutput = Boolean(alt.output_dir);
                        }
                    }
                    const c = window.app.canvas;
                    const n0 = nodes[0];
                    if (c && n0 && n0._bioHeaderLocalRect) {
                        const r = n0._bioHeaderLocalRect;
                        const canvasEl = c.canvas;
                        const rect = canvasEl.getBoundingClientRect();
                        const sx = rect.left + (n0.pos[0] + r.x + r.w / 2 + c.ds.offset[0]) * c.ds.scale;
                        const sy = rect.top + (n0.pos[1] + r.y + r.h / 2 + c.ds.offset[1]) * c.ds.scale;
                        canvasEl.dispatchEvent(new PointerEvent('pointerdown', {
                            bubbles: true, cancelable: true, button: 0, clientX: sx, clientY: sy
                        }));
                    }
                    await new Promise(r => setTimeout(r, 1500));
                    const allBtn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('All Results'));
                    if (allBtn) { allBtn.click(); await new Promise(r => setTimeout(r, 1200)); }
                    const ov = Array.from(document.querySelectorAll('div')).filter(d => getComputedStyle(d).position === 'fixed').pop();
                    if (!ov) return {ok: false};
                    ov.style.background = '#0f172a';
                    ov.style.visibility = 'visible';
                    ov.querySelectorAll('*').forEach(el => { el.style.visibility = 'visible'; });
                    // Size modal card to 1500px wide so all 6 pipeline navigator pills fit unclipped
                    // and compact vertical paddings so Figure 1 (A+B) fits comfortably under 6.3 in tall at 7 in width
                    ov.style.padding = '0';
                    const hdr = ov.children[0];
                    const card = ov.children[1];
                    if (hdr && card) {
                        ov.style.justifyContent = 'center';
                        ov.style.alignItems = 'center';
                        hdr.style.width = '1500px';
                        hdr.style.padding = '8px 14px';
                        hdr.style.boxSizing = 'border-box';
                        card.style.width = '1500px';
                        card.style.height = 'auto';
                        card.style.maxHeight = '980px';
                        card.style.flex = '0 0 auto';
                    }
                    // Tighten MultiQC table cells & overview stage padding vertically
                    ov.querySelectorAll('th, td').forEach(cell => { cell.style.padding = '3px 10px'; });
                    if (card?.children?.[1]?.children?.[0]) {
                        card.children[1].children[0].style.padding = '6px 12px';
                        card.children[1].children[0].style.gap = '5px';
                    }
                    // Arrange gallery plots cleanly (single row up to 6 plots; balanced 2-row grid for 7-8 plots)
                    const grids = Array.from(ov.querySelectorAll('div')).filter(el => {
                        const st = getComputedStyle(el);
                        return st.display === 'grid' && el.querySelectorAll('img').length >= 4;
                    });
                    for (const gr of grids) {
                        const nImgs = gr.querySelectorAll('img').length;
                        const cols = nImgs <= 6 ? Math.max(nImgs, 1) : Math.ceil(nImgs / 2);
                        gr.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
                        gr.style.gap = '6px';
                        gr.querySelectorAll('img').forEach(im => {
                            im.style.maxHeight = nImgs > 6 ? '128px' : '160px';
                            im.style.width = '100%';
                            im.style.objectFit = 'contain';
                        });
                        Array.from(gr.children).forEach(cardEl => {
                            cardEl.style.padding = '4px 6px';
                            const titleDiv = cardEl.querySelector('div');
                            if (titleDiv) {
                                titleDiv.style.fontSize = '9.5px';
                                titleDiv.style.lineHeight = '1.2';
                            }
                        });
                    }
                    const imgs = Array.from(ov.querySelectorAll('img'));
                    await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => { img.onload = res; img.onerror = res; })));
                    await new Promise(r => setTimeout(r, 400));
                    const rH = hdr.getBoundingClientRect();
                    const rC = card.getBoundingClientRect();
                    return {
                        ok: true,
                        imgs: imgs.length,
                        clip: [
                            Math.floor(Math.min(rH.left, rC.left)),
                            Math.floor(rH.top),
                            Math.ceil(Math.max(rH.width, rC.width)),
                            Math.ceil(rC.bottom - rH.top),
                        ],
                        titles: Array.from(ov.querySelectorAll('img')).map(i => i.closest('div')?.parentElement?.innerText?.split('\n')[0] || ''),
                    };
                })()""",
                await_promise=True,
            )
            print("Panel B modal info:", modal_info)
            if not modal_info or not modal_info.get("ok"):
                raise RuntimeError("Failed to open All Results & MultiQC Overview modal in Chrome CDP")

            bx, by, bw, bh = modal_info["clip"]
            shot_b = cdp.call(
                "Page.captureScreenshot",
                {"format": "png", "clip": {"x": bx, "y": by, "width": bw, "height": bh, "scale": 1}},
            )
            args.out_b.parent.mkdir(parents=True, exist_ok=True)
            args.out_b.write_bytes(base64.b64decode(shot_b["data"]))
            print(f"Saved Panel B: {args.out_b}")
            cdp.close()
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()
