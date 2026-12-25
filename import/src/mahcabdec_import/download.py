"""``make download``: the files neither on the dataset nor here, from the site, a try a decision a day
(import.md 1.1 §I7 rules 1 to 4). Adapted from mahgetNewGRs3's ``download``.

A decision is fetched when it is not on the dataset, has no valid file here, has had fewer tries than
``download_attempts`` (settings.yml; ``--max-attempts`` for one run) and was not tried today. Newest first.

A try: a random pause (``pause_seconds``), the URL as listed, then, on a 404, the same URL with its runs of
spaces made one (the site's own typo: two links of June 2012 have two spaces where the file has one); if that
fails, one second go after ``second_go_pause_seconds``. The URL that answered is kept as ``url_fetched``. Every try counts, whatever its outcome, and a failed decision waits for the next day.
**Each file is checked as it comes** (``lib/filecheck.py``, §I4a): its type from its first bytes, then opened by
type: ``valid``, ``empty`` or ``corrupt``, recorded as ``pdf_check`` with ``format``, ``size`` and ``sha1``
(base32). Only a valid file is kept, as ``<record_key>.<ext>`` (through ``.part``); an empty or corrupt one is not
kept, and is a failed try. Also recorded: ``http_status``, and ``last_modified`` and ``etag`` as the server gave
them. Infos saved every 50; the run stops when the site fails ``circuit_breaker`` times in a row.
"""

from __future__ import annotations

import re
import time
from collections import Counter

from mahcabdec_import.lib.filecheck import check as check_file, ext_of
from mahcabdec_import.lib.hashes import sha1_b32_bytes
from mahcabdec_import.lib.http import Client, publisher_client
from mahcabdec_import.lib.infos import InfoStore, may_try, next_day_utc, now_utc
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.lib.settings import attempts

SAVE_EVERY = 50
SOURCE = "maharashtra.gov.in"
SPACES_RE = re.compile(r"(?:%20){2,}")


def candidate_urls(source_url: str) -> list[str]:
    """The URL as listed, then, if it has runs of spaces, the same URL with each run made one space."""
    single = SPACES_RE.sub("%20", source_url)
    return [source_url] if single == source_url else [source_url, single]


def one_go(client: Client, source_url: str):
    """The URLs in turn, the next only on a 404: (response, the URL that answered)."""
    for candidate in candidate_urls(source_url):
        response = client.get(candidate, accept="application/pdf,*/*")
        if response.status != 404:
            break
    return response, candidate


def select(store: InfoStore, paths: Paths, since: str, limit: int, now: str | None = None) -> list[str]:
    now = now or now_utc()
    chosen = []
    for key, url in store.rows["urlinfos"].items():
        if (url.get("record_date") or "") < since:
            continue
        if store.get("hfinfos", key)["status"] == "success":
            continue
        dl = store.get("downloadinfos", key)
        if dl["status"] == "success" and paths.pdf(url["record_date"], key, ext=ext_of(dl)).exists():
            continue
        if not may_try(dl, limit, now):
            continue
        chosen.append(key)
    chosen.sort(key=lambda k: (store.get("urlinfos", k)["record_date"], k), reverse=True)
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

        response, fetched = one_go(client, url["source_url"])
        if not response.ok:
            sleep(settings["second_go_pause_seconds"])
            response, fetched = one_go(client, url["source_url"])

        ts = now_utc()
        dl.update(attempts=dl.get("attempts", 0) + 1, http_status=response.status, url_fetched=fetched,
                  next_attempt_after_utc=None, updated_at_utc=ts, source=SOURCE)
        dl.pop("sha256", None)
        content = response.body if response.ok else None
        pdf_check, fmt = check_file(content) if content is not None else ("", "")
        if content is not None:
            dl.update(size=len(content), sha1=sha1_b32_bytes(content), downloaded_at_utc=ts, pdf_check=pdf_check,
                      last_modified=response.headers.get("last-modified", ""), etag=response.headers.get("etag", ""))
            dl.pop("format", None)
        if pdf_check == "valid":
            if fmt != "pdf":
                dl["format"] = fmt
            target = paths.pdf(url["record_date"], key, ext=fmt)
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            part.write_bytes(content)
            part.replace(target)
            dl.update(status="success", error="")
            counts["downloaded"] += 1
            if fmt != "pdf":
                counts[f"downloaded: {fmt}"] += 1
            failures_in_a_row = 0
            outcome = f"ok {fmt} {len(content) // 1024} KB"
        else:
            error = pdf_check or response.error or f"http {response.status}"
            dl.update(status="failed", error=error, next_attempt_after_utc=next_day_utc())
            counts["failed"] += 1
            counts[f"failed: {error[:40]}"] += 1
            failures_in_a_row = 0 if response.status in (200, 404) else failures_in_a_row + 1
            outcome = f"failed: {error}"
        store.put("downloadinfos", dl)
        print(f"[{done}/{len(keys)}] {url['record_date']} {key}: {outcome} (try {dl['attempts']} of {limit})",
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
