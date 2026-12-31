"""What mahSearch needs of a decision, under its names (its docs/INPUT.md, and "What mahSearch needs from each kind of
document", December 31, 2026). `add` puts these on each decision, beside the fields that are ours:

  search_id           cab:<page key>; it never changes once loaded
  title_mr, title_en  the subject in one line
  issue_date          the meeting's date; the file's when the meeting's is not known
  kind                A approved, R reported, U not said
  dept, depts         mahSearch's codes: the first department, and the others when there are any
  landed_at           when the crawl first saw the PDF, UTC
  left_out            in place of all of these, why the decision is not for the search
"""

import json
import re
from functools import cache
from pathlib import Path
from typing import Any

KINDS = {"approved": "A", "reported": "R", "unstated": "U"}
# a department split in 2026 is under its older code, which covers all years
DEPTS = {ours: code for code, codes in {
  "mahadmin": "general_administration", "mahagri": "agriculture animal_husbandry fisheries horticulture",
  "mahbah": "obc_welfare", "mahcoop": "cooperation marketing textiles", "mahdis": "disability_welfare",
  "mahedu": "school_education sports", "mahenv": "environment", "mahfin": "finance", "mahfood": "food_civil_supplies",
  "mahhea": "public_health", "mahhome": "home transport state_excise ports", "mahhouse": "housing",
  "mahind": "industries energy labour mining", "mahit": "information_technology", "mahlaw": "law_judiciary",
  "mahmar": "marathi_language", "mahmed": "medical_education food_drugs", "mahmin": "minorities",
  "mahpar": "parliamentary_affairs", "mahplan": "planning employment_guarantee", "mahpwd": "public_works",
  "mahrev": "revenue forest relief", "mahrural": "rural_development", "mahsanit": "water_supply",
  "mahskill": "skill_development", "mahsoc": "social_justice", "mahsoil": "soil_water_conservation",
  "mahtech": "higher_technical_education", "mahtour": "tourism cultural_affairs", "mahtrib": "tribal_development",
  "mahurb": "urban_development", "mahwater": "water_resources", "mahwom": "women_child"}.items() for ours in codes.split()}
# pages that are no decision, each by its key and the subject it has: a key can move to another decision
HEADING = "a heading, no decision"
LEFT_OUT = {
  "12102022-1_01": ("इतर निर्णय", HEADING),
  "22122010-1_01": ("मंत्रिमंडळ बैठक २२ डिसेंबर २०१०", HEADING),
  "18062012-1_01": ("९ ]राज्य मंत्रिमंडळाचे निर्णय, दि. ६ ६जून २०१२ | राज्य मंत्रिमंडळाचे निर्णय, दि. जून २०३२ ``", HEADING),
  "23062026-1_01": ("विधानमंडळाचे पावसाळी अधिवेशन – जून - जुलै २०२६ (बैठक क्र. २४ ते २७)",
                    "the PDF has no decisions yet"),
}


def one_line(text: Any) -> str:
  return " ".join(str(text or "").split())


@cache
def landed(infos: Path) -> dict[str, str]:
  """{record key: when the crawl first saw it}, of import/infos/urlinfos/. The first run's records have only the day in
  `first_seen_utc`; the run's name has the time ("2026-12-02T154041Z")."""
  out = {}
  for path in sorted((infos / "urlinfos").glob("*.jsonl")):
    for line in path.read_text(encoding="utf-8").splitlines():
      r = json.loads(line)
      seen, run = r.get("first_seen_utc") or "", r.get("first_seen_run") or ""
      if "T" not in seen:
        m = re.fullmatch(r"(\d{4}-\d\d-\d\d)T(\d\d)(\d\d)(\d\d)Z", run)
        if not m or m[1] != seen:
          raise SystemExit(f"{r['record_key']}: no time it was first seen ({seen}, {run})")
        seen = f"{m[1]}T{m[2]}:{m[3]}:{m[4]}Z"
      out[r["record_key"]] = seen
  return out


def add(record: dict[str, Any], landed_at: str) -> None:
  record["decisions"] = [{"number": d["number"], "id": d["id"], **_fields(d, record["date"], landed_at),
                          **{k: v for k, v in d.items() if k not in ("number", "id")}} for d in record["decisions"]]


def _fields(d: dict[str, Any], date: str, landed_at: str) -> dict[str, Any]:
  key = (d["id"] or "").removeprefix("MAHCABDEC_")
  if not key:
    return {"left_out": "only the PDF's index names it: no page"}
  subject, why = LEFT_OUT.get(key, (None, ""))
  if subject and one_line(d["subject"]) == subject:
    return {"left_out": why}
  depts = list(dict.fromkeys(DEPTS[x["code"]] for x in d["departments"]))
  return {
    "search_id": f"cab:{key}",
    "title_mr": one_line(d["subject"]),
    **({"title_en": one_line(d["subject_en"])} if d["subject_en"] else {}),  # not in English yet: it waits
    "issue_date": d["meeting"]["date"] or date,
    "kind": KINDS[d["outcome"]],
    **({"dept": depts[0]} if depts else {}),
    **({"depts": depts[1:]} if depts[1:] else {}),
    "landed_at": landed_at,
  }
