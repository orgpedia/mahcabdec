"""``make to_import_1_1`` (once): the infos and files of import.md 0.4 brought to 1.1.

* **urlinfos** (§I4): ``record_date`` = ``listed_date`` (the date that filed the decision and made its key,
  decision C2); where a later listing showed another date (``listed_date_now``), ``listed_date`` takes it and
  ``record_date`` keeps the filing one. ``first_seen_crawl_date`` and ``last_seen_crawl_date`` become
  ``first_seen_utc`` and ``last_seen_utc``, kept as the day alone (no time was recorded, §I4a); ``listed: true``.
* **The other kinds** (§I3): a line that says only ``not_attempted`` (no try, no error) is dropped: no line means
  ``not_attempted``.
* **Empty and corrupt files** (§I7 rule 4): the ``.invalid.pdf`` files in ``import/pdfs/`` are deleted; their size,
  SHA-1 and ``pdf_check`` are in downloadinfos already.

Run again, it finds nothing to do.
"""

from __future__ import annotations

import json
from collections import Counter

from mahcabdec_import.lib.infos import STATUS_KINDS, _write_jsonl_atomic
from mahcabdec_import.lib.paths import Paths


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def convert_urlinfo(row: dict) -> dict:
    row = dict(row)
    if "record_date" not in row:
        row["record_date"] = row.get("listed_date") or ""
    if "listed_date_now" in row:
        row["listed_date"] = row.pop("listed_date_now")
    if "first_seen_crawl_date" in row:
        row["first_seen_utc"] = row.pop("first_seen_crawl_date")
    if "last_seen_crawl_date" in row:
        row["last_seen_utc"] = row.pop("last_seen_crawl_date")
    row.setdefault("listed", True)
    return row


def only_not_attempted(row: dict) -> bool:
    return row.get("status") == "not_attempted" and not row.get("attempts") and not row.get("error")


def run(paths: Paths) -> Counter:
    counts: Counter = Counter()
    for path in sorted(paths.infos.glob(paths.info_glob("urlinfos"))):
        rows = _rows(path)
        new = [convert_urlinfo(r) for r in rows]
        if new != rows:
            _write_jsonl_atomic(path, sorted(new, key=lambda r: r["record_key"]))
            counts["urlinfos files converted"] += 1
            counts["urlinfos converted"] += sum(a != b for a, b in zip(rows, new))
    for kind in STATUS_KINDS:
        for path in sorted(paths.infos.glob(paths.info_glob(kind))):
            rows = _rows(path)
            kept = [r for r in rows if not only_not_attempted(r)]
            if len(kept) != len(rows):
                counts[f"{kind}: not_attempted lines dropped"] += len(rows) - len(kept)
                if kept:
                    _write_jsonl_atomic(path, kept)
                else:
                    path.unlink()
    for path in sorted(paths.pdfs.rglob("*.invalid.pdf")) if paths.pdfs.exists() else []:
        path.unlink()
        counts["empty or corrupt files deleted"] += 1
    if not counts:
        counts["nothing to do"] = 1
    return counts
