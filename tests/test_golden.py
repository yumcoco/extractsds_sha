"""Whole pipeline on the sample PDFs: golden regression, and what replay does without a cached answer."""
import json

from sds_extract import config
from sds_extract import step3_extract_llm as extract_llm
from sds_extract.pipeline import process

from conftest import BISON, GRIFFON, KROON, pdf


class NoLog:
    def event(self, *args, **kwargs):
        pass


# What the pipeline should do with each sample. This tests the pipeline's design and is not part of the
# golden set: the hidden trade names are in the text layer and cannot be seen on the page.
REVIEW_REASONS = {GRIFFON: ["trade_name: text_layer_mismatch"], KROON: [], BISON: ["trade_name: text_layer_mismatch"]}


def test_rules_only_matches_golden_and_sends_hidden_names_to_review():
    golden = json.loads(config.GOLDEN_FILE.read_text(encoding="utf-8"))["documents"]
    for name in (GRIFFON, KROON, BISON):
        record = process(pdf(name), "rules-only", NoLog())
        want = golden[name]
        assert record["fields"]["trade_name"]["value"] == want["trade_name"]
        assert record["fields"]["revision_date"]["value"] == want["revision_date"]
        assert record["fields"]["hazard_statements"]["value"] == want["hazard_statements"]
        assert record["review_reasons"] == REVIEW_REASONS[name]
        assert record["needs_review"] == bool(REVIEW_REASONS[name])


def test_replay_without_a_cached_answer_keeps_the_rules_result_and_flags_llm_error(tmp_path, monkeypatch):
    monkeypatch.setattr(extract_llm, "CACHE_DIR", tmp_path)          # empty cache, as for a new PDF
    record = process(pdf(KROON), "replay", NoLog())
    assert record["needs_review"] and "document: llm_error" in record["review_reasons"]
    assert record["fields"]["trade_name"]["value"] == "Kroon-Oil Fuel Optimix 2T"
    assert record["fields"]["hazard_statements"]["method"] == "rules"
