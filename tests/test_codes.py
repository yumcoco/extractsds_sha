"""Hazard codes: glued text, combined codes, order, suffixes."""
import pytest

from sds_extract.helpers.codes import find_codes, loose_bases

codes = lambda text: [c["code"] for c in find_codes(text)]


def test_code_glued_to_text():
    assert codes("H225Licht ontvlambare vloeistof en damp.") == ["H225"]


def test_combined_codes_are_split_and_kept_as_written():
    found = find_codes("H302+H332 Schadelijk bij inslikken of inademing.")
    assert [c["code"] for c in found] == ["H302", "H332"]
    assert {c["as_written"] for c in found} == {"H302+H332"}


def test_document_order_without_repeats():
    assert codes("H319 ... H225 ... H319 ... EUH066") == ["H319", "H225", "EUH066"]


def test_euh_codes_are_included():
    assert codes("Aanvullende gegevens: EUH208 Bevat ... EUH210 Veiligheidsinformatieblad") == ["EUH208", "EUH210"]


def test_valid_suffixes_are_kept():
    assert codes("H361f Wordt ervan verdacht") == ["H361f"]
    assert codes("H350i Kan kanker veroorzaken bij inademing") == ["H350i"]
    assert codes("H360FD") == ["H360FD"]
    assert codes("EUH201A Let op!") == ["EUH201A"]


def test_text_glued_to_a_code_is_no_suffix():
    found = find_codes("H225Licht ontvlambaar. H319Dit")
    assert [c["code"] for c in found] == ["H225", "H319"]
    assert [c["suspect"] for c in found] == [None, None]


def test_suffix_letters_outside_the_clp_list_are_flagged_not_lost():
    # suffixes are case-sensitive: H361d exists, H361D does not; H360FD exists, H360fd does not
    for written, code in [("H361D Wordt ervan verdacht", "H361"), ("H360fd", "H360")]:
        found = find_codes(written)[0]
        assert found["code"] == code and found["suspect"]


@pytest.mark.parametrize("written, expected", [
    ("H302 + H332", ["H302", "H332"]),
    ("H302+H312+H332", ["H302", "H312", "H332"]),
    ("H 302", ["H302"]),
    ("EUH 066", ["EUH066"]),
    ("H 225 Licht", ["H225"]),             # non-breaking space
    ("H302/H332", ["H302", "H332"]),
    ("H302, H332", ["H302", "H332"]),
])
def test_formats_the_strict_reading_understands(written, expected):
    assert codes(written) == expected


@pytest.mark.parametrize("written, strict, loose", [
    ("h319 Veroorzaakt ernstige oogirritatie", [], ["H319"]),
    ("H-319", [], ["H319"]),
    ("EUH.066", [], ["EUH066"]),
    ("24 h 100 mg", [], []),                    # H100 is no CLP code, so it is not taken for one
])
def test_formats_only_the_safety_net_catches(written, strict, loose):
    assert codes(written) == strict and loose_bases(written) == loose


def test_precautionary_and_pictogram_codes_are_ignored():
    assert codes("P280 Beschermende handschoenen dragen. GHS02 GHS07") == []


def test_codes_outside_the_clp_list_are_marked_invalid():
    assert [c["valid"] for c in find_codes("H225 H999")] == [True, False]
