"""``make register`` (a step of ``make crawl``): a crawl's rows into urlinfos, and ``import/pdfs.txt``. It writes
urlinfos only (import.md 1.1 §I3: one writer a kind; no line in another kind means ``not_attempted``).

A decision is its PDF's URL: the English and Marathi rows of one URL are one decision, with ``title_en`` and
``title_mr``. A new URL gets its ``record_key``: ``DDMMYYYY-n``, the listed date and a number from 1 for the
decisions of that date, given oldest first (in the listing's order, bottom up) and never changed. Its
``record_date`` is the listed date when first seen (decision C2), set once: it files the decision, so its files never
move. ``listed_date`` follows the site; a later change is counted. ``first_seen_utc`` and ``last_seen_utc`` are the
times the listing pages that showed it were fetched (§I4a).

``import/pdfs.txt`` lists the decisions to download: ``<YYYY-MM>/<record_key>`` a line, newest first (§I2: the
domain level is left out, the repository has none).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from mahcabdec_import.lib.filecheck import ext_of
from mahcabdec_import.lib.infos import UNKNOWN, InfoStore, now_utc, partition_year
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.parse import title_facts

KEY_RE = re.compile(r"^(\d{8}|unknown)-(\d+)$")


def latest_run(crawl_root: Path) -> Path:
    runs = sorted(p.parent for p in crawl_root.glob("*/run.json"))
    if not runs:
        raise SystemExit(f"no crawl under {crawl_root}: run `make crawl` first")
    return runs[-1]


def read_rows(run_dir: Path) -> dict[str, list[dict]]:
    rows = {}
    for path in sorted(run_dir.glob("*/rows.jsonl")):
        rows[path.parent.name] = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                                  if line.strip()]
    return rows


def key_stem(listed_date: str) -> str:
    if not listed_date:
        return UNKNOWN
    year, month, day = listed_date.split("-")
    return f"{day}{month}{year}"


def seen_at(row: dict) -> str:
    """When the listing page that showed a row was fetched (a crawl before 1.1 kept only its day)."""
    return row.get("fetched_at_utc") or row["crawl_date"]


def next_key(stem: str, taken: set[str]) -> str:
    numbers = [int(m.group(2)) for k in taken if (m := KEY_RE.match(k)) and m.group(1) == stem]
    return f"{stem}-{max(numbers, default=0) + 1}"


def write_pdfs_txt(store: InfoStore, paths: Paths) -> int:
    """The decisions neither on the dataset nor here as a valid PDF, newest first."""
    lines = []
    for key, url in store.rows["urlinfos"].items():
        if store.get("hfinfos", key)["status"] == "success":
            continue
        dl = store.get("downloadinfos", key)
        if dl["status"] == "success" and paths.pdf(url["record_date"], key, ext=ext_of(dl)).exists():
            continue
        lines.append((url["record_date"], key, paths.pdfs_txt_line(url["record_date"], key)))
    lines.sort(reverse=True)
    paths.pdfs_txt.parent.mkdir(parents=True, exist_ok=True)
    paths.pdfs_txt.write_text("".join(f"{line}\n" for _, _, line in lines), encoding="utf-8")
    return len(lines)


def run(paths: Paths, run_id: str | None = None) -> Counter:
    run_dir = paths.crawl / run_id if run_id else latest_run(paths.crawl)
    by_lang = read_rows(run_dir)
    store = InfoStore(paths.infos, paths).load()
    by_url = {row["source_url"]: key for key, row in store.rows["urlinfos"].items()}
    counts: Counter = Counter()
    ts = now_utc()

    merged: dict[str, dict[str, dict]] = {}
    for lang, rows in by_lang.items():
        counts[f"rows {lang}"] = len(rows)
        for row in rows:
            entry = merged.setdefault(row["source_url"], {})
            if lang in entry:
                counts[f"the same URL twice in the {lang} listing"] += 1
                continue
            entry[lang] = row

    def order(url: str):
        row = merged[url].get("en") or merged[url].get("mr")
        return (row["listed_date"] or "", -(row.get("sr_no") or 0))

    for url in sorted(merged, key=order):  # oldest first, so a date's first decision gets -1
        en, mr = merged[url].get("en"), merged[url].get("mr")
        base = en or mr
        if en and mr and en["listed_date"] != mr["listed_date"]:
            counts["listed dates differ between the languages (English kept)"] += 1
        key = by_url.get(url)
        if key is None:
            listed_date = base["listed_date"]
            key = next_key(key_stem(listed_date), set(store.where))
            urlinfo = {
                "record_key": key,
                "source_url": url,
                "file_name": base["file_name"],
                "title_en": en["title"] if en else "",
                "title_mr": mr["title"] if mr else "",
                "listed_date": listed_date,
                **title_facts(en and en["title"], mr and mr["title"]),
                "size_listed": base["size_listed"],
                "record_date": listed_date,
                "listed": True,
                "first_seen_utc": seen_at(base),
                "last_seen_utc": seen_at(base),
                "first_seen_run": base["run_id"],
                "created_at_utc": ts,
                "updated_at_utc": ts,
            }
            store.put("urlinfos", urlinfo, partition_year(listed_date))
            by_url[url] = key
            counts["new decisions"] += 1
            if not listed_date:
                counts["new, with no listed date (filed under unknown)"] += 1
            continue

        urlinfo = dict(store.get("urlinfos", key))
        for lang, row in (("en", en), ("mr", mr)):
            if not row:
                continue
            field = f"title_{lang}"
            if urlinfo.get(field) != row["title"]:
                if urlinfo.get(field):
                    urlinfo.setdefault("titles_before", []).append({field: urlinfo[field],
                                                                     "until": row["crawl_date"]})
                    counts[f"{field} changed"] += 1
                else:
                    counts[f"{field} added"] += 1
                urlinfo[field] = row["title"]
                if not urlinfo.get("title_date") and not urlinfo.get("meeting_nos"):
                    urlinfo.update(title_facts(urlinfo.get("title_en"), urlinfo.get("title_mr")))
        if base["listed_date"] != urlinfo["listed_date"]:
            counts["listed date changed (record_date, key and files kept)"] += 1
            urlinfo["listed_date"] = base["listed_date"]
        if seen_at(base) > (urlinfo.get("last_seen_utc") or ""):
            urlinfo["last_seen_utc"] = seen_at(base)
        urlinfo["listed"] = True
        if urlinfo != store.get("urlinfos", key):
            urlinfo["updated_at_utc"] = ts
            store.put("urlinfos", urlinfo)
            counts["known, updated"] += 1
        else:
            counts["known, unchanged"] += 1

    counts["files written"] = store.save()
    counts["in pdfs.txt"] = write_pdfs_txt(store, paths)
    print(f"register: {run_dir}", flush=True)
    return counts
