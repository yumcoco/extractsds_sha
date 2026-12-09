"""Evaluation against the golden set.

Per field and per reading (rules, LLM, final result): exact match for trade name and
revision date; recall and precision per hazard code and exact set match. A routing
table per field shows wrong values that were accepted automatically (must be 0).
Three documents make this a smoke test, not an accuracy estimate.
"""
from __future__ import annotations

import json
from pathlib import Path

FIELDS = ["trade_name", "revision_date", "hazard_statements"]
READINGS = ["final", "rules", "llm"]


def _value(field: dict, reading: str):
    if reading == "final":
        return field.get("value")
    return field.get(reading)


def _correct(name: str, got, want) -> bool:
    if name == "hazard_statements":
        return set(got or []) == set(want or [])
    return got == want


def evaluate(records: list[dict], golden_file: Path) -> dict:
    golden = json.loads(golden_file.read_text(encoding="utf-8"))
    docs = golden["documents"]
    scored = [r for r in records if r["source_file"] in docs]
    result = {"golden_version": golden.get("version"), "documents": len(scored), "readings": {},
              "routing": {}, "errors": []}
    for reading in READINGS:
        acc = {"trade_name": 0, "revision_date": 0, "hazard_sets": 0, "all_fields": 0, "tp": 0, "fp": 0, "fn": 0,
               "available": 0}
        for r in scored:
            gold = docs[r["source_file"]]
            ok_all, seen = True, False
            for name in FIELDS:
                got = _value(r["fields"][name], reading)
                if reading == "llm" and got is not None and got != []:
                    seen = True
                want = gold[name]
                ok = _correct(name, got, want)
                ok_all &= ok
                key = "hazard_sets" if name == "hazard_statements" else name
                acc[key] += ok
                if name == "hazard_statements":
                    g, w = set(got or []), set(want)
                    acc["tp"] += len(g & w); acc["fp"] += len(g - w); acc["fn"] += len(w - g)
                if not ok:
                    result["errors"].append({"document": r["source_file"], "field": name, "reading": reading,
                                             "expected": want, "got": got})
            acc["all_fields"] += ok_all
            acc["available"] += seen if reading == "llm" else 1
        acc["code_recall"] = round(acc["tp"] / (acc["tp"] + acc["fn"]), 3) if acc["tp"] + acc["fn"] else None
        acc["code_precision"] = round(acc["tp"] / (acc["tp"] + acc["fp"]), 3) if acc["tp"] + acc["fp"] else None
        result["readings"][reading] = acc

    for name in FIELDS:
        table = {"correct_auto": 0, "correct_review": 0, "wrong_auto": 0, "wrong_review": 0}
        for r in scored:
            ok = _correct(name, r["fields"][name].get("value"), docs[r["source_file"]][name])
            table[f"{'correct' if ok else 'wrong'}_{'review' if r['needs_review'] else 'auto'}"] += 1
        result["routing"][name] = table
    result["review_decisions"] = [{"document": r["source_file"], "needs_review": r["needs_review"],
                                   "reasons": r["review_reasons"]} for r in scored]
    result["wrong_and_auto_accepted"] = sum(t["wrong_auto"] for t in result["routing"].values())
    return result


def markdown(ev: dict, run_info: dict) -> str:
    n = ev["documents"]
    lines = [
        "# Evaluation against the golden set",
        "",
        f"Run `{run_info['run_id']}`, mode `{run_info['mode']}`, golden set `{ev['golden_version']}`, {n} documents.",
        "Three documents make this a smoke test, not an accuracy estimate.",
        "",
        "## Field accuracy per reading",
        "",
        "| Reading | Trade name | Revision date | Hazard code sets | Code recall | Code precision | All fields correct |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for reading, a in ev["readings"].items():
        if reading == "llm" and not a["available"]:
            lines.append("| llm | not run in this mode | | | | | |")
            continue
        lines.append(f"| {reading} | {a['trade_name']}/{n} | {a['revision_date']}/{n} | {a['hazard_sets']}/{n} | "
                     f"{a['code_recall']} | {a['code_precision']} | {a['all_fields']}/{n} |")
    lines += ["", "## Routing (final values)", "",
              "| Field | Correct, auto-accepted | Correct, sent to review | Wrong, sent to review | **Wrong, auto-accepted** |",
              "| --- | --- | --- | --- | --- |"]
    for name, t in ev["routing"].items():
        lines.append(f"| {name} | {t['correct_auto']} | {t['correct_review']} | {t['wrong_review']} | **{t['wrong_auto']}** |")
    lines += ["", f"Wrong values accepted automatically: **{ev['wrong_and_auto_accepted']}** (must be 0).", "",
              "## Review decisions", "",
              "| Document | needs_review | reasons |", "| --- | --- | --- |"]
    for d in ev["review_decisions"]:
        lines.append(f"| {d['document']} | {d['needs_review']} | {'; '.join(d['reasons']) or '-'} |")
    lines += ["", "## Errors", ""]
    errs = [e for e in ev["errors"] if not (e["reading"] == "llm" and e["got"] in (None, []) and
                                            not ev["readings"]["llm"]["available"])]
    if errs:
        lines += ["| Document | Field | Reading | Expected | Got |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {e['document']} | {e['field']} | {e['reading']} | {e['expected']} | {e['got']} |" for e in errs]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"
