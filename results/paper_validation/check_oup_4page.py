#!/usr/bin/env python3
"""Render a Markdown manuscript to an OUP Bioinformatics 2-column A4 PDF via headless Chrome."""

from __future__ import annotations

import argparse
import base64
import html
import os
import re
import subprocess
import tempfile
from pathlib import Path

import fitz  # PyMuPDF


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
        if cand.startswith("/"):
            if Path(cand).is_file():
                return cand
        else:
            import shutil

            found = shutil.which(cand)
            if found:
                return found
    raise RuntimeError("No Chromium/Chrome executable found for OUP PDF layout check")


def _inline_html(text: str) -> str:
    tokens = re.split(r"(\*\*.*?\*\*|\*[^*]+?\*|`[^`]+?`)", text)
    out: list[str] = []
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            out.append(f"<strong>{html.escape(tok[2:-2])}</strong>")
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            out.append(f"<em>{html.escape(tok[1:-1])}</em>")
        elif tok.startswith("`") and tok.endswith("`"):
            out.append(f"<code>{html.escape(tok[1:-1])}</code>")
        else:
            out.append(html.escape(tok))
    return "".join(out)


def md_to_oup_html(md_path: Path) -> tuple[str, int]:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    title = ""
    meta_lines: list[str] = []
    abstract_parts: list[str] = []
    body_parts: list[str] = []
    ref_parts: list[str] = []

    section = "header"
    i = 0
    word_count_excl_refs = 0

    while i < len(lines):
        raw = lines[i].rstrip()
        s = raw.strip()

        if s.startswith("# ") and not title:
            title = s[2:].strip()
            i += 1
            continue

        if s == "---":
            i += 1
            continue

        if s.startswith("## Abstract"):
            section = "abstract"
            i += 1
            continue
        if s.startswith("## References"):
            section = "refs"
            i += 1
            continue
        if s.startswith("## "):
            section = "body"
            heading = s[3:].strip()
            body_parts.append(f"<h2>{_inline_html(heading)}</h2>")
            word_count_excl_refs += len(heading.split())
            i += 1
            continue

        if section == "header":
            if s:
                meta_lines.append(f"<div class='meta'>{_inline_html(s)}</div>")
            i += 1
            continue

        if section == "abstract":
            if s:
                abstract_parts.append(f"<p>{_inline_html(s)}</p>")
                word_count_excl_refs += len(re.sub(r"[*_`]", "", s).split())
            i += 1
            continue

        if section == "refs":
            if s:
                ref_parts.append(f"<p class='ref'>{_inline_html(s)}</p>")
            i += 1
            continue

        # Body blocks
        if s.startswith("### "):
            h3 = s[4:].strip()
            body_parts.append(f"<h3>{_inline_html(h3)}</h3>")
            word_count_excl_refs += len(h3.split())
            i += 1
            continue

        m_img = re.match(r"^!\[(.*?)\]\((.*?)\)$", s)
        if m_img:
            img_rel = m_img.group(2)
            img_file = (md_path.parent / img_rel).resolve()
            data_uri = ""
            if img_file.is_file():
                b64 = base64.b64encode(img_file.read_bytes()).decode("ascii")
                mime = "image/png" if img_file.suffix.lower() == ".png" else "image/jpeg"
                data_uri = f"data:{mime};base64,{b64}"
            cap_html = ""
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and lines[j].strip().startswith("**Fig."):
                cap_html = f"<figcaption>{_inline_html(lines[j].strip())}</figcaption>"
                word_count_excl_refs += len(re.sub(r"[*_`]", "", lines[j].strip()).split())
                i = j
            body_parts.append(
                f"<figure class='span-all'><img src='{data_uri}' alt='Figure 1'>{cap_html}</figure>"
            )
            i += 1
            continue

        if s.startswith("**Table ") and i + 2 < len(lines):
            # Look ahead for markdown table
            cap_text = s
            word_count_excl_refs += len(re.sub(r"[*_`]", "", cap_text).split())
            k = i + 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            t_rows: list[list[str]] = []
            while k < len(lines) and lines[k].strip().startswith("|"):
                row_s = lines[k].strip()
                if not re.match(r"^\|[\s\-:|]+\|$", row_s):
                    t_rows.append([c.strip() for c in row_s.strip("|").split("|")])
                k += 1
            notes: list[str] = []
            while k < len(lines) and (lines[k].strip().startswith(">") or not lines[k].strip()):
                if lines[k].strip().startswith(">"):
                    nt = lines[k].strip().lstrip(">").strip()
                    notes.append(nt)
                    word_count_excl_refs += len(re.sub(r"[*_`]", "", nt).split())
                k += 1
            if t_rows:
                ths = "".join(f"<th>{_inline_html(c)}</th>" for c in t_rows[0])
                trs = []
                for row in t_rows[1:]:
                    is_tot = any("Total" in c for c in row)
                    cls = " class='total'" if is_tot else ""
                    tds = "".join(
                        f"<td class='{'num' if idx > 0 else 'txt'}'>{_inline_html(c)}</td>"
                        for idx, c in enumerate(row)
                    )
                    trs.append(f"<tr{cls}>{tds}</tr>")
                note_html = f"<div class='tnote'>{' '.join(_inline_html(x) for x in notes)}</div>" if notes else ""
                body_parts.append(
                    f"<div class='table-wrap'><table><caption>{_inline_html(cap_text)}</caption>"
                    f"<thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>{note_html}</div>"
                )
                i = k
                continue

        if s.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                item_t = lines[i].strip()[2:].strip()
                word_count_excl_refs += len(re.sub(r"[*_`]", "", item_t).split())
                items.append(f"<li>{_inline_html(item_t)}</li>")
                i += 1
            body_parts.append(f"<ul>{''.join(items)}</ul>")
            continue

        if s:
            word_count_excl_refs += len(re.sub(r"[*_`]", "", s).split())
            body_parts.append(f"<p>{_inline_html(s)}</p>")
        i += 1

    html_doc = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  @page {{
    size: A4 portrait;
    margin: 26mm 16mm 36mm 16mm;
  }}
  body {{
    font-family: "Times New Roman", Georgia, serif;
    font-size: 9pt;
    line-height: 1.24;
    color: #111;
    margin: 0;
    padding: 0;
  }}
  .front {{
    border-bottom: 1.2pt solid #1f3a60;
    padding-bottom: 6pt;
    margin-bottom: 8pt;
  }}
  h1 {{
    font-size: 14.5pt;
    line-height: 1.18;
    margin: 0 0 4pt 0;
    color: #0f172a;
  }}
  .meta {{
    font-size: 8.2pt;
    color: #334155;
    line-height: 1.25;
  }}
  .abstract {{
    background: #f8fafc;
    border-left: 2pt solid #1f3a60;
    padding: 4pt 8pt;
    margin: 6pt 0 8pt 0;
    font-size: 8.6pt;
    line-height: 1.22;
  }}
  .abstract p {{
    margin: 2pt 0;
    text-align: justify;
  }}
  .two-col {{
    column-count: 2;
    column-gap: 6mm;
    text-align: justify;
  }}
  h2 {{
    font-size: 10pt;
    font-weight: bold;
    color: #1f3a60;
    margin: 7pt 0 2.5pt 0;
    break-after: avoid;
  }}
  h3 {{
    font-size: 9.2pt;
    font-style: italic;
    margin: 5pt 0 2pt 0;
    break-after: avoid;
  }}
  p {{
    margin: 0 0 4pt 0;
  }}
  ul {{
    margin: 2pt 0 4pt 14pt;
    padding: 0;
  }}
  li {{
    margin-bottom: 2pt;
  }}
  code {{
    font-family: "Courier New", monospace;
    font-size: 7.8pt;
  }}
  figure.span-all {{
    column-span: all;
    margin: 6pt 0;
    padding: 4pt;
    border-top: 0.6pt solid #cbd5e1;
    border-bottom: 0.6pt solid #cbd5e1;
    break-inside: avoid;
  }}
  figure.span-all img {{
    width: 100%;
    max-height: 148mm;
    object-fit: contain;
    display: block;
    margin: 0 auto 3pt auto;
  }}
  figcaption {{
    font-size: 7.8pt;
    line-height: 1.2;
    text-align: justify;
    color: #1e293b;
  }}
  .table-wrap {{
    break-inside: avoid;
    margin: 5pt 0;
    font-size: 7.5pt;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    border-top: 1pt solid #111;
    border-bottom: 1pt solid #111;
  }}
  caption {{
    text-align: left;
    font-size: 7.8pt;
    margin-bottom: 2pt;
  }}
  th, td {{
    padding: 1.5pt 3pt;
    border-bottom: 0.3pt solid #e2e8f0;
  }}
  th {{
    border-bottom: 0.7pt solid #111;
    font-weight: bold;
  }}
  td.num, th:not(:first-child) {{
    text-align: right;
  }}
  tr.total td {{
    border-top: 0.7pt solid #111;
    font-weight: bold;
  }}
  .tnote {{
    font-size: 7pt;
    line-height: 1.15;
    color: #334155;
    margin-top: 2pt;
  }}
  .refs h2 {{
    margin-top: 6pt;
  }}
  p.ref {{
    font-size: 7.8pt;
    line-height: 1.16;
    margin: 0 0 2pt 0;
    padding-left: 8pt;
    text-indent: -8pt;
    text-align: left;
  }}
</style>
</head>
<body>
  <div class="front">
    <h1>{_inline_html(title)}</h1>
    {"".join(meta_lines)}
    <div class="abstract">{"".join(abstract_parts)}</div>
  </div>
  <div class="two-col">
    {"".join(body_parts)}
    <div class="refs">
      <h2>References</h2>
      {"".join(ref_parts)}
    </div>
  </div>
</body>
</html>"""
    return html_doc, word_count_excl_refs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manuscript", type=Path)
    ap.add_argument("--out-pdf", type=Path, default=None)
    ap.add_argument("--render-png-dir", type=Path, default=None)
    args = ap.parse_args()

    html_doc, words = md_to_oup_html(args.manuscript.resolve())
    chrome = _find_chrome()

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        html_path = tmp_dir / "oup_preview.html"
        pdf_path = args.out_pdf.resolve() if args.out_pdf else (tmp_dir / "oup_preview.pdf")
        html_path.write_text(html_doc, encoding="utf-8")
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf_path}",
                f"file://{html_path}",
            ],
            check=True,
            capture_output=True,
        )
        doc = fitz.open(str(pdf_path))
        pages = len(doc)
        last_page_fill = 0.0
        if pages > 0:
            blocks = doc[-1].get_text("blocks")
            if blocks:
                max_y = max(b[3] for b in blocks)
                last_page_fill = max(0.0, min(1.0, (max_y - 70.0) / 670.0))
        if args.render_png_dir:
            args.render_png_dir.mkdir(parents=True, exist_ok=True)
            for idx, page in enumerate(doc, start=1):
                pix = page.get_pixmap(dpi=150)
                pix.save(str(args.render_png_dir / f"page_{idx}.png"))
        print(
            f"manuscript={args.manuscript.name} words_excl_refs={words} "
            f"oup_pages={pages} last_page_fill={last_page_fill:.2f}"
        )


if __name__ == "__main__":
    main()
