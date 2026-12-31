"""A page for every decision, made to look like its part of the PDF, and a picture of the PDF's page where it starts:

  docs/<record_key>_<nn>.html     the decision (its GovDoc document's id without MAHCABDEC_)
  docs/t/<record_key>_<nn>.webp   the page it starts on: 200 px wide, greyscale
  docs/gr.css, docs/gr.js         one copy for every page
  docs/sitemap.xml, robots.txt    for the search engines: every page with a text, and the day its text last changed
  docs/index.html, 404.html       the bare address, on to the search site; any address with nothing at it
  docs/CNAME, .nojekyll           the site's address, for GitHub Pages (from main's docs/, as the departments')

The pages are made as those of the Maharashtra departments' GRs (https://mahadmin.orgpedia.in): the layout, the style, the
script and the pictures are mahdept's (orgpedia/template.mahdept), so a change there reaches both. What is ours: a page
holds the blocks of one decision and not a whole PDF, and its facts are a decision's. A page or a picture whose bytes would
be the same is not written again; one of a decision that is no more is removed.
"""

import ctypes
import hashlib
import html
import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Optional

import pypdfium2 as pdfium
import pypdfium2.raw as raw
import zstandard
from PIL import Image

from govdoc import GovFile
from mahcabdec.extract import corrected, extract
from mahdept import pages as gr_pages
from mahdept.pages.layout import Doc
from mahdept.pages.make import TODAY, sitemap, words

NAME = "mahcabdec"
SITE = f"https://{NAME}.orgpedia.in"
SEARCH = "https://mahsearch.orgpedia.in/mr/"
LISTING = "https://maharashtra.gov.in/Site/1603/Government-Decisions"
KIND = "मंत्रिमंडळ निर्णय"
CABINET = "महाराष्ट्र राज्य मंत्रिमंडळ"
SUFFIX = ".pdf.govdoc.json.zst"
WIDTH, QUALITY = 200, 60  # the departments' pictures' (mahdept thumbnails)
text = lambda s: html.escape(s, quote=False)
attr = lambda s: '"' + html.escape(s, quote=True) + '"'


BULLETS = {0x2022, 0x25CF, 0x25AA, 0xF0B7, 0xF0A7, 0xF0D8, 0xF0FC, 0xF076}  # the bullet, and Symbol's and Wingdings' own
RULE = re.compile(r"^[\s\-_=.*~—–०oO0Q॥।•°×xX]{4,}$")  # flow.yml's separators
SERIAL = re.compile(r"^\W*[\d०-९]{1,2}\s*[).]\W*$")  # "४)", printed beside the department
OURS = """
/* the cabinet decisions' own (src/mahcabdec/pages.py): a subject's lines stand together; an underlined line */
h2.c+h2.c{margin-top:-.45em}.u{text-decoration:underline;text-underline-offset:.2em}
"""


def ink(sheet: Any) -> tuple[list[tuple[float, ...]], ...]:
  """What a page's GovDoc does not keep of its look: (x0, y0, x1, y1, colour) of its coloured letters, (x0, y, x1) of its
  thin lines, and (x, y) of its bullets, all in fractions of the page's width, y from the top."""
  w, h = sheet.get_size()
  bullets = []
  tp = sheet.get_textpage()
  for i in range(tp.count_chars()):
    if raw.FPDFText_GetUnicode(tp.raw, i) in BULLETS:
      x0, y0, x1, y1 = tp.get_charbox(i, loose=True)
      bullets.append(((x0 + x1) / 2 / w, (h - (y0 + y1) / 2) / w))
  coloured, lines = [], []
  for o in sheet.get_objects(max_depth=1):
    if o.type not in (raw.FPDF_PAGEOBJ_TEXT, raw.FPDF_PAGEOBJ_PATH):
      continue
    x0, y0, x1, y1 = o.get_bounds() if hasattr(o, "get_bounds") else o.get_pos()
    if o.type == raw.FPDF_PAGEOBJ_PATH and y1 - y0 < 2.5 and x1 - x0 > 8:
      lines.append((x0 / w, (h - (y0 + y1) / 2) / w, x1 / w))
      continue
    c = [ctypes.c_uint() for _ in range(4)]
    if not raw.FPDFPageObj_GetFillColor(o.raw, *c):
      continue
    r, g, b, alpha = (x.value for x in c)
    if alpha > 100 and max(r, g, b) - min(r, g, b) > 60 and max(r, g, b) < 256 and min(r, g, b) < 160 and y1 - y0 < 60:
      coloured.append((x0 / w, (h - y1) / w, x1 / w, (h - y0) / w, f"{r:02x}{g:02x}{b:02x}"))
  return coloured, lines, bullets


class Page(Doc):
  """mahdept's layout, with a line's colour and its underline from the PDF."""

  def __init__(self, file: GovFile, inks: dict[int, Any]):
    super().__init__(file)
    self.inks = inks
    self.line_bold = {}  # an OCR's words are bold as their line is: by itself a digit's strokes say little
    for ln in file.lines:
      ws = [self.ix.word[w] for w in ln.words]
      if any(w.confidence is not None for w in ws):
        size = sum(len(w.text) for w in ws)
        bold = sum(len(w.text) for w in ws if super(Page, self).bold(w.id))
        self.line_bold.update({w.id: 2 * bold > size for w in ws})
    # a bullet left of a line, which the text layer's reading leaves out: written before it, on a line of its own
    for b in file.blocks:
      for i, lid in enumerate(b.lines if b.in_flow and b.table is None else ()):
        ln = self.lbox.get(lid)
        word = self.ix.word[self.ix.line[lid].words[0]] if ln else None
        if ln and word.confidence is None and any(-0.09 < x - ln[1] < 0 and ln[2] < y < ln[4] for x, y in inks.get(ln[0], ([], [], []))[2]) \
            and not word.text.startswith("•"):
          word.text = "• " + word.text
          if i:
            b.joins = b.joins[:i - 1] + "n" + b.joins[i:]

  def bold(self, wid: str) -> bool:
    return self.line_bold[wid] if wid in self.line_bold else super().bold(wid)

  def look(self, b: Any, bx: Any) -> list[str]:
    cls = super().look(b, bx)
    coloured, lines, _ = self.inks.get(bx[0], ([], [], []))
    first = [ln for ln in bx[5] if ln[0] == bx[0]]
    size: Counter[str] = Counter()
    for x0, y0, x1, y1, c in coloured:
      if any(min(x1, ln[3]) - max(x0, ln[1]) > 0.5 * (x1 - x0) and ln[2] < (y0 + y1) / 2 < ln[4] for ln in first):
        size[c] += x1 - x0
    if size and sum(size.values()) > 0.5 * sum(ln[3] - ln[1] for ln in first):
      cls.append("x" + size.most_common(1)[0][0])

    def under(ln: Any) -> bool:
      width, height = ln[3] - ln[1], ln[4] - ln[2]
      on = [x for x in lines if ln[4] - 0.35 * height < x[1] < ln[4] + 0.3 * height]
      return bool(on) and abs(min(x[0] for x in on) - ln[1]) < 0.03 and abs(max(x[2] for x in on) - ln[3]) < 0.03 \
          and sum(x[2] - x[0] for x in on) > 0.8 * width
    # a subject's second line is a little off the page's middle when the text's margins are uneven
    L, R = self.pm.get(bx[0], (self.L, self.R))
    if b.type == "heading" and "c" not in cls and min(bx[1] - L, R - bx[3]) > 0.1 * (R - L) \
        and abs(bx[1] + bx[3] - L - R) / 2 < 0.09 * (R - L):
      cls = ["c"] + [c for c in cls if c not in ("r", "j", "t") and c[0] not in "mi"]
    if first and all(map(under, first)):
      cls.append("u")
    return cls


def without_running(file: GovFile, doc_id: str, blocks: list[str]) -> list[str]:
  """A decision's blocks without the press note's title printed again at the top of a page inside it."""
  said = {label: [b for a in file.annotations if a.doc_id == doc_id and a.label == f"mahcabdec:{label}"
                  for b in a.target.blocks] for label in ("subject", "label")}
  if not said["subject"]:
    return blocks
  start = blocks.index(said["subject"][0])
  return [b for i, b in enumerate(blocks) if i <= start or b not in said["label"]]


def body(file: GovFile, blocks: list[str], inks: dict[int, Any]) -> tuple[str, int]:
  """The page's body, and the PDF's page it starts on. The layout measures the whole file (its margins, its usual size of
  type), then writes these blocks only; a divider is drawn between two pages of the PDF, none before the first."""
  doc = Page(file, inks)
  own = set(blocks)
  at = [i for i, b in enumerate(file.blocks) if b.id in own]
  text_of = lambda b: " ".join(doc.ix.block_text(b.id).split()) if b.table is None else ""
  # with it, what stands outside the text: its number before it, the rules typed in it and after it ("-----०-----")
  if at and at[0] and not file.blocks[at[0] - 1].in_flow and SERIAL.match(text_of(file.blocks[at[0] - 1])):
    own.add(file.blocks[at[0] - 1].id)
  for i in range(at[0], min(at[-1] + 2, len(file.blocks))) if at else ():
    if not file.blocks[i].in_flow and RULE.match(text_of(file.blocks[i])):
      own.add(file.blocks[i].id)
  file.blocks = [b.model_copy(update={"in_flow": b.id in own}) for b in file.blocks if b.id in own or not b.in_flow]
  first = min((doc.box(b.lines)[0] for b in file.blocks if b.id in own and doc.box(b.lines)), default=1)
  out = doc.body()
  dividers = "".join(f"<div class=pg>{n}</div>\n" for n in range(2, first + 1))
  return out.removeprefix(dividers).removeprefix("<hr>\n"), first


def thin(main: str) -> bool:
  """Under 100 characters of text: kept from the search engines, as the departments' pages are (mahgrs.md §W20)."""
  return len(" ".join(html.unescape(re.sub(r"<[^>]+>", " ", main)).split())) < 100


def page(name: str, d: dict[str, Any], record: dict[str, Any], main: str, first: int, archive: str) -> str:
  s = "https://schema.org/"
  me = f"{SITE}/{name}.html"
  title, en = d["subject"] or d["subject_in_index"] or KIND, d.get("subject_en") or ""
  depts = [x["mr"] + (" विभाग" if "विभाग" not in x["mr"] else "") for x in d["departments"]]
  by_us = {"subject": "subject_inferred" in d["flags"], "departments": "department_inferred" in d["flags"]}
  note = " <small>(संगणकाने सुचवलेला)</small>"  # not in the print: a model's (steps.py, cabinet_fill)
  date = d["meeting"]["date"] or record["date"] or ""
  dated = f"{date[8:10]}-{date[5:7]}-{date[:4]}" if date else ""
  number = d["meeting"]["number"]
  pdf = (record["source"]["url"] or "") + (f"#page={first}" if record["source"]["url"] else "")
  link = lambda c, t: f"<a{c} href={attr(pdf)} rel=noopener>{t}</a>" if pdf else ""
  about = ". ".join(x for x in (", ".join(x for x in (f"दि. {dated}" if dated else "", *depts) if x), en) if x)
  crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
    {"@type": "ListItem", "position": 1, "name": "महाशोध", "item": SEARCH},
    {"@type": "ListItem", "position": 2, "name": KIND, "item": LISTING},
    {"@type": "ListItem", "position": 3, "name": title}]}
  ld = json.dumps(crumbs, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
  colours = "".join(f".x{c}{{color:#{c}}}" for c in sorted(set(re.findall(r"[ \"=]x([0-9a-f]{6})[ \">]", main))))
  text_hash = hashlib.sha1(re.sub(r"<[^>]+>", "", main).encode()).hexdigest()[:16]
  head = (f"<title>{text(' | '.join(x for x in (title, *depts, KIND, date) if x))}</title>"
          f"<meta name=description content={attr(about)}>"
          + ("<meta name=robots content=noindex>" if thin(main) else "") +
          f'<link rel=canonical href="{me}"><meta property=og:type content=article><meta property=og:url content="{me}">'
          f'<meta property=og:image content="{SITE}/t/{name}.webp"><meta property=og:image:alt content={attr(title)}>'
          f'<meta name=twitter:image content="{SITE}/t/{name}.webp"><meta property=og:locale content=mr_IN>'
          "<meta property=og:site_name content=Orgpedia><meta name=twitter:card content=summary>"
          f"<meta name=text-hash content={text_hash}><script type=application/ld+json>{ld}</script><link rel=stylesheet href=gr.css>"
          + (f"<style>{colours}</style>" if colours else ""))
  facts = (f'<link itemprop=url href="{me}">' + (f"<link itemprop=sameAs href={attr(archive)}>" if archive else "")
           + "<meta itemprop=inLanguage content=mr>" + (f"<meta itemprop=legislationDate content={date}>" if date else "")
           + f'<meta itemprop=legislationType content="{KIND}">'
           '<meta itemprop=legislationJurisdiction content="Maharashtra, India">'
           f"<link itemprop=legislationLegalValue href={s}UnofficialLegalValue>"
           + f'<link itemprop=thumbnailUrl href="{SITE}/t/{name}.webp"><meta itemprop=identifier content="{name}">'
           + f"<span itemprop=legislationPassedBy itemscope itemtype={s}GovernmentOrganization>"
             f"<meta itemprop=name content={attr(CABINET)}></span>"
           + (f"<span itemprop=workExample itemscope itemtype={s}Legislation><link itemprop=url href={attr(pdf)}>"
              "<meta itemprop=encodingFormat content=application/pdf>"
              f"<link itemprop=legislationLegalValue href={s}OfficialLegalValue></span>" if pdf else "")
           + "".join(f"<span itemprop=legislationResponsible itemscope itemtype={s}GovernmentOrganization>"
                     f"<meta itemprop=name content={attr(x)}></span>" for x in depts if not by_us["departments"]))
  top = (f'<header id=o><nav id=bc aria-label="{KIND}"><a href="{SEARCH}" translate=no>महाशोध</a>'
         f'<a href="{LISTING}" rel=noopener>{KIND}</a></nav><h1 itemprop=name>{text(title)}</h1>{facts}'
         f"<button id=fb type=button aria-controls=f aria-expanded=false>माहिती ▾</button>{link('', 'PDF ↗')}</header>")
  rows = [("दिनांक", f"<time datetime={date}>{dated}</time>" if date else ""),
          ("विषय", text(title) + note if by_us["subject"] else ""),
          ("विषय (इंग्रजी)", f"<span lang=en itemprop=alternateName>{text(en)}</span>" if en else ""),
          ("विभाग", "<br>".join(map(text, depts)) + (note if by_us["departments"] else "")),
          ("मंत्रिमंडळ बैठक क्र.", str(number) if number else ""),
          ("प्रकार", f"<span class=k>{KIND}</span>"),
          ("मूळ PDF मधील पाने", str(d["pages"][0]) if d["pages"][0] == d["pages"][1] else f"{d['pages'][0]}–{d['pages'][1]}"),
          ("संग्रहित प्रत", f"<a href={attr(archive)} rel=noopener>archive.org ↗</a>" if archive else ""),
          ("सांकेतांक", name)]
  card = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v)
  return ('<!doctype html><html lang=mr><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
          f"{head}</head>\n<body itemscope itemtype={s}Legislation data-pdf={attr(pdf)}>{top}<aside id=f hidden><dl>{card}</dl>"
          f"{link(' class=pdf', 'मूळ PDF ↗')}</aside><main data-clarity-mask=true>\n{main}\n</main>\n"
          '<script src="gr.js" defer></script>\n</body></html>\n')


def picture(pdf: Any, n: int) -> Image.Image:
  """Page n drawn at twice the width and made smaller, so thin strokes stay clear (as mahdept thumbnails draws page 1)."""
  sheet = pdf[n - 1]
  w, h = sheet.get_size()
  img = sheet.render(scale=2 * WIDTH / w, grayscale=True).to_pil().convert("L")
  return img.resize((WIDTH, max(1, round(h * WIDTH / w))), Image.Resampling.LANCZOS)


def _put(path: Path, data: bytes) -> bool:
  if path.exists() and path.read_bytes() == data:
    return False
  tmp = path.with_name(path.name + ".part")
  tmp.write_bytes(data)
  tmp.replace(path)
  return True


def plain(title: str, head: str, main: str) -> str:
  """index.html and 404.html; a 404 is shown at any address, so its links are from the root."""
  return ('<!doctype html><html lang=mr><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
          f"<title>{title}</title>{head}<link rel=stylesheet href=/gr.css></head>\n<body><main class=s>\n{main}\n</main>\n"
          '<script src="/gr.js" defer></script>\n</body></html>\n')


def around(target: Path, changed: set[str], bare: set[str], names: set[str]) -> None:
  """What the site has beside the pages. The day a page's text last changed is kept in the sitemap itself."""
  old = target / "sitemap.xml"
  was = dict(re.findall(r"/([^/<]+)\.html</loc><lastmod>([\d-]+)<", old.read_text())) if old.exists() else {}
  key = lambda n: (n[4:8], n[2:4], n[:2], n)  # by date: a record's key starts with it, day first
  rows = [(n, TODAY if n in changed else was.get(n, TODAY), f"t/{n}.webp" if (target / "t" / f"{n}.webp").exists() else "")
          for n in sorted(names - bare, key=key)]
  _put(old, sitemap(NAME, rows).encode())
  _put(target / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n".encode())
  _put(target / "CNAME", (SITE.removeprefix("https://") + "\n").encode())
  _put(target / ".nojekyll", b"")
  _put(target / "index.html", plain(
    f"{KIND} | महाशोध", f'<link rel=canonical href="{SEARCH}"><meta http-equiv=refresh content="0;url={SEARCH}">',
    f'<h1>{KIND}</h1>\n<p><a href="{SEARCH}">महाशोध</a></p>').encode())
  _put(target / "404.html", plain(
    f"हे पान येथे नाही | {KIND}", "<meta name=robots content=noindex>",
    f"<h1>हे पान येथे नाही</h1>\n<p>पत्ता चुकीचा असू शकतो किंवा हे पान काढले गेले असू शकते.</p><p lang=en>This page is not here: "
    "the address may be wrong, or the page may have been removed.</p>"
    f'<p><a href="{SEARCH}">महाशोध</a> · <a href="{LISTING}" rel=noopener>maharashtra.gov.in</a></p>').encode())


def headings(main: str, wrong: str) -> str:
  """The page's headings with what OCR misread put right ("read>printed|read>printed", subjects.tsv)."""
  for pair in filter(None, wrong.split("|")):
    read, printed = pair.split(">")
    main = re.sub(r"<h2\b[^>]*>.*?</h2>", lambda m: m[0].replace(read, printed), main, flags=re.S)
  return main


def make_file(args: tuple[Path, Path, Optional[Path], str]) -> tuple[list[str], set[str], set[str], Counter[str]]:
  """The pages and the pictures of one PDF's decisions: their names, those whose text changed, those with hardly any, and
  what was done."""
  source, target, pdf_path, archive = args
  data = zstandard.ZstdDecompressor().stream_reader(source.open("rb")).read()
  record = extract(GovFile.model_validate_json(data), source.name)
  names, changed, bare, n, drawn = [], set(), set(), Counter(), {}
  pdf = pdfium.PdfDocument(pdf_path) if pdf_path else None
  inks = {i + 1: ink(pdf[i]) for i in range(len(pdf))} if pdf else {}
  file = GovFile.model_validate_json(data)
  blocks = {d.id: without_running(file, d.id, d.block_ids) for d in file.documents}
  for d in record["decisions"]:
    if not d["id"]:
      n["only in the index, no page"] += 1
      continue
    name = d["id"].removeprefix("MAHCABDEC_")
    main, first = body(GovFile.model_validate_json(data), blocks[d["id"]], inks)
    fixes = [r["heading"] for (k, _), r in corrected().items() if k == name and d["subject"] in (r["subject"], r["subject_mr"])]
    main = headings(main, "|".join(fixes))
    names.append(name)
    n["pages"] += 1
    made, at = page(name, d, record, main, first, archive).encode(), target / f"{name}.html"
    if not at.exists() or words(at.read_bytes()) != words(made):
      changed.add(name)
    if thin(main):
      bare.add(name)
    n["pages written"] += _put(at, made)
    out = target / "t" / f"{name}.webp"
    if pdf is None:
      n["no PDF, no picture"] += 1
      continue
    if first not in drawn:
      tmp = target / "t" / f"{name}.tmp"
      picture(pdf, first).save(tmp, "WEBP", quality=QUALITY, method=6)
      drawn[first] = tmp.read_bytes()
      tmp.unlink()
    n["pictures"] += 1
    n["pictures written"] += _put(out, drawn[first])
  return names, changed, bare, n


def make(source: Path, target: Path, pdfs: Path, infos: Path, jobs: int) -> int:
  (target / "t").mkdir(parents=True, exist_ok=True)
  style = (Path(gr_pages.__file__).parent / "gr.css").read_text(encoding="utf-8")
  # its own words for a printed page name the GRs' site
  style = style.replace("मूळ शासन निर्णय (PDF) डाउनलोड करा: gr.maharashtra.gov.in", "मूळ PDF डाउनलोड करा: maharashtra.gov.in")
  _put(target / "gr.css", (style + OURS).encode())
  _put(target / "gr.js", (Path(gr_pages.__file__).parent / "gr.js").read_bytes())
  where = {p.stem: p for p in pdfs.glob("*/*.pdf")}
  # the PDF's copy at archive.org: its item there, else the Wayback Machine's copy
  archived = {}
  for path in sorted((infos / "waybackinfos").glob("*.jsonl")):
    for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
      if r.get("status") == "success" and r.get("url"):
        archived[r["record_key"]] = r["url"]
  for path in sorted((infos / "archiveinfos").glob("*.jsonl")):
    for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
      if r.get("status") == "success" and r.get("identifier"):
        archived[r["record_key"]] = f"https://archive.org/details/{r['identifier']}"
  work = [(p, target, where.get(k), archived.get(k, "")) for p in sorted(source.glob(f"*{SUFFIX}"))
          for k in [p.name.removesuffix(SUFFIX)]]
  names, changed, bare, total = set(), set(), set(), Counter()
  with ProcessPoolExecutor(jobs) as pool:
    for got, new, empty, n in pool.map(make_file, work, chunksize=4):
      names.update(got)
      changed |= new
      bare |= empty
      total.update(n)
  if work:  # only this program's own pages, whose decision is no more
    for p in [*target.glob("*_[0-9]*.html"), *target.glob("t/*_[0-9]*.webp")]:
      if p.stem not in names:
        p.unlink()
        total["removed"] += 1
    around(target, changed, bare, names)
  print("pages: " + ", ".join(f"{v:,} {k}" for k, v in total.items()))
  return 0 if work else 1
