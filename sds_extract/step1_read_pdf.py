"""Step 1, Read the PDF: document info + content blocks (lines), visible text only.

Each line keeps its page, box, reading order and role, plus any hidden text on it.
A character is hidden when it is drawn invisible, lies under an opaque fill drawn
later, or has the same colour as what lies beneath it (the page counts as white).
White text on a coloured band is visible. Library: pypdfium2.
"""
from __future__ import annotations

import ctypes
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

LINE_TOLERANCE = 2.0      # points: baselines closer than this form one line
SPACE_GAP = 0.15          # gap wider than this share of the font size becomes a space
MARGIN_TOP = 0.22         # share of the page height counted as the top margin
MARGIN_BOTTOM = 0.08      # share of the page height counted as the bottom margin
REPEAT_Y_TOLERANCE = 6.0  # points: a repeated header line sits at about the same height
INVISIBLE_RENDER_MODE = 3
COLOUR_TOLERANCE = 30     # summed RGB difference below which text and background look the same
WHITE = (255, 255, 255)


@dataclass
class Line:
    page: int                      # 1-based
    text: str                      # visible text
    box: tuple[float, float, float, float]   # left, bottom, right, top (PDF points)
    order: int = 0                 # reading order in the document
    role: str = "body"             # body, header or footer
    hidden: str = ""               # text on this line that cannot be seen


@dataclass
class Document:
    path: Path
    sha256: str
    pages: int = 0
    status: str = "ok"             # ok, unreadable_file, no_text_layer
    error: str = ""
    lines: list[Line] = field(default_factory=list)


def _fill(handle) -> tuple[int, int, int, int] | None:
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    if raw.FPDFPageObj_GetFillColor(handle, r, g, b, a):
        return r.value, g.value, b.value, a.value
    return None


def _opaque_fills(page):
    """Filled, opaque paths (drawing position, box, colour), and each object's drawing position."""
    fills, order = [], {}
    for i, obj in enumerate(page.get_objects(max_depth=10)):
        order[ctypes.cast(obj.raw, ctypes.c_void_p).value] = i
        if obj.type != raw.FPDF_PAGEOBJ_PATH:
            continue
        mode, stroke = ctypes.c_int(), ctypes.c_int()
        raw.FPDFPath_GetDrawMode(obj.raw, mode, stroke)
        colour = _fill(obj.raw)
        if mode.value and colour and colour[3] == 255:
            fills.append((i, obj.get_bounds(), colour[:3]))
    return fills, order


def _chars(page, textpage):
    """Yield (char, x, baseline, box, font size, hidden) for every real character."""
    fills, order = _opaque_fills(page)
    for i in range(textpage.count_chars()):
        ch = textpage.get_text_range(i, 1)
        if not ch.strip() or raw.FPDFText_IsGenerated(textpage.raw, i) == 1:
            continue
        x, y = ctypes.c_double(), ctypes.c_double()
        raw.FPDFText_GetCharOrigin(textpage.raw, i, x, y)
        box = textpage.get_charbox(i, loose=True)
        size = raw.FPDFText_GetFontSize(textpage.raw, i) or 10.0
        obj = raw.FPDFText_GetTextObject(textpage.raw, i)
        idx = order.get(ctypes.cast(obj, ctypes.c_void_p).value, -1)
        colour = _fill(obj)
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        under = [(j, c) for j, (l, b, r, t), c in fills if l <= cx <= r and b <= cy <= t]
        covered = any(j > idx for j, _ in under)
        background = max((u for u in under if u[0] < idx), default=(-1, WHITE))[1]
        same_colour = colour is not None and sum(abs(a - b) for a, b in zip(colour[:3], background)) < COLOUR_TOLERANCE
        hidden = covered or same_colour or raw.FPDFTextObj_GetTextRenderMode(obj) == INVISIBLE_RENDER_MODE
        yield ch, x.value, y.value, box, size, hidden


def _join(chars) -> str:
    """Join characters left to right, adding a space where the gap is wide."""
    out, prev_right = [], None
    for ch, x, _, box, size, _ in sorted(chars, key=lambda c: c[1]):
        if prev_right is not None and box[0] - prev_right > SPACE_GAP * size:
            out.append(" ")
        out.append(ch)
        prev_right = box[2]
    return "".join(out).strip()


def _page_lines(page, page_no: int) -> list[Line]:
    textpage = page.get_textpage()
    groups: list[list] = []
    for c in sorted(_chars(page, textpage), key=lambda c: (-c[2], c[1])):
        if groups and abs(groups[-1][0][2] - c[2]) <= LINE_TOLERANCE:
            groups[-1].append(c)
        else:
            groups.append([c])
    lines = []
    for g in groups:
        visible = [c for c in g if not c[5]]
        hidden = [c for c in g if c[5]]
        boxes = [c[3] for c in (visible or g)]
        box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
               max(b[2] for b in boxes), max(b[3] for b in boxes))
        lines.append(Line(page=page_no, text=_join(visible), box=box, hidden=_join(hidden)))
    return lines


def _normalise(text: str) -> str:
    return re.sub(r"\d+", "#", text).strip()


def _mark_headers(lines: list[Line], heights: dict[int, float], pages: int) -> None:
    """Header or footer: the same text (digits ignored) at about the same height on at
    least 2 pages and at least 40% of the pages, inside the top or bottom margin."""
    needed = max(2, round(0.4 * pages))
    by_text: dict[str, list[Line]] = {}
    for l in lines:
        by_text.setdefault(_normalise(l.text or l.hidden), []).append(l)
    for group in by_text.values():
        for l in group:
            same_place = {o.page for o in group if abs(o.box[1] - l.box[1]) <= REPEAT_Y_TOLERANCE}
            if len(same_place) < needed:
                continue
            h = heights[l.page]
            if l.box[1] >= h * (1 - MARGIN_TOP):
                l.role = "header"
            elif l.box[3] <= h * MARGIN_BOTTOM:
                l.role = "footer"


def read_pdf(path: str | Path) -> Document:
    path = Path(path)
    doc = Document(path=path, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:          # corrupt or encrypted
        doc.status, doc.error = "unreadable_file", str(exc)
        return doc
    doc.pages = len(pdf)
    heights = {}
    for n in range(doc.pages):
        page = pdf[n]
        heights[n + 1] = page.get_height()
        doc.lines.extend(_page_lines(page, n + 1))
    if not any(l.text for l in doc.lines):
        doc.status = "no_text_layer"
    _mark_headers(doc.lines, heights, doc.pages)
    for i, l in enumerate(doc.lines):
        l.order = i
    return doc
