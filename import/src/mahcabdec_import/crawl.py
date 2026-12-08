"""``make crawl``: the cabinet decisions' listing, page after page, in English then in Marathi.

For each language: the language set in the site's session (``/HeaderMain/ChangeCurrentCulture/<n>``), then page 1
of the listing, then the ``>`` link, page after page. A random pause of 1 to 4 seconds before every request. Every
page is saved as fetched (``import/crawl/<run_id>/<lang>/page-NNN.html``) before it is parsed; its rows go to
``<lang>/rows.jsonl``. The run is described in ``run.json``. ``<run_id>`` is ``<YYYY-MM-DD>T<HHMM>-crawl``.

A language stops at the first of:

1. the last page (no ``>``);
2. a page whose first decision is the previous page's (past the end the site repeats its last page);
3. a page whose every decision is older than the window (``--since`` or ``--days``);
4. ``stop_known`` pages in a row with no decision new to that language (not with ``--full``);
5. ``--max-pages``, or the time budget;
6. a page that fails, or that comes in the other language: the run is marked incomplete; ``register`` still takes
   what was read.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from mahcabdec_import.lib.http import Client, publisher_client
from mahcabdec_import.lib.infos import InfoStore
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.lib.settings import culture_url, listing_url
from mahcabdec_import.parse import parse_listing

LANGUAGES = ("en", "mr")


def new_run_id(job: str = "crawl") -> str:
    return f"{datetime.now(timezone.utc):%Y-%m-%dT%H%M}-{job}"


def known_urls(paths: Paths) -> dict[str, set[str]]:
    """The URLs already registered with a title in each language."""
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos",))
    known = {lang: set() for lang in LANGUAGES}
    for row in store.rows["urlinfos"].values():
        for lang in LANGUAGES:
            if row.get(f"title_{lang}"):
                known[lang].add(row["source_url"])
    return known


def _append_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def crawl_language(client: Client, settings: dict, lang: str, out_dir: Path, known: set[str], run_id: str,
                   full: bool, since: str, max_pages: int, deadline: float | None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {"pages": 0, "rows": 0, "new": 0, "complete": False, "stopped": ""}
    switched = client.get(culture_url(settings, lang))
    if switched.status is None or switched.status >= 400:
        summary["stopped"] = f"the language could not be set: {switched.error}"
        return summary
    stop_known = 0 if full else int(settings["crawl"].get("stop_known") or 0)
    max_pages = max_pages or int(settings["crawl"].get("max_pages") or 0)
    url, page, known_streak, previous_first = listing_url(settings), 1, 0, None
    crawl_date = datetime.now(timezone.utc).date().isoformat()
    while True:
        response = client.get(url)
        if not response.ok:
            summary["stopped"] = f"page {page} failed: {response.error or response.status}"
            break
        fetched_at_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # import.md 1.1 §I4a
        (out_dir / f"page-{page:03d}.html").write_bytes(response.body)
        parsed = parse_listing(response.body, url)
        if parsed["language"] != lang:
            summary["stopped"] = f"page {page} came in {parsed['language']!r}, not {lang!r}"
            break
        rows = parsed["rows"]
        if not rows:
            summary["stopped"], summary["complete"] = f"page {page} has no rows", True
            break
        if rows[0]["source_url"] == previous_first:
            summary["stopped"], summary["complete"] = f"page {page} repeats page {page - 1}", True
            break
        previous_first = rows[0]["source_url"]
        for row in rows:
            row.update(language=lang, page=page, page_url=url, run_id=run_id, crawl_date=crawl_date,
                       fetched_at_utc=fetched_at_utc)
        _append_jsonl(out_dir / "rows.jsonl", rows)
        new = sum(1 for row in rows if row["source_url"] not in known)
        summary["pages"], summary["rows"], summary["new"] = page, summary["rows"] + len(rows), summary["new"] + new
        print(f"crawl {lang} page {page}: {len(rows)} rows, {new} new", flush=True)
        known_streak = 0 if new else known_streak + 1
        if not parsed["next_url"]:
            summary["stopped"], summary["complete"] = f"page {page} is the last (no '>')", True
            break
        if since and all(row["listed_date"] and row["listed_date"] < since for row in rows):
            summary["stopped"], summary["complete"] = f"page {page} is all before {since}", True
            break
        if stop_known and known_streak >= stop_known:
            summary["stopped"] = f"{known_streak} pages in a row with nothing new"
            summary["complete"] = True  # complete for what it is meant to do: nothing new was left
            break
        if max_pages and page >= max_pages:
            summary["stopped"] = f"--max-pages {max_pages}"
            break
        if deadline is not None and time.monotonic() > deadline:
            summary["stopped"] = "budget spent"
            break
        url, page = parsed["next_url"], page + 1
    return summary


def run(settings: dict, paths: Paths, languages=LANGUAGES, full: bool = False, since: str = "",
        max_pages: int = 0, budget_seconds: float = 0, client: Client | None = None) -> Counter:
    run_id = new_run_id()
    run_dir = paths.crawl / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    known = known_urls(paths)
    client = client or publisher_client(settings)
    deadline = time.monotonic() + budget_seconds if budget_seconds else None
    info = {"run_id": run_id, "started_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "full": full, "since": since, "listing": listing_url(settings), "languages": {}}
    counts: Counter = Counter()
    for lang in languages:
        summary = crawl_language(client, settings, lang, run_dir / lang, known[lang], run_id, full, since,
                                 max_pages, deadline)
        info["languages"][lang] = summary
        counts[f"{lang} pages"], counts[f"{lang} rows"], counts[f"{lang} new"] = (
            summary["pages"], summary["rows"], summary["new"])
        print(f"crawl {lang}: stopped: {summary['stopped']}", flush=True)
    info["finished_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    info["complete"] = all(s["complete"] for s in info["languages"].values())
    (run_dir / "run.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts["complete" if info["complete"] else "incomplete"] += 1
    print(f"crawl: {run_dir}", flush=True)
    return counts
