"""Step 4, Check: combine the two readings, run every check, decide whether the document goes to review.

Each check is named after the reason code it raises when it fails.
A document is accepted automatically only when every check passes.
"""
from __future__ import annotations

import re

from .helpers import dates
from .helpers.codes import base, clp_codes, loose_bases
from .step2_locate import Region
from .step3_extract_rules import scan_codes


def _ws(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _nospace(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "")


def _evidence(line) -> dict:
    if line is None:
        return {}
    return {"page": line.page, "box": [round(v, 1) for v in line.box], "quote": line.text}


class Checks:
    def __init__(self):
        self.items: list[dict] = []

    def add(self, field: str, reason: str, passed: bool, detail: str = "") -> None:
        self.items.append({"field": field, "check": reason, "passed": bool(passed), "detail": detail})

    @property
    def reasons(self) -> list[str]:
        out = []
        for c in self.items:
            r = f"{c['field']}: {c['check']}"
            if not c["passed"] and r not in out:
                out.append(r)
        return out


def _method(rules_value, llm_value, llm_ran: bool, agree: bool) -> str:
    if not llm_ran:
        return "rules"
    if agree and rules_value is not None:
        return "rules+llm"
    return "rules" if rules_value is not None else "llm"


def trade_name(rules: dict, llm: dict | None, region: Region, checks: Checks) -> dict:
    f = "trade_name"
    r_val = rules.get("value")
    l_val = (llm or {}).get("trade_name", {}).get("value") if llm else None
    agree = _ws(r_val) == _ws(l_val)
    value = r_val if r_val is not None else l_val
    checks.add(f, "section_not_found", region.found, "section 1.1")
    checks.add(f, "value_not_found", value is not None)
    hidden = rules["line"].hidden if rules.get("line") else ""
    checks.add(f, "text_layer_mismatch", not hidden, f"hidden text on the same line: {hidden!r}" if hidden else "")
    if llm is not None:
        checks.add(f, "rules_llm_disagree", agree, f"rules={r_val!r} llm={l_val!r}")
        if l_val:
            checks.add(f, "value_not_in_source", _ws(l_val) in _ws(region.text), f"llm={l_val!r}")
    return {"value": value, "method": _method(r_val, l_val, llm is not None, agree),
            "rules": r_val, "llm": l_val, "hidden_text": hidden or None, **_evidence(rules.get("line"))}


def revision_date(rules: dict, llm: dict | None, region: Region, checks: Checks) -> dict:
    f = "revision_date"
    order = rules["day_first"]
    r_val = rules.get("value")
    l_raw = (llm or {}).get("revision_date", {}).get("value") if llm else None
    l_val = dates.fmt(dates.parse(l_raw, dayfirst=order is not False)) if l_raw else None
    agree = r_val == l_val
    value = r_val if r_val is not None else l_val
    checks.add(f, "value_not_found", value is not None)
    checks.add(f, "invalid_value", order is not None, "dates in this document contradict each other on day/month order")
    checks.add(f, "invalid_value", not rules["conflict"], "different revision dates in the header area")
    if llm is not None:
        checks.add(f, "rules_llm_disagree", agree, f"rules={r_val!r} llm={l_raw!r}")
        if l_raw:
            checks.add(f, "value_not_in_source", _ws(l_raw) in _ws(region.text), f"llm={l_raw!r}")
            checks.add(f, "invalid_value", l_val is not None, f"llm date {l_raw!r} is not a real date")
    # Order of dates: issue <= revision <= print; superseded version < revision
    if value:
        rev = dates.parse(value, dayfirst=True)
        for other in rules["other_dates"]:
            o = dates.parse(other["value"], dayfirst=True) if other.get("value") else None
            if o is None:
                continue
            bad = ((other["role"] in ("issue", "supersedes") and o > rev)
                   or (other["role"] == "print" and o < rev))
            checks.add(f, "invalid_value", not bad, f"revision {value} vs {other['role']} {other['value']}")
    return {"value": value, "as_written": rules.get("as_written") or l_raw, "label": rules.get("label"),
            "method": _method(r_val, l_val, llm is not None, agree), "rules": r_val, "llm": l_val,
            "day_first": order, **_evidence(rules.get("line"))}


def _locate(code: str, region: Region):
    """The first line of the region where the program finds this code written.

    Allowed: a space after the prefix ("H 302") and text glued after the code ("H225Licht").
    Not allowed: the code inside a longer one ("H066" in "EUH066", "H302" in "H3021").
    """
    m = re.fullmatch(r"(EUH|H)(\d{3})([A-Za-z]{0,2})", code)
    if m:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){m.group(1)}\s?{m.group(2)}{m.group(3)}(?!\d)")
        found = lambda text: pattern.search(text)
    else:                                   # not a single code, e.g. an unsplit "H302+H332"
        found = lambda text: code in _nospace(text)
    return next((line for line in region.lines if found(line.text)), None)


def hazard_statements(rules: dict, llm: dict | None, region: Region, section2: Region, checks: Checks) -> dict:
    f = "hazard_statements"
    r_codes = [c["code"] for c in rules["codes"]]
    l_part = (llm or {}).get("hazard_statements", {}) if llm else {}
    # The LLM returns codes already split and normalised. The program does not re-parse them, so a
    # format one reading misreads shows up as a disagreement; it only locates each LLM code in
    # section 2.2 as evidence.
    l_codes = list(dict.fromkeys(_nospace(c) for c in l_part.get("codes", []) if _nospace(c)))
    located = {c: _locate(c, region) for c in l_codes}
    status = rules["status"]
    if not r_codes and l_codes:
        status = "listed"
    elif status == "not_found" and l_part.get("status") == "not_applicable":
        status = "not_applicable"
    codes = r_codes if r_codes else l_codes
    agree = set(r_codes) == set(l_codes) and rules["status"] == l_part.get("status", rules["status"])

    checks.add(f, "section_not_found", region.found, region.note or "section 2.2")
    checks.add(f, "value_not_found", status != "not_found")
    invalid = [c for c in codes + l_codes if c not in clp_codes()]
    checks.add(f, "invalid_value", not invalid, f"not in the CLP list: {sorted(set(invalid))}" if invalid else "")
    suspect = [c["suspect"] for c in rules["codes"] if c.get("suspect")]
    checks.add(f, "invalid_value", not suspect, "; ".join(suspect))
    if llm is not None:
        checks.add(f, "rules_llm_disagree", agree, f"rules={r_codes} llm={l_codes}")
        untraced = [c for c, line in located.items() if line is None]
        checks.add(f, "value_not_in_source", not untraced,
                   f"llm codes not found in section 2.2: {untraced}" if untraced else "")
    # Safety net: every code anywhere in section 2 must be in the result,
    # also when written in a looser form ("h319", "H-319") that the strict reading skips
    checks.add(f, "section_not_found", section2.found, "section 2 (safety net could not run)")
    if section2.found:
        missed = [c for c in scan_codes(section2) if c not in codes]
        have = {base(c) for c in codes}
        missed += [b for b in loose_bases(section2.text) if b not in have and b not in missed]
        checks.add(f, "possible_missed_code", not missed, f"in section 2 but not in the result: {missed}" if missed else "")
    hidden = [c["line"].hidden for c in rules["codes"] if c["line"].hidden]
    checks.add(f, "text_layer_mismatch", not hidden, f"hidden text on code lines: {hidden}" if hidden else "")
    # Evidence per code: page, position and line; for codes only the LLM returned, the line the program found
    details = [{"code": c["code"], "as_written": c["as_written"], "suspect": c.get("suspect"),
                "found_by": "rules+llm" if c["code"] in l_codes else "rules", **_evidence(c["line"])}
               for c in rules["codes"]]
    details += [{"code": c, "found_by": "llm", **_evidence(located[c])} for c in l_codes if c not in r_codes]
    return {"value": codes, "status": status, "method": _method(r_codes or None, l_codes or None, llm is not None, agree),
            "rules": r_codes, "llm": l_codes, "llm_status": l_part.get("status") if llm else None, "codes": details}
