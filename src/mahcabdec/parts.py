"""Finding the decisions in a PDF's blocks: its index, and where each decision starts. No GovDoc here: plain items in,
plain results out, so that it can be tested on a few lines.

A PDF is a cover (the meeting's date and number, an index of subjects and departments) and the decisions, one after the
other: often a rule ("-----०-----"), then the department on its own line, then the subject in bold, then the text. No
mark is always there. A decision starts where enough of them meet, or where a subject of the index is printed again.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Optional

from govdoc import ascii_digits
from mahcabdec import departments

SEPARATOR = re.compile(r"^[\s\-_=.*~—–०oO0Q॥।•°×xX]{4,}$")
MONTHS = {"जानेवारी": 1, "फेब्रुवारी": 2, "मार्च": 3, "एप्रिल": 4, "मे": 5, "जून": 6, "जुलै": 7, "ऑगस्ट": 8, "सप्टेंबर": 9,
          "ऑक्टोबर": 10, "नोव्हेंबर": 11, "डिसेंबर": 12}
D = r"[\d०-९]"
DATE = re.compile(rf"(?<!{D})({D}{{1,2}})\s*([\u0900-\u0963]{{2,11}})\s*,?\s*({D}{{4}})(?!{D})"
                  rf"|(?<!{D})({D}{{1,2}})\s*[-./]\s*({D}{{1,2}})\s*[-./]\s*({D}{{4}})(?!{D})")
AROUND_DATE = re.compile(  # what a line that is a meeting's date may print beside it
  r"^\W*(?:मंत्रिमंडळ\s+(?:निर्णय|बैठक)\W*)?(?:\S{2,5}वार\W*)?(?:दि(?:नांक)?\W*)?(?:रोजी\S*)?\W*(?:विधानभवन\W*)?(?:एकूण\s+निर्णय\W*[\d०-९]+\W*)?(?:\([^)]*\)?\W*)*$")


@lru_cache(maxsize=None)
def month_of(word: str) -> Optional[int]:
  """A month's number by its name, as OCR may read it ("ऑकटोबार", "फेबुवारी")."""
  if word in MONTHS:
    return MONTHS[word]
  if len(word) < 4:
    return 7 if word in ("जुले", "जुल") else None
  best, n = max((SequenceMatcher(None, word, m, autojunk=False).ratio(), n) for m, n in MONTHS.items())
  return n if best >= 0.6 else None


def date_in(text: str) -> tuple[Optional[str], str]:
  """The first date written in full in a text, as ISO, and the text without it."""
  for m in DATE.finditer(text):
    d, word, y, d2, m2, y2 = m.groups()
    month = month_of(word) if word else int(ascii_digits(m2))
    try:
      day = date(int(ascii_digits(y or y2)), month or 0, int(ascii_digits(d or d2)))
    except ValueError:
      continue
    return day.isoformat(), text[:m.start()] + " " + text[m.end():]
  return None, text


@lru_cache(maxsize=4096)
def date_line(text: str) -> Optional[str]:
  """The date of a line that prints a meeting's date and nothing else."""
  if len(text) > 110:
    return None
  day, rest = date_in(text)
  return day if day and AROUND_DATE.match(rest) else None


COVER = re.compile(r"जनसंपर्क|मुख्यमंत्री सचिवालय|^\W*मंत्र[िी]\s?(?:मंडळ|परिषद)\S*\s*(?:निर्णय|बैठक)|बैठक\s*क्र|^\W*दि(?:नांक)?\W*[\d०-९]"
                   r"|एकूण\s*(?:निर्णय)?\W*[\d०-९]|पुढील\s+(?:महत्त्वाचे\s+)?निर्णय|अधिवेशन|^\W*(?:मंत्रिमंडळ\s*)?निर्णय\W*$|^\W*इतर\W*$|निरंक")
NOT_SUBJECT = re.compile(  # lines that stand over a decision and are no part of it: a cover's, a label's, a number alone
  r"^\W*(?:(?:.*\sशके(?:\s|$)|\S*\W*निरंक|निर्णय नाही|बातमी$|मंत्र[िी]मंडळ\s+निर्णय.*एकूण|मत्री|जनसंपर्क कक्ष|मुख्यमंत्री सचिवालय|\(?मंत्र[िी](?:मंडळ|परिषद)\S*\s+बैठक\s*क्र|(?:\S+\s+)?(?:अ[तथ]ि[तथ][िी]\s?गृह)).*"
  r"|मंत्र[िी](?:मंडळ|परिषद)\s+(?:निर्णय|बैठक)\W*(?:\(?\s*एकूण.*)?|\(?\s*एकूण\s*(?:निर्णय)?\W*[\d०-९]+\W*"
  r"|इतर\s*(?:महत्[त्व]*ाचे\s+निर्णय|वृत्त|बातम्या|बातमी)?\W*[\d०-९]*\W*(?:बातम्या)?\W*|[\d०-९]{1,2}\W*)$")
TITLE = re.compile(r"^\W*(?:राज्य\s*)?\S{0,6}त्र[िी]\s?मंडळ\S*\s+(?:बै?े?ठक\S*\s+)?निर्णय\W*(?:दि(?:नांक)?\W.{0,30})?(?:सह्याद्री\W*)?$"
                   r"|बैठकीत\s.*(?:पुढील|खालील).*(?:निर्णय|घेण्यात)[^।.]*[.।:\-\s]*$")  # a press note's opening lines
SUBHEAD = re.compile(r"(?:[:.।]|[:.]\s*-)\W*$|^\W*[\d०-९]+\s*[).]|पुढील|खालील|^\W*\S+ विभागात|वैशिष्ट्ये|पार्श्वभूमी|^\W*कलम")  # a bold line inside a decision
NUMBERED = re.compile(r"^\W*([\d०-९]{1,2})\s*[).]\s*(.+)$", re.S)


@dataclass
class Item:
  """A block: what the splitter knows of it."""
  text: str
  kind: str = "paragraph"  # paragraph, heading, table, separator, aside (out of the flow, no separator)
  page: int = 1
  id: str = ""
  cells: list[tuple[int, int, int, str, str]] = field(default_factory=list)  # a table's: row, column, columns spanned,
  # text, id


@dataclass
class Entry:
  """A row of the index."""
  subject: str
  department: str = ""
  serial: Optional[int] = None
  block: str = ""
  cells: list[str] = field(default_factory=list)  # its cells in the table, by id
  part: Optional[int] = None  # the decision it is (its place in the list of parts)
  score: float = 0.0


@dataclass
class Part:
  """A decision: items[start:end]."""
  start: int
  end: int = 0
  signs: list[str] = field(default_factory=list)  # what said that it starts here
  subject: int = 0  # the item its subject starts at
  lead: Optional[int] = None  # where that label starts
  label: str = ""  # a line over it that is no part of its subject ("इतर वृत्त :"), just before it
  date: Optional[str] = None  # its meeting's, in a PDF of several meetings


@lru_cache(maxsize=4096)
def letters(text: str) -> str:
  return re.sub(r"[^\w\u0900-\u097f]+", "", ascii_digits(text)).lower()


@lru_cache(maxsize=4096)
def _grams(text: str) -> frozenset[str]:
  s = letters(text)
  return frozenset({s[i:i + 3] for i in range(len(s) - 2)} or {s})


def likeness(a: str, b: str) -> float:
  """How alike two subjects are, 0 to 1: one may be printed with more words than the other."""
  x, y = _grams(a), _grams(b)
  both = len(x & y)
  dice = 2 * both / (len(x) + len(y))
  small = min(len(x), len(y))
  return max(dice, 0.9 * both / small if small >= 15 else 0.0)


# ---------------------------------------------------------------- the index

def _is_index(it: Item) -> bool:
  head = " ".join(t for r, _, _, t, _ in it.cells if r <= 2)
  return bool(re.search(r"वि\s?षय", head)) and "ठिकाण" not in head


def read_index(items: list[Item]) -> tuple[list[Entry], set[int]]:
  """The index tables' rows and the items the covers are made of. A table headed "विषय" is an index, with the tables
  that follow it with nothing between them but page numbers; a PDF of two meetings may have a second cover and index
  further on. The short lines under an index on its own page (other news of the meeting) are the cover's too."""
  entries: list[Entry] = []
  used: set[int] = set()
  i = 0
  while i < len(items):
    it = items[i]
    if it.kind != "table" or not _is_index(it) or used and not _cover_before(items, i):
      i += 1
      continue
    if used:
      used |= set(range(_cover_before(items, i), i))
    rows: list[Entry] = []
    cols: Optional[tuple[int, int]] = None
    page = it.page
    while i < len(items) and (items[i].kind == "aside" or items[i].kind == "table" and items[i].page <= page + 1):
      if items[i].kind == "table":
        cols = _rows(items[i], cols, rows)
        page = items[i].page
      used.add(i)
      i += 1
    under = i
    while under < len(items) and items[under].page == page:
      under += 1
    rest = items[i:under]
    if under < len(items) and not any(len(x.text) > 230 or x.kind == "table" or _names_department(x) for x in rest):
      used |= set(range(i, under))
      i = under
    entries += [e for e in _whole(rows) if len(letters(e.subject)) > 3]
  if used:
    used |= set(range(0, min(used)))
  return entries, used


def _cover_before(items: list[Item], i: int) -> int:
  """Where the cover above a second index starts: its lines on the same page that a cover prints; 0 when none does."""
  k = i
  while k > 0 and items[k - 1].page == items[i].page and (items[k - 1].kind == "aside" or COVER.search(
      items[k - 1].text) and _short(items[k - 1])):
    k -= 1
  return k if k < i else 0


def _rows(it: Item, cols: Optional[tuple[int, int]], entries: list[Entry]) -> Optional[tuple[int, int]]:
  rows: dict[int, list[tuple[int, str, str]]] = {}
  for r, c, _, t, cell in it.cells:
    t = " ".join(t.split())
    if t:
      rows.setdefault(r, []).append((c, t, cell))
  merged = False
  for r in sorted(rows):
    cells = sorted(rows[r])
    subject = next((c for c, t, _ in cells if re.search(r"वि\s?षय", t) and len(t) < 20), None)
    if subject is not None:
      dept = next((c for c, t, _ in cells if re.search(r"वि\s?भाग", t) and c > subject), None)
      merged = dept is None
      cols = (subject, dept if dept is not None else 99)
      continue
    s, d = cols or (1, 2)
    serial, title, dept = None, [], []
    for c, t, _ in cells:
      m = re.fullmatch(r"\W*([\d०-९]{1,2})\W*", t)
      if m and c <= s and not title:
        serial = int(ascii_digits(m[1]))
      elif c >= d or (c > s and departments.find(t) and title):
        dept.append(t)
      elif len(letters(t)) > 1:
        title.append(t)
    name = " ".join(title)
    if merged and not dept:
      name, dept = _cut_department(name)
    m = NUMBERED.match(name)
    if serial is None and m and len(m[2]) > 8:
      serial, name = int(ascii_digits(m[1])), m[2]
    if name or dept:
      entries.append(Entry(name, " ".join(dept), serial, it.id, [x for _, _, x in cells]))
  return cols


def _whole(rows: list[Entry]) -> list[Entry]:
  """The entries of the table's rows: one entry may be printed over several, each line of it a row. A numbered row
  starts one. A row without a number does when a number is missing there (some are printed as shapes and lost, some
  tables have none) and it has a subject and a department of its own; else it goes on with the one before."""
  out: list[Entry] = []
  numbers = [e.serial for e in rows]
  for i, e in enumerate(rows):
    last = out[-1] if out else None
    if last is None or e.serial is not None:
      out.append(e)
      continue
    ahead = next((n for n in numbers[i:] if n is not None), None)
    at = next((k for k in range(len(out) - 1, -1, -1) if out[k].serial is not None), None)
    missing = 99 if ahead is None or at is None else ahead - out[at].serial - 1 - (len(out) - 1 - at)
    own = (len(letters(e.subject)) > 12 and departments.find(e.department) and departments.find(last.department)
           and not re.match(r"\W*व\s", e.department))
    if missing > 0 and own:
      out.append(e)
    else:
      last.subject = f"{last.subject} {e.subject}".strip()
      last.department = f"{last.department} {e.department}".strip()
      if e.block == last.block:
        last.cells += e.cells
  return out


def _cut_department(text: str) -> tuple[str, list[str]]:
  """A subject with its department run on at its end: the longest ending that is a department's name."""
  words = text.split()
  for k in range(max(1, len(words) - 7), len(words)):
    tail = " ".join(words[k:])
    if departments.find(tail, fuzzy=0.95):
      return " ".join(words[:k]), [tail]
  return text, []


def read_list(items: list[Item]) -> tuple[list[Entry], set[int]]:
  """The subjects listed on the first page of a PDF without an index table: numbered paragraphs before any rule."""
  entries, used = [], set()
  for i, it in enumerate(items):
    if it.kind == "separator" and entries or it.page > 1 or it.kind == "table":
      break
    m = NUMBERED.match(it.text)
    if it.kind != "aside" and m and len(m[2]) < 220:
      entries.append(Entry(" ".join(m[2].split()), "", int(ascii_digits(m[1])), it.id))
      used.add(i)
  used |= set(range(min(used, default=0)))
  return (entries, used) if len(entries) > 1 else ([], set())


# ---------------------------------------------------------------- the decisions

def _short(it: Item) -> bool:
  return len(it.text) <= 230


def head_line(text: str) -> tuple[list[str], Optional[str]]:
  """The departments and the meeting's date of a line that prints them alone, or both together ("२० मार्च २०१८/ गृह विभाग")."""
  if len(text) > 110:
    return [], None
  day, rest = date_in(text)
  codes = departments.find(re.sub(r"(?:^|(?<=\s))दि(?:नांक)?\W*(?=/|$)", "", rest).strip(" /.,:-") if day else text)
  return codes, day if codes else date_line(text)


def _names_department(it: Item) -> bool:
  return it.kind in ("paragraph", "heading") and bool(head_line(it.text)[0])


def _is_kicker(items: list[Item], i: int) -> bool:
  """A short line in plain type between a department and the bold subject."""
  it = items[i]
  return (it.kind == "paragraph" and len(it.text) < 130 and not re.search(r"[.।]\W*$", it.text)
          and i + 1 < len(items) and items[i + 1].kind == "heading" and not _names_department(items[i + 1])
          and i > 0 and _names_department(items[i - 1]))


def _subject(items: list[Item], i: int, most: int = 4) -> str:
  """The headings that start at item i, or its text when it is short."""
  out = []
  for it in items[i:i + most]:
    if it.kind == "heading" and not _names_department(it):
      out.append(it.text)
    elif it.kind != "aside":
      break
  if not out and i < len(items) and items[i].kind == "paragraph":
    out = [items[i].text[:260]]
  return " ".join(out)


def _lead(items: list[Item], i: int, floor: int) -> tuple[int, list[str]]:
  """Back from a subject at i over its department and its meeting's date."""
  signs = []
  k = i
  while k - 1 >= floor:
    p = items[k - 1]
    if p.kind == "aside":
      k -= 1
    elif _names_department(p) and "department" not in signs:
      signs += ["department", "date"] if head_line(p.text)[1] else ["department"]
      k -= 1
    elif NOT_SUBJECT.match(p.text) and p.kind != "separator":
      k -= 1
    elif date_line(p.text) and p.kind != "separator" and "date" not in signs:
      signs.append("date")
      k -= 1
    elif not signs and _is_kicker(items, k - 1):
      k -= 1
    else:
      break
  while k < i and items[k].kind == "aside":
    k += 1
  j = k - 1
  while j >= floor and items[j].kind == "aside":
    j -= 1
  if j >= 0 and items[j].kind == "separator":
    signs.append("rule")
  return k, signs


def find_parts(items: list[Item]) -> tuple[list[Entry], set[int], list[Part]]:
  """The index's entries, the items of the covers, and the decisions."""
  entries, used = read_index(items)
  listed = False
  if not entries:
    entries, used = read_list(items)
    listed = bool(entries)
  parts = _parts(items, entries, used)
  if listed and sum(e.part is not None for e in entries) * 2 < len(entries):
    entries, used = [], set()  # numbered decisions, not a list of them
    parts = _parts(items, entries, used)
  return entries, used, parts


def _parts(items: list[Item], entries: list[Entry], cover: set[int]) -> list[Part]:
  stops = {i for i in cover if i - 1 not in cover}  # where a cover starts, a decision ends
  body = next((i for i in range(len(items)) if i not in cover), len(items)) if 0 in cover else 0
  for e in entries:
    e.part, e.score = None, 0.0
  while body < len(items) and (items[body].kind in ("separator", "aside") or not items[body].text.strip() or (
      _short(items[body]) and COVER.search(items[body].text) and not _names_department(items[body])
      and (items[body].page == 1 or not date_line(items[body].text)))):
    body += 1
  # the press notes before 2012 print no index and no departments, and few rules: there a bold line of some length is a
  # decision's subject, unless it reads as a heading inside one
  bare = not entries and not any(_names_department(it) for it in items[body:])
  starts: dict[int, Part] = {}
  subjects: dict[int, int] = {}  # a part's start -> where its subject is
  i = body
  while i < len(items):
    it = items[i]
    if i in cover or it.kind not in ("heading", "paragraph") or _names_department(it) or (
        date_line(it.text) or NOT_SUBJECT.match(it.text) or TITLE.search(it.text) or _is_kicker(items, i) or len(letters(it.text)) < 6):
      i += 1
      continue
    after = max([subjects[max(starts)] + 1 if starts else body, *(x + 1 for x in cover if x < i)])
    k, signs = _lead(items, i, after)
    if it.kind == "heading":
      signs.append("heading")
    text = _subject(items, i)
    alike = max((likeness(e.subject, text) for e in entries), default=0.0)
    if alike >= 0.6 and (it.kind == "heading" or _short(it) or alike > 0.85):
      signs.append("index")
    if bare and it.kind == "heading" and len(letters(text)) >= 28 and not SUBHEAD.search(text):
      signs.append("subject")
    first = not starts
    marks = set(signs)
    if (first or len(marks) >= 2 and marks != {"date", "heading"} or "date" in marks and "heading" in marks
        or "rule" in marks and _short(it)):
      if not (marks <= {"department"} and not first):
        starts[k] = Part(k, signs=signs)
        subjects[k] = i
    # past the headings of this subject
    i += 1
    while i < len(items) and items[i].kind in ("heading", "aside") and it.kind == "heading" and not (
        _names_department(items[i])):
      i += 1
  _match(items, entries, starts, subjects)
  _missed(items, entries, starts, subjects, [i for i in range(body, len(items)) if i not in cover])
  parts = [starts[k] for k in sorted(starts)]
  parts = _merge(items, entries, parts)
  meeting = None
  for n, p in enumerate(parts):
    p.end = min([parts[n + 1].start if n + 1 < len(parts) else len(items), *(x for x in stops if x > p.start)])
    for it in items[p.start:subjects[p.start] + 1]:
      meeting = head_line(it.text)[1] or meeting
    p.date = meeting
    p.subject = subjects[p.start]
  _match(items, entries, {p.start: p for p in parts}, subjects)
  order = {p.start: n for n, p in enumerate(parts)}
  for e in entries:
    if e.part is not None:
      e.part = order[e.part]
  for n, p in enumerate(parts):
    if p.lead is not None:  # the label over a decision goes with it
      p.start = p.lead
      if n:
        parts[n - 1].end = min(parts[n - 1].end, p.lead)
  return parts


def _match(items: list[Item], entries: list[Entry], starts: dict[int, Part], subjects: dict[int, int]) -> None:
  """Each entry of the index with its decision: the best pairs that keep the index's order (most PDFs do), then the
  best of what is left in any order."""
  ks = sorted(starts)
  if not ks or not entries:
    return
  texts = [_subject(items, subjects[k]) for k in ks]
  depts = [set(sum((head_line(it.text)[0] for it in items[k:subjects[k]]), [])) for k in ks]
  sim = []
  for e in entries:
    own = set(departments.find(e.department))
    sim.append([likeness(e.subject, t) + (0.15 if own & d else 0.0) for t, d in zip(texts, depts)])
  n, m = len(entries), len(ks)
  best = [[0.0] * (m + 1) for _ in range(n + 1)]
  for a in range(n - 1, -1, -1):
    for b in range(m - 1, -1, -1):
      s = sim[a][b] if sim[a][b] >= 0.42 else -1
      best[a][b] = max(best[a + 1][b], best[a][b + 1], s + best[a + 1][b + 1])
  for e in entries:
    e.part, e.score = None, 0.0
  a = b = 0
  taken = set()
  while a < n and b < m:
    s = sim[a][b] if sim[a][b] >= 0.42 else -1
    if s > 0 and abs(best[a][b] - (s + best[a + 1][b + 1])) < 1e-9:
      entries[a].part, entries[a].score = ks[b], round(min(1.0, sim[a][b]), 2)
      taken.add(b)
      a, b = a + 1, b + 1
    elif best[a][b] == best[a + 1][b]:
      a += 1
    else:
      b += 1
  rest = sorted(((sim[a][b], a, b) for a in range(n) if entries[a].part is None for b in range(m)
                 if b not in taken and sim[a][b] >= 0.6), reverse=True)
  for s, a, b in rest:
    if entries[a].part is None and b not in taken:
      entries[a].part, entries[a].score = ks[b], round(min(1.0, s), 2)
      taken.add(b)


def _missed(items: list[Item], entries: list[Entry], starts: dict[int, Part], subjects: dict[int, int],
            places: list[int]) -> None:
  """The entries with no decision: their subjects printed at a place that did not look like a start."""
  held = {e.part for e in entries if e.part is not None}
  for e in entries:
    if e.part is not None:
      continue
    best, at = 0.0, None
    for i in places:
      it = items[i]
      if it.kind not in ("heading", "paragraph") or i in subjects.values() or _names_department(it):
        continue
      text = _subject(items, i) if it.kind == "heading" else it.text[:max(60, int(len(e.subject) * 1.4))]
      s = likeness(e.subject, text)
      if s > best:
        best, at = s, i
    if at is None or best < 0.72:
      continue
    k, signs = _lead(items, at, 0)
    if any(k <= x <= at for x in starts):
      continue
    owner = max((x for x in starts if x < k), default=None)
    if owner is not None and owner in held and at - subjects[owner] < 2 and items[at].kind != "heading":
      continue
    starts[k] = Part(k, signs=[*signs, "index"])
    subjects[k] = at


def _merge(items: list[Item], entries: list[Entry], parts: list[Part]) -> list[Part]:
  """Without the parts that are none: with an index that the others answer to, one that no entry names and that starts
  at a bold line alone (a heading inside the decision before it); the second line of a subject, after a decision's
  headings and before any text of it; and a label over the next one, headings with no text under them."""
  named = {e.part for e in entries if e.part is not None}
  full = entries and len(named) >= 0.8 * len(entries)
  out: list[Part] = []
  for p in parts:
    weak = p.start not in named and "department" not in p.signs and not {"rule", "heading"} <= set(p.signs)
    if out and weak and full:
      continue
    if out and all(it.kind in ("heading", "aside", "separator") or _names_department(it)
                   for it in items[out[-1].start:p.start]):
      last = out[-1]
      if "department" in last.signs and "department" not in p.signs and "rule" not in p.signs and not (
          last.start in named and p.start in named):
        continue
      if last.start not in named and "department" not in last.signs:
        out.pop()
        p.signs += [x for x in last.signs if x not in p.signs]
        p.lead = last.start
        p.label = " ".join(it.text for it in items[last.start:p.start] if it.kind == "heading")
    out.append(p)
  return out
