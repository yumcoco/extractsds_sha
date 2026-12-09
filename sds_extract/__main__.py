"""Command line: python -m sds_extract [--mode replay|rules-only|live] [--input <folder with PDFs>]"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import config, evaluate
from . import step5_output as output
from .pipeline import process_safely

PACKAGES = ["pypdfium2", "google-genai", "python-dotenv"]


def _shown(path: Path) -> str:
    """A path inside the repository relative to it, so logs do not record the local folder."""
    path = path.resolve()
    return str(path.relative_to(config.ROOT)) if path.is_relative_to(config.ROOT) else str(path)


def run_info(run_id: str, mode: str, input_dir: Path) -> dict:
    return {
        "run_id": run_id,
        "mode": mode,
        "input": _shown(input_dir),
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": {p: md.version(p) for p in PACKAGES},
        "llm": None if mode == "rules-only" else {
            "model": config.MODEL, "thinking_level": config.THINKING_LEVEL,
            "temperature": "model default (not set)", "prompt_version": config.PROMPT_VERSION,
            "context": "three labelled regions: header area, section 1.1, section 2.2",
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sds_extract", description="Extract trade name, revision date and hazard "
                                                                 "statements from SDS PDFs.")
    ap.add_argument("--input", type=Path, default=config.INPUT_DIR, help="folder with PDF files (default: data/pdf)")
    ap.add_argument("--mode", choices=["replay", "rules-only", "live"], default="replay",
                    help="replay: cached LLM responses (default); rules-only: no LLM; live: call Gemini")
    ap.add_argument("--out", type=Path, default=config.OUTPUT_DIR, help="results folder (default: output)")
    ap.add_argument("--golden", type=Path, default=config.GOLDEN_FILE, help="golden set for the evaluation")
    ap.add_argument("--eval", type=Path, default=config.EVAL_DIR, help="evaluation folder (default: evaluation)")
    args = ap.parse_args(argv)

    pdfs = sorted(args.input.glob("*.pdf"))
    if not pdfs:
        print(f"No PDF files in {args.input}", file=sys.stderr)
        return 2
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"_{args.mode}"
    info = run_info(run_id, args.mode, args.input)
    log = output.RunLog(config.LOG_DIR / f"run_{run_id}.jsonl", run_id)
    log.event("run_start", **info)

    records = []
    for pdf in pdfs:
        print(f"  {pdf.name} ...", flush=True)
        records.append(process_safely(pdf, args.mode, log))

    summary = {
        "documents": len(records),
        "auto_accepted": sum(not r["needs_review"] for r in records),
        "sent_to_review": sum(r["needs_review"] for r in records),
        "failed": sum(r["status"] != "ok" for r in records),
    }
    info["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    info["summary"] = summary
    output.write(records, args.out, info)
    log.event("run_summary", **summary)

    # Evaluate only documents that are in the golden set. With none, write nothing, so a run on
    # other PDFs does not replace the existing evaluation with an empty one.
    ev = evaluate.evaluate(records, args.golden) if args.golden.exists() else None
    if ev and ev["documents"]:
        args.eval.mkdir(parents=True, exist_ok=True)
        (args.eval / "evaluation.json").write_text(json.dumps(ev, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (args.eval / "evaluation.md").write_text(evaluate.markdown(ev, info), encoding="utf-8")
        log.event("evaluation", documents=ev["documents"], wrong_and_auto_accepted=ev["wrong_and_auto_accepted"],
                  readings={k: {m: v[m] for m in ("trade_name", "revision_date", "hazard_sets", "all_fields")}
                            for k, v in ev["readings"].items()})
        eval_note = f"{args.eval}/"
    else:
        log.event("evaluation_skipped", reason="no document in the golden set")
        eval_note = "skipped (no document in the golden set)"
    log.close()

    print(f"\nRun {run_id}: {summary}")
    for r in records:
        s = output.simple(r)
        print(f"  {s['source_file']}: {s['trade_name']!r} | {s['revision_date']} | {s['hazard_statements']} | "
              f"review={s['needs_review']} {s['review_reasons']}")
    print(f"Results: {args.out}/  Evaluation: {eval_note}  Log: {_shown(log.path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
