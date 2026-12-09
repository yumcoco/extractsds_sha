"""Step 5, Output: simple view (JSON, CSV) for MDM import, full view (JSON), and the run log."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

# Columns for MDM import; hazard_status separates "not applicable" from "not found" when no code is listed.
SIMPLE_FIELDS = ["source_file", "sha256", "trade_name", "revision_date", "hazard_statements", "hazard_status",
                 "needs_review", "review_reasons", "run_id"]


class RunLog:
    """One JSON object per line: what ran, step by step, so failures can be investigated."""

    def __init__(self, path: Path, run_id: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.run_id = path, run_id
        self._f = path.open("w", encoding="utf-8")

    def event(self, event: str, **data) -> None:
        row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run_id": self.run_id,
               "event": event, **data}
        self._f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        self._f.flush()

    def close(self) -> None:
        self._f.close()


def simple(record: dict, run_id: str | None = None) -> dict:
    f = record["fields"]
    return {
        "source_file": record["source_file"],
        "sha256": record.get("sha256"),
        "trade_name": f["trade_name"]["value"],
        "revision_date": f["revision_date"]["value"],
        "hazard_statements": ", ".join(f["hazard_statements"]["value"]),
        "hazard_status": f["hazard_statements"]["status"],
        "needs_review": record["needs_review"],
        "review_reasons": record["review_reasons"],
        "run_id": run_id,
    }


def write(records: list[dict], out_dir: Path, run_info: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [simple(r, run_info["run_id"]) for r in records]
    (out_dir / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with (out_dir / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SIMPLE_FIELDS)
        w.writeheader()
        for row in rows:
            w.writerow({**row, "review_reasons": "; ".join(row["review_reasons"])})
    full = {"run": run_info, "documents": records}
    (out_dir / "results_full.json").write_text(json.dumps(full, indent=2, ensure_ascii=False, default=str) + "\n",
                                               encoding="utf-8")
