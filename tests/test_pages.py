"""A decision's page: its facts, and its name."""

import re

from mahcabdec.pages import RULE, SERIAL, page

DECISION = {"flags": [], "subject": "<नवीन> पदे", "subject_in_index": None, "subject_en": "New posts & pay", "pages": [4, 5],
            "departments": [{"code": "x", "mr": "विधि व न्याय", "en": "Law and Judiciary"}],
            "meeting": {"number": 94, "date": "2012-11-07"}}
RECORD = {"date": "2012-11-07", "source": {"url": "https://maharashtra.gov.in/a%20b.pdf"}}


def test_page():
  got = page("07112012-1_04", DECISION, RECORD, '<p id=b1 class="c xff0000">मजकूर</p>', 4, "")
  assert "<h1 itemprop=name>&lt;नवीन&gt; पदे</h1>" in got
  assert "<span lang=en itemprop=alternateName>New posts &amp; pay</span>" in got
  assert "a%20b.pdf#page=4" in got and "4–5" in got
  assert "t/07112012-1_04.webp" in got and "विधि व न्याय विभाग" in got
  assert re.search(r"<style>\.xff0000\{color:#ff0000\}</style>", got)
  assert "archive.org" not in got
  picture = "https://mahcabdec.orgpedia.in/t/07112012-1_04.webp"
  assert f'<meta name=twitter:image content="{picture}">' in got and f'og:image content="{picture}"' in got
  assert "itemprop=legislationPassedBy" in got and "OfficialLegalValue" in got
  assert "noindex" in got  # one word of text


def test_a_page_with_text_is_for_the_search_engines():
  assert "noindex" not in page("a_01", DECISION, RECORD, f"<p>{'निर्णय ' * 30}</p>", 1, "")


def test_page_not_translated():
  assert "विषय (इंग्रजी)" not in page("a_01", DECISION | {"subject_en": None}, RECORD, "<p>क</p>", 1, "")


def test_what_stands_outside_the_text():
  assert SERIAL.match("४)") and SERIAL.match("12.") and not SERIAL.match("४) विधी")
  assert RULE.match("-----०-----") and RULE.match("* * * *") and not RULE.match("निर्णय")
