"""Dates: day/month order per document, labels and roles."""
from sds_extract import step3_extract_rules as extract_rules
from sds_extract.helpers import dates

from conftest import region


def test_ambiguous_date_is_day_first():
    assert dates.day_first(["herzien op: 05.04.2026"]) is True
    assert dates.fmt(dates.parse("05.04.2026", dayfirst=True)) == "05/04/2026"   # 5 April, not 4 May


def test_order_decided_by_a_part_above_12():
    assert dates.day_first(["Datum van uitgave: 22-11-2018"]) is True
    assert dates.day_first(["Revision date: 11/22/2018"]) is False
    assert dates.fmt(dates.parse("4/5/2026", dayfirst=False)) == "05/04/2026"


def test_contradicting_document_is_flagged():
    assert dates.day_first(["22-11-2018 and 11/22/2018"]) is None


def test_invalid_and_written_dates():
    assert dates.parse("31.02.2026") is None
    assert dates.fmt(dates.parse("20 april 2026")) == "20/04/2026"
    assert dates.fmt(dates.parse("2026-04-20")) == "20/04/2026"


def test_labels_before_and_after_the_date():
    kroon = "Datum van uitgave: 22-11-2018 Datum herziening: 21-7-2026 Vervangt versie van: 7-12-2023 Versie: 1.10"
    roles = {(d["role"], d["as_written"]) for d in dates.labelled_dates(kroon)}
    assert roles == {("issue", "22-11-2018"), ("revision", "21-7-2026"), ("supersedes", "7-12-2023")}
    footer = dates.labelled_dates("21-7-2026 (Datum herziening) NL (Nederlands) 1/15")
    assert footer == [{"role": "revision", "label": "Datum herziening", "as_written": "21-7-2026"}]


def test_missing_revision_date_is_never_replaced():
    header = region("Afdrukdatum: 08.07.2026 Versienummer 1", "Datum van uitgave: 01.02.2026")
    result = extract_rules.revision_date(header)
    assert result["value"] is None
    assert {d["role"] for d in result["other_dates"]} == {"print", "issue"}
