"""The rules that read money, posts, acts and places, on the press notes' own phrases."""

import pytest

from mahcabdec import departments, facts


@pytest.mark.parametrize("text, rupees", [
  ("यासाठी १ हजार २०६ कोटी ८९ लाख रुपये खर्च", 12_068_900_000),
  ("१५ हजार कोटींच्या कर्जास", 150_000_000_000),
  ("६८ कोटी ९३ लाख खर्चास तसेच", 689_300_000),
  ("रु. ४५.३० कोटी इतका", 453_000_000),
  ("साडेतीन लाख रुपये", 350_000),
  ("६३ लाख ५० हजार एवढा आवर्ती खर्च", 6_350_000),
  ("१,५०० रुपये", 1_500),
  ("२३ हजार ४९८ रुपये", 23_498),
])
def test_amounts(text, rupees):
  assert [a.rupees for a in facts.amounts(text)] == [rupees]


@pytest.mark.parametrize("text", ["२ लाख शेतकरी", "२ कोटी नागरिकांना", "५० हजार हेक्टर क्षेत्र", "सन २०१५ मध्ये"])
def test_not_money(text):
  assert facts.amounts(text) == []


def test_posts():
  found = facts.posts("२२ शिक्षकीय आणि ३० शिक्षकेतर अशी ५२ पदे निर्माण करण्यास; एकूण ३३९ पदनिर्मितीस")
  assert [p["count"] for p in found] == [52, 339]


def test_acts():
  assert facts.acts("महाराष्ट्र जमीन महसूल अधिनियम १९६६ च्या कलम ३८, महाराष्ट्र सहकारी संस्था अधिनियमात सुधारणा") == [
    {"name": "महाराष्ट्र जमीन महसूल अधिनियम", "year": "1966"}, {"name": "महाराष्ट्र सहकारी संस्था अधिनियम"}]


def test_districts():
  assert facts.districts("पुण्यातील आणि औरंगाबादच्या पोलीस ठाण्यात") == ["Chhatrapati Sambhajinagar", "Pune"]


def test_deciding():
  text = "मुंबई, दि. ३ : राज्यात नवी योजना आहे. ही योजना राबविण्यास आज मान्यता देण्यात आली. पुढे काम होईल."
  assert facts.deciding([text]) == ["ही योजना राबविण्यास आज मान्यता देण्यात आली."]


@pytest.mark.parametrize("name, codes", [
  ("(महसूल विभाग)", ["revenue"]), ("कृषि", ["agriculture"]), ("उच्च व तंत्रशिक्षण विभाग", ["higher_technical_education"]),
  ("नगर विकास (२)", ["urban_development"]), ("१) वैद्यकीय शिक्षण", ["medical_education"]),
  ("कृषी/ जलसंपदा", ["agriculture", "water_resources"]), ("-----०----- सामान्य प्रशासन विभाग", ["general_administration"]),
  ("कृषी/मदत व पुनर्वसन", ["agriculture", "relief"]), ("राज्यात नवीन योजना राबविणार", []), ("पुणे विभाग :", []),
])
def test_departments(name, codes):
  assert departments.find(name) == codes


def test_odd_amounts():
  assert [a.rupees for a in facts.amounts("५००/- रुपये प्रमाणे लाभ, १००/- रुपये वाढ")] == [500, 100]
  assert [a.rupees for a in facts.amounts("दर युनिटमागे १.५ रुपये")] == [1.5]
  assert [a.rupees for a in facts.amounts("वाटा ६ कोटी ७ लाख ६५ हजार ८०० कोटी रूपये असेल")] == [None]


def test_mismapped_letters():
  from mahcabdec.steps import remapped
  assert remapped("विर्द्याथ्र्यांना") == "विद्यार्थ्यांना"
  assert remapped("प्रशिक्षर्णाथ्र्यांना") == "प्रशिक्षणार्थ्यांना"
  assert remapped("आर्थिकदृष्या") == "आर्थिकदृष्ट्या"
  assert remapped("राष्ट्रीय विद्यार्थ्यांचे") == "राष्ट्रीय विद्यार्थ्यांचे"


def test_stars_read_by_ocr():
  from govdoc import Word
  from mahcabdec.steps import stars
  def word(i, text, y, height):
    return Word(id=f"w{i}", text=text, bbox=(i * 20, y, i * 20 + 15, y + height), confidence=0.5)
  row = [word(i, t, 100, 5) for i, t in enumerate(["ने", "नः", "न", "नेः"], 1)]
  other = [word(i, "मान्यता", 50, 12) for i in range(5, 12)]
  stars([*row, *other])
  assert [w.text for w in row] == ["*"] * 4 and other[0].text == "मान्यता"


def test_a_misread_year():
  from mahcabdec.extract import _right_year
  assert _right_year("2029-03-09", "2011-03-09") == "2011-03-09"
  assert _right_year("2023-12-28", "2024-01-05") == "2023-12-28"


def test_a_decision_printed_twice():
  from mahcabdec.extract import _once
  a = {"id": "x_01", "subject": "क", "paragraphs": [{"block": "b1", "page": 1, "text": "मजकूर"}]}
  b = {"id": "x_02", "subject": "क", "paragraphs": [{"block": "b9", "page": 3, "text": "मजकूर"}]}
  c = {"id": "x_03", "subject": "क", "paragraphs": []}
  index = [{"decision": "x_01"}, {"decision": "x_02"}]
  assert _once([a, b, c, c], index) == ([a, c, c], 1) and index[1]["decision"] == "x_01"


def test_mobiles_are_masked():
  from mahcabdec.steps import without_mobiles
  assert without_mobiles("०९८६८१४०६६३,") == "XXXX," and without_mobiles("+91-9868140663") == "+91-XXXX"
  assert without_mobiles("18002330418") == "18002330418" and without_mobiles("22027990") == "22027990"


def test_masking_runs_before_the_step_returns():
  import inspect
  from mahcabdec import steps
  src = inspect.getsource(steps.cabinet_text.__wrapped__ if hasattr(steps.cabinet_text, "__wrapped__") else steps.cabinet_text)
  assert src.index("without_mobiles(") < src.rindex("return file")


def test_subjects_asked_for():
  from mahcabdec import fill
  assert fill.doubted("") and fill.doubted("मंत्रिपरिषदेचा महत्वपूर्ण निर्णय") and fill.doubted("(सामाजिक विकास समन्वय)")
  assert fill.doubted("हजारो कर्मचाऱ्यांना लाभ") and not fill.doubted("महाराष्ट्र कॅसिनो कायदा रद्द", "महाराष्ट्र कॅसिनो कायदा रद्द")
  assert not fill.doubted("मुख्यमंत्री बळीराजा वीज सवलत योजना")
  assert fill.doubted("१७ भाद्रपद १९३२ शके(सायं ५.३० वा.)")  # the Indian calendar's date


def test_an_answer_with_a_number_of_its_own_will_not_do():
  from mahcabdec import fill
  d = {"subject": "आकस्मिकता निधीत २०० कोटींनी वाढ", "subject_in_index": None, "kicker": None, "department_printed": None,
       "paragraphs": []}
  assert fill.usable({"subject": "आकस्मिकता निधीत 200 कोटींची वाढ"}, d, ["subject"])
  assert not fill.usable({"subject": "आकस्मिकता निधीत ३०० कोटींची वाढ"}, d, ["subject"])
  assert not fill.usable({"departments": ["no_such"]}, d, ["departments"])
  assert fill.usable({"subject": ""}, d, ["subject", "departments"]) == {"subject": ""}  # one of two


def test_calls_stop_at_the_budget(tmp_path, monkeypatch):
  import types

  import pytest
  from mahcabdec import fill
  monkeypatch.delenv("DOCFLOW_DEFER", raising=False)
  monkeypatch.setenv("MAHCABDEC_SPENT", str(tmp_path / "spent.jsonl"))
  ctx = types.SimpleNamespace(calls={"made": 0}, file_id="f", key=lambda m, r: "k", cached=lambda k: None)

  def call(model, request):
    ctx.calls["made"] += 1
    return {"text": "", "tokens": {"in": 800_000, "out": 0, "thinking": 0}}
  ctx.call = call
  monkeypatch.setattr(fill, "price", lambda day: (0.75, 3.75))
  paying = fill.Paying(ctx)
  paying.call("gemini", {}), paying.call("gemini", {})
  with pytest.raises(fill.OverBudget):
    paying.call("gemini", {})
  assert ctx.calls["made"] == 2 and round(paying.spent(), 2) == 1.2
