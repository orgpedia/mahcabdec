"""What a decision's print does not give, asked of a model (Gemini): a subject of the right length where the print has
none that can stand as a title, and a department where none is printed. And the budget such calls keep to.

A subject is asked for when the rules doubt it (`doubted`); the model may answer that the printed one is good. The print
is kept beside the answer (extract.py: `subject_printed`), and flags say which values are a model's.
"""

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from docflow.tasks.model import FileRef
from govdoc import ascii_digits
from mahcabdec import departments, parts

LONG = 150  # characters: one headline is seldom longer (99 in 100 are shorter)
BODY = 1500  # characters of the text sent
SENTENCE = re.compile(r"(?:आहेत?|आला|आली|आले|होते|येईल|येतील)\s*[.।]?\s*$|बैठ[कको]*\S*\s+(?:\S+\s+){0,2}घेण्यात")
LABEL = re.compile(r"^\(.*\)$|^\S*मंत्रि\S*\s+(?:\S+\s+){0,3}निर्णय\W*$|^सोबत\s|^इतर\s+(?:बातम्या|निर्णय)\W*$|^मुंबई,?\s*दि|^\W*[\d०-९]{1,2}\s+[\u0900-\u0963]+\s+[\d०-९]{4}(?![\d०-९])\W*(?:शके|\(|$)")
CUT = re.compile(r"(?:\s(?:व|आणि|तसेच|किंवा)|[,;:–-])\s*$")


def plain(text: Optional[str]) -> str:
  return " ".join((text or "").split())


def doubted(subject: str, in_index: Optional[str] = None) -> bool:
  """Whether a printed subject may not do as a title: none, several or a paragraph's worth, a sentence of the text, a
  label, a line cut short, or a few words that may say nothing by themselves (unless the PDF's index has them too)."""
  s = plain(subject)
  letters = re.sub(r"\W", "", s)
  return (len(letters) < 18 and not plain(in_index) or len(letters) < 5 or len(s) > LONG or len(s) > 70 and bool(SENTENCE.search(s)) or bool(LABEL.search(s))
          or bool(CUT.search(s)))


BUDGET = 1.0  # dollars, unless MAHCABDEC_BUDGET says otherwise. Not a setting of the steps: a change would run them all again


def price(day: str) -> tuple[float, float]:
  """Gemini 3.8 Flash's dollars a million tokens in, and out (thinking is out), on a day: double from January 1, 2027."""
  return (0.75, 3.75) if day < "2027-01-01" else (1.5, 7.5)


class OverBudget(RuntimeError):
  pass


class Paying:
  """A step's context whose calls made one by one keep to a budget, in dollars. What each call cost is a line of MAHCABDEC_SPENT (else
  review/tmp/spent.jsonl): delete it, or name another, to begin a new budget. An answer kept before costs nothing."""

  def __init__(self, ctx: Any):
    self._ctx, self._budget = ctx, float(os.environ.get("MAHCABDEC_BUDGET") or BUDGET)
    self._spent = Path(os.environ.get("MAHCABDEC_SPENT") or "review/tmp/spent.jsonl")

  def __getattr__(self, name: str) -> Any:
    return getattr(self._ctx, name)

  def spent(self) -> float:
    if not self._spent.exists():
      return 0.0
    return sum(json.loads(x)["usd"] for x in self._spent.read_text(encoding="utf-8").splitlines() if x.strip())

  def call(self, model: str, request: dict[str, Any]) -> Any:
    made = self._ctx.calls["made"]
    if self._ctx.cached(self._ctx.key(model, request)) is None and not os.environ.get("DOCFLOW_DEFER") \
        and self.spent() >= self._budget:
      raise OverBudget(f"{model}: the budget of ${self._budget:.2f} is spent ({self._spent}); not asked")
    answer = self._ctx.call(model, request)
    if self._ctx.calls["made"] > made:
      t = answer.get("tokens", {})
      into, out = price(time.strftime("%Y-%m-%d", time.gmtime()))
      usd = (t.get("in", 0) * into + (t.get("out", 0) + t.get("thinking", 0)) * out) / 1e6
      self._spent.parent.mkdir(parents=True, exist_ok=True)
      with open(self._spent, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "file": self._ctx.file_id,
                             "tokens": t, "usd": round(usd, 6)}) + "\n")
    return answer


class FillConfig(BaseModel):
  model_config = ConfigDict(extra="forbid")
  model: str
  instructions: FileRef  # relative to the flow file
  thinking: Optional[str] = "low"
  max_decisions: int = Field(default=12, ge=1)  # decisions in one call


def schema() -> dict[str, Any]:
  code = {"type": "string", "enum": [d.code for d in departments.DEPARTMENTS]}
  return {"type": "object", "required": ["decisions"], "properties": {"decisions": {"type": "array", "items": {
      "type": "object", "required": ["id"], "properties": {
          "id": {"type": "integer"}, "subject": {"type": "string"},
          "departments": {"type": "array", "items": code, "maxItems": 2}, "sure": {"type": "boolean"}}}}}}


def department_list() -> str:
  return "\n".join(f"{d.code}: {d.mr} ({d.en})" for d in departments.DEPARTMENTS)


def asked(decisions: list[dict[str, Any]]) -> list[tuple[dict[str, Any], list[str]]]:
  """The decisions to ask about, each with what is asked: "subject", "departments"."""
  out = []
  for d in decisions:
    want = [w for w, yes in (("subject", doubted(d["subject"], d["subject_in_index"])), ("departments", not d["departments"])) if yes]
    if want and (parts.letters(d["subject"] or "") or d["paragraphs"]):
      out.append((d, want))
  return out


def piece(n: int, d: dict[str, Any], want: list[str]) -> str:
  body = plain(" ".join(p.get("text") or p.get("heading") or " | ".join(c for r in p["table"][:6] for c in r)
                        for p in d["paragraphs"]))[:BODY]
  rows = [f"[{n}] give: {', '.join(want)}", f"printed subject: {plain(d['subject'])[:900] or '(none)'}"]
  if d["subject_in_index"] and plain(d["subject_in_index"]) != plain(d["subject"]):
    rows.append(f"in the index: {plain(d['subject_in_index'])[:300]}")
  if d["kicker"]:
    rows.append(f"line above it: {plain(d['kicker'])[:200]}")
  if d["department_printed"]:
    rows.append(f"department as printed: {plain(d['department_printed'])[:100]}")
  return "\n".join([*rows, f"text: {body or '(none)'}"])


def numbers(text: str) -> set[str]:
  return set(re.findall(r"\d+", ascii_digits(text).replace(",", "")))


def usable(answer: dict[str, Any], d: dict[str, Any], want: list[str]) -> dict[str, Any]:
  """What can be used of an answer: a subject in Marathi of a headline's length, with no number the decision has not
  (an empty one: the print's is good, unless too long); departments there are. The model sometimes gives one of the two asked."""
  out: dict[str, Any] = {}
  s = plain(answer.get("subject")).rstrip(".।")
  if "subject" in want and "subject" in answer and (not s and len(plain(d["subject"])) <= LONG or s and (
      len(s) <= LONG + 20 and re.search(r"[\u0900-\u097f]{3}", s) and not numbers(s) - numbers(piece(0, d, want)))):
    out["subject"] = s
  codes = answer.get("departments") or []
  if "departments" in want and codes and all(c in departments.BY_CODE for c in codes):
    out |= {"departments": list(dict.fromkeys(codes)), "sure": answer.get("sure", True)}
  return out
