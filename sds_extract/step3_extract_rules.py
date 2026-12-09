"""Step 3, Extract with rules: label lists and patterns on the located regions."""
from __future__ import annotations

import re

from .helpers import dates
from .helpers.codes import find_codes
from .config import NOT_APPLICABLE, TRADE_NAME_LABELS
from .step2_locate import Region

LABEL = re.compile(
    r"^[\s·*•-]*(" + "|".join(re.escape(l) for l in sorted(TRADE_NAME_LABELS, key=len, reverse=True)) + r")\s*:?\s*(.*)$",
    re.IGNORECASE,
)


def trade_name(region: Region) -> dict:
    """The text after the trade-name label in section 1.1, verbatim."""
    for i, line in enumerate(region.lines):
        m = LABEL.match(line.text)
        if not m:
            continue
        value, source = m.group(2).strip(), line
        if not value and i + 1 < len(region.lines):          # label alone on its line
            source = region.lines[i + 1]
            value = source.text.strip()
        if value:
            return {"value": value, "line": source, "label": m.group(1)}
    return {"value": None}


def all_dates(region: Region) -> list[dict]:
    """Every labelled date in the header area, with its role, label and line."""
    found, seen = [], set()
    for line in region.lines:
        for d in dates.labelled_dates(line.text):
            key = (d["role"], d["as_written"])
            if key not in seen:
                seen.add(key)
                found.append({**d, "line": line})
    return found


def revision_date(region: Region) -> dict:
    """The revision date; never the print or issue date. Day/month order per document."""
    found = all_dates(region)
    order = dates.day_first([l.text for l in region.lines])
    revisions = [d for d in found if d["role"] == "revision"]
    for d in found:
        d["value"] = dates.fmt(dates.parse(d["as_written"], dayfirst=order is not False))
    values = {d["value"] for d in revisions}
    result = {"value": None, "other_dates": [d for d in found if d["role"] != "revision"],
              "day_first": order, "conflict": len(values) > 1}
    if revisions:
        best = revisions[0]
        result.update(value=best["value"], as_written=best["as_written"], label=best["label"], line=best["line"])
    return result


def hazard_statements(region: Region) -> dict:
    """Every H and EUH code anywhere in section 2.2, in document order."""
    codes = []
    for line in region.lines:
        for c in find_codes(line.text):
            if c["code"] not in {x["code"] for x in codes}:
                codes.append({**c, "line": line})
    if codes:
        status = "listed"
    elif any(p in region.text.lower() for p in NOT_APPLICABLE):
        status = "not_applicable"
    else:
        status = "not_found"
    return {"status": status, "codes": codes}


def scan_codes(region: Region) -> list[str]:
    """Plain code scan of a region, used by the section-2 safety net."""
    return [c["code"] for c in find_codes(region.text)]
