"""Step 2, Locate: the header area, section 1.1, section 2.2 and all of section 2.

Body lines of all pages are used in reading order, so a section that crosses a page
stays whole; page headers and footers are kept apart. A region counts as found only
when both its start and its end are found.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import SECTION_WORDS
from .step1_read_pdf import Document, Line

SECTION = re.compile(rf"^[\s·*•]*(?:{'|'.join(SECTION_WORDS)})\s+(\d{{1,2}})\b", re.IGNORECASE)


def _sub(n: str) -> re.Pattern:
    major, minor = n.split(".")
    return re.compile(rf"^[\s·*•]*{major}\.{minor}\.?(?:\s|$)")


@dataclass
class Region:
    name: str
    lines: list[Line] = field(default_factory=list)
    found: bool = False
    note: str = ""

    @property
    def text(self) -> str:
        return "\n".join(l.text for l in self.lines if l.text)


def _first(lines: list[Line], pattern: re.Pattern, start: int = 0, stop: int | None = None) -> int | None:
    for i in range(start, len(lines) if stop is None else stop):
        if pattern.search(lines[i].text):
            return i
    return None


def _section(lines: list[Line], number: int, start: int = 0) -> int | None:
    for i in range(start, len(lines)):
        m = SECTION.search(lines[i].text)
        if m and int(m.group(1)) == number:
            return i
    return None


def locate(doc: Document) -> dict[str, Region]:
    body = [l for l in doc.lines if l.role == "body" and l.text]
    s1, s2 = _section(body, 1), None
    s2 = _section(body, 2, (s1 or 0) + 1)
    s3 = _section(body, 3, (s2 or 0) + 1) if s2 is not None else None
    regions: dict[str, Region] = {}

    # Header area: page 1 above the section 1 heading, plus all headers and footers
    first_page_top = [l for l in doc.lines if l.page == 1 and l.text and (s1 is None or l.order < body[s1].order)]
    seen, header = set(), []
    for l in first_page_top + [l for l in doc.lines if l.role != "body" and l.text]:
        if l.text not in seen:
            seen.add(l.text)
            header.append(l)
    regions["header"] = Region("header", header, found=bool(header))

    # Section 1.1: from "1.1" to "1.2" or the section 2 heading, inside section 1
    r = Region("section_1_1")
    if s1 is not None:
        end_of_1 = s2 if s2 is not None else len(body)
        a = _first(body, _sub("1.1"), s1, end_of_1)
        b = _first(body, _sub("1.2"), (a or s1) + 1, end_of_1) if a is not None else None
        b = b if b is not None else (s2 if s2 is not None else None)
        if a is not None and b is not None:
            r.lines, r.found = body[a:b], True
    regions["section_1_1"] = r

    # Section 2: from its heading to the section 3 heading (safety net)
    r2 = Region("section_2")
    if s2 is not None and s3 is not None:
        r2.lines, r2.found = body[s2:s3], True
    regions["section_2"] = r2

    # Section 2.2: from "2.2" to "2.3" or the section 3 heading
    r22 = Region("section_2_2")
    if s2 is not None:
        stop = s3 if s3 is not None else len(body)
        a = _first(body, _sub("2.2"), s2, stop)
        b = _first(body, _sub("2.3"), (a or s2) + 1, stop) if a is not None else None
        b = b if b is not None else s3
        if a is not None and b is not None:
            r22.lines, r22.found = body[a:b], True
    if not r22.found and r2.found:          # widen on doubt: use all of section 2, flagged
        r22.lines, r22.note = r2.lines, "section 2.2 not found; all of section 2 used"
    regions["section_2_2"] = r22
    return regions
