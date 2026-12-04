"""``make pdfinfo``: a quick, approximate picture of each PDF, and the check before the push (IMPORT_SPEC.md §I7
rule 4). The measuring is mahgetNewGRs3's ``pdfinfo`` as it is (its SPEC.md §6.1); the program around it reads this
repository's paths.

Read with pypdfium2 only. For every PDF downloaded here and not yet measured in the current shape: pages, words,
pages with images, pages whose images cover at least half the page, and the fonts that have words with their words
by script. A PDF with no pages is ``empty``; one that does not open, or breaks while read, is ``corrupt``: its
pdfinfo and its download become ``failed``, and the file is renamed ``<record_key>.invalid.pdf``, kept for
archive.org and never pushed to the dataset. A good one gets ``pdf_check: valid`` in downloadinfos.
"""

from __future__ import annotations

import ctypes
import time
import unicodedata
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from mahcabdec_import.lib.infos import InfoStore, next_day_utc, now_utc
from mahcabdec_import.lib.paths import Paths

SAVE_EVERY = 50
LARGE_IMAGE_SHARE = 0.5
SHAPE_FIELDS = ("page_count", "word_count", "pages_with_images", "pages_with_large_images", "fonts")


class PdfProblem(Exception):
    """The file is not a usable PDF: ``kind`` is ``empty`` or ``corrupt``."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind
        self.detail = detail


# -- scripts

def _char_script(ch: str) -> str | None:
    """The Unicode script of a letter or mark, from its name ('DEVANAGARI LETTER KA' → 'Devanagari'); else None."""
    if not (ch.isalpha() or unicodedata.category(ch).startswith("M")):
        return None
    name = unicodedata.name(ch, "")
    return name.split(" ", 1)[0].title() if name else None


def word_script(word: str) -> str:
    scripts = Counter(s for s in map(_char_script, word) if s)
    return scripts.most_common(1)[0][0] if scripts else "Other"


# -- fonts

def _font_name(font) -> str:
    size = raw.FPDFFont_GetBaseFontName(font, None, 0)
    if size <= 1:
        return ""
    buffer = ctypes.create_string_buffer(size)
    raw.FPDFFont_GetBaseFontName(font, buffer, size)
    return buffer.value.decode("utf-8", "replace")


# -- measuring

def _page_images(page, width_height: tuple[float, float], bbox: tuple[float, float, float, float]) -> tuple[bool, bool]:
    left, bottom, right, top = bbox
    page_area = max((right - left) * (top - bottom), 1e-9)
    covered, any_image = 0.0, False
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=15):
        any_image = True
        l, b, r, t = obj.get_bounds()
        covered += max(0.0, min(r, right) - max(l, left)) * max(0.0, min(t, top) - max(b, bottom))
    return any_image, covered >= LARGE_IMAGE_SHARE * page_area


def _page_words(textpage, fonts: dict[str, dict], font_names: dict[int, str]) -> int:
    count = textpage.count_chars()
    words = 0
    word: list[str] = []
    word_font = ""

    def flush() -> None:
        nonlocal words, word, word_font
        if word:
            words += 1
            if word_font:
                entry = fonts.setdefault(word_font, {"name": word_font, "word_count": 0, "script_word_counts": Counter()})
                entry["word_count"] += 1
                entry["script_word_counts"][word_script("".join(word))] += 1
        word, word_font = [], ""

    for index in range(count):
        code = raw.FPDFText_GetUnicode(textpage, index)
        ch = chr(code) if 0 < code < 0x110000 else " "
        if ch.isspace() or ch in "￾￿":
            flush()
            continue
        if not word:
            obj = raw.FPDFText_GetTextObject(textpage, index)
            font = raw.FPDFTextObj_GetFont(obj) if obj else None
            if font:
                key = ctypes.cast(font, ctypes.c_void_p).value or 0
                if key not in font_names:
                    font_names[key] = _font_name(font)
                word_font = font_names[key]
        word.append(ch)
    flush()
    return words


def measure(path: Path) -> dict:
    """The pdfinfo fields of one PDF (§6.1); raises PdfProblem for an empty or corrupt file."""
    if path.stat().st_size == 0:
        raise PdfProblem("empty", "0 bytes")
    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:
        if getattr(exc, "err_code", None) == 0:  # parsed without error, nothing to load: a PDF with no pages
            raise PdfProblem("empty", "no pages") from exc
        raise PdfProblem("corrupt", f"does not open: {exc}") from exc
    try:
        page_count = len(pdf)
        if page_count == 0:
            raise PdfProblem("empty", "no pages")
        fonts: dict[str, dict] = {}
        font_names: dict[int, str] = {}
        word_count = pages_with_images = pages_with_large_images = 0
        for index in range(page_count):
            page = pdf[index]
            try:
                has_image, large = _page_images(page, page.get_size(), page.get_bbox())
                pages_with_images += has_image
                pages_with_large_images += large
                textpage = page.get_textpage()
                try:
                    word_count += _page_words(textpage, fonts, font_names)
                finally:
                    textpage.close()
            finally:
                page.close()
    except PdfProblem:
        raise
    except Exception as exc:  # pdfium failing on a page: the file is broken
        raise PdfProblem("corrupt", f"breaks while read: {type(exc).__name__}: {exc}") from exc
    finally:
        pdf.close()
    font_list = sorted(fonts.values(), key=lambda f: (-f["word_count"], f["name"]))
    for entry in font_list:
        entry["script_word_counts"] = dict(entry["script_word_counts"].most_common())
    return {
        "page_count": page_count,
        "word_count": word_count,
        "pages_with_images": pages_with_images,
        "pages_with_large_images": pages_with_large_images,
        "fonts": font_list,
    }


# -- the program

def needs_measuring(pdf: dict | None, dl: dict) -> bool:
    if pdf is None or pdf.get("status") != "success" or any(f not in pdf for f in SHAPE_FIELDS):
        return True
    return (dl.get("downloaded_at_utc") or "") > (pdf.get("updated_at_utc") or "")


def run(paths: Paths, since: str = "", max_records: int = 0, budget_seconds: float = 0, force: bool = False) -> Counter:
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos", "downloadinfos", "pdfinfos", "hfinfos"))
    keys = []
    for key, url in store.rows["urlinfos"].items():
        if since and (url.get("listed_date") or "") < since:
            continue
        dl = store.get("downloadinfos", key)
        if dl["status"] != "success" or store.get("hfinfos", key)["status"] == "success":
            continue
        if not paths.pdf(url["listed_date"], key).exists():
            continue
        if force or needs_measuring(store.get("pdfinfos", key), dl):
            keys.append(key)
    keys.sort(key=lambda k: (store.get("urlinfos", k)["listed_date"], k), reverse=True)
    if max_records:
        keys = keys[:max_records]
    counts: Counter = Counter(selected=len(keys))
    print(f"pdfinfo: {len(keys)} PDFs to measure", flush=True)
    deadline = time.monotonic() + budget_seconds if budget_seconds else None
    for done, key in enumerate(keys, 1):
        if deadline is not None and time.monotonic() > deadline:
            counts["left for the next run (budget spent)"] = len(keys) - done + 1
            break
        url = store.get("urlinfos", key)
        path = paths.pdf(url["listed_date"], key)
        dl = store.get("downloadinfos", key)
        ts = now_utc()
        try:
            fields = measure(path)
        except PdfProblem as problem:
            store.put("pdfinfos", {"record_key": key, "status": "failed", "error": str(problem), "updated_at_utc": ts})
            dl.update(status="failed", error=problem.kind, pdf_check=problem.kind, updated_at_utc=ts,
                      next_attempt_after_utc=next_day_utc())  # a failed try: downloaded again tomorrow
            store.put("downloadinfos", dl)
            path.replace(paths.invalid_pdf(url["listed_date"], key))
            counts[f"invalid: {problem.kind}"] += 1
            print(f"[{done}/{len(keys)}] {key}: {problem}", flush=True)
        else:
            store.put("pdfinfos", {"record_key": key, "status": "success", "error": "", "updated_at_utc": ts, **fields})
            if dl.get("pdf_check") != "valid":
                dl.update(pdf_check="valid", updated_at_utc=ts)
                store.put("downloadinfos", dl)
            counts["valid"] += 1
        if done % SAVE_EVERY == 0:
            store.save()
    counts["files written"] = store.save()
    return counts
