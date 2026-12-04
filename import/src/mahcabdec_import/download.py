"""``make download``: the PDFs neither on the dataset nor here, from the site, a try a decision a day
(IMPORT_SPEC.md §I7 rules 1 to 4). Adapted from mahgetNewGRs3's ``download``.

A decision is fetched when it is not on the dataset, has no PDF here, has had fewer tries than
``download_attempts`` (settings.yml; ``--max-attempts`` for one run) and was not tried today. Newest first.

A try: a random pause (``pause_seconds``), the URL as listed; if that fails, one second go after
``second_go_pause_seconds``. Every try counts, whatever its outcome, and a failed decision waits for the next day.
Then a first look at the bytes: 0 bytes is ``empty``, bytes not starting ``%PDF-`` are ``corrupt``; either is a
failed try, kept as ``<record_key>.invalid.pdf`` for archive.org. Otherwise the file is saved as
``<record_key>.pdf`` (through ``.part``) and ``pdfinfo`` decides whether it is valid. Recorded: ``http_status``,
``size``, ``sha1`` (base32), ``last_modified`` and ``etag`` as the server gave them. Infos saved every 50; the run
stops when the site fails ``circuit_breaker`` times in a row.
"""

from __future__ import annotations

import time
from collections import Counter

from mahcabdec_import.lib.hashes import sha1_b32_bytes
from mahcabdec_import.lib.http import Client, publisher_client
from mahcabdec_import.lib.infos import InfoStore, may_try, next_day_utc, now_utc
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.lib.settings import attempts

SAVE_EVERY = 50
SOURCE = "maharashtra.gov.in"


def first_look(content: bytes) -> str:
    """'empty', 'corrupt', or '' (a PDF by its first bytes; pdfinfo decides whether it is valid)."""
    if len(content) == 0:
        return "empty"
    if content[:5] != b"%PDF-":
        return "corrupt"
    return ""


def select(store: InfoStore, paths: Paths, since: str, limit: int, now: str | None = None) -> list[str]:
    now = now or now_utc()
    chosen = []
    for key, url in store.rows["urlinfos"].items():
        if (url.get("listed_date") or "") < since:
            continue
        if store.get("hfinfos", key)["status"] == "success":
            continue
        dl = store.get("downloadinfos", key)
        if dl["status"] == "success" and paths.pdf(url["listed_date"], key).exists():
            continue
        if not may_try(dl, limit, now):
            continue
        chosen.append(key)
    chosen.sort(key=lambda k: (store.get("urlinfos", k)["listed_date"], k), reverse=True)
    return chosen


def run(paths: Paths, settings: dict, since: str = "", max_records: int = 0, budget_seconds: float = 0,
        max_attempts: int = 0, dry_run: bool = False, client: Client | None = None, sleep=time.sleep) -> Counter:
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos", "downloadinfos", "hfinfos"))
    limit = attempts(settings, "download", max_attempts)
    keys = select(store, paths, since, limit)
    if max_records:
        keys = keys[:max_records]
    counts: Counter = Counter(selected=len(keys))
    print(f"download: {len(keys)} decisions{f' from {since}' if since else ''}, newest first, "
          f"fewer than {limit} tries", flush=True)
    if dry_run or not keys:
        return counts

    client = client or publisher_client(settings)
    deadline = time.monotonic() + budget_seconds if budget_seconds else None
    failures_in_a_row = 0
    for done, key in enumerate(keys, 1):
        if deadline is not None and time.monotonic() > deadline:
            counts["left for the next run (budget spent)"] = len(keys) - done + 1
            break
        url = store.get("urlinfos", key)
        dl = store.get("downloadinfos", key)

        response = client.get(url["source_url"], accept="application/pdf,*/*")
        if not response.ok:
            sleep(settings["second_go_pause_seconds"])
            response = client.get(url["source_url"], accept="application/pdf,*/*")

        ts = now_utc()
        dl.update(attempts=dl.get("attempts", 0) + 1, http_status=response.status, url_fetched=url["source_url"],
                  next_attempt_after_utc=None, updated_at_utc=ts, source=SOURCE)
        dl.pop("sha256", None)
        content = response.body if response.ok else None
        problem = first_look(content) if content is not None else ""
        if content is not None:
            dl.update(size=len(content), sha1=sha1_b32_bytes(content), downloaded_at_utc=ts,
                      last_modified=response.headers.get("last-modified", ""), etag=response.headers.get("etag", ""))
            target = (paths.invalid_pdf if problem else paths.pdf)(url["listed_date"], key)
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            part.write_bytes(content)
            part.replace(target)
        if content is not None and not problem:
            dl.update(status="success", error="", pdf_check=None)
            counts["downloaded"] += 1
            failures_in_a_row = 0
            outcome = f"ok {len(content) // 1024} KB"
        else:
            error = problem or response.error or f"http {response.status}"
            if problem:
                dl["pdf_check"] = problem
            dl.update(status="failed", error=error, next_attempt_after_utc=next_day_utc())
            counts["failed"] += 1
            counts[f"failed: {error[:40]}"] += 1
            failures_in_a_row = 0 if response.status in (200, 404) else failures_in_a_row + 1
            outcome = f"failed: {error}"
        store.put("downloadinfos", dl)
        print(f"[{done}/{len(keys)}] {url['listed_date']} {key}: {outcome} (try {dl['attempts']} of {limit})",
              flush=True)
        if done % SAVE_EVERY == 0:
            store.save()
        if failures_in_a_row >= settings["circuit_breaker"]:
            counts["stopped: the site failed in a row"] += 1
            print(f"download: the site failed {failures_in_a_row} times in a row; stopping (run again later)",
                  flush=True)
            break
    counts["files written"] = store.save()
    return counts
