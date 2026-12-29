"""The flow's own steps, as docflow tasks (pyproject.toml registers this module under `docflow.tasks`).

  cabinet_text   docflow's `pdf_text`, and what it cannot see in these PDFs:
                 * outlined text: since January 2025 the PDFs' bold text (the subjects, the departments, the cover) is
                   drawn as shapes, one path a word, with no letters behind it. The page is rendered with its text and
                   its rules taken out, so only those shapes are left, and read by Tesseract;
                 * boldness: a word read by OCR has no style, and the headings of 2009 to 2012 are told from the text by
                   their boldness alone. It is measured: the width of a word's strokes against its page's median;
                 * recoded fonts: some 2011 and 2012 PDFs use DVOT-Surekh with private codes (U+F0xx) that no
                   converter knows. Such a page is read whole by Tesseract;
                 * garbled text: a few PDFs (2020 to 2022, 2026) map their glyphs to the wrong letters ("चनर्कय" for
                   निर्णय, "िवभाग" for विभाग). Words that no writer of Devanagari could type give them away, and such
                   a page is read whole too.
  cabinet_blocks  docflow's `pdftable_finder`, with a frame drawn round a page's text or a heading (no table: one cell a
                  row) read as the paragraphs in it, and a department or a meeting's date set solid with the line under
                  it cut into a paragraph of its own.
  cabinet_splitter  the cover with its index as one document and each decision as its child (parts.py says how).
  cabinet_tagger  the parts of both, as roles: the index's rows, a decision's department, subject and body.
  cabinet_fill    a subject where the print has none that will do, and a department where it names none (fill.py; Gemini).
  cabinet_subjects  each decision's subject in English, by docflow's translator (Gemini; an answer is paid once and kept).
"""

import json
import re
from typing import Any, Optional

import numpy as np
import pypdfium2 as pdfium
from pydantic import BaseModel, ConfigDict, Field

from docflow.context import Context
from docflow.task import Deferred, task
from docflow.tasks.ocr import engine_words, tesseract_version
from docflow.tasks.pdftables import TableFinderConfig, _paragraphs, _Tables, _Text, pdftable_finder
from docflow.tasks.pdftext import PdfTextConfig, ocr_image, page_image, pdf_text
from docflow.tasks.recognizers import box_iou
from docflow.tasks.translate import TranslateConfig, _ask, _read
from docflow.util.spans import span
from govdoc import Annotation, Block, BlocksTarget, CellsTarget, Document, GovFile, Issue, TextStyle, Word
from mahcabdec import departments, facts, fill, parts

UNCONVERTED = "unipdf:unconverted_char"
LETTERS = re.compile(r"[\w\u0900-\u097f]")
DEVA_WORD = re.compile(r"[\u0900-\u0963\u0970-\u097f]+")
IMPOSSIBLE = re.compile(r"^[\u093e-\u094d\u0902\u0903]|\u094d[\u093e-\u094c]|[\u093e-\u094c]{2}")  # a vowel sign with
# no letter to stand on
LONG_DASH = re.compile(r"^[-–—_=~.*•]+$")


# what Sakal Marathi's own table of letters gets wrong, always in the same way (about 1,100 words): "विर्द्याथ्र्यांना" is
# विद्यार्थ्यांना, "लार्भाथ्र्यांसाठी" is लाभार्थ्यांसाठी, "आर्थिकदृष्या" is आर्थिकदृष्ट्या; none of them is a word
MISMAPPED = [(re.compile(r"र्([क-ह](?:्[क-ह])*ा)थ्र्य"), r"\1र्थ्य"), (re.compile("थ्र्य"), "र्थ्य"),
             (re.compile("दृष्या"), "दृष्ट्या")]


def remapped(text: str) -> str:
  for wrong, right in MISMAPPED:
    text = wrong.sub(right, text)
  return text


STAR = re.compile(r"[नगम][नगमह\u0947\u0948\u0903\u093d]{0,3}")  # what Tesseract makes of a "*" of "* * * *"


def stars(words: list[Word]) -> None:
  """The row of stars that ends a decision, read by an OCR, comes out as "ने नः न नेः नः": three or more such words alone on
  a line, lower than the page's others, are stars again."""
  read = [w for w in words if w.confidence is not None and w.bbox and STAR.fullmatch(w.text)]
  if len(read) < 3:
    return
  usual = float(np.median([w.bbox[3] - w.bbox[1] for w in words if w.bbox]))
  for w in read:
    row = [x for x in words if x.bbox and min(x.bbox[3], w.bbox[3]) - max(x.bbox[1], w.bbox[1]) > 0]
    if len(row) >= 3 and all(STAR.fullmatch(x.text) or set(x.text) == {"*"} for x in row) \
        and max(x.bbox[3] - x.bbox[1] for x in row) < 0.85 * usual:
      for x in row:
        x.text = "**" if len(re.findall("[नगम]", x.text)) > 1 else "*"


MOBILE = re.compile(r"(?<![\d०-९])[0०]?[6-9६-९][\d०-९]{9}(?![\d०-९])")


def without_mobiles(text: str) -> str:
  """A person's mobile number is not kept (as on the GR pages, mahgrs.md §W22); an office's landline or helpline is."""
  return MOBILE.sub("XXXX", text)


class CabinetTextConfig(PdfTextConfig):
  outline_segments: int = Field(default=8, ge=2)  # a path with this many segments may be letters; fewer, a rule
  outline_height: tuple[float, float] = (2, 60)  # and it is this high, in points
  outline_paths: int = Field(default=1, ge=1)  # a page with this many such paths has outlined text
  outline_psm: int = Field(default=11, ge=0, le=13)  # Tesseract's mode for them (11: sparse text, in no order)
  outline_confidence: float = Field(default=0.2, ge=0, le=1)  # a word read under this is not kept
  outline_bold: int = Field(default=20, ge=0)  # outlined words are bold on a page with this many words of text; with
  # fewer the whole page is outlined, bold or not
  bold_strokes: float = Field(default=1.3, gt=1)  # an OCR word with strokes this x its page's median is bold (the
  # headings measure 1.5 to 2.3, the text 0.94 to 1.08)
  garbled_share: float = Field(default=0.02, gt=0, le=1)  # a page is read whole when this share of its Devanagari
  # words, and at least `garbled_words` of them, could not have been typed (the good pages measure under 0.01)
  garbled_words: int = Field(default=4, ge=1)
  recoded_chars: int = Field(default=6, ge=1)  # a page with this many characters no converter knows is read whole


def outlined(page: pdfium.PdfPage, cfg: CabinetTextConfig) -> tuple[list[Any], list[Any]]:
  """The page's top-level paths that look like letters, and its other objects."""
  letters, others = [], []
  for o in page.get_objects(max_depth=1):
    if o.type == pdfium.raw.FPDF_PAGEOBJ_PATH and pdfium.raw.FPDFPath_CountSegments(o) >= cfg.outline_segments:
      _, bottom, _, top = o.get_bounds()
      if cfg.outline_height[0] <= top - bottom <= cfg.outline_height[1]:
        letters.append(o)
        continue
    others.append(o)
  return letters, others


def garbled(words: list[Word], cfg: CabinetTextConfig) -> int:
  """How many of the text layer's words could not have been typed, when they are enough to doubt the page; else 0."""
  deva = [d for w in words if w.confidence is None for d in DEVA_WORD.findall(w.text)]
  bad = sum(bool(IMPOSSIBLE.search(d)) for d in deva)
  return bad if bad >= cfg.garbled_words and bad >= cfg.garbled_share * len(deva) else 0


def stroke_widths(image: Any, boxes: list[tuple[int, int, int, int]]) -> list[float]:
  """The mean width of the strokes in each box, in pixels: twice the ink over the ink at its edge."""
  ink = np.asarray(image.convert("L")) < 128
  inner = np.zeros_like(ink)
  inner[1:-1, 1:-1] = ink[:-2, 1:-1] & ink[2:, 1:-1] & ink[1:-1, :-2] & ink[1:-1, 2:]
  edge = ink & ~inner
  out = []
  for x1, y1, x2, y2 in boxes:
    n = int(edge[y1:y2, x1:x2].sum())
    out.append(2 * int(ink[y1:y2, x1:x2].sum()) / n if n else 0.0)
  return out


@task(name="cabinet_text", version=9, tool="extractor", writes=["pages", "styles", "issues"],
      requires={"pip": ["unipdf"], "apt": ["tesseract-ocr"]}, reads_source=True)
def cabinet_text(file: GovFile, config: CabinetTextConfig, ctx: Context) -> GovFile:
  """The words of each page (see the module's text): pdf_text's, then the outlined and the recoded text by OCR."""
  file = pdf_text(file, config, ctx)
  pdf = pdfium.PdfDocument(ctx.source_path().read_bytes())
  recoded: dict[int, int] = {}
  for i in file.issues:
    if i.code == UNCONVERTED and i.run == ctx.run_id:
      recoded[i.page] = recoded.get(i.page, 0) + 1
  run = None
  params: dict[str, Any] = {"method": "ocr", "engine": "tesseract", "languages": config.languages, "dpi": config.dpi,
                            "pages": {}}

  def issue(code: str, page: int, target: Any, message: str, details: dict[str, Any]) -> None:
    file.issues.append(Issue(id=ctx.new_id("i"), code=code, severity="info", page=page, target=target,
                             run=ctx.run_id, details=details, message=message))

  made: dict[tuple[Optional[str], bool], TextStyle] = {}

  def style(font: Optional[str], bold: bool) -> str:
    if (font, bold) not in made:
      made[font, bold] = TextStyle(id=f"s{len(file.styles) + 1}", font=font, bold=bold)
      file.styles.append(made[font, bold])
    return made[font, bold].id

  def measure(p: Any, image: Any) -> None:
    """The page's OCR words without a style given one: bold or not, by their strokes."""
    plain = [w for w in p.words if w.style is None and w.bbox and LETTERS.search(w.text)]
    if not plain or len(plain) * 2 < len(p.words):
      return  # a few words among the text layer's: no median to go by
    widths = stroke_widths(image, [w.bbox for w in plain])
    median = float(np.median(widths))
    for w, x in zip(plain, widths):
      w.style = style(None, x >= config.bold_strokes * median)

  for p in file.pages:
    for w in p.words:
      if w.confidence is None and (right := remapped(w.text)) != w.text:
        w.original_text, w.text = w.original_text or w.text, right
    page = pdf[p.page - 1]
    chars, bad = recoded.get(p.page, 0), garbled(p.words, config)
    whole = chars >= config.recoded_chars or bad > 0
    if whole:
      image, psm, paths = page_image(page, config.dpi), None, 0
    else:
      letters, others = outlined(page, config)
      if len(letters) < config.outline_paths:
        stars(p.words)
        if any(w.confidence is not None for w in p.words):
          measure(p, page_image(page, config.dpi))
        continue
      paths, psm = len(letters), config.outline_psm
      for o in others:
        page.remove_obj(o)
      page.gen_content()
      image = page_image(page, config.dpi)
    run = run or ctx.open_run(params, model=tesseract_version())
    found, key = ocr_image(ctx, image, config, psm)
    kept = [] if whole else p.words
    mixed = not whole and len(kept) >= config.outline_bold
    new: list[Word] = []
    for text, box, conf in engine_words(found, p.width, p.height):
      if not whole and (not LETTERS.search(text) and not LONG_DASH.match(text) and text not in "()"
                        or conf is not None and conf < config.outline_confidence):
        continue  # a shape read as a bar or a dot
      if any(box_iou(box, w.bbox) > 0.5 for w in kept):
        continue  # the text layer has it too
      new.append(Word(id=ctx.new_id("w"), text=text, bbox=box, confidence=conf, run=run,
                      style=style("outlined", True) if mixed else None))
    p.words = [*kept, *new]
    stars(p.words)
    measure(p, image)
    kind = "outlined" if not whole else "garbled" if chars < config.recoded_chars else "recoded"
    params["pages"][str(p.page)] = {"mode": kind, "words": len(new), "answers": [key]}
    ctx.metric(f"{kind}_pages", 1)
    ctx.metric("ocr_words", len(new))
    if whole:
      # what pdf_text said of the page's words is of words no longer there
      file.issues = [i for i in file.issues if not (i.run == ctx.run_id and i.page == p.page)]
      issue("core:text_by_ocr", p.page, new[0].id if new else None,
            f"page {p.page}: " + (f"{chars} characters in a font with private codes" if kind == "recoded" else
                                  f"{bad} words whose letters are mapped wrong") +
            f"; the whole page read by OCR (tesseract): {len(new)} words",
            {"kind": kind, "characters": chars, "impossible_words": bad, "ocr_words": len(new)})
    else:
      issue("core:text_by_ocr", p.page, new[0].id if new else None,
            f"page {p.page}: text drawn as {paths} shapes, with no letters; read by OCR (tesseract): {len(new)} words",
            {"kind": kind, "paths": paths, "ocr_words": len(new)})
  for p in file.pages:
    for w in p.words:
      if (masked := without_mobiles(w.text)) != w.text:
        w.original_text, w.text = None, masked
        ctx.metric("mobiles_masked", 1)
  return file


# ---------------------------------------------------------------- the blocks

@task(name="cabinet_blocks", version=4, tool="block_builder", writes=["blocks"], reads_source="fallback")
def cabinet_blocks(file: GovFile, config: TableFinderConfig, ctx: Context) -> GovFile:
  """pdftable_finder's blocks, with the frames opened and a first line that is a department or a date alone cut from
  the lines after it."""
  file = pdftable_finder(file, config, ctx)
  file.blocks = _open_frames(file, config, ctx)
  ix = file.index()
  text = {ln.id: " ".join(ix.word[w].text for w in ln.words) for ln in file.lines}
  out: list[Block] = []
  for b in file.blocks:
    while b.in_flow and b.type != "table" and len(b.lines) > 1 and _stands_alone(text[b.lines[0]]):
      head = Block(id=ctx.new_id("b"), type=b.type, lines=b.lines[:1], joins="", run=ctx.run_id)
      b = Block(id=b.id, type=b.type, lines=b.lines[1:], joins=b.joins[1:], run=ctx.run_id)
      out.append(head)
      ctx.metric("lines_cut", 1)
    out.append(b)
  file.blocks = out
  return file


def _open_frames(file: GovFile, config: TableFinderConfig, ctx: Context) -> list[Block]:
  """The blocks, with each table that is none, most of its rows having one cell with text, as paragraphs and headings:
  a page's border, a box round a heading. The page's index has its three columns filled in every row."""
  if not any(b.type == "table" for b in file.blocks):
    return file.blocks
  ix = file.index()
  pages = {p.page: p for p in file.pages}
  tables, t = _Tables(ctx, config.settings, file), _Text(file)
  out: list[Block] = []
  for b in file.blocks:
    if b.type != "table":
      out.append(b)
      continue
    rows: dict[tuple[int, int], set[int]] = {}
    for x in b.lines:
      n = ix.page(x)
      g = next((g for g in tables.page(pages[n]) if g.holds(t.boxes[x])), None)
      if g is not None:
        c = g.cell_of(t.boxes[x])
        rows.setdefault((n, c.row), set()).add(c.col)
    several = sum(len(cols) > 1 for cols in rows.values())
    titled = all(t.bold[x] for x in b.lines) and len(b.lines) <= config.heading_lines + 2 and ix.page(b.lines[0]) > 1
    if not rows or several * 3 > len(rows) and not titled:
      out.append(b)
      continue
    ctx.metric("frames_opened", 1)
    for n in sorted({ix.page(x) for x in b.lines}):
      run: list[str] = []
      lines = [x for x in b.lines if ix.page(x) == n]
      for x in [*lines, None]:
        aside = x is not None and parts.SEPARATOR.match(t.text[x])
        if x is not None and not aside:
          run.append(x)
          continue
        for para in _whole_rows(_paragraphs(run, t, config, pages[n].width or 1) if run else [], t):
          heading = len(para) <= config.heading_lines + 2 and all(t.bold[y] for y in para)
          out.append(Block(id=ctx.new_id("b"), type="heading" if heading else "paragraph", lines=para,
                           joins=config.join * (len(para) - 1), run=ctx.run_id))
        run = []
        if aside:
          out.append(Block(id=ctx.new_id("b"), type="paragraph", lines=[x], joins="", in_flow=False, run=ctx.run_id))
  return out


def _whole_rows(paras: list[list[str]], t: Any) -> list[list[str]]:
  """The paragraphs, with a line the frame's rules cut in two put together again."""
  out: list[list[str]] = []
  for p in paras:
    a, b = t.boxes[out[-1][-1]] if out else None, t.boxes[p[0]]
    if a and min(a[3], b[3]) - max(a[1], b[1]) > 0.6 * min(a[3] - a[1], b[3] - b[1]):
      out[-1] += p
    else:
      out.append(list(p))
  return out


def _stands_alone(line: str) -> bool:
  codes, day = parts.head_line(line)
  return bool(day or codes and ("विभाग" in line or len(parts.letters(line)) < 25))


# ---------------------------------------------------------------- the documents

class NoConfig(BaseModel):
  model_config = ConfigDict(extra="forbid")


def file_items(file: GovFile, tables: bool = True) -> list[parts.Item]:
  """The file's blocks as parts.py takes them."""
  ix = file.index()
  out = []
  for b in file.blocks:
    text = ix.block_text(b.id)
    kind = b.type if b.type in ("table", "heading") else "paragraph"
    if not b.in_flow:
      kind = "separator" if any(parts.SEPARATOR.match(x) for x in text.split("\n")) else "aside"
    cells = []
    if b.table:
      for c in b.table.cells:
        row, col = map(int, re.findall(r"\d+", c.id)[:2])
        cells.append((row, col, c.colspan, ix.text[b.id, c.id][0] if (b.id, c.id) in ix.text else "", c.id))
    out.append(parts.Item(text, kind, ix.page(b.lines[0]) if b.lines else 0, b.id, cells))
  return out


COVER, DECISION = "mahcabdec_list", "mahcabdec_decision"


@task(name="cabinet_splitter", version=6, tool="splitter", writes=["documents"], uses=["profiles"])
def cabinet_splitter(file: GovFile, config: NoConfig, ctx: Context) -> GovFile:
  """The cover and one document per decision, in the PDF's order: MAHCABDEC_<key> and MAHCABDEC_<key>_01, _02, …"""
  items = file_items(file)
  flow = {b.id for b in file.blocks if b.in_flow}
  if not flow:
    ctx.log.warning("no blocks: the file stays partial")
    file.documents = []
    return file
  _, _, found = parts.find_parts(items)
  version = ctx.data_version("profiles") or "1"
  top = f"MAHCABDEC_{record_key(file)}"
  owned = {i for p in found for i in range(p.start, p.end)}
  head = [it.id for i, it in enumerate(items) if i not in owned and it.id in flow]
  docs = []
  if head:
    docs.append(Document(id=top, doc_type=COVER, profile_version=version, block_ids=head, run=ctx.run_id))
  for n, p in enumerate(found, 1):
    ids = [it.id for it in items[p.start:p.end] if it.id in flow]
    if ids:
      docs.append(Document(id=f"{top}_{n:02d}", doc_type=DECISION, profile_version=version,
                           parent=top if head else None, block_ids=ids, run=ctx.run_id))
  ctx.metric("decisions", len(docs) - bool(head))
  file.documents = docs
  return file


def record_key(file: GovFile) -> str:
  """The record's own code ("18062012-2"), as the sources listing gives it: the PDF is named by it."""
  return str((file.source.record or {}).get("Unique Code") or file.file_id.removeprefix("f_"))


# ---------------------------------------------------------------- the roles

@task(name="cabinet_tagger", version=11, tool="tagger", writes=["annotations"])
def cabinet_tagger(file: GovFile, config: NoConfig, ctx: Context) -> GovFile:
  """The roles of the cover's blocks (masthead, index and its rows) and of each decision's (the meeting's date, the
  department with its codes, the subject, the body, the
  sums of money)."""
  items = file_items(file)
  ix = file.index()
  entries, _, found = parts.find_parts(items)
  at = {it.id: i for i, it in enumerate(items)}
  starts = {items[i].id: p for p in found for i in range(p.start, p.end)}
  decisions = {}

  def tag(label: str, blocks: list[str], doc: Document, value: Any = None) -> None:
    if blocks:
      file.annotations.append(Annotation(id=ctx.new_id("a"), layer="role", label=f"mahcabdec:{label}",
                                         target=BlocksTarget(kind="blocks", blocks=blocks), doc_id=doc.id, value=value,
                                         run=ctx.run_id))

  for d in file.documents:
    p = starts.get(d.block_ids[0])
    if d.doc_type == COVER or p is None:
      for run in _runs(d.block_ids, at, lambda b: items[at[b]].kind == "table"):
        tag("index" if items[at[run[0]]].kind == "table" else "masthead", run, d)
      continue
    decisions[found.index(p)] = d
    subject, body, cut = [], [], []
    for b in d.block_ids:
      it = items[at[b]]
      if at[b] < p.subject:
        codes, day = parts.head_line(it.text)
        for c in codes:
          tag("department", [b], d, c)
        if day:
          tag("meeting_date", [b], d, day)
        if not codes and not day:
          tag("label" if parts.NOT_SUBJECT.match(it.text) else "kicker", [b], d)
      elif not body and (at[b] == p.subject or it.kind == "heading" and not subject_ended(items, p, at[b])):
        subject.append(b)
      elif len(it.text) < 60 and "बैठकीत " not in it.text and parts.TITLE.search(it.text):
        tag("label", [b], d)  # "मंत्रीमंडळ बैठकीचे निर्णय" again at the top of a page
        cut.append(len(body))
      else:
        body.append(b)
    if len(subject) == 1 and items[p.subject].kind == "paragraph" and len(items[p.subject].text) > 260 and not body:
      subject, body = [], subject  # a decision printed as one paragraph, without a subject
    tag("subject", subject, d, " ".join(" ".join(items[at[b]].text.split()) for b in subject))
    for i, j in zip([0, *cut], [*cut, len(body)]):
      tag("body", body[i:j], d)
    for b in (*subject, *body):  # sums of money: value_tagger reads "१ हजार २०६ कोटी ८९ लाख रुपये" as its last part
      if (b, None) in ix.text:
        for m in facts.amounts(ix.block_text(b)):
          t = span(ix, (b, None), m.start, m.end)
          if t is not None and m.rupees is not None:
            file.annotations.append(Annotation(id=ctx.new_id("a"), layer="role", label="mahcabdec:amount", target=t,
                                               doc_id=d.id, value={"amount": str(m.rupees), "currency": "INR"},
                                               run=ctx.run_id))
  for e in entries:
    cover = next((d for d in file.documents if e.block in d.block_ids), None)
    if cover is None:
      continue
    value = {"subject": e.subject, "department": e.department, "departments": departments.find(e.department)}
    if e.serial is not None:
      value["serial"] = e.serial
    if e.part is not None and e.part in decisions:
      value |= {"decision": decisions[e.part].id, "likeness": e.score}
    target = (CellsTarget(kind="cells", block=e.block, cells=e.cells) if e.cells
              else BlocksTarget(kind="blocks", blocks=[e.block]))
    file.annotations.append(Annotation(id=ctx.new_id("a"), layer="role", label="mahcabdec:index_entry", target=target,
                                       doc_id=cover.id, value=value, run=ctx.run_id))
  return file


def subject_ended(items: list[parts.Item], p: parts.Part, i: int) -> bool:
  """Whether something other than headings stands between the subject's first line and item i."""
  return any(it.kind not in ("heading", "aside") for it in items[p.subject:i])


def _runs(blocks: list[str], at: dict[str, int], key: Any) -> list[list[str]]:
  """The blocks in runs of one kind that follow each other."""
  out: list[list[str]] = []
  for b in blocks:
    if out and key(out[-1][-1]) == key(b) and at[b] - at[out[-1][-1]] <= 2:
      out[-1].append(b)
    else:
      out.append([b])
  return out


def _places(file: GovFile) -> Any:
  """Where a decision's subject stands, for an annotation about it: (document id, target)."""
  where = {a.doc_id: a.target for a in file.annotations if a.label == "mahcabdec:subject"}
  first = {d.id: d.block_ids[:1] for d in file.documents}

  def place(d: dict[str, Any]) -> tuple[str, Any]:
    doc = d["id"] or f"MAHCABDEC_{record_key(file)}"
    return doc, where.get(d["id"]) or BlocksTarget(kind="blocks", blocks=first[doc])
  return place


@task(name="cabinet_fill", version=3, tool="tagger", writes=["annotations", "issues"])
def cabinet_fill(file: GovFile, config: fill.FillConfig, ctx: Context) -> GovFile:
  """A role mahcabdec:filled on a decision's subject for what the model gave: {"printed", "subject", "departments",
  "sure"}. Asked only of the decisions that need it (fill.asked), a few in one call; an answer is paid once and kept."""
  from mahcabdec.extract import extract  # extract reads files with this module's file_items

  asked = fill.asked(extract(file, "")["decisions"])
  place, paying = _places(file), fill.Paying(ctx)
  instructions = _read(ctx, config.instructions).replace("{departments}", fill.department_list())
  got: dict[int, dict[str, Any]] = {}
  deferred: Optional[Deferred] = None

  def ask(chunk: list[tuple[int, list[str]]]) -> None:
    nonlocal deferred
    document = "\n\n".join(fill.piece(k, asked[i][0], want) for k, (i, want) in enumerate(chunk, 1))
    try:
      answer = paying.call("gemini", {"model": config.model, "instructions": instructions, "document": document,
                                      "schema": fill.schema(), "temperature": 0.0, "thinking": config.thinking})
    except Deferred as e:
      deferred = e
      return
    try:
      rows = {r["id"]: r for r in json.loads(answer["text"])["decisions"]}
    except (ValueError, KeyError, TypeError):
      rows = {}
    for k, (i, want) in enumerate(chunk, 1):
      got[i] = got.get(i, {}) | fill.usable(rows.get(k, {}), asked[i][0], want)

  every = [(i, want) for i, (_, want) in enumerate(asked)]
  for start in range(0, len(every), config.max_decisions):
    ask(every[start:start + config.max_decisions])
  for i, want in [] if deferred else every:  # what was not given, or will not do: once more, one thing at a time
    for w in want:
      if w not in got[i]:
        ask([(i, [w])])
  if deferred:
    raise deferred
  for i, (d, want) in enumerate(asked):
    doc, target = place(d)
    if "subject" in want and "subject" not in got[i] and 5 < len(fill.plain(d["subject_in_index"])) <= fill.LONG:
      got[i]["subject"] = fill.plain(d["subject_in_index"])  # the PDF's own shorter words
    if missing := [w for w in want if w not in got[i]]:
      file.issues.append(Issue(id=ctx.new_id("i"), code="mahcabdec:not_filled", severity="warning", run=ctx.run_id,
                               page=d["pages"][0], target=None, details={"document": doc, "asked": missing},
                               message=f"{doc}: the model gave no {' or '.join(missing)} that will do"))
    value = {"printed": fill.plain(d["subject"])} | {k: v for k, v in got[i].items() if k != "subject"}
    if got[i].get("subject") and got[i]["subject"] != value["printed"]:
      value["subject"] = got[i]["subject"]
    if len(value) > 1:
      file.annotations.append(Annotation(id=ctx.new_id("a"), layer="role", label="mahcabdec:filled", target=target,
                                         doc_id=doc, value=value, run=ctx.run_id))
  ctx.metric("asked", len(asked))
  return file


@task(name="cabinet_subjects", version=1, tool="tagger", writes=["annotations", "issues"])
def cabinet_subjects(file: GovFile, config: TranslateConfig, ctx: Context) -> GovFile:
  """The English of each decision's subject, those only the index names too: a role mahcabdec:subject_en on the subject's
  blocks, {"mr", "en"}. Only subjects are sent. The answers are kept subject by subject (docflow's `_ask`): one asked
  before is never paid for again, whatever changes round it."""
  from mahcabdec.extract import extract  # extract reads files with this module's file_items

  place = _places(file)
  asked: dict[str, tuple[Any, Any]] = {}
  for d in extract(file, "")["decisions"]:
    if parts.letters(d["subject"] or ""):
      asked.setdefault(" ".join(d["subject"].split()), place(d))
  items = [{"coded": mr, "gloss": [], "legend": {}, "unit": (t.blocks[0], None)} for mr, (_, t) in asked.items()]
  if not items:
    return file
  got = _ask(fill.Paying(ctx), config, items, file)
  for i, (mr, (doc, target)) in enumerate(asked.items()):
    if i in got:
      file.annotations.append(Annotation(id=ctx.new_id("a"), layer="role", label="mahcabdec:subject_en", target=target,
                                         doc_id=doc, value={"mr": mr, "en": " ".join(got[i].split())}, run=ctx.run_id))
  return file
