"""``make convert_0_4`` (once): the records and PDFs of IMPORT_SPEC.md 0.1 brought to 0.4.

* **No domain level** (§I2a, ``domains: none``): ``import/pdfs/cabinet/<YYYY-MM>/`` → ``import/pdfs/<YYYY-MM>/``,
  ``import/infos/cabinet/<kind>/`` → ``import/infos/<kind>/``; urlinfos' ``domain_code`` dropped.
* **SHA-1 in base32** (§I7 rule 5): downloadinfos' ``sha256`` replaced by ``sha1``, computed from the PDF here;
  waybackinfos' ``content_url`` dropped (it is ``url`` with ``id_``); the archive.org items made from a PDF here get
  that PDF's ``sha1`` (they were uploaded from it, and it has not been downloaded again since).

Nothing is deleted: the old infos are moved, as they were, to ``import/logs/before-0.4/``, and the PDFs are moved,
not copied. Run again, it finds nothing to do. ``pdf_check`` is left to ``make pdfinfo``.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

from mahcabdec_import.lib.hashes import sha1_b32_file, to_b32
from mahcabdec_import.lib.infos import KINDS, _write_jsonl_atomic
from mahcabdec_import.lib.paths import Paths

OLD_DOMAIN = "cabinet"


def _move_pdfs(paths: Paths, counts: Counter) -> None:
    old = paths.pdfs / OLD_DOMAIN
    if not old.is_dir():
        return
    for month in sorted(p for p in old.iterdir() if p.is_dir()):
        target = paths.pdfs / month.name
        if not target.exists():
            os.rename(month, target)
            counts["PDF months moved"] += 1
            continue
        for pdf in sorted(month.iterdir()):
            if (target / pdf.name).exists():
                raise SystemExit(f"{target / pdf.name} exists already: not moving {pdf}")
            os.rename(pdf, target / pdf.name)
            counts["PDFs moved one by one"] += 1
    backup = paths.logs / "before-0.4" / "pdfs-cabinet (empty)"
    backup.parent.mkdir(parents=True, exist_ok=True)
    os.rename(old, backup)  # left empty: moved aside, as nothing may be deleted here


def _read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(paths: Paths) -> Counter:
    counts: Counter = Counter()
    if paths.with_domains:
        raise SystemExit("convert_0_4 is for `domains: none`")
    _move_pdfs(paths, counts)
    old = paths.infos / OLD_DOMAIN
    if not old.is_dir():
        counts["infos already in the 0.4 layout"] += 1
        return counts

    rows: dict[tuple[str, str], list[dict]] = {}
    for kind in KINDS:
        for path in sorted((old / kind).glob("*.jsonl")):
            target = paths.info_file(paths.infos, "", kind, path.stem)
            if target.exists():
                raise SystemExit(f"{target} exists already: the infos are half converted; look before running again")
            rows[(kind, path.stem)] = _read(path)
    listed = {r["record_key"]: r["listed_date"] for (kind, _), rs in rows.items() if kind == "urlinfos" for r in rs}
    sha1_of: dict[str, str] = {}
    for (kind, year), rs in rows.items():
        for row in rs:
            key = row["record_key"]
            if kind == "urlinfos" and row.pop("domain_code", None) is not None:
                counts["urlinfos: domain_code dropped"] += 1
            elif kind == "downloadinfos" and "sha256" in row:
                row.pop("sha256")
                pdf = paths.pdf(listed[key], key)
                if pdf.exists():
                    row["sha1"] = sha1_of[key] = sha1_b32_file(pdf)
                    row.setdefault("source", "maharashtra.gov.in")
                    counts["downloadinfos: sha256 → sha1"] += 1
                else:
                    counts["downloadinfos: sha256 dropped, no PDF here to hash"] += 1
            elif kind == "waybackinfos":
                if row.pop("content_url", None) is not None:
                    counts["waybackinfos: content_url dropped"] += 1
                if row.get("sha1"):
                    row["sha1"] = to_b32(row["sha1"]) or row["sha1"]
    for (kind, year), rs in rows.items():
        if kind != "archiveinfos":
            continue
        for row in rs:
            key = row["record_key"]
            if row["status"] == "success" and not row.get("found_existing") and not row.get("sha1") and key in sha1_of:
                row["sha1"] = sha1_of[key]
                counts["archiveinfos: sha1 of the PDF uploaded"] += 1
    for (kind, year), rs in rows.items():
        rs.sort(key=lambda r: r["record_key"])
        _write_jsonl_atomic(paths.info_file(paths.infos, "", kind, year), rs)
        counts["info files written"] += 1
    backup = paths.logs / "before-0.4" / "infos-cabinet"
    backup.parent.mkdir(parents=True, exist_ok=True)
    os.rename(old, backup)
    print(f"convert_0_4: the old infos are in {backup}", flush=True)
    return counts
