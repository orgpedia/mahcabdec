"""The decisions of one PDF as JSON, from its GovDoc: `mahcabdec extract` (the format: flow/extract_decisions_/README.md).

Everything here is read by rules from the GovDoc: nothing is asked of a model here, and nothing is guessed silently. What
the rules doubt is named in a decision's `flags`, and so is what a model gave earlier (steps.py, cabinet_fill).
"""

import csv
import json
import re
from functools import cache
from pathlib import Path
from typing import Any, Optional

from govdoc import GovFile, ascii_digits
from mahcabdec import departments, facts, parts
from mahcabdec.steps import COVER, file_items, record_key

FORMAT = "mahcabdec-decisions/1"
TITLE_ROW = re.compile(r"मंत्रिमंडळ निर्णय .*\(बैठक क्र")  # the cover's title, when its box touches the index's table


def extract(file: GovFile, name: str) -> dict[str, Any]:
  """The PDF's record: where it is from, its meetings, its index and its decisions."""
  ix = file.index()
  record = file.source.record or {}
  items = {it.id: it for it in file_items(file)}
  notes: dict[str, list[Any]] = {}
  for a in file.annotations:
    if a.doc_id and a.label.startswith("mahcabdec:"):
      notes.setdefault(a.doc_id, []).append(a)
  read = {w.id: w.confidence is not None for p in file.pages for w in p.words}
  words = {ln.id: ln.words for ln in file.lines}

  def by_ocr(blocks: list[str]) -> float:
    ws = [w for b in blocks for ln in ix.block[b].lines for w in words[ln]]
    return sum(read[w] for w in ws) / len(ws) if ws else 0.0

  covers = [d for d in file.documents if d.doc_type == COVER]
  index = [dict(a.value) for d in covers for a in notes.get(d.id, []) if a.label == "mahcabdec:index_entry"]
  index = [e for e in index if e.get("decision") or not TITLE_ROW.match(e["subject"])]
  numbers = record.get("Meetings") or []
  meetings = _meetings(items, numbers, record.get("Date"))
  entry_of = {e["decision"]: e for e in index if e.get("decision")}
  decisions = []
  day = None  # a meeting's date heads its decisions until the next one's
  for d in file.documents:
    if d.doc_type != COVER:
      printed = next((a.value for a in notes.get(d.id, []) if a.label == "mahcabdec:meeting_date"), None)
      day = _right_year(printed, record.get("Date")) if printed else day
      decisions.append(_decision(d, items, notes.get(d.id, []), entry_of.get(d.id), meetings, day, bool(index), by_ocr))
  others = bool(decisions)
  for e in index:
    if not e.get("decision"):
      decisions.append(_index_only(e, meetings, others))
  decisions, repeated = _once(decisions, index)
  english = {a.value["mr"]: a.value["en"] for a in file.annotations if a.label == "mahcabdec:subject_en"}
  filled = {(a.doc_id, a.value["printed"]): a.value for a in file.annotations if a.label == "mahcabdec:filled"}
  cover = f"MAHCABDEC_{record_key(file)}"
  for n, x in enumerate(decisions, 1):
    x["number"] = n
    _fill(x, filled.get((x["id"] or cover, " ".join((x["subject"] or "").split())), {}))
    mr = " ".join((x["subject"] or "").split())
    x["subject_en"] = english.get(mr)
    better = corrected().get(((x["id"] or "").removeprefix("MAHCABDEC_"), mr)) or {}
    if better.get("subject_mr"):
      _correct(x, better["subject_mr"])
    if better.get("subject_en"):
      x["subject_en"] = better["subject_en"]
      x["flags"].append("subject_en_corrected")
    elif x["subject_en"] and _numbers(x["subject"]) != _numbers(x["subject_en"]):
      x["flags"].append("subject_en_numbers_differ")
  matched = sum("decision" in e for e in index)
  doubts = []
  if not decisions:
    doubts.append("no_decisions")
  if index and matched < len(index):
    doubts.append("index_entries_without_text")
  if not index and len(decisions) > 1:
    doubts.append("no_index")
  if repeated:
    doubts.append("printed_twice")
  return {
    "format": FORMAT,
    "record_key": record_key(file),
    "title": {"mr": record.get("Title (Marathi)"), "en": record.get("Title")},
    "date": record.get("Date"),
    "meetings": meetings,
    "source": {"url": file.source.url, "sha256": file.source.sha256, "pages": len(file.pages)},
    "govdoc": {"file": name, "file_id": file.file_id},
    "text_from": _text_from(by_ocr([b.id for b in file.blocks])),
    "counts": {"index_entries": len(index), "index_entries_matched": matched, "decisions": len(decisions)},
    "flags": doubts,
    "index": index,
    "decisions": decisions,
  }


@cache
def corrected() -> dict[tuple[str, str], dict[str, str]]:
  """Subjects put right against the PDF (subjects.tsv: `subject_mr`, `subject_en`, any may be empty, and `heading`, what the
  page's headings have wrong: "read>printed|read>printed"), by the page's
  key and the Marathi subject each was written for: a key can move to another decision when its PDF is split again."""
  with Path(__file__).with_name("subjects.tsv").open(encoding="utf-8", newline="") as f:
    return {(r["key"], r["subject"]): r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)}


def _correct(d: dict[str, Any], subject: str) -> None:
  """The heading as printed, and the facts read from it again: OCR takes १ for ९ in some headings."""
  if subject != d["subject"]:
    d["subject"] = subject
    d["flags"] = [f for f in d["flags"] if f != "subject_inferred"] + ["subject_corrected"]
    d.pop("subject_printed", None)
  whole = "\n".join([subject, *(p.get("text") or p.get("heading") or "" for p in d["paragraphs"])])
  d["amounts"] = [{"rupees": a.rupees, "text": a.text} for a in facts.amounts(whole)]
  d["posts"], d["acts"] = facts.posts(whole), facts.acts(whole)


def _fill(d: dict[str, Any], value: dict[str, Any]) -> None:
  """What the model gave for what the print has not: the print's own words stay, in `subject_printed`."""
  if value.get("subject"):
    d["subject_printed"], d["subject"] = d["subject"], value["subject"]
    d["flags"] = [f for f in d["flags"] if f != "long_subject"] + ["subject_inferred"]
  if value.get("departments") and not d["departments"]:
    d["departments"] = _named(value["departments"])
    d["flags"] = [f for f in d["flags"] if f != "no_department"] + ["department_inferred"]
    if not value.get("sure", True):
      d["flags"].append("department_unsure")


def _numbers(text: str) -> list[str]:
  """The numbers a text has in digits, in order of size: a translation keeps them all."""
  return sorted(re.sub(r"[,.]+$", "", n).replace(",", "") for n in re.findall(r"[0-9][0-9,.]*", ascii_digits(text)))


def _text_from(share: float) -> str:
  return "text_layer" if share < 0.02 else "ocr" if share > 0.9 else "text_layer_and_ocr"


def _meetings(items: dict[str, parts.Item], numbers: list[int], date: Optional[str]) -> list[dict[str, Any]]:
  """The meetings the PDF covers. One has the listing's number and date; of several, each has its date and place from
  the cover's table ("१८२ | ३ जुलै | रामगिरी, नागपूर")."""
  if len(numbers) == 1:
    return [{"number": numbers[0], "date": date}]
  if len(numbers) == 2 and numbers[1] - numbers[0] > 10:  # no such range is real: the listing's "2-19" is one meeting
    return [{"number": None, "date": date}]
  if len(numbers) == 2 and numbers[1] > numbers[0]:  # the listing gives the first and the last
    numbers = list(range(numbers[0], numbers[1] + 1))
  out: dict[int, dict[str, Any]] = {n: {"number": n, "date": None} for n in numbers}
  for it in items.values():
    if it.kind != "table" or it.page > 2:
      continue
    rows: dict[int, list[str]] = {}
    for r, _, _, t, _ in sorted(it.cells):
      if t.strip():
        rows.setdefault(r, []).append(" ".join(t.split()))
    for cells in rows.values():
      m = re.fullmatch(r"\W*([\d०-९]{1,3})\W*", cells[0])
      full = next((x for c in cells[1:3] for x in [parts.date_in(c)[0]] if x), None)  # "०६-१२-२०२३"
      day = next((x for c in cells[1:3] for x in [re.search(r"([\d०-९]{1,2})\s*([\u0900-\u0963]+)", c)]
                 if x and parts.month_of(x[2])),
                 None)
      if m and (full or day) and int(ascii_digits(m[1])) in out and date:
        row = out[int(ascii_digits(m[1]))]
        row["date"] = full or _near(int(ascii_digits(day[1])), parts.month_of(day[2]) or 0, date)
        place = next((c for c in cells[2:] if parts.letters(c) and not re.fullmatch(r"[\d०-९\W]+", c)), None)
        if place:
          row["place"] = place
        if len(cells) > 3 and re.fullmatch(r"[\d०-९]{1,2}", cells[-1]):
          row["decisions_printed"] = int(ascii_digits(cells[-1]))
  return list(out.values())


def _once(decisions: list[dict[str, Any]], index: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
  """The decisions without those printed a second time, word for word (three PDFs of October 2025 have the whole note
  twice): the first is kept, and an index entry of the second is the first's. And how many were left out."""
  first: dict[Any, dict[str, Any]] = {}
  kept, same = [], {}
  for d in decisions:
    said = (d["subject"], *(json.dumps({k: v for k, v in p.items() if k not in ("block", "page")}) for p in d["paragraphs"]))
    if d["paragraphs"] and said in first:
      same[d["id"]] = first[said]["id"]
      continue
    first.setdefault(said, d)
    kept.append(d)
  for e in index:
    if e.get("decision") in same:
      e["decision"] = same[e["decision"]]
  return kept, len(same)


def _right_year(day: str, date: Optional[str]) -> str:
  """A meeting's date as printed, but one a year or more from the listing's date has its year misread ("२०२९" of २०११)."""
  if not date or abs(int(day[:4]) - int(date[:4])) <= 1:
    return day
  return _near(int(day[8:10]), int(day[5:7]), date)


def _near(day: int, month: int, date: str) -> str:
  """A day and a month in the year that brings it nearest to the listing's date."""
  y, m = int(date[:4]), int(date[5:7])
  y += 1 if month - m < -6 else -1 if month - m > 6 else 0
  return f"{y}-{month:02d}-{day:02d}"


def _named(codes: list[str]) -> list[dict[str, str]]:
  return [{"code": c, "mr": departments.BY_CODE[c].mr, "en": departments.BY_CODE[c].en} for c in dict.fromkeys(codes)]


def _meeting(day: Optional[str], meetings: list[dict[str, Any]]) -> dict[str, Any]:
  if len(meetings) > 1 and all("decisions_printed" in m for m in meetings):  # those the cover says decided nothing
    meetings = [m for m in meetings if m["decisions_printed"]] or meetings
  if len(meetings) == 1:
    return {"number": meetings[0]["number"], "date": meetings[0]["date"]}
  return {"number": next((m["number"] for m in meetings if day and m["date"] == day), None), "date": day}


def _decision(d: Any, items: dict[str, parts.Item], notes: list[Any], entry: Optional[dict[str, Any]],
              meetings: list[dict[str, Any]], day: Optional[str], indexed: bool, by_ocr: Any) -> dict[str, Any]:
  def of(label: str) -> list[Any]:
    return [a for a in notes if a.label == f"mahcabdec:{label}"]

  def text(blocks: list[str]) -> str:
    return " ".join(" ".join(items[b].text.split()) for b in blocks)

  printed = of("department")
  codes = [a.value for a in printed]
  heading = next((text(a.target.blocks) for a in of("subject")), "")
  body = [b for a in of("body") for b in a.target.blocks]
  texts = [text([b]) for b in body if items[b].kind != "table"]
  subject = heading or (entry or {}).get("subject", "")
  decided = facts.deciding(texts)
  flags = []
  if not codes and entry and entry["departments"]:
    codes = entry["departments"]
    flags.append("department_from_index")
  if not codes:
    flags.append("no_department")
  if entry and codes and entry["departments"] and not set(codes) & set(entry["departments"]):
    flags.append("department_differs_from_index")
  if not heading:
    flags.append("no_heading")
  if not body:
    flags.append("no_text")
  if indexed and not entry:
    flags.append("not_in_index")
  if entry and entry["likeness"] < 0.6:
    flags.append("weak_index_match")
  if len(subject) > 400:
    flags.append("long_subject")
  whole = "\n".join([heading, *texts])
  share = by_ocr(d.block_ids)
  if share > 0.9:
    flags.append("read_by_ocr")
  paragraphs = []
  for b in body:
    it = items[b]
    p: dict[str, Any] = {"block": b, "page": it.page}
    if it.kind == "table":
      p["table"] = _grid(it)
    elif it.kind == "heading":
      p["heading"] = text([b])
    else:
      p["text"] = text([b])
    paragraphs.append(p)
  pages = [items[b].page for b in d.block_ids]
  return {
    "number": 0,
    "id": d.id,
    "meeting": _meeting(day, meetings),
    "index_serial": (entry or {}).get("serial"),
    "departments": _named(codes),
    "department_printed": " / ".join(dict.fromkeys(text(a.target.blocks).strip("() ") for a in printed))
                          or (entry or {}).get("department") or None,
    "subject": subject,
    "subject_in_index": (entry or {}).get("subject"),
    "kicker": " ".join(text(a.target.blocks) for a in of("kicker")) or None,
    "outcome": facts.outcome(subject, decided),
    "topics": facts.topics(subject, decided),
    "decision_text": decided,
    "amounts": [{"rupees": a.rupees, "text": a.text} for a in facts.amounts(whole)],
    "posts": facts.posts(whole),
    "acts": facts.acts(whole),
    "districts": facts.districts(whole),
    "paragraphs": paragraphs,
    "pages": [min(pages), max(pages)],
    "text_from": _text_from(share),
    "flags": flags,
  }


def _grid(it: parts.Item) -> list[list[str]]:
  """A table's rows, each with its cells that hold something."""
  rows: dict[int, list[tuple[int, str]]] = {}
  for r, c, _, t, _ in it.cells:
    if t.strip():
      rows.setdefault(r, []).append((c, " ".join(t.split())))
  return [[t for _, t in sorted(rows[r])] for r in sorted(rows)]


def _index_only(e: dict[str, Any], meetings: list[dict[str, Any]], others: bool) -> dict[str, Any]:
  """A decision that only the index names: some PDFs are an index alone; in others its text was not found."""
  return {
    "number": 0, "id": None, "meeting": _meeting(None, meetings), "index_serial": e.get("serial"),
    "departments": _named(e["departments"]), "department_printed": e["department"] or None, "subject": e["subject"],
    "subject_in_index": e["subject"], "kicker": None, "outcome": facts.outcome(e["subject"], []),
    "topics": facts.topics(e["subject"], []), "decision_text": [], "amounts": [
      {"rupees": a.rupees, "text": a.text} for a in facts.amounts(e["subject"])],
    "posts": facts.posts(e["subject"]), "acts": facts.acts(e["subject"]), "districts": facts.districts(e["subject"]),
    "paragraphs": [], "pages": [1, 1], "text_from": None, "flags": ["text_not_found" if others else "index_only"],
  }
