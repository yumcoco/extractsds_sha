"""Read and locate on the sample PDFs: hidden text, headers, sections."""
import pypdfium2 as pdfium

from sds_extract import step3_extract_rules as extract_rules
from sds_extract import step4_check as check
from sds_extract.step1_read_pdf import read_pdf
from sds_extract.step2_locate import Region, locate

from conftest import BISON, GRIFFON, KROON, pdf


def _line(doc, start):
    return next(l for l in doc.lines if l.page == 1 and l.role == "body" and l.text.startswith(start))


def test_visible_and_hidden_trade_names():
    griffon, bison = read_pdf(pdf(GRIFFON)), read_pdf(pdf(BISON))
    g, b = _line(griffon, "· Handelsnaam"), _line(bison, "· Handelsnaam")
    assert g.text == "· Handelsnaam: GRF SILICONE S-200 TR CQ 300ML*12 L001" and g.hidden == "Super Silicone Kitchen"
    assert b.text == "· Handelsnaam: BIS CONTACT KIT TR BD 100ML*6 NLFR" and b.hidden == "BISON KIT TRANSPARANT"


def test_white_text_on_a_coloured_band_is_visible():
    bison, kroon = read_pdf(pdf(BISON)), read_pdf(pdf(KROON))
    assert any(l.text == "6305943 - BIS CONTACT KIT TR BD 100ML*6 NLFR" for l in bison.lines)
    assert not any(l.hidden for l in kroon.lines)
    assert any(l.text.startswith("RUBRIEK 1:") for l in kroon.lines)


def test_headers_and_footers_are_set_aside():
    bison = read_pdf(pdf(BISON))
    roles = {l.text: l.role for l in bison.lines if l.page == 2}
    assert roles["Veiligheidsinformatieblad"] == "header"
    assert roles["Handelsnaam: BIS CONTACT KIT TR BD 100ML*6 NLFR"] == "header"


def test_section_2_2_crosses_the_page_and_excludes_headers():
    regions = locate(read_pdf(pdf(BISON)))
    r = regions["section_2_2"]
    assert r.found and {l.page for l in r.lines} == {1, 2}
    assert "EUH066" in r.text and "Handelsnaam" not in r.text


def test_safety_net_catches_a_section_cut_too_short():
    regions = locate(read_pdf(pdf(BISON)))
    short = Region("section_2_2", [l for l in regions["section_2_2"].lines if l.page == 1], found=True)
    checks = check.Checks()
    check.hazard_statements(extract_rules.hazard_statements(short), None, short, regions["section_2"], checks)
    assert "hazard_statements: possible_missed_code" in checks.reasons
    assert any("EUH066" in c["detail"] for c in checks.items if c["check"] == "possible_missed_code")


def test_pdf_without_text_is_flagged(tmp_path):
    blank = pdfium.PdfDocument.new()
    blank.new_page(595, 842)
    path = tmp_path / "scan.pdf"
    blank.save(path)
    assert read_pdf(path).status == "no_text_layer"


def test_unreadable_file_is_flagged(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"not a pdf")
    assert read_pdf(path).status == "unreadable_file"
