"""``mahcabdec_import hfinfo``, a step of ``make import`` (``pull_hf``) and ``make push_hf``: hfinfos from the
dataset's own listing (import.md 1.1 §I3, §I7c; layout ``files``).

``LFS/<dataset>/files.json`` is ``hf datasets ls <dataset> -R --json`` (made by ``make import`` and ``make push_hf``):
a line a file, with its ``size``, its git ``blob_id``, ``lfs.sha256`` when stored by LFS, and its ``last_commit``.
**The listing is the truth:** a decision whose ``pdfs/<YYYY-MM>/<key>.pdf`` it names is on the dataset, whatever its
hfinfo said; one whose hfinfo said ``success`` and that it does not name is set back to ``not_attempted``.

The file is compared with the PDF here (or in the dataset's local copy), by ``lfs.sha256``, else by the git blob id:
the same bytes, and hfinfo gets our SHA-1 (base32); other bytes, and hfinfo says so in ``error`` for a person
(``make check``). With no copy here, the sizes are compared and the download's SHA-1 kept when they agree.

``--remove-pushed``: the PDFs whose copy on the dataset is the same bytes are removed from ``import/pdfs/`` (the
link in the dataset's local copy stays, for archive.org). Nothing is removed on any doubt.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from mahcabdec_import.lib.filecheck import ext_of
from mahcabdec_import.lib.hashes import sha1_b32_file
from mahcabdec_import.lib.infos import InfoStore, now_utc
from mahcabdec_import.lib.paths import Paths

PDF_PATH_RE = re.compile(r"^pdfs/(\d{4}-\d{2}|unknown)/([^/]+)\.(pdf|jpg|png|tif|doc|docx)$")


def read_listing(path: Path) -> dict[str, dict]:
    """The dataset's files by path (folders left out)."""
    text = path.read_text(encoding="utf-8").strip()
    if text in ("", "(empty)"):  # `hf datasets ls` on a dataset with no files
        return {}
    try:
        items = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{path}: not the JSON of `hf datasets ls -R --json` ({text[:80]!r})") from exc
    return {item["path"]: item for item in items if "size" in item and "blob_id" in item}


def same_bytes(item: dict, local: Path) -> bool | None:
    """True or False against the listing's hash; None if the listing gives none to compare."""
    if local.stat().st_size != item.get("size"):
        return False
    lfs = item.get("lfs") or {}
    digest = hashlib.sha256() if lfs.get("sha256") else hashlib.sha1()
    if not lfs.get("sha256"):
        if not item.get("blob_id"):
            return None
        digest.update(b"blob %d\0" % local.stat().st_size)
    with local.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest() == (lfs.get("sha256") or item["blob_id"])


def run(paths: Paths, remove_pushed: bool = False) -> Counter:
    if paths.layout != "files":
        raise SystemExit("hfinfo: only layout `files` is built (no zips in this repository)")
    if not paths.listing.exists():
        raise SystemExit(f"hfinfo: no listing at {paths.listing}: run `make import` first")
    listed = read_listing(paths.listing)
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos", "downloadinfos", "hfinfos"))
    counts: Counter = Counter(files_on_the_dataset=len(listed))
    ts = now_utc()
    known = set()
    for key, url in store.rows["urlinfos"].items():
        hf, dl = store.get("hfinfos", key), store.get("downloadinfos", key)
        ext = ext_of(dl)
        path = paths.dataset_pdf(url["record_date"], key, ext=ext)
        known.add(path)
        item = listed.get(path)
        if item is None:
            if hf["status"] == "success":
                hf.update(status="not_attempted", error="not in the dataset's listing", checked_at_utc=ts,
                          updated_at_utc=ts)
                store.put("hfinfos", hf)
                counts["marked on the dataset, not in its listing: set to not_attempted"] += 1
            continue
        here = paths.pdf(url["record_date"], key, ext=ext)
        local = here if here.exists() else paths.lfs_pdf(url["record_date"], key, ext=ext)
        commit = item.get("last_commit") or {}
        new = dict(hf, status="success", path=path, size=item["size"], commit=commit.get("oid"),
                   pushed_at_utc=commit.get("date"), checked_at_utc=ts)
        if local.exists():
            same = same_bytes(item, local)
            if same:
                new.update(sha1=sha1_b32_file(local), error="")
            else:
                new.update(sha1=None, error="differs from the PDF here" if same is False else "no hash to compare")
                counts[f"on the dataset, {new['error']}"] += 1
        elif dl.get("size") == item["size"]:
            new.update(sha1=dl.get("sha1"), error="")
        else:
            new.update(sha1=None, error=f"size {item['size']} on the dataset, {dl.get('size')} downloaded")
            counts["on the dataset, another size than downloaded"] += 1
        if {k: v for k, v in new.items() if k != "checked_at_utc"} != {k: v for k, v in hf.items() if k != "checked_at_utc"}:
            new["updated_at_utc"] = ts
            store.put("hfinfos", new)
            counts["on the dataset: newly known" if hf["status"] != "success" else "on the dataset: updated"] += 1
        else:
            counts["on the dataset: as recorded"] += 1
        if remove_pushed and here.exists() and not new["error"] and new.get("sha1") and \
                new["sha1"] == dl.get("sha1") and same_bytes(item, here):
            here.unlink()
            counts["removed from import/pdfs (on the dataset)"] += 1
    strays = [p for p in listed if PDF_PATH_RE.match(p) and p not in known]
    if strays:
        counts["PDFs on the dataset, in no urlinfo"] = len(strays)
    counts["files written"] = store.save()
    return counts
