from mahcabdec.extract import TITLE_ROW, _correct, corrected
from mahcabdec.pages import headings


def test_the_corrections_are_whole():
  got = corrected()
  assert got and all(key and mr and (r["subject_mr"] or r["subject_en"]) for (key, mr), r in got.items())
  assert "2026" in next(r["subject_en"] for (key, _), r in got.items() if key == "05032026-1_02")


def test_a_corrected_heading_has_its_facts_read_again():
  d = {"subject": "१९७ पदांची निर्मिती", "flags": [], "paragraphs": [{"text": "एकूण ११७ पदांची निर्मिती"}]}
  _correct(d, "११७ पदांची निर्मिती")
  assert [p["count"] for p in d["posts"]] == [117, 117] and d["flags"] == ["subject_corrected"]


def test_the_covers_title_is_no_decision():
  assert TITLE_ROW.match("मंत्रिमंडळ निर्णय मंगळवार, दिनांक १० डिसेंबर, २०२६ (बैठक क्र ४८)")
  assert not TITLE_ROW.match("मंत्रिमंडळ निर्णयांच्या अंमलबजावणीसाठी समिती")


def test_only_a_heading_is_put_right():
  assert headings("<h2 id=b2>१९७ पदे</h2>\n<p id=b3>१९७ गावे</p>", "१९७>११७") == "<h2 id=b2>११७ पदे</h2>\n<p id=b3>१९७ गावे</p>"
