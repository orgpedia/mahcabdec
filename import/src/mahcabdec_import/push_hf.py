"""``mahcabdec_import push_hf``, the step of ``make push_hf`` before the upload: the valid files not yet on the
dataset, put in the dataset's local copy for ``hf upload`` (import.md 1.1 §I6, §I7c; layout ``files``, so no
``hf_zip``).

A file is put there when its download is ``success`` with ``pdf_check: valid`` (checked by ``download`` as it came;
``pdfinfo`` decides nothing), its hfinfo is not ``success``, and it is here. It is linked (a hard link, else a copy)
from ``import/pdfs/<YYYY-MM>/<key>.<ext>`` to ``LFS/<dataset>/pdfs/<YYYY-MM>/<key>.<ext>``, the dataset's path.
``make push_hf`` uploads that folder (``hf upload`` sends only what the dataset lacks).

**A file on the dataset is never rewritten:** the dataset's listing (``make import``, fetched again by ``make push_hf``)
is read first, and a file it already names is not put there again, whatever hfinfo says; ``hfinfo`` sets it right.

**The listing pages too** (import.md §I5): each crawl run, ``import/crawl/<run_id>/``, is added to its month's
zip, ``LFS/<dataset>/crawl/<YYYY-MM>.zip`` (the month of its ``run_id``), as members ``<run_id>/<lang>/page-NNN.html``,
``rows.jsonl`` and ``run.json``, names sorted, times fixed. A member already in the zip is never rewritten, so a run
is added once. A month zip on the dataset and not here is brought first (``--crawl-zips-needed``, for ``hf
download``), so the dataset's members are kept. The runs stay in ``import/crawl/`` (``register`` reads the newest).
"""

from __future__ import annotations

import os
import re
import shutil
import zipfile
from collections import Counter

from mahcabdec_import.hfinfo import read_listing
from mahcabdec_import.lib.filecheck import ext_of
from mahcabdec_import.lib.infos import InfoStore
from mahcabdec_import.lib.paths import Paths


def link(src, dest) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    if part.exists():
        part.unlink()
    try:
        os.link(src, part)
    except OSError:
        shutil.copy2(src, part)
    part.replace(dest)


RUN_MONTH_RE = re.compile(r"^(\d{4}-\d{2})-\d{2}T")
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def crawl_months(paths: Paths) -> dict[str, list]:
    """The crawl runs here by the month of their run_id."""
    months: dict[str, list] = {}
    for run_dir in sorted(p for p in paths.crawl.glob("*") if p.is_dir()):
        match = RUN_MONTH_RE.match(run_dir.name)
        if match:
            months.setdefault(match.group(1), []).append(run_dir)
    return months


def crawl_zip(paths: Paths, month: str):
    return paths.lfs / "crawl" / f"{month}.zip"


def crawl_zips_needed(paths: Paths) -> list[str]:
    """The month zips on the dataset, for months with runs here, that are not in its local copy."""
    on_dataset = read_listing(paths.listing) if paths.listing.exists() else {}
    return [f"crawl/{m}.zip" for m in crawl_months(paths)
            if f"crawl/{m}.zip" in on_dataset and not crawl_zip(paths, m).exists()]


def pack_crawl(paths: Paths, counts: Counter) -> None:
    needed = crawl_zips_needed(paths)
    if needed:
        raise SystemExit(f"push_hf: {needed} are on the dataset and not here: `make push_hf` brings them first")
    for month, runs in crawl_months(paths).items():
        dest = crawl_zip(paths, month)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        if dest.exists():
            shutil.copy2(dest, part)
        elif part.exists():
            part.unlink()
        added = 0
        with zipfile.ZipFile(part, "a", compression=zipfile.ZIP_DEFLATED) as zf:
            members = set(zf.namelist())
            for run_dir in runs:
                for file in sorted(f for f in run_dir.rglob("*") if f.is_file()):
                    name = file.relative_to(paths.crawl).as_posix()
                    if name in members:
                        continue
                    info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    zf.writestr(info, file.read_bytes())
                    added += 1
        if added:
            part.replace(dest)
            counts["crawl pages and rows added to their month zip"] += added
        else:
            part.unlink()
            counts["crawl months already packed"] += 1


def run(paths: Paths) -> Counter:
    if paths.layout != "files":
        raise SystemExit("push_hf: only layout `files` is built (no zips in this repository)")
    if not paths.listing.exists():
        raise SystemExit(f"push_hf: no listing at {paths.listing}: run `make import` first")
    on_dataset = read_listing(paths.listing)
    store = InfoStore(paths.infos, paths).load(kinds=("urlinfos", "downloadinfos", "hfinfos"))
    counts: Counter = Counter()
    for key, url in sorted(store.rows["urlinfos"].items()):
        if store.get("hfinfos", key)["status"] == "success":
            continue
        dl = store.get("downloadinfos", key)
        ext = ext_of(dl)
        src = paths.pdf(url["record_date"], key, ext=ext)
        if dl["status"] != "success" or not src.exists():
            continue
        if dl.get("pdf_check") != "valid":
            counts["here, not checked valid (download again)"] += 1
            continue
        if paths.dataset_pdf(url["record_date"], key, ext=ext) in on_dataset:
            counts["on the dataset already (hfinfo sets it right)"] += 1
            continue
        dest = paths.lfs_pdf(url["record_date"], key, ext=ext)
        if dest.exists() and dest.stat().st_size == src.stat().st_size and os.path.samefile(dest, src):
            counts["packed before"] += 1
            continue
        link(src, dest)
        counts["packed"] += 1
    pack_crawl(paths, counts)
    print(f"push_hf: {counts['packed']} files into {paths.lfs / 'pdfs'}; "
          f"{counts['crawl pages and rows added to their month zip']} crawl files into {paths.lfs / 'crawl'}", flush=True)
    return counts
