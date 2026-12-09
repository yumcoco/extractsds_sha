"""Main flow: one document through steps 1 to 5, in order; one record per document."""
from __future__ import annotations

import hashlib
import traceback
from pathlib import Path

from . import step3_extract_llm as extract_llm
from . import step3_extract_rules as extract_rules
from . import step4_check as check
from .step1_read_pdf import read_pdf
from .step2_locate import locate


def _empty(path: Path, sha: str, reason: str, detail: str) -> dict:
    return {
        "source_file": path.name, "sha256": sha, "status": reason,
        "fields": {
            "trade_name": {"value": None},
            "revision_date": {"value": None},
            "hazard_statements": {"value": [], "status": "not_found"},
        },
        "reference": {},
        "checks": [{"field": "document", "check": reason, "passed": False, "detail": detail}],
        "needs_review": True,
        "review_reasons": [f"document: {reason}"],
    }


def process(path: Path, mode: str, log) -> dict:
    doc = read_pdf(path)
    log.event("read", file=path.name, status=doc.status, pages=doc.pages, lines=len(doc.lines),
              hidden_lines=sum(1 for l in doc.lines if l.hidden))
    if doc.status != "ok":
        return _empty(path, doc.sha256, doc.status, doc.error or "no text found in the PDF")

    regions = locate(doc)
    log.event("locate", file=path.name, **{k: {"found": r.found, "lines": len(r.lines), "note": r.note}
                                           for k, r in regions.items()})

    rules = {
        "trade_name": extract_rules.trade_name(regions["section_1_1"]),
        "revision_date": extract_rules.revision_date(regions["header"]),
        "hazard_statements": extract_rules.hazard_statements(regions["section_2_2"]),
    }
    log.event("extract_rules", file=path.name,
              trade_name=rules["trade_name"]["value"], revision_date=rules["revision_date"]["value"],
              hazard_statements=[c["code"] for c in rules["hazard_statements"]["codes"]],
              hazard_status=rules["hazard_statements"]["status"])

    checks = check.Checks()
    llm, call = None, {}
    try:
        llm, call = extract_llm.run(doc.sha256, regions, mode)
        if mode != "rules-only":
            log.event("llm", file=path.name, **{k: v for k, v in call.items() if k != "response_text"},
                      response=llm)
    except extract_llm.LLMError as exc:         # the rules result is kept and flagged
        checks.add("document", "llm_error", False, str(exc))
        log.event("llm_error", file=path.name, error=str(exc))

    fields = {
        "trade_name": check.trade_name(rules["trade_name"], llm, regions["section_1_1"], checks),
        "revision_date": check.revision_date(rules["revision_date"], llm, regions["header"], checks),
        "hazard_statements": check.hazard_statements(rules["hazard_statements"], llm, regions["section_2_2"],
                                                     regions["section_2"], checks),
    }
    reference = {
        "other_dates": [{k: d.get(k) for k in ("role", "label", "as_written", "value")}
                        for d in rules["revision_date"]["other_dates"]],
        "hidden_trade_name": fields["trade_name"].get("hidden_text"),
    }
    reasons = checks.reasons
    record = {
        "source_file": path.name, "sha256": doc.sha256, "status": "ok", "pages": doc.pages,
        "fields": fields, "reference": reference, "checks": checks.items,
        "needs_review": bool(reasons), "review_reasons": reasons,
        "llm": {k: call.get(k) for k in ("model", "model_version", "prompt_version", "thinking_level",
                                         "cache", "cache_file", "tokens", "seconds")} if call.get("model") else None,
    }
    log.event("result", file=path.name, needs_review=record["needs_review"], review_reasons=reasons,
              values={k: v["value"] for k, v in fields.items()})
    return record


def process_safely(path: Path, mode: str, log) -> dict:
    """A failing document never stops the run."""
    try:
        return process(path, mode, log)
    except Exception as exc:  # any unexpected error becomes a reviewed record
        log.event("error", file=path.name, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc())
        try:                                   # a failed document must still be traceable to its source
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            sha = ""
        return _empty(path, sha, "processing_error", f"{type(exc).__name__}: {exc}")
