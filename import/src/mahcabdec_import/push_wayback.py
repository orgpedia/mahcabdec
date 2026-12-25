"""``make push_wayback``: a Wayback Machine copy of every decision's file URL; waybackinfos (import.md 1.1 §I6).

For each decision without a copy, fewer than ``wayback_attempts`` tries (settings.yml) and not tried today, newest
first:

1. **A copy already there** (the CDX index, the newest capture with HTTP 200) is recorded, ``found_existing: true``,
   and not saved again.
2. **Otherwise Save Page Now 2** (needs ``IA_ACCESS_KEY`` and ``IA_SECRET_KEY``): the job's id kept with
   ``status: pending``, polled within the run (up to ``max_wait_minutes``) and by the next run, until ``success``
   or ``failed``; ``job_id`` cleared then. Without the keys only step 1 is done.
3. **A job still pending after ``pending_hours``** (Save Page Now forgets some jobs, and then says ``pending`` for
   ever): the CDX index is asked instead. A capture there is the job's: ``success``. None: the job is taken as
   lost, ``failed``, and asked again the next day (the try it took is already counted).
4. **Save Page Now's limit of active sessions** (too many of our jobs still running): no more are asked for in this
   run, and the decision is not charged a try for it; the run goes on to poll the jobs it has.

A try is a lookup that fails or a Save Page Now request; each counts, and a failed decision waits for the next
day. The Wayback Machine takes the URL, not our file, so a decision is saved whatever its download gave. ``url`` is
the capture's page; its bytes are at the same URL with ``id_`` after the timestamp. ``sha1`` is base32, as the
Wayback Machine gives it.
"""

from __future__ import annotations

import json
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from mahcabdec_import.lib.http import Client
from mahcabdec_import.lib.infos import InfoStore, may_try, next_day_utc, now_utc
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.lib.settings import attempts

CDX = "https://web.archive.org/cdx/search/cdx"
SAVE = "https://web.archive.org/save"
STATUS = "https://web.archive.org/save/status/"
SAVE_EVERY = 20


def snapshot(timestamp: str, original: str, **extra) -> dict:
    when = datetime.strptime(timestamp[:14], "%Y%m%d%H%M%S")
    return {"url": f"https://web.archive.org/web/{timestamp}/{original}",
            "archive_time": when.strftime("%Y-%m-%d %H:%M:%S"), **extra}


def lookup(client: Client, url: str) -> tuple[dict | None, str]:
    """The newest 200 capture of the URL: (fields, '') or (None, '') if none, or (None, error)."""
    query = urlencode({"url": url, "output": "json", "limit": "-1", "filter": "statuscode:200",
                       "fl": "timestamp,original,mimetype,statuscode,digest,length"}, quote_via=quote)
    response = client.get(f"{CDX}?{query}", accept="application/json")
    if not response.ok:
        return None, f"cdx: {response.error or response.status}"
    text = response.text().strip()
    if not text:
        return None, ""
    try:
        rows = json.loads(text)
    except json.JSONDecodeError:
        return None, f"cdx: not JSON ({text[:60]!r})"
    if len(rows) < 2:
        return None, ""
    ts, original, mimetype, statuscode, digest, length = rows[-1]
    return snapshot(ts, original, mimetype=mimetype, status_code=statuscode, sha1=digest, length=length), ""


def submit(client: Client, url: str, keys: tuple[str, str]) -> tuple[str | None, str]:
    """Save Page Now 2: (job_id, '') or (None, error)."""
    data = urlencode({"url": url, "skip_first_archive": "1"}).encode()
    response = client.request(SAVE, method="POST", data=data, accept="application/json",
                              headers={"Authorization": f"LOW {keys[0]}:{keys[1]}",
                                       "Content-Type": "application/x-www-form-urlencoded"})
    try:
        answer = json.loads(response.text() or "{}")
    except json.JSONDecodeError:
        answer = {}
    if answer.get("job_id"):
        return answer["job_id"], ""
    return None, f"save: {answer.get('message') or answer.get('status_ext') or response.error or response.status}"


def poll(client: Client, job_id: str) -> dict:
    """{'status': 'pending'|'success'|'error'|'unknown', ...} as Save Page Now 2 says."""
    response = client.get(STATUS + job_id, accept="application/json")
    try:
        return json.loads(response.text() or "{}") or {"status": "unknown"}
    except json.JSONDecodeError:
        return {"status": "unknown", "message": response.error or str(response.status)}


def _fail(row: dict, error: str) -> None:
    row.update(status="failed", error=error, job_id=None, next_attempt_after_utc=next_day_utc())


def _apply_poll(row: dict, answer: dict, url: str) -> str:
    status = answer.get("status")
    if status == "success":
        row.update(status="success", error="", job_id=None, next_attempt_after_utc=None, found_existing=False,
                   **snapshot(answer["timestamp"], answer.get("original_url") or url))
        return "success"
    if status == "error":
        _fail(row, f"save: {answer.get('status_ext') or ''} {answer.get('message') or ''}".strip())
        return "failed"
    return "pending"


def run(paths: Paths, settings: dict, max_records: int = 0, budget_seconds: float = 0, max_attempts: int = 0,
        dry_run: bool = False, client: Client | None = None, keys: tuple[str, str] | None = None) -> Counter:
    conf = settings["wayback"]
    limit = attempts(settings, "wayback", max_attempts)
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos", "waybackinfos"))
    now = now_utc()
    pending, todo = [], []
    for key in store.rows["urlinfos"]:
        row = store.get("waybackinfos", key)  # no line yet: not_attempted
        if store.get("urlinfos", key).get("version_of"):
            continue  # an earlier version: the URL now serves the newer file (§I4)
        if row["status"] == "pending" and row.get("job_id"):
            pending.append(key)
        elif row["status"] != "success" and may_try(row, limit, now):
            todo.append(key)
    todo.sort(key=lambda k: (store.get("urlinfos", k)["record_date"], k), reverse=True)
    if max_records:
        todo = todo[:max_records]
    counts: Counter = Counter(pending=len(pending), selected=len(todo))
    print(f"wayback: {len(pending)} pending, {len(todo)} to look up (fewer than {limit} tries)", flush=True)
    if dry_run or not (pending or todo):
        return counts

    if keys is None:
        access, secret = os.environ.get("IA_ACCESS_KEY", ""), os.environ.get("IA_SECRET_KEY", "")
        keys = (access, secret) if access and secret else None
    if keys is None:
        print("wayback: no IA_ACCESS_KEY / IA_SECRET_KEY: copies looked up only, none asked for", flush=True)
    client = client or Client(settings["publisher"]["user_agent"], conf["pause_seconds"], settings["timeout_seconds"])
    deadline = time.monotonic() + budget_seconds if budget_seconds else None

    def save_row(row):
        row["updated_at_utc"] = now_utc()
        store.put("waybackinfos", row)

    stale_before = (datetime.now(timezone.utc) - timedelta(hours=conf.get("pending_hours", 12))).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    for key in pending:
        row = store.get("waybackinfos", key)
        url = store.get("urlinfos", key)["source_url"]
        outcome = _apply_poll(row, poll(client, row["job_id"]), url)
        if outcome == "pending" and (row.get("asked_at_utc") or row.get("updated_at_utc") or "") < stale_before:
            found, error = lookup(client, url)
            if found:
                row.update(status="success", error="", job_id=None, next_attempt_after_utc=None,
                           found_existing=False, **found)
                outcome = "success (found by the index; the job was lost)"
            elif not error:
                _fail(row, f"save: job {row['job_id']} still pending after {conf.get('pending_hours', 12)} h: lost")
                outcome = "failed (the job was lost)"
        counts[f"pending → {outcome}"] += 1
        save_row(row)

    failures_in_a_row = 0
    for done, key in enumerate(todo, 1):
        if deadline is not None and time.monotonic() > deadline:
            counts["left for the next run (budget spent)"] = len(todo) - done + 1
            break
        url = store.get("urlinfos", key)["source_url"]
        row = store.get("waybackinfos", key)
        found, error = lookup(client, url)
        if found:
            row.update(status="success", error="", job_id=None, next_attempt_after_utc=None, found_existing=True,
                       **found)
            counts["found existing"] += 1
            failures_in_a_row = 0
            outcome = "found"
        elif error:
            row["attempts"] = row.get("attempts", 0) + 1
            _fail(row, error)
            counts["failed: lookup"] += 1
            failures_in_a_row += 1
            outcome = error
        elif keys is None:
            counts["no copy; not asked for (no keys)"] += 1
            continue
        else:
            job_id, error = submit(client, url, keys)
            if not job_id and "limit of active sessions" in error:
                counts["not asked: Save Page Now's limit of active sessions (the rest wait for the next run)"] += 1
                break
            row["attempts"] = row.get("attempts", 0) + 1
            if job_id:
                row.update(status="pending", error="", job_id=job_id, next_attempt_after_utc=None,
                           asked_at_utc=now_utc())
                pending.append(key)
                counts["asked for"] += 1
                failures_in_a_row = 0
                outcome = f"asked for ({job_id})"
            else:
                _fail(row, error)
                counts["failed: save"] += 1
                failures_in_a_row += 1
                outcome = error
        save_row(row)
        print(f"[{done}/{len(todo)}] {key}: {outcome}", flush=True)
        if done % SAVE_EVERY == 0:
            store.save()
        if failures_in_a_row >= settings["circuit_breaker"]:
            counts["stopped: the Wayback Machine failed in a row"] += 1
            break
    store.save()

    wait_until = time.monotonic() + 60 * conf["max_wait_minutes"]
    waiting = [k for k in pending if store.get("waybackinfos", k)["status"] == "pending"]
    while waiting and time.monotonic() < wait_until:
        client.sleep(conf["poll_seconds"])
        for key in list(waiting):
            row = store.get("waybackinfos", key)
            outcome = _apply_poll(row, poll(client, row["job_id"]), store.get("urlinfos", key)["source_url"])
            if outcome != "pending":
                counts[f"saved: {outcome}"] += 1
                save_row(row)
                waiting.remove(key)
    counts["still pending (polled next run)"] = len(waiting)
    counts["files written"] = store.save()
    return counts
