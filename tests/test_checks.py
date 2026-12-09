"""Fault injection: every check must fire on a case built to trigger it."""
from sds_extract import step3_extract_rules as extract_rules
from sds_extract import step4_check as check
from sds_extract.step2_locate import Region

from conftest import region

NAME_1_1 = region("· 1.1 Productidentificatie", "· Handelsnaam: ACME SEAL 300ML")
HEADER = region("Afdrukdatum: 08.07.2026 herzien op: 20.04.2026")
S22 = region("· 2.2 Etiketteringselementen", "· Gevarenaanduidingen", "H225 Licht ontvlambaar.")
S2 = region("RUBRIEK 2: Identificatie van de gevaren", "· 2.2 Etiketteringselementen", "H225 Licht ontvlambaar.")


def llm(name="ACME SEAL 300ML", date="20.04.2026", codes=("H225",), status="listed"):
    return {"trade_name": {"value": name, "quote": ""},
            "revision_date": {"value": date, "label": "herzien op", "quote": ""},
            "hazard_statements": {"status": status, "codes": list(codes)}}


def codes_case(line, answer):
    """Hazard checks only, on a section 2.2 holding one line."""
    s22 = region("· 2.2 Etiketteringselementen", line)
    s2 = region("RUBRIEK 2", line)
    c = check.Checks()
    return check.hazard_statements(extract_rules.hazard_statements(s22), answer, s22, s2, c), c.reasons


def run(answer=None, name=NAME_1_1, header=HEADER, s22=S22, s2=S2):
    c = check.Checks()
    check.trade_name(extract_rules.trade_name(name), answer, name, c)
    check.revision_date(extract_rules.revision_date(header), answer, header, c)
    check.hazard_statements(extract_rules.hazard_statements(s22), answer, s22, s2, c)
    return c.reasons


def test_clean_case_passes_every_check():
    assert run(llm()) == []


def test_rules_and_llm_disagree():
    assert "trade_name: rules_llm_disagree" in run(llm(name="ACME SEAL 500ML"))


def test_llm_value_not_in_source_such_as_a_copied_prompt_example():
    reasons = run(llm(name="SAMPLE DEGREASER PRO 5L*4"))
    assert "trade_name: value_not_in_source" in reasons


def test_llm_code_not_in_source():
    assert "hazard_statements: value_not_in_source" in run(llm(codes=("H225", "H319")))


def test_code_outside_the_clp_list():
    s22 = region("· 2.2 Etiketteringselementen", "H999 Onbekend.")
    s2 = region("RUBRIEK 2", "H999 Onbekend.")
    assert "hazard_statements: invalid_value" in run(None, s22=s22, s2=s2)


def test_section_not_found():
    missing_1_1, missing_2_2, missing_2 = (Region(n, [], found=False) for n in ("section_1_1", "section_2_2", "section_2"))
    reasons = run(None, name=missing_1_1, s22=missing_2_2, s2=missing_2)
    assert "trade_name: section_not_found" in reasons and "hazard_statements: section_not_found" in reasons


def test_missing_revision_date():
    assert "revision_date: value_not_found" in run(None, header=region("Afdrukdatum: 08.07.2026"))


def test_contradicting_day_month_order():
    header = region("herzien op: 20.04.2026", "Datum van uitgave: 04/25/2025")
    assert "revision_date: invalid_value" in run(None, header=header)


def test_revision_after_print_date():
    assert "revision_date: invalid_value" in run(None, header=region("Afdrukdatum: 01.01.2026 herzien op: 20.04.2026"))


def test_hidden_text_on_the_trade_name_line():
    name = region("· 1.1 Productidentificatie", "· Handelsnaam: ACME SEAL 300ML", hidden={1: "OLD NAME"})
    assert "trade_name: text_layer_mismatch" in run(None, name=name)


def test_safety_net_finds_a_code_outside_the_cut():
    s2 = region("RUBRIEK 2", "· 2.2 Etiketteringselementen", "H225 Licht ontvlambaar.", "EUH066 Herhaalde blootstelling")
    assert "hazard_statements: possible_missed_code" in run(None, s2=s2)


def test_not_applicable_is_not_an_error():
    s22 = region("· 2.2 Etiketteringselementen", "· Gevarenaanduidingen Niet van toepassing")
    s2 = region("RUBRIEK 2", "· Gevarenaanduidingen Niet van toepassing")
    c = check.Checks()
    result = check.hazard_statements(extract_rules.hazard_statements(s22), None, s22, s2, c)
    assert result["status"] == "not_applicable" and result["value"] == [] and c.reasons == []


COMBINED = "H302+H332 Schadelijk bij inslikken of inademing."


def test_llm_splits_a_combined_code_and_the_program_finds_both_parts():
    result, reasons = codes_case(COMBINED, llm(codes=("H302", "H332")))
    assert result["llm"] == ["H302", "H332"] and result["value"] == ["H302", "H332"]
    assert result["method"] == "rules+llm" and result["codes"][0]["as_written"] == "H302+H332"
    assert [c["found_by"] for c in result["codes"]] == ["rules+llm", "rules+llm"]
    assert reasons == []


def test_llm_code_left_combined_is_invalid():
    _, reasons = codes_case(COMBINED, llm(codes=("H302+H332",)))
    assert "hazard_statements: invalid_value" in reasons and "hazard_statements: rules_llm_disagree" in reasons


def test_unusual_format_makes_the_readings_disagree_instead_of_failing_silently():
    line = "H302/332 Schädlich bei Verschlucken oder Einatmen."   # the rules read only H302
    result, reasons = codes_case(line, llm(codes=("H302", "H332")))
    assert result["rules"] == ["H302"] and result["llm"] == ["H302", "H332"]
    assert "hazard_statements: rules_llm_disagree" in reasons
    assert "hazard_statements: value_not_in_source" in reasons        # "H332" is not written as such


def test_program_records_where_it_found_a_code_only_the_llm_returned():
    line = "H361D Wordt ervan verdacht het kind in de moederschoot te schaden."
    result, reasons = codes_case(line, llm(codes=("H361D",)))           # the LLM keeps the suffix as written
    assert result["rules"] == ["H361"]
    extra = [d for d in result["codes"] if d["found_by"] == "llm"]
    assert extra[0]["code"] == "H361D" and extra[0]["quote"] == line and "page" in extra[0]
    assert "hazard_statements: invalid_value" in reasons                # H361D is not in the CLP list


def test_locate_allows_a_space_and_glued_text_but_not_a_code_inside_a_longer_one():
    assert check._locate("H336", region("H 336 Kan slaperigheid veroorzaken.")) is not None
    assert check._locate("H225", region("H225Licht ontvlambaar.")) is not None
    assert check._locate("H066", region("EUH066 Herhaalde blootstelling")) is None
    assert check._locate("H302", region("H3021")) is None


def test_llm_code_not_in_section_2_2():
    _, reasons = codes_case("H225 Licht ontvlambaar.", llm(codes=("H225", "H336")))
    assert "hazard_statements: value_not_in_source" in reasons


def test_suffix_outside_the_clp_list_is_flagged_in_rules_only_mode():
    _, reasons = codes_case("H361D Wordt ervan verdacht.", None)
    assert "hazard_statements: invalid_value" in reasons


def test_safety_net_catches_a_loosely_written_code():
    s2 = region("RUBRIEK 2", "· 2.2 Etiketteringselementen", "H225 Licht ontvlambaar.", "h319 Veroorzaakt oogirritatie.")
    assert "hazard_statements: possible_missed_code" in run(None, s2=s2)
