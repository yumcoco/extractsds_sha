"""Dates: find labelled dates, decide day/month order per document, format dd/mm/yyyy."""
from __future__ import annotations

import re
from datetime import date

from ..config import DATE_LABELS, MONTHS

NUMERIC = r"\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{4}-\d{2}-\d{2}"
WRITTEN = r"\d{1,2}\.?\s+[A-Za-zäéû]{3,10}\.?\s+\d{4}"
DATE = re.compile(rf"(?<!\d)(?:{NUMERIC}|{WRITTEN})(?!\d)")


def day_first(texts: list[str]) -> bool | None:
    """Day/month order for one document: a part above 12 decides.

    True: day first. False: month first. None: the document contradicts itself.
    With no deciding date, day first is assumed (European SDSs).
    """
    first_big = second_big = False
    for text in texts:
        for m in re.finditer(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-]\d{4}(?!\d)", text):
            a, b = int(m.group(1)), int(m.group(2))
            first_big |= a > 12
            second_big |= b > 12
    if first_big and second_big:
        return None
    return not second_big


def parse(written: str, dayfirst: bool = True) -> date | None:
    """A date as written -> date, or None if it is not a real date."""
    s = written.strip()
    try:
        if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", s):
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            return date(y, b, a) if dayfirst else date(y, a, b)
        if m := re.fullmatch(r"(\d{1,2})\.?\s+([A-Za-zäéû]{3,10})\.?\s+(\d{4})", s):
            month = MONTHS.get(m[2].lower())
            return date(int(m[3]), month, int(m[1])) if month else None
    except ValueError:
        return None
    return None


def fmt(d: date | None) -> str | None:
    return d.strftime("%d/%m/%Y") if d else None


def labelled_dates(line: str) -> list[dict]:
    """Dates with a known label on one line: 'label: date' or 'date (label)'."""
    found = []
    low = line.lower()
    for role, labels in DATE_LABELS.items():
        for label in labels:
            for m in re.finditer(re.escape(label), low):
                after = DATE.match(line, pos=m.end() + len(re.match(r"\s*:?\s*", line[m.end():]).group(0)))
                before = re.search(rf"({NUMERIC})\s*\(\s*$", line[: m.start()])
                hit = after or before
                if hit:
                    value = after.group(0) if after else before.group(1)
                    found.append({"role": role, "label": line[m.start(): m.end()], "as_written": value})
    return found
