"""Simple view for MDM import: every row is traceable and an empty code list is never ambiguous."""
import csv
import json
import shutil

import pytest

from conftest import KROON, pdf
from sds_extract import __main__ as cli
from sds_extract import config, pipeline
from sds_extract import step5_output as output


class NoLog:
    def event(self, *args, **kwargs):
        pass


def record(codes, status, needs_review=False, reasons=()):
    return {"source_file": "a.pdf", "sha256": "ab12", "needs_review": needs_review, "review_reasons": list(reasons),
            "fields": {"trade_name": {"value": "ACME SEAL"}, "revision_date": {"value": "20/04/2026"},
                       "hazard_statements": {"value": codes, "status": status}}}


def test_simple_view_carries_status_source_and_run(tmp_path):
    records = [record(["H225", "EUH066"], "listed"), record([], "not_applicable")]
    output.write(records, tmp_path, {"run_id": "RUN1"})
    rows = list(csv.DictReader((tmp_path / "results.csv").open(encoding="utf-8")))
    assert list(rows[0]) == output.SIMPLE_FIELDS
    assert rows[0]["hazard_statements"] == "H225, EUH066" and rows[0]["hazard_status"] == "listed"
    assert rows[1]["hazard_statements"] == "" and rows[1]["hazard_status"] == "not_applicable"
    assert {r["sha256"] for r in rows} == {"ab12"} and {r["run_id"] for r in rows} == {"RUN1"}
    assert json.loads((tmp_path / "results.json").read_text())[1]["hazard_status"] == "not_applicable"


def test_a_document_that_fails_is_still_traceable(tmp_path, monkeypatch):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 something")

    def boom(*args, **kwargs):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(pipeline, "process", boom)
    row = output.simple(pipeline.process_safely(path, "rules-only", NoLog()), "RUN1")
    assert row["sha256"] and row["hazard_status"] == "not_found" and row["needs_review"] is True
    assert row["review_reasons"] == ["document: processing_error"]


def test_run_info_records_the_sample_folder_without_the_local_path(tmp_path):
    assert cli.run_info("RUN1", "replay", config.INPUT_DIR)["input"] == "data/pdf"
    assert cli.run_info("RUN1", "replay", tmp_path)["input"] == str(tmp_path.resolve())


@pytest.mark.parametrize("name, evaluated", [(KROON, True), ("own_document.pdf", False)])
def test_evaluation_is_written_only_for_documents_in_the_golden_set(tmp_path, monkeypatch, name, evaluated):
    """A run on other PDFs must not replace the existing evaluation with an empty one."""
    folder = tmp_path / "pdfs"
    folder.mkdir()
    shutil.copy(pdf(KROON), folder / name)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    args = ["--mode", "rules-only", "--input", str(folder), "--out", str(tmp_path / "out"),
            "--eval", str(tmp_path / "eval")]
    assert cli.main(args) == 0
    assert (tmp_path / "out" / "results.csv").exists()
    assert (tmp_path / "eval").exists() is evaluated
    if evaluated:
        ev = json.loads((tmp_path / "eval" / "evaluation.json").read_text(encoding="utf-8"))
        assert ev["documents"] == 1 and ev["wrong_and_auto_accepted"] == 0
    events = [json.loads(l)["event"] for f in (tmp_path / "logs").glob("*.jsonl") for l in f.read_text().splitlines()]
    assert ("evaluation" in events) is evaluated and ("evaluation_skipped" in events) is not evaluated
