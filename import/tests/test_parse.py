from conftest import page

from mahcabdec_import.parse import parse_date, parse_listing, source_url, title_facts

PAGE_URL = "https://maharashtra.gov.in/Site/ViewPDFList?doctype=TOKEN"


def test_first_page_in_english():
    parsed = parse_listing(page("en-page-001.html"), PAGE_URL)
    assert parsed["language"] == "en" and not parsed["problems"]
    rows = parsed["rows"]
    assert len(rows) == 15
    first = rows[0]
    assert first["sr_no"] == 1 and first["title"] == "Cabinet Decisions 25/11/2026 (Meeting No. 45)"
    assert first["listed_date"] == "2026-11-25" and first["size_listed"] == "1.68"
    assert first["source_url"] == "https://maharashtra.gov.in/Upload/PDF/Cabinet-Decisions-25112026-Meeting-No-45.pdf"
    assert parsed["next_url"] == "https://maharashtra.gov.in/Site/ViewPDFList?doctype=TOKEN&page=2"


def test_last_page_has_no_next_and_urls_with_spaces():
    parsed = parse_listing(page("en-page-040.html"), PAGE_URL)
    assert parsed["next_url"] is None
    assert len(parsed["rows"]) == 11 and parsed["rows"][-1]["sr_no"] == 596
    last = parsed["rows"][-1]
    assert last["source_url"] == "https://maharashtra.gov.in/Upload/PDF/Cabinet%20Decision%20(12.01.2009).pdf"
    assert last["file_name"] == "Cabinet Decision (12.01.2009).pdf"
    assert last["size_listed"] == "131"


def test_marathi_page_lists_the_same_pdfs():
    en = parse_listing(page("en-page-001.html"), PAGE_URL)
    mr = parse_listing(page("mr-page-001.html"), PAGE_URL)
    assert mr["language"] == "mr"
    assert [r["source_url"] for r in mr["rows"]] == [r["source_url"] for r in en["rows"]]
    assert mr["rows"][0]["title"] == "मंत्रिमंडळाचे निर्णय 25/11/2026 (बैठक क्रमांक 45)"


def test_source_url_is_encoded_one_way():
    a = source_url(PAGE_URL, "../../Upload/PDF/Cabinet Decision (17.03.2010).pdf")
    b = source_url(PAGE_URL, "../../Upload/PDF/Cabinet%20Decision%20(17.03.2010).pdf")
    assert a == b == "https://maharashtra.gov.in/Upload/PDF/Cabinet%20Decision%20(17.03.2010).pdf"
    dots = source_url(PAGE_URL, "../../Upload/PDF/19-11-2018 to 30-11-2018 Cabinet Decision (Meeting No. 200-201)......1.pdf")
    assert dots.endswith("(Meeting%20No.%20200-201)......1.pdf")


def test_dates():
    assert parse_date("25/11/2026") == "2026-11-25"
    assert parse_date("17.03.2010") == "2010-03-17"
    assert parse_date("31/02/2026") == ""
    assert parse_date("") == ""


def test_title_facts():
    assert title_facts("Cabinet Decisions 25/11/2026 (Meeting No. 45)") == \
        {"title_date": "2026-11-25", "title_date_to": "", "meeting_nos": [45]}
    assert title_facts("Cabinet Decisions 10/01/2024 (Meeting No.60)")["meeting_nos"] == [60]
    assert title_facts("19-11-2018 to 30-11-2018 Cabinet Decision (Meeting No. 200-201)") == \
        {"title_date": "2018-11-19", "title_date_to": "2018-11-30", "meeting_nos": [200, 201]}
    assert title_facts("Cabinet Decision (24.06.2010)") == \
        {"title_date": "2010-06-24", "title_date_to": "", "meeting_nos": []}
    assert title_facts("", "मंत्रिमंडळ निर्णय (१२-०१-२००९)")["title_date"] == "2009-01-12"
    assert title_facts(None, "मंत्रिमंडळाचे निर्णय 25/11/2026 (बैठक क्रमांक 45)")["meeting_nos"] == [45]
    assert title_facts("", "") == {"title_date": "", "title_date_to": "", "meeting_nos": []}
