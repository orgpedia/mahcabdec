"""The six kinds of info (IMPORT_SPEC.md §I3), kept as the dataset keeps them.

From mahgetNewGRs3 (``lib/infos.py``), with its GR-only helpers left out, and its paths made by ``lib/paths.py``
(§I2a): ``<root>/[<domain>/]<kind>/<YYYY>.jsonl``, one line a source, joined by ``record_key``. Every source has a
line in every kind, in the same domain (if any) and year. A repository without domains files every source under
the domain ``''``.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Iterator

KINDS = ("urlinfos", "downloadinfos", "pdfinfos", "hfinfos", "waybackinfos", "archiveinfos")
STATUS_KINDS = tuple(kind for kind in KINDS if kind != "urlinfos")
STATUSES = ("not_attempted", "pending", "success", "failed")
UNKNOWN = "unknown"
IST = timezone(timedelta(hours=5, minutes=30))

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def next_day_utc(now: datetime | None = None) -> str:
    """The start of tomorrow in India, in UTC: a source tried today waits for it (IMPORT_SPEC.md §I7 rule 3)."""
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return tomorrow.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def partition_year(listed_date: str | None) -> str:
    return listed_date[:4] if listed_date and ISO_DATE_RE.match(listed_date) else UNKNOWN


def partition_month(listed_date: str | None) -> str:
    return listed_date[:7] if listed_date and ISO_DATE_RE.match(listed_date) else UNKNOWN


def new_status_row(record_key: str, status: str = "not_attempted", updated_at_utc: str | None = None) -> dict:
    """The fields every kind but urlinfos has (IMPORT_SPEC.md §I3)."""
    return {
        "record_key": record_key,
        "status": status,
        "attempts": 0,
        "error": "",
        "next_attempt_after_utc": None,
        "updated_at_utc": updated_at_utc or now_utc(),
    }


def may_try(row: dict, limit: int, now: str | None = None) -> bool:
    """Fewer tries than the limit, and not tried today (IMPORT_SPEC.md §I7 rule 3)."""
    if row.get("attempts", 0) >= limit:
        return False
    after = row.get("next_attempt_after_utc")
    return not after or after <= (now or now_utc())


class InfoError(Exception):
    pass


class InfoStore:
    """The infos under one root, read by kind, domain and year, written back atomically.

    ``put`` marks a file to write; ``save`` writes only those files. A file written that was not read first is
    read and merged before it is written, so a partial load never drops lines.
    """

    def __init__(self, root: str | Path, paths):
        self.root = Path(root)
        self.paths = paths
        self.rows: dict[str, dict[str, dict]] = {kind: {} for kind in KINDS}
        self.where: dict[str, tuple[str, str]] = {}
        self._loaded: set[tuple[str, str, str]] = set()
        self._dirty: set[tuple[str, str, str]] = set()

    # -- paths
    def path(self, domain: str, kind: str, year: str) -> Path:
        return self.paths.info_file(self.root, domain, kind, year)

    def files(self, kinds: Iterable[str] = KINDS) -> Iterator[tuple[str, str, str, Path]]:
        for kind in kinds:
            for path in sorted(self.root.glob(self.paths.info_glob(kind))):
                yield self.paths.info_domain(path), kind, path.stem, path

    def exists(self) -> bool:
        return any(True for _ in self.files())

    # -- reading
    def load(self, kinds: Iterable[str] = KINDS, years: set[str] | None = None) -> "InfoStore":
        for domain, kind, year, path in self.files(kinds):
            if years and year not in years:
                continue
            for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                key = row.get("record_key")
                if not key:
                    raise InfoError(f"{path}:{line_no}: no record_key")
                if key in self.rows[kind]:
                    raise InfoError(f"{path}:{line_no}: {key} twice in {kind}")
                self.rows[kind][key] = row
                where = self.where.setdefault(key, (domain, year))
                if where != (domain, year):
                    raise InfoError(f"{path}:{line_no}: {key} in {where} and {(domain, year)}")
            self._loaded.add((domain, kind, year))
        return self

    def get(self, kind: str, key: str) -> dict | None:
        return self.rows[kind].get(key)

    def keys(self) -> list[str]:
        return list(self.where)

    # -- writing
    def put(self, kind: str, row: dict, year: str | None = None, domain: str = "") -> None:
        """A row; a new source needs its year (and its domain, with domains)."""
        key = row["record_key"]
        if key in self.where:
            if year is not None and (domain, year) != self.where[key]:
                raise InfoError(f"{key}: in {self.where[key]}, not {(domain, year)}")
            domain, year = self.where[key]
        elif year is None:
            raise InfoError(f"{key}: a new record needs its year")
        elif self.paths.with_domains and not domain:
            raise InfoError(f"{key}: a new record needs its domain")
        else:
            self.where[key] = (domain, year)
        self.rows[kind][key] = row
        self._dirty.add((domain, kind, year))

    def save(self) -> int:
        """Write every file changed since the last save; returns how many files were written."""
        by_file: dict[tuple[str, str, str], list[dict]] = {part: [] for part in self._dirty}
        dirty_kinds = {kind for _, kind, _ in self._dirty}
        for kind in dirty_kinds:
            for key, row in self.rows[kind].items():
                domain, year = self.where[key]
                part = (domain, kind, year)
                if part in by_file:
                    by_file[part].append(row)
        for (domain, kind, year), rows in by_file.items():
            path = self.path(domain, kind, year)
            if path.exists() and (domain, kind, year) not in self._loaded:
                ours = {row["record_key"] for row in rows}
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        old = json.loads(line)
                        if old["record_key"] not in ours:
                            rows.append(old)
            rows.sort(key=lambda row: row["record_key"])
            _write_jsonl_atomic(path, rows)
            self._loaded.add((domain, kind, year))
        written = len(by_file)
        self._dirty.clear()
        return written


def _write_jsonl_atomic(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
