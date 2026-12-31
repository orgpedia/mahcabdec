import json

import pytest
from mahcabdec import departments, search


def decision(**more):
  return {"number": 1, "id": "MAHCABDEC_18072024-1_33", "subject": "वीज\nसवलत", "subject_en": "Electricity  concession", "outcome": "approved",
          "meeting": {"number": 75, "date": "2024-07-11"}, "departments": [{"code": c} for c in ("energy", "labour", "forest")], **more}


def made(d):
  record = {"date": "2024-07-18", "decisions": [d]}
  search.add(record, "2026-12-02T15:40:41Z")
  return record["decisions"][0]


def test_the_fields():
  d = made(decision())
  assert {k: d[k] for k in ("search_id", "title_mr", "title_en", "issue_date", "kind", "dept", "depts", "landed_at")} == {
    "search_id": "cab:18072024-1_33", "title_mr": "वीज सवलत", "title_en": "Electricity concession", "issue_date": "2024-07-11",
    "kind": "A", "dept": "mahind", "depts": ["mahrev"], "landed_at": "2026-12-02T15:40:41Z"}
  assert made(decision(meeting={"number": None, "date": None}))["issue_date"] == "2024-07-18"


def test_what_is_no_decision_is_left_out():
  subject = search.LEFT_OUT["12102022-1_01"][0]
  for d in (decision(id=None), decision(id="MAHCABDEC_12102022-1_01", subject=subject)):
    assert made(d)["left_out"] and "search_id" not in made(d)
  assert made(decision(id="MAHCABDEC_12102022-1_01"))["search_id"]  # the key is another decision's now


def test_every_department_has_a_code():
  assert {d.code for d in departments.DEPARTMENTS} <= set(search.DEPTS)


def test_when_it_was_first_seen(tmp_path):
  (tmp_path / "urlinfos").mkdir()
  lines = [{"record_key": "a", "first_seen_utc": "2026-12-02", "first_seen_run": "2026-12-02T154041Z"},
           {"record_key": "b", "first_seen_utc": "2026-12-31T10:05:07Z", "first_seen_run": "2026-12-31T1005-crawl"}]
  (tmp_path / "urlinfos/2026.jsonl").write_text("\n".join(map(json.dumps, lines)))
  assert search.landed(tmp_path) == {"a": "2026-12-02T15:40:41Z", "b": "2026-12-31T10:05:07Z"}
  (tmp_path / "urlinfos/2025.jsonl").write_text(json.dumps({"record_key": "c", "first_seen_utc": "2026-12-02"}))
  search.landed.cache_clear()
  with pytest.raises(SystemExit):
    search.landed(tmp_path)
