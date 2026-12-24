"""``make push_archive``: an archive.org item for every decision whose valid file is to hand; archiveinfos
(import.md 1.1 §I6, §I7 rule 4, §I7b). ``make archive_metadata``: only the items' details written again.

Nothing is done while ``archive.enabled`` is false. The item is ``<identifier_prefix><record_key>``
(``in.gov.maharashtra.cabinet.25112026-1``), holding the file as ``<record_key>.<ext>`` and the decision's metadata: titles in both languages, date, meeting numbers, the source URL,
``pdf_check``, the Wayback URL when waybackinfo has one, and its subjects: Cabinet Decisions (in English and
Marathi), Maharashtra, and the ministry of the meeting's day with its chief minister (``MINISTRIES``).

**Until archive.org makes our collection** (settings.yml ``archive.collection`` is null), items go to
``default_collection`` and at most ``max_items_without_collection`` (55) are made, newest first; then the run stops
and says so. Once ``collection`` is set, new items go there, and the items made before are moved into it.

For each decision, fewer than ``archive_attempts`` tries and not tried today:

1. **An item of ours that lacks something** the infos now have: the Wayback URL; the collection, once set; its
   subjects, when ``MINISTRIES`` or ``subjects()`` change; the
   ``pdf_check`` of its file (items made before it was recorded); or **a good PDF in place of an empty or corrupt
   one** (uploaded into the same item under the same name; ``pdf_replaced_at_utc``).
2. **No item yet:** looked up first (an item that exists is only recorded, ``found_existing: true``, and not counted
   against the 55); otherwise made from the valid file, read here, else from the dataset's local copy (brought from
   the dataset by ``make push_archive`` first; never from the site again). A decision whose download is empty or
   corrupt gets no item: archiveinfo ``skipped``, until a valid file comes. A file archive.org refuses ("Uploaded
   content is unacceptable") is ``rejected``, final, and listed by ``make check``.

A try is one call that changes archive.org; a failed one waits for the next day. ``attempts`` counts the tries of
the work at hand and starts again from 0 once it is done, so a later change (the Wayback URL, a good PDF) has its
own tries.
"""

from __future__ import annotations

import bisect
import os
import random
import time
from collections import Counter
from pathlib import Path

from mahcabdec_import.lib.filecheck import ext_of
from mahcabdec_import.lib.hashes import sha1_b32_file
from mahcabdec_import.lib.infos import InfoStore, may_try, next_day_utc, now_utc
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.lib.settings import attempts

INVALID = ("empty", "corrupt")


class IAClient:
    """The few archive.org calls used, through the ``internetarchive`` library."""

    def __init__(self, access: str, secret: str):
        import internetarchive

        self.session = internetarchive.get_session(config={"s3": {"access": access, "secret": secret}})

    def exists(self, identifier: str) -> bool:
        return bool(self.session.get_item(identifier).exists)

    def upload(self, identifier: str, path: Path, name: str, metadata: dict) -> None:
        item = self.session.get_item(identifier)
        responses = item.upload({name: str(path)}, metadata=metadata, retries=3, retries_sleep=30,
                                validate_identifier=True)
        bad = [r for r in responses if getattr(r, "status_code", 200) != 200]
        if bad:
            raise RuntimeError(f"upload: http {bad[0].status_code} {bad[0].text[:120]}")

    def modify(self, identifier: str, metadata: dict) -> None:
        response = self.session.get_item(identifier).modify_metadata(metadata)
        if getattr(response, "status_code", 200) != 200:
            raise RuntimeError(f"metadata: http {response.status_code} {response.text[:120]}")


def identifier(settings: dict, key: str) -> str:
    return settings["archive"]["identifier_prefix"] + key


def target_collection(settings: dict) -> str:
    return settings["archive"].get("collection") or settings["archive"]["default_collection"]


# The governments of Maharashtra, by the day each was sworn in (checked December 8, 2026; Wikipedia's names, with
# the chief minister's full name: "Third Devendra Fadnavis ministry" for its "Third Fadnavis ministry").
# A government holds office until the next is sworn in, its caretaker days included. Add a line when a new ministry
# is sworn in; `make archive_metadata` then sets the subjects of the items it changes.
MINISTRIES = (
    ("2008-12-08", "First Ashok Chavan ministry", "Ashok Chavan"),
    ("2009-11-07", "Second Ashok Chavan ministry", "Ashok Chavan"),
    ("2010-11-11", "Prithviraj Chavan ministry", "Prithviraj Chavan"),
    ("2014-09-28", "President's rule", ""),
    ("2014-10-31", "First Devendra Fadnavis ministry", "Devendra Fadnavis"),
    ("2019-11-12", "President's rule", ""),
    ("2019-11-23", "Second Devendra Fadnavis ministry", "Devendra Fadnavis"),
    ("2019-11-28", "Uddhav Thackeray ministry", "Uddhav Thackeray"),
    ("2022-06-30", "Eknath Shinde ministry", "Eknath Shinde"),
    ("2024-12-05", "Third Devendra Fadnavis ministry", "Devendra Fadnavis"),
)
_MINISTRY_STARTS = [start for start, _, _ in MINISTRIES]


def ministry_of(day: str) -> tuple[str, str] | None:
    """(the ministry, its chief minister) in office on a day 'YYYY-MM-DD'; None before the table."""
    i = bisect.bisect_right(_MINISTRY_STARTS, day or "") - 1
    return MINISTRIES[i][1:] if i >= 0 else None


def subjects(url: dict) -> list[str]:
    """The item's subjects: the listing's name in both languages, the state, and the ministry of the meeting's
    day (the Subject's date, else the listed date) with its chief minister."""
    out = ["Cabinet Decisions", "मंत्रिमंडळ निर्णय", "Maharashtra"]
    found = ministry_of(url.get("title_date") or url["record_date"])
    if found:
        out.extend(name for name in found if name)
    return out


def metadata(settings: dict, url: dict, wayback_url: str | None, pdf_check: str) -> dict:
    pub = settings["publisher"]
    title = url.get("title_en") or url.get("title_mr") or f"{pub['name_en']} {url['record_date']}"
    lines = [t for t in (url.get("title_en"), url.get("title_mr")) if t]
    lines.append(f"Published by the Government of Maharashtra on maharashtra.gov.in ({pub['name_en']}).")
    lines.append(f"Source: {url['source_url']}")
    if wayback_url:
        lines.append(f"Wayback Machine: {wayback_url}")
    if pdf_check in INVALID:
        lines.append(f"The file is as the site served it: {pdf_check}, not a readable PDF.")
    meta = {
        "mediatype": "texts",
        "collection": target_collection(settings),
        "title": title,
        "date": url["record_date"],
        "creator": "Government of Maharashtra",
        "subject": subjects(url),
        "description": "<br>".join(lines),
        "source": url["source_url"],
        "record_key": url["record_key"],
        "pdf_check": pdf_check,
    }
    if url.get("title_mr"):
        meta["title_mr"] = url["title_mr"]
    if url.get("meeting_nos"):
        meta["meeting_no"] = ", ".join(str(n) for n in url["meeting_nos"])
    if wayback_url:
        meta["wayback_url"] = wayback_url
    return meta


def file_here(paths: Paths, url: dict, dl: dict) -> tuple[Path | None, str]:
    """The valid file to put on archive.org: here, else in the dataset's local copy (§I7b); (None, '') if neither."""
    if dl.get("pdf_check") != "valid":
        return None, ""
    ext = ext_of(dl)
    for valid in (paths.pdf(url["record_date"], url["record_key"], ext=ext),
                  paths.lfs_pdf(url["record_date"], url["record_key"], ext=ext)):
        if valid.exists():
            return valid, "valid"
    return None, ""


def is_refusal(exc: Exception) -> bool:
    """archive.org refusing the file itself, not failing: no try will change it."""
    return "unacceptable" in str(exc).lower()


def needed_from_dataset(paths: Paths, settings: dict, since: str = "") -> list[str]:
    """The dataset's paths of the valid PDFs archive.org still needs that are neither here nor in the dataset's
    local copy (pushed, then removed here; or another machine): ``make push_archive`` fetches them with ``hf download``
    first (import.md §I7b: never from the publisher again). None while no new item may be made."""
    conf = settings["archive"]
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos", "downloadinfos", "hfinfos", "archiveinfos"))
    made = sum(1 for r in store.rows["archiveinfos"].values() if r["status"] == "success" and not r.get("found_existing"))
    room = None if conf.get("collection") else max(int(conf["max_items_without_collection"]) - made, 0)
    needed = []
    if not conf.get("enabled", True):
        return []
    for key, url in sorted(store.rows["urlinfos"].items(), key=lambda kv: kv[1]["record_date"], reverse=True):
        if since and (url.get("record_date") or "") < since:
            continue
        row, dl = store.get("archiveinfos", key), store.get("downloadinfos", key)
        if store.get("hfinfos", key)["status"] != "success" or dl.get("pdf_check") != "valid":
            continue
        if row["status"] == "rejected":
            continue
        replacing = row["status"] == "success" and row.get("pdf_check") in INVALID
        if row["status"] == "success" and not replacing:
            continue
        if file_here(paths, url, dl)[0] is not None:
            continue
        if not replacing:
            if room is not None and len(needed) >= room:
                continue
        needed.append(paths.dataset_pdf(url["record_date"], key, ext=ext_of(dl)))
    return needed


def run(paths: Paths, settings: dict, max_records: int = 0, budget_seconds: float = 0, max_attempts: int = 0,
        dry_run: bool = False, ia=None, sleep=time.sleep, metadata_only: bool = False, since: str = "") -> Counter:
    """``since``: new items only for decisions of that date or later (``daily_archive``: the last days' sources);
    the items to update are updated whatever their date."""
    conf = settings["archive"]
    if not conf.get("enabled", True):
        print("push_archive: archive.enabled is false in settings.yml: nothing done", flush=True)
        return Counter(disabled=1)
    collection = conf.get("collection")
    cap = int(conf["max_items_without_collection"])
    limit = attempts(settings, "archive", max_attempts)
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos", "downloadinfos", "waybackinfos", "archiveinfos"))
    now = now_utc()
    counts: Counter = Counter()

    def wayback_url(key):
        wb = store.get("waybackinfos", key)
        return wb.get("url") if wb["status"] == "success" else None

    def changes(key: str, row: dict) -> tuple[dict, Path | None]:
        """What an item of ours lacks: (metadata changes, a good PDF to put in place of a bad one)."""
        url, dl = store.get("urlinfos", key), store.get("downloadinfos", key)
        path, check = file_here(paths, url, dl)
        change, replace = {}, None
        if check == "valid" and row.get("pdf_check") in INVALID:
            replace = path
        elif check and not row.get("pdf_check") and row.get("sha1") == dl.get("sha1"):
            change["pdf_check"] = check
        wb = wayback_url(key)
        if wb and not row.get("wayback_url_added"):
            change["wayback_url"] = wb
            change["description"] = metadata(settings, url, wb, check or row.get("pdf_check") or "")["description"]
        if collection and row.get("collection") != collection:
            change["collection"] = collection
        if row.get("subject") != subjects(url):
            change["subject"] = subjects(url)
        return change, replace

    updates, new = [], []
    for key in store.rows["urlinfos"]:
        row = store.get("archiveinfos", key)  # no line yet: not_attempted
        if row["status"] == "rejected" or not may_try(row, limit, now):
            continue
        if row["status"] == "success":
            if not row.get("found_existing") and any(changes(key, row)):
                updates.append(key)
            continue
        if metadata_only or (since and (store.get("urlinfos", key)["record_date"] or "") < since):
            continue
        dl = store.get("downloadinfos", key)
        if file_here(paths, store.get("urlinfos", key), dl)[0]:
            new.append(key)
        elif dl.get("pdf_check") in INVALID and row["status"] != "skipped":
            row.update(status="skipped", error=f"the file is {dl['pdf_check']}: nothing uploaded until a valid one "
                                               f"comes", updated_at_utc=now)
            store.put("archiveinfos", row)
            counts["skipped: the download is empty or corrupt"] += 1
    new.sort(key=lambda k: (store.get("urlinfos", k)["record_date"], k), reverse=True)
    made = sum(1 for r in store.rows["archiveinfos"].values() if r["status"] == "success" and not r.get("found_existing"))
    room = len(new) if collection else max(cap - made, 0)
    if max_records:
        room = min(room, max_records)
    counts.update(items_made_before=made, to_update=len(updates), waiting=len(new), to_make_now=min(room, len(new)))
    print(f"archive: {made} items made so far; {len(updates)} to update; {len(new)} without an item, "
          f"{min(room, len(new))} to make now{'' if collection else f' (at most {cap} before the collection exists)'}",
          flush=True)
    if dry_run or not (updates or new):
        if not dry_run:
            counts["files written"] = store.save()
        return counts

    if ia is None:
        access, secret = os.environ.get("IA_ACCESS_KEY", ""), os.environ.get("IA_SECRET_KEY", "")
        if not (access and secret):
            raise SystemExit("archive: IA_ACCESS_KEY and IA_SECRET_KEY are needed (.env)")
        ia = IAClient(access, secret)
    deadline = time.monotonic() + budget_seconds if budget_seconds else None
    failures_in_a_row = 0

    def pause():
        sleep(random.uniform(*conf["pause_seconds"]))

    def failed(row, exc):
        nonlocal failures_in_a_row
        row.update(attempts=row.get("attempts", 0) + 1, error=f"{type(exc).__name__}: {exc}",
                   next_attempt_after_utc=next_day_utc(), updated_at_utc=now_utc())
        failures_in_a_row += 1

    def done_ok(row, **fields):
        nonlocal failures_in_a_row
        row.update(attempts=0, error="", next_attempt_after_utc=None, updated_at_utc=now_utc(), **fields)
        failures_in_a_row = 0

    for key in updates:
        if failures_in_a_row >= settings["circuit_breaker"]:
            counts["stopped: archive.org failed in a row"] += 1
            break
        row = store.get("archiveinfos", key)
        change, replace = changes(key, row)
        url, dl = store.get("urlinfos", key), store.get("downloadinfos", key)
        pause()
        try:
            if replace is not None:
                ia.upload(row["identifier"], replace, f"{key}.{ext_of(dl)}",
                          metadata(settings, url, wayback_url(key), "valid") | change | {"pdf_check": "valid"})
            elif change:
                ia.modify(row["identifier"], change)
        except Exception as exc:
            failed(row, exc)
            counts["update failed"] += 1
        else:
            ts = now_utc()
            fields = {"metadata_updated_at_utc": ts}
            if replace is not None:
                fields.update(pdf_check="valid", sha1=sha1_b32_file(replace), pdf_replaced_at_utc=ts,
                              wayback_url_added=bool(wayback_url(key)), collection=target_collection(settings))
                counts["bad file replaced by a good PDF"] += 1
            if "pdf_check" in change:
                fields["pdf_check"] = change["pdf_check"]
            if "wayback_url" in change:
                fields["wayback_url_added"] = True
            if "collection" in change:
                fields["collection"] = collection
            if "subject" in change or replace is not None:
                fields["subject"] = subjects(url)
            done_ok(row, **fields)
            counts["updated"] += 1
        store.put("archiveinfos", row)

    for done, key in enumerate(new, 1):
        if room <= 0:
            if not collection:
                counts[f"stopped: {cap} items made; set archive.collection once archive.org has made it"] += 1
                print(f"archive: {cap} items made without a collection; the rest wait for `archive.collection`",
                      flush=True)
            break
        if deadline is not None and time.monotonic() > deadline:
            counts["left for the next run (budget spent)"] += 1
            break
        if failures_in_a_row >= settings["circuit_breaker"]:
            counts["stopped: archive.org failed in a row"] += 1
            break
        url, dl, row = store.get("urlinfos", key), store.get("downloadinfos", key), store.get("archiveinfos", key)
        ident = identifier(settings, key)
        path, check = file_here(paths, url, dl)
        pause()
        try:
            if ia.exists(ident):
                done_ok(row, status="success", identifier=ident, found_existing=True,
                        url=f"https://archive.org/details/{ident}")
                counts["found existing"] += 1
                outcome = "found existing"
            else:
                wb = wayback_url(key)
                pause()
                ia.upload(ident, path, f"{key}.{ext_of(dl)}", metadata(settings, url, wb, check))
                ts = now_utc()
                done_ok(row, status="success", identifier=ident, found_existing=False,
                        url=f"https://archive.org/details/{ident}", collection=target_collection(settings),
                        sha1=sha1_b32_file(path), pdf_check=check, wayback_url_added=bool(wb), uploaded_at_utc=ts,
                        subject=subjects(url))
                room -= 1
                counts["made"] += 1
                if check != "valid":
                    counts[f"made with a file {check}"] += 1
                outcome = f"made ({check})"
        except Exception as exc:
            failed(row, exc)
            if is_refusal(exc):
                row.update(status="rejected", next_attempt_after_utc=None)
                counts["rejected by archive.org (final)"] += 1
            else:
                row["status"] = "failed"
                counts["failed"] += 1
            outcome = f"{row['status']}: {row['error']}"
        store.put("archiveinfos", row)
        print(f"[{done}] {key} {ident}: {outcome}", flush=True)
        if done % 20 == 0:
            store.save()
    counts["files written"] = store.save()
    return counts
