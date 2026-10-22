#!/usr/bin/env python3
"""Generate an editable PowerPoint file (figures/fig1_architecture.pptx) for Figure 1.

Matches the user's layout from Screenshot 2026-10-22 at 5.05.36 PM.png:
- Left of STAR node card: 3 widget/port explanation cards ([a], [b], [c]) connected via
  elbow arrows to matching highlight boxes on the STAR 2.5.2a node card.
- Right of STAR node card: 4 stacked backend execution stages (1 -> 2 -> 3 -> 4) inside
  a zoomed container, with an elbow return arrow from 4. Result Output to the node's output ports.
- Panel B: Full 17-node workflow canvas with (i)-(iv) ComfyUI (unchanged) callouts.

Slide 1: Improved Korean version (한국어 개선본)
Slide 2: Matching English version (영문본)
"""

from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "figures"
CANVAS_PNG = ROOT / "figures/source/fig1d_canvas_en.png"
NODE_CROP_PNG = ROOT / "figures/source/fig1a_star_node_crop.png"

SCALE = 2.0
FIG_W_IN = 7.2 * SCALE
FIG_H_IN = 6.2 * SCALE

BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
PURPLE = "#7b5cc4"
INK = "#0b0b0b"
INK2 = "#52514e"
SURFACE = "#f5f6f8"
PASS_FILL = "#dbe8f8"
WHITE = "#ffffff"


def rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def set_roundness(shape, adj: float = 0.04):
    try:
        shape.adjustments[0] = adj
    except Exception:
        pass


def style_line(line, color_hex: str, lw_pt: float, dash: str | None = None):
    line.color.rgb = rgb(color_hex)
    line.width = Pt(lw_pt * SCALE)
    if dash == "dash":
        line.dash_style = MSO_LINE_DASH_STYLE.DASH
    elif dash == "dot":
        line.dash_style = MSO_LINE_DASH_STYLE.ROUND_DOT


def add_connector(
    slide,
    x1_in: float,
    y1_in: float,
    x2_in: float,
    y2_in: float,
    color_hex: str = INK2,
    lw_pt: float = 0.85,
    head_arrow: bool = False,
    tail_arrow: bool = True,
    dash: str | None = None,
):
    conn = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        Inches(x1_in),
        Inches(y1_in),
        Inches(x2_in),
        Inches(y2_in),
    )
    conn.shadow.inherit = False
    style_line(conn.line, color_hex, lw_pt, dash=dash)

    ln = conn.line._get_or_add_ln()
    ns = nsdecls("a")
    for tag in ("a:headEnd", "a:tailEnd"):
        for existing in ln.findall(f"{{{ln.nsmap['a']}}}{tag.split(':')[1]}"):
            ln.remove(existing)
    if head_arrow:
        ln.append(parse_xml(f'<a:headEnd {ns} type="triangle" w="med" len="med"/>'))
    if tail_arrow:
        ln.append(parse_xml(f'<a:tailEnd {ns} type="triangle" w="med" len="med"/>'))
    return conn


def add_polyline_arrow(slide, pts_in: list[tuple[float, float]], color_hex: str, lw_pt: float = 0.95):
    """Draw a multi-segment orthogonal path using straight connectors, with an arrowhead on the last segment."""
    for i in range(len(pts_in) - 1):
        is_last = i == len(pts_in) - 2
        x1, y1 = pts_in[i]
        x2, y2 = pts_in[i + 1]
        add_connector(slide, x1, y1, x2, y2, color_hex=color_hex, lw_pt=lw_pt, tail_arrow=is_last)


def add_textbox(
    slide,
    left_in: float,
    top_in: float,
    width_in: float,
    height_in: float,
    text: str,
    fs_pt: float,
    color_hex: str = INK,
    bold: bool = False,
    font_name: str = "Helvetica",
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.MIDDLE,
    bg_hex: str | None = None,
    ec_hex: str | None = None,
    lw_pt: float = 0.6,
    rounded: bool = False,
    word_wrap: bool = False,
):
    if rounded or bg_hex or ec_hex:
        shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
        shp = slide.shapes.add_shape(
            shape_type, Inches(left_in), Inches(top_in), Inches(width_in), Inches(height_in)
        )
        if rounded:
            set_roundness(shp, 0.18)
        if bg_hex:
            shp.fill.solid()
            shp.fill.fore_color.rgb = rgb(bg_hex)
        else:
            shp.fill.background()
        if ec_hex:
            style_line(shp.line, ec_hex, lw_pt)
        else:
            shp.line.fill.background()
    else:
        shp = slide.shapes.add_textbox(
            Inches(left_in), Inches(top_in), Inches(width_in), Inches(height_in)
        )
        shp.fill.background()
        shp.line.fill.background()

    shp.shadow.inherit = False
    tf = shp.text_frame
    tf.word_wrap = word_wrap
    tf.vertical_anchor = valign
    tf.margin_left = Pt(2.5 * SCALE)
    tf.margin_right = Pt(2.5 * SCALE)
    tf.margin_top = Pt(1.0 * SCALE)
    tf.margin_bottom = Pt(1.0 * SCALE)

    for idx, line_str in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_before = Pt(0)
        p.space_after = Pt(0)
        run = p.add_run()
        run.text = line_str
        run.font.name = font_name
        run.font.size = Pt(fs_pt * SCALE)
        run.font.bold = bold
        run.font.color.rgb = rgb(color_hex)
    return shp


def add_card(
    slide,
    left_in: float,
    top_in: float,
    width_in: float,
    height_in: float,
    fill_hex: str | None,
    ec_hex: str,
    lw_pt: float = 0.85,
    title: str | None = None,
    title_fs: float = 5.2,
    title_color: str = INK,
    body_lines: list[tuple[str, str, str, float]] | None = None,
    dash: str | None = None,
    adj: float = 0.05,
):
    shp = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left_in),
        Inches(top_in),
        Inches(width_in),
        Inches(height_in),
    )
    shp.shadow.inherit = False
    set_roundness(shp, adj)
    if fill_hex:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill_hex)
    else:
        shp.fill.background()
    style_line(shp.line, ec_hex, lw_pt, dash=dash)

    if title is None and not body_lines:
        return shp

    tf = shp.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Pt(6.5 * SCALE)
    tf.margin_right = Pt(6.0 * SCALE)
    tf.margin_top = Pt(4.5 * SCALE)
    tf.margin_bottom = Pt(4.5 * SCALE)

    p_idx = 0
    if title is not None:
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        p.space_before = Pt(0)
        p.space_after = Pt(3.0 * SCALE)
        run = p.add_run()
        run.text = title
        run.font.name = "Helvetica"
        run.font.size = Pt(title_fs * SCALE)
        run.font.bold = True
        run.font.color.rgb = rgb(title_color)
        p_idx += 1

    for text_line, col_hex, font_name, fs_pt in (body_lines or []):
        p = tf.paragraphs[0] if p_idx == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.space_before = Pt(0)
        p.space_after = Pt(1.2 * SCALE)
        run = p.add_run()
        run.text = text_line
        run.font.name = font_name
        run.font.size = Pt(fs_pt * SCALE)
        run.font.bold = False
        run.font.color.rgb = rgb(col_hex)
        p_idx += 1

    return shp


def build_slide(prs, lang: str = "ko"):
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = rgb(SURFACE)

    rect_a = [0.02, 0.495, 0.96, 0.48]
    rect_b = [0.02, 0.015, 0.96, 0.425]

    def fig_to_in(fx: float, fy: float) -> tuple[float, float]:
        return fx * FIG_W_IN, (1.0 - fy) * FIG_H_IN

    def axa_box_to_in(x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
        fx0 = rect_a[0] + (x / 32.0) * rect_a[2]
        fy_top = rect_a[1] + ((y + h) / 10.8) * rect_a[3]
        fw = (w / 32.0) * rect_a[2]
        fh = (h / 10.8) * rect_a[3]
        return fx0 * FIG_W_IN, (1.0 - fy_top) * FIG_H_IN, fw * FIG_W_IN, fh * FIG_H_IN

    def axa_pt_to_in(x: float, y: float) -> tuple[float, float]:
        fx = rect_a[0] + (x / 32.0) * rect_a[2]
        fy = rect_a[1] + (y / 10.8) * rect_a[3]
        return fig_to_in(fx, fy)

    with Image.open(CANVAS_PNG) as im:
        iw, ih = im.size
        crop = im.crop((1005, 95, 1720, 1008))
        NODE_CROP_PNG.parent.mkdir(parents=True, exist_ok=True)
        crop.save(NODE_CROP_PNG)
        crop_w, crop_h = crop.size

    def axb_pt_to_in(xb: float, yb: float) -> tuple[float, float]:
        fx = rect_b[0] + (xb / iw) * rect_b[2]
        fy = rect_b[1] + (1.0 - yb / ih) * rect_b[3]
        return fig_to_in(fx, fy)

    def axb_box_to_in(xb: float, yb: float, wb: float, hb: float) -> tuple[float, float, float, float]:
        l0, t0 = axb_pt_to_in(xb, yb)
        l1, t1 = axb_pt_to_in(xb + wb, yb + hb)
        return l0, t0, l1 - l0, t1 - t0

    # =========================================================================
    # PANEL A (matches Screenshot 2026-10-22 at 5.05.36 PM.png)
    # =========================================================================
    la_x, la_y = fig_to_in(0.003, 0.992)
    add_textbox(slide, la_x, la_y, 0.45 * SCALE, 0.30 * SCALE, "A", fs_pt=11, color_hex=INK, bold=True, valign=MSO_ANCHOR.TOP)

    # Panel A title
    t_a_x, t_a_y = fig_to_in(0.032, 0.990)
    add_textbox(
        slide,
        t_a_x,
        t_a_y,
        6.8 * SCALE,
        0.24 * SCALE,
        "ComfyBIO tool wrapper node (zoomed from panel B: STARAlignReads, STAR 2.5.2a)"
        if lang == "en"
        else "ComfyBIO 도구 래퍼 노드의 구성 및 작동 (패널 B에서 확대: STARAlignReads, STAR 2.5.2a)",
        fs_pt=7.1,
        color_hex=INK,
        bold=True,
        valign=MSO_ANCHOR.TOP,
    )

    # Center STAR 2.5.2a node card
    X0, Y0, h_node = 9.35, 0.85, 8.25
    sx = rect_a[2] * 7.2 / 32.0
    sy = rect_a[3] * 6.2 / 10.8
    w_node = h_node * (crop_w / crop_h) * sy / sx

    nl, nt, nw_in, nh_in = axa_box_to_in(X0, Y0, w_node, h_node)
    pic_node = slide.shapes.add_picture(str(NODE_CROP_PNG), Inches(nl), Inches(nt), Inches(nw_in), Inches(nh_in))
    pic_node.shadow.inherit = False

    # Dotted outer border around the node card
    node_border = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(nl), Inches(nt), Inches(nw_in), Inches(nh_in))
    node_border.fill.background()
    style_line(node_border.line, "#2c6b74", 0.9, dash="dot")
    node_border.shadow.inherit = False

    # Three colored highlight rectangles on the STAR node card:
    # [a] Input ports region (star_index_dir, reads_fwd, reads_rev): y_frac 0.465 .. 0.625
    ha_y0, ha_h = Y0 + h_node * 0.465, h_node * 0.160
    hal, hat, haw, hah = axa_box_to_in(X0 + 0.18, ha_y0, w_node - 0.36, ha_h)
    add_card(slide, hal, hat, haw, hah, fill_hex=None, ec_hex=BLUE, lw_pt=0.95, adj=0.04)

    # [b] Tool parameter widgets region (threads .. output_dir): y_frac 0.140 .. 0.450
    hb_y0, hb_h = Y0 + h_node * 0.140, h_node * 0.310
    hbl, hbt, hbw, hbh = axa_box_to_in(X0 + 0.18, hb_y0, w_node - 0.36, hb_h)
    add_card(slide, hbl, hbt, hbw, hbh, fill_hex=None, ec_hex=PURPLE, lw_pt=0.95, adj=0.03)

    # [c] extra_command widget region: y_frac 0.008 .. 0.128
    hc_y0, hc_h = Y0 + h_node * 0.008, h_node * 0.120
    hcl, hct, hcw, hch = axa_box_to_in(X0 + 0.18, hc_y0, w_node - 0.36, hc_h)
    add_card(slide, hcl, hct, hcw, hch, fill_hex=None, ec_hex=ORANGE, lw_pt=0.95, adj=0.04)

    # Left 3 explanation cards ([a], [b], [c])
    if lang == "ko":
        left_cards = [
            (
                6.70,
                2.25,
                "[a] Input ports (STRING paths)",
                BLUE,
                [
                    ("대용량 파일을 메모리에 올리지 않고 문자열(STRING) 경로만", INK2, "Helvetica", 4.25),
                    ("입력받아 도구에 전달함. 실행 전 파일 확장자와 인덱스를", INK2, "Helvetica", 4.25),
                    ("검사해 형식에 맞지 않으면 즉시 오류와 올바른 형식을 안내함.", INK2, "Helvetica", 4.25),
                ],
            ),
            (
                3.75,
                2.35,
                "[b] Tool parameter widgets",
                PURPLE,
                [
                    ("자주 조정하는 주요 파라미터와 동시 처리 샘플 수(max_parallel),", INK2, "Helvetica", 4.25),
                    ("출력 폴더(output_dir)를 위젯으로 제공하여, 복잡한 명령어", INK2, "Helvetica", 4.25),
                    ("입력 없이 화면에서 바로 설정·변경할 수 있음.", INK2, "Helvetica", 4.25),
                ],
            ),
            (
                0.80,
                2.35,
                "[c] extra_command widget",
                ORANGE,
                [
                    ("위젯으로 노출되지 않은 도구의 세부 옵션을 기존 CLI 환경과", INK, "Helvetica", 4.25),
                    ("동일한 플래그 형식으로 추가 입력하는 위젯. 셸을 거치지 않고", INK, "Helvetica", 4.25),
                    ("(shlex.split, shell=False) 안전하게 인자 목록으로 전달함.", INK, "Helvetica", 4.25),
                ],
            ),
        ]
    else:
        left_cards = [
            (
                6.70,
                2.25,
                "[a] Input ports (STRING paths)",
                BLUE,
                [
                    ("Passes file paths as STRING inputs without loading large files", INK2, "Helvetica", 4.25),
                    ("into memory. Validates file extensions and index files before", INK2, "Helvetica", 4.25),
                    ("execution, halting with the expected format on mismatch.", INK2, "Helvetica", 4.25),
                ],
            ),
            (
                3.75,
                2.35,
                "[b] Tool parameter widgets",
                PURPLE,
                [
                    ("Exposes frequently tuned CLI parameters, sample concurrency", INK2, "Helvetica", 4.25),
                    ("(max_parallel), and output_dir as interactive widgets so runs", INK2, "Helvetica", 4.25),
                    ("can be configured in the UI without typing CLI flags.", INK2, "Helvetica", 4.25),
                ],
            ),
            (
                0.80,
                2.35,
                "[c] extra_command widget",
                ORANGE,
                [
                    ("Accepts any additional tool flags not exposed as widgets in", INK, "Helvetica", 4.25),
                    ("native CLI syntax, splitting them safely into an argument list", INK, "Helvetica", 4.25),
                    ("(shlex.split, shell=False) without invoking a shell.", INK, "Helvetica", 4.25),
                ],
            ),
        ]

    bx_left, bw_left = 0.45, 7.95
    for by0, bh_c, title, col, lines in left_cards:
        cl, ct, cw, ch = axa_box_to_in(bx_left, by0, bw_left, bh_c)
        add_card(
            slide,
            cl,
            ct,
            cw,
            ch,
            fill_hex=WHITE,
            ec_hex=col,
            lw_pt=0.9,
            title=title,
            title_fs=5.1,
            title_color=col,
            body_lines=lines,
        )

    # Elbow connectors from highlight boxes on the STAR node card to the 3 left cards ([a], [b], [c])
    # [a]: from top of blue highlight box -> up to y_center of [a] card -> left to right edge of [a] card
    a_card_yc = 6.70 + 2.25 / 2
    a_start_x = X0 + 0.18 + (w_node - 0.36) * 0.52
    add_polyline_arrow(
        slide,
        [
            axa_pt_to_in(a_start_x, ha_y0 + ha_h),
            axa_pt_to_in(a_start_x, a_card_yc),
            axa_pt_to_in(bx_left + bw_left, a_card_yc),
        ],
        color_hex=BLUE,
        lw_pt=0.95,
    )

    # [b]: from left of purple highlight box -> left to mid-channel -> up to y_center of [b] card -> left to [b] card
    b_card_yc = 3.75 + 2.35 / 2
    b_mid_x = (bx_left + bw_left + X0 + 0.18) / 2
    add_polyline_arrow(
        slide,
        [
            axa_pt_to_in(X0 + 0.18, hb_y0 + hb_h * 0.45),
            axa_pt_to_in(b_mid_x, hb_y0 + hb_h * 0.45),
            axa_pt_to_in(b_mid_x, b_card_yc),
            axa_pt_to_in(bx_left + bw_left, b_card_yc),
        ],
        color_hex=PURPLE,
        lw_pt=0.95,
    )

    # [c]: from left of orange highlight box -> left to mid-channel -> up to y_center of [c] card -> left to [c] card
    c_card_yc = 0.80 + 2.35 * 0.42
    c_mid_x = (bx_left + bw_left + X0 + 0.18) / 2
    add_polyline_arrow(
        slide,
        [
            axa_pt_to_in(X0 + 0.18, hc_y0 + hc_h * 0.50),
            axa_pt_to_in(c_mid_x, hc_y0 + hc_h * 0.50),
            axa_pt_to_in(c_mid_x, c_card_yc),
            axa_pt_to_in(bx_left + bw_left, c_card_yc),
        ],
        color_hex=ORANGE,
        lw_pt=0.95,
    )

    # Right outer container + dashed zoom lines from STAR node card
    wx, wy, ww, wh = 19.10, 0.25, 12.45, 9.75
    for ny, cy in [(Y0 + h_node, wy + wh), (Y0, wy)]:
        zx1, zy1 = axa_pt_to_in(X0 + w_node, ny)
        zx2, zy2 = axa_pt_to_in(wx, cy)
        add_connector(slide, zx1, zy1, zx2, zy2, color_hex=BLUE, lw_pt=0.65, tail_arrow=False, dash="dash")

    rl, rt, rw, rh = axa_box_to_in(wx, wy, ww, wh)
    add_card(slide, rl, rt, rw, rh, fill_hex=WHITE, ec_hex=BLUE, lw_pt=0.9, adj=0.03)

    # 4 stacked light-blue stages inside the right container
    if lang == "ko":
        stages = [
            (
                7.65,
                1.95,
                "1. Environment Lookup & Install",
                [
                    ("노드 실행 시 도구를 구동할 실행 파일과 격리된 Conda 환경을", INK, "Helvetica", 4.25),
                    ("우선 탐색하며, 환경이 설치되어 있지 않으면 명세 파일", INK, "Helvetica", 4.25),
                    ("(engine/envs/*.yaml)을 바탕으로 필요한 환경과 도구를 자동 설치함.", INK, "Helvetica", 4.25),
                ],
            ),
            (
                5.25,
                1.95,
                "2. Multi-File Recognition",
                [
                    ("쉼표(,)로 이어진 다중 파일 경로 문자열([a])을 분리하고", BLUE, "Helvetica", 4.25),
                    ("샘플 ID별로 짝지어(예: paired-end R1/R2), 노드 하나에서", BLUE, "Helvetica", 4.25),
                    ("여러 샘플의 반복 작업을 일괄 처리함.", BLUE, "Helvetica", 4.25),
                ],
            ),
            (
                2.85,
                1.95,
                "3. Tool Calling & Execution",
                [
                    ("위젯 값과 추가 옵션([b], [c])으로 명령줄을 조립해 로그", BLUE, "Helvetica", 4.25),
                    ("(commands.jsonl)에 기록한 뒤, 격리된 환경에서 외부 도구를", BLUE, "Helvetica", 4.25),
                    ("최대 max_parallel개 샘플까지 병렬 호출·실행함.", BLUE, "Helvetica", 4.25),
                ],
            ),
            (
                0.45,
                1.95,
                "4. Result Output",
                [
                    ("실행 완료 후 생성된 결과 파일의 존재를 검증하고 입력 샘플", BLUE, "Helvetica", 4.25),
                    ("순서대로 묶어 STRING 경로로 반환하며, 이를 다음 노드의", BLUE, "Helvetica", 4.25),
                    ("입력 포트에 바로 연결해 후속 분석을 이어감.", BLUE, "Helvetica", 4.25),
                ],
            ),
        ]
    else:
        stages = [
            (
                7.65,
                1.95,
                "1. Environment Lookup & Install",
                [
                    ("Searches for the tool executable and its isolated Conda", INK, "Helvetica", 4.25),
                    ("environment before execution; if missing, automatically installs", INK, "Helvetica", 4.25),
                    ("the required environment and tools from engine/envs/*.yaml.", INK, "Helvetica", 4.25),
                ],
            ),
            (
                5.25,
                1.95,
                "2. Multi-File Recognition",
                [
                    ("Splits comma-separated file path strings ([a]) and pairs files", BLUE, "Helvetica", 4.25),
                    ("by sample ID (e.g., paired-end R1/R2), enabling a single node", BLUE, "Helvetica", 4.25),
                    ("to batch-process multiple samples without loading files in RAM.", BLUE, "Helvetica", 4.25),
                ],
            ),
            (
                2.85,
                1.95,
                "3. Tool Calling & Execution",
                [
                    ("Assembles the command line from widget values and extra flags", BLUE, "Helvetica", 4.25),
                    ("([b], [c]), logs it to commands.jsonl, and runs up to max_parallel", BLUE, "Helvetica", 4.25),
                    ("tool subprocesses concurrently in the isolated environment.", BLUE, "Helvetica", 4.25),
                ],
            ),
            (
                0.45,
                1.95,
                "4. Result Output",
                [
                    ("Verifies that all expected output files exist on disk and emits", BLUE, "Helvetica", 4.25),
                    ("their paths as comma-joined STRING outputs in input sample", BLUE, "Helvetica", 4.25),
                    ("order, ready to connect directly to downstream nodes.", BLUE, "Helvetica", 4.25),
                ],
            ),
        ]

    sx_box, sw_box = wx + 0.80, ww - 1.60
    for sy0, sh_c, stitle, slines in stages:
        sl, st, sw_in, sh_in = axa_box_to_in(sx_box, sy0, sw_box, sh_c)
        add_card(
            slide,
            sl,
            st,
            sw_in,
            sh_in,
            fill_hex=PASS_FILL,
            ec_hex=BLUE,
            lw_pt=0.85,
            title=stitle,
            title_fs=5.1,
            title_color=BLUE,
            body_lines=slines,
        )

    # Vertical downward arrows between stages 1 -> 2 -> 3 -> 4
    mid_sx = sx_box + sw_box / 2
    for y_top, y_bot in [(7.65, 5.25 + 1.95), (5.25, 2.85 + 1.95), (2.85, 0.45 + 1.95)]:
        vx1, vy1 = axa_pt_to_in(mid_sx, y_top)
        vx2, vy2 = axa_pt_to_in(mid_sx, y_bot)
        add_connector(slide, vx1, vy1, vx2, vy2, color_hex=BLUE, lw_pt=1.0, tail_arrow=True)

    # Return elbow arrow from 4. Result Output -> aligned_bam output port on STAR node card
    ret_x = wx - 0.35
    out_port_y = Y0 + h_node * 0.84
    add_polyline_arrow(
        slide,
        [
            axa_pt_to_in(sx_box, 0.45 + 1.95 * 0.45),
            axa_pt_to_in(ret_x, 0.45 + 1.95 * 0.45),
            axa_pt_to_in(ret_x, out_port_y),
            axa_pt_to_in(X0 + w_node + 0.04, out_port_y),
        ],
        color_hex=BLUE,
        lw_pt=1.0,
    )

    # =========================================================================
    # PANEL B
    # =========================================================================
    lb_x, lb_y = fig_to_in(0.003, 0.468)
    add_textbox(slide, lb_x, lb_y, 0.45 * SCALE, 0.30 * SCALE, "B", fs_pt=11, color_hex=INK, bold=True, valign=MSO_ANCHOR.TOP)

    tb_x, tb_y = fig_to_in(0.032, 0.466)
    add_textbox(
        slide,
        tb_x,
        tb_y,
        6.8 * SCALE,
        0.24 * SCALE,
        "ComfyUI (unchanged engine) & example workflow canvas: GSE110004 published Methods (17 nodes, 20 links)"
        if lang == "en"
        else "ComfyUI 엔진(수정 없음) 및 예제 워크플로우 캔버스: GSE110004 원 논문 Methods (노드 17개, 링크 20개)",
        fs_pt=7.1,
        color_hex=INK,
        bold=True,
        valign=MSO_ANCHOR.TOP,
    )

    c_left, c_top = fig_to_in(rect_b[0], rect_b[1] + rect_b[3])
    c_w = rect_b[2] * FIG_W_IN
    c_h = rect_b[3] * FIG_H_IN
    pic_canvas = slide.shapes.add_picture(str(CANVAS_PNG), Inches(c_left), Inches(c_top), Inches(c_w), Inches(c_h))
    pic_canvas.shadow.inherit = False

    canvas_border = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(c_left), Inches(c_top), Inches(c_w), Inches(c_h))
    canvas_border.fill.background()
    style_line(canvas_border.line, INK2, 0.6)
    canvas_border.shadow.inherit = False

    sx0, sy0, sw, sh = 985, 75, 755, 955
    hl_l, hl_t, hl_w, hl_h = axb_box_to_in(sx0, sy0, sw, sh)
    add_card(slide, hl_l, hl_t, hl_w, hl_h, fill_hex=None, ec_hex=BLUE, lw_pt=1.6, adj=0.05)

    bd_l, bd_t, bd_w, bd_h = axb_box_to_in(sx0 - 135, 3, sw + 270, 74)
    add_textbox(
        slide,
        bd_l,
        bd_t,
        bd_w,
        bd_h,
        "STAR 2.5.2a node (zoomed in A)" if lang == "en" else "STAR 2.5.2a 노드 (패널 A에 확대)",
        fs_pt=4.8,
        color_hex=WHITE,
        bold=True,
        align=PP_ALIGN.CENTER,
        bg_hex=BLUE,
        ec_hex=BLUE,
        rounded=True,
    )

    for bx_px, ax_x in [(sx0, X0), (sx0 + sw, X0 + w_node)]:
        p1x, p1y = axb_pt_to_in(bx_px, sy0)
        p2x, p2y = axa_pt_to_in(ax_x, Y0)
        add_connector(slide, p1x, p1y, p2x, p2y, color_hex=BLUE, lw_pt=0.8, tail_arrow=False, dash="dash")

    if lang == "en":
        callouts = [
            (
                1720,
                2410,
                3250,
                155,
                750,
                2280,
                "(i) ComfyUI input cache (unchanged): hashes widget values + file path, size, mtime",
                INK2,
            ),
            (
                5420,
                1440,
                2750,
                155,
                5620,
                960,
                "(ii) ComfyUI DAG & queue (unchanged): 1 node at a time along STRING links",
                AQUA,
            ),
            (
                3780,
                1880,
                2700,
                155,
                3710,
                1590,
                "(iii) On-canvas PreviewText nodes: inspect reports, logs & count matrices",
                INK2,
            ),
            (
                4920,
                2340,
                3400,
                155,
                4920,
                2340,
                "(iv) ComfyUI graph editor & PNG export (unchanged): exported PNG embeds workflow JSON",
                BLUE,
            ),
        ]
    else:
        callouts = [
            (
                1720,
                2410,
                3250,
                155,
                750,
                2280,
                "(i) ComfyUI 입력 캐시 (수정 없음): 위젯 값 + 입력 파일 경로·크기·수정시각(mtime) 해싱",
                INK2,
            ),
            (
                5420,
                1440,
                2750,
                155,
                5620,
                960,
                "(ii) ComfyUI DAG 및 작업 큐 (수정 없음): STRING 링크를 따라 한 번에 노드 1개씩 실행",
                AQUA,
            ),
            (
                3780,
                1880,
                2700,
                155,
                3710,
                1590,
                "(iii) 캔버스 내 PreviewText 노드: 리포트·로그·정량 행렬을 화면에서 즉시 확인",
                INK2,
            ),
            (
                4920,
                2340,
                3400,
                155,
                4920,
                2340,
                "(iv) ComfyUI 그래프 편집기 및 PNG 내보내기 (수정 없음): 내보낸 PNG에 워크플로우 JSON 내장",
                BLUE,
            ),
        ]

    for tx, ty, cw_px, ch_px, px, py, text, col in callouts:
        if (tx, ty) != (px, py):
            ax1, ay1 = axb_pt_to_in(tx, ty)
            ax2, ay2 = axb_pt_to_in(px, py)
            add_connector(slide, ax1, ay1, ax2, ay2, color_hex=col, lw_pt=0.75, tail_arrow=True)
        cl, ct, cw_in, ch_in = axb_box_to_in(tx - cw_px / 2, ty - ch_px / 2, cw_px, ch_px)
        add_textbox(
            slide,
            cl,
            ct,
            cw_in,
            ch_in,
            text,
            fs_pt=5.0,
            color_hex=col,
            bold=True,
            align=PP_ALIGN.CENTER,
            bg_hex=WHITE,
            ec_hex=col,
            lw_pt=0.65,
            rounded=True,
        )


def main():
    prs = Presentation()
    prs.slide_width = Inches(FIG_W_IN)
    prs.slide_height = Inches(FIG_H_IN)

    build_slide(prs, lang="ko")
    build_slide(prs, lang="en")

    out_path = OUT_DIR / "fig1_architecture.pptx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    print(f"[OK] {out_path} (2 slides: Slide 1 KO, Slide 2 EN)")


if __name__ == "__main__":
    main()
