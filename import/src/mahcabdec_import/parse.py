"""A listing page read into rows, and the facts a title holds.

The listing (``/Site/ViewPDFList``) is one table, ``#pdflistgrid``: Sr.No, Subject, Date, View, Download,
Size(KB), 15 rows a page, newest first. Its footer links the pages by ``&page=N``; ``>`` is the next page. Past the
last page the site answers with the last page again, so the end is the page without ``>``.

Both languages list the same decisions with the same PDFs; only the subject is translated. The language is told
by the first column's header.
"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

FIRST_HEADER = {"Sr.No": "en", "क्रमांक": "mr"}
NEXT_TEXTS = {">", "›", "»", "&gt;"}
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DATE_RE = re.compile(r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})(?!\d)")
MEETING_RE = re.compile(r"(?:Meeting\s*No|बैठक\s*क्रमांक)[\s._:-]*(\d+(?:\s*(?:-|–|,|&|and|to|व)\s*\d+)*)", re.I)
PATH_SAFE = "/()!$&'*+,;=:@-._~"


def parse_date(text: str | None) -> str:
    """'25/11/2026', '25-11-2026', '25.11.2026' (day first) → '2026-11-25'; anything else → ''."""
    match = DATE_RE.search((text or "").translate(DEVANAGARI_DIGITS))
    return _iso(match) if match else ""


def _iso(match: re.Match) -> str:
    day, month, year = (int(g) for g in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def source_url(page_url: str, href: str) -> str:
    """The PDF's absolute URL, its path percent-encoded one way (spaces as %20), however the page wrote it."""
    parts = urlsplit(urljoin(page_url, href.strip()))
    return urlunsplit((parts.scheme, parts.netloc, quote(unquote(parts.path), safe=PATH_SAFE), parts.query, ""))


def file_name(url: str) -> str:
    return unquote(urlsplit(url).path.rsplit("/", 1)[-1])


def title_facts(title_en: str | None, title_mr: str | None = None) -> dict:
    """The dates and meeting numbers a title gives (the English title first, else the Marathi one)."""
    for title in (title_en, title_mr):
        text = (title or "").translate(DEVANAGARI_DIGITS)
        if not text:
            continue
        dates = [d for d in (_iso(m) for m in DATE_RE.finditer(text)) if d]
        meeting = MEETING_RE.search(text)
        if dates or meeting:
            return {
                "title_date": dates[0] if dates else "",
                "title_date_to": dates[-1] if len(dates) > 1 and dates[-1] != dates[0] else "",
                "meeting_nos": [int(n) for n in re.findall(r"\d+", meeting.group(1))] if meeting else [],
            }
    return {"title_date": "", "title_date_to": "", "meeting_nos": []}


def _text(cell) -> str:
    return re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).strip()


def parse_listing(html: str | bytes, page_url: str) -> dict:
    """{'language': 'en'|'mr'|None, 'rows': [...], 'next_url': str|None, 'problems': [...]}"""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="pdflistgrid")
    result = {"language": None, "rows": [], "next_url": None, "problems": []}
    if table is None:
        result["problems"].append("no #pdflistgrid table")
        return result
    header = table.find("th")
    result["language"] = FIRST_HEADER.get(_text(header)) if header else None
    for position, tr in enumerate(table.select("tbody > tr"), 1):
        cells = tr.find_all("td", recursive=False)
        link = tr.find("a", href=True)
        if len(cells) < 6 or link is None:
            result["problems"].append(f"row {position}: {len(cells)} cells, link {'yes' if link else 'no'}")
            continue
        url = source_url(page_url, link["href"])
        sr = _text(cells[0]).translate(DEVANAGARI_DIGITS)
        result["rows"].append({
            "position": position,
            "sr_no": int(sr) if sr.isdigit() else None,
            "title": _text(cells[1]),
            "listed_date_text": _text(cells[2]),
            "listed_date": parse_date(_text(cells[2])),
            "size_listed": _text(cells[5]),
            "href": link["href"],
            "source_url": url,
            "file_name": file_name(url),
        })
    footer = table.find("tfoot")
    if footer:
        for a in footer.find_all("a", href=True):
            if a.get_text(strip=True) in NEXT_TEXTS:
                result["next_url"] = urljoin(page_url, a["href"])
                break
    return result
