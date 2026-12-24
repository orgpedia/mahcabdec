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
is added once. A month zip on the dataset that is not here, or that differs from ours (another machine pushed since),
is brought first into ``LFS/<dataset>/from_dataset/`` (``--crawl-zips-needed``, for ``hf download``) and ours added
to it, so no machine's runs are lost. The runs stay in ``import/crawl/`` (``register`` reads the newest).
"""

from __future__ import annotations

import os
import re
import shutil
import zipfile
from collections import Counter

from mahcabdec_import.hfinfo import read_listing, same_bytes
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
    """The month zips on the dataset to bring before ours are written: for each month with runs or a zip here, the
    dataset's zip when there is none here or ours has other bytes (another machine pushed runs since, or ours has
    runs not pushed yet)."""
    on_dataset = read_listing(paths.listing) if paths.listing.exists() else {}
    months = set(crawl_months(paths)) | {p.stem for p in (paths.lfs / "crawl").glob("*.zip")}
    needed = []
    for month in sorted(months):
        name, local = f"crawl/{month}.zip", crawl_zip(paths, month)
        if name in on_dataset and not (local.exists() and same_bytes(on_dataset[name], local)):
            needed.append(name)
    return needed


def pack_crawl(paths: Paths, counts: Counter) -> None:
    """Each month's zip: the dataset's as brought, plus the members only our zip has, plus the runs here. A member
    already there is never rewritten."""
    needed = crawl_zips_needed(paths)
    on_dataset = read_listing(paths.listing)
    missing = [n for n in needed if not ((paths.fetched / n).exists()
                                         and same_bytes(on_dataset[n], paths.fetched / n))]
    if missing:
        raise SystemExit(f"push_hf: {missing} on the dataset are not here, or not the same: `make push_hf` brings "
                         f"them first")
    runs_here = crawl_months(paths)
    for month in sorted(set(runs_here) | {n.removeprefix("crawl/").removesuffix(".zip") for n in needed}):
        name, dest = f"crawl/{month}.zip", crawl_zip(paths, month)
        base = paths.fetched / name if name in needed else dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        part.unlink(missing_ok=True)
        if base.exists():
            shutil.copy2(base, part)
        added = 0
        with zipfile.ZipFile(part, "a", compression=zipfile.ZIP_DEFLATED) as zf:
            members = set(zf.namelist())

            def add(member: str, content: bytes) -> None:
                info = zipfile.ZipInfo(member, date_time=FIXED_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, content)
                members.add(member)

            if name in needed and dest.exists():
                with zipfile.ZipFile(dest) as ours:
                    for member in ours.namelist():
                        if member not in members:
                            add(member, ours.read(member))
                            added += 1
            for run_dir in runs_here.get(month, []):
                for file in sorted(f for f in run_dir.rglob("*") if f.is_file()):
                    member = file.relative_to(paths.crawl).as_posix()
                    if member not in members:
                        add(member, file.read_bytes())
                        added += 1
        if added or name in needed:
            part.replace(dest)
        else:
            part.unlink()
        if name in needed:
            base.unlink()
            counts["crawl month zips brought from the dataset"] += 1
        if added:
            counts["crawl pages and rows added to their month zip"] += added
        else:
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
