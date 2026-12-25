"""push_hf, hfinfo and push_archive's list of PDFs to bring from the dataset, against a listing shaped as
`hf datasets ls <repo> -R --json` gives it (huggingface_hub 2.6: RepoFile and RepoFolder as dicts)."""

import hashlib
import json

from test_services import _decision, make_pdf

from mahcabdec_import import hfinfo
from mahcabdec_import import push_archive as archive
from mahcabdec_import import push_hf as pack
from mahcabdec_import.lib.hashes import sha1_b32_bytes
from mahcabdec_import.lib.infos import InfoStore


def _ready(paths, keys):
    """Decisions downloaded, checked valid as they came."""
    store = InfoStore(paths.infos, paths)
    contents = {}
    for key, listed_date in keys:
        _decision(store, key, listed_date, downloadinfos="success", pdfinfos="success")
        content = contents[key] = make_pdf(paths.pdf(listed_date, key))
        dl = store.get("downloadinfos", key)
        dl.update(pdf_check="valid", sha1=sha1_b32_bytes(content), size=len(content))
        store.put("downloadinfos", dl)
    store.save()
    return contents


def _listing(paths, files, lfs=True):
    """files: {dataset path: bytes}. As the CLI prints it: folders too, files with size, blob_id, lfs, last_commit."""
    items = [{"path": "README.md", "size": 31, "blob_id": "abc"}, {"path": "pdfs", "tree_id": "t1"}]
    for path, content in files.items():
        item = {"path": path, "size": len(content), "blob_id": "0" * 40,
                "last_commit": {"oid": "c0ffee", "title": "PDFs", "date": "2026-12-04T17:00:00+00:00"}}
        if lfs:
            item["lfs"] = {"size": len(content), "sha256": hashlib.sha256(content).hexdigest(), "pointer_size": 132}
        else:
            item["blob_id"] = hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()
        items.append(item)
    paths.listing.parent.mkdir(parents=True, exist_ok=True)
    paths.listing.write_text(json.dumps(items, indent=2))


def test_push_hf_links_only_valid_files_not_on_the_dataset(paths):
    contents = _ready(paths, [("01012026-1", "2026-01-01"), ("01022026-1", "2026-02-01"), ("01032026-1", "2026-03-01")])
    store = InfoStore(paths.infos, paths).load()
    dl = store.get("downloadinfos", "01032026-1")
    dl["pdf_check"] = "corrupt"  # not valid: never pushed
    store.put("downloadinfos", dl)
    store.save()
    _listing(paths, {"pdfs/2026-01/01012026-1.pdf": contents["01012026-1"]})  # already there: never rewritten
    counts = pack.run(paths)
    assert counts["packed"] == 1 and counts["here, not checked valid (download again)"] == 1
    assert counts["on the dataset already (hfinfo sets it right)"] == 1
    dest = paths.lfs / "pdfs" / "2026-02" / "01022026-1.pdf"
    assert dest.read_bytes() == contents["01022026-1"]
    assert not (paths.lfs / "pdfs" / "2026-01" / "01012026-1.pdf").exists()
    assert pack.run(paths)["packed before"] == 1


def test_hfinfo_from_the_listing_and_remove_pushed(paths):
    contents = _ready(paths, [("01012026-1", "2026-01-01"), ("01022026-1", "2026-02-01")])
    _listing(paths, {"pdfs/2026-01/01012026-1.pdf": contents["01012026-1"],
                     "pdfs/2026-02/01022026-1.pdf": b"%PDF-1.4 other bytes",  # not ours
                     "pdfs/2025-01/stray.pdf": b"x"})
    counts = hfinfo.run(paths, remove_pushed=True)
    assert counts["on the dataset: newly known"] == 2 and counts["PDFs on the dataset, in no urlinfo"] == 1
    assert counts["removed from import/pdfs (on the dataset)"] == 1
    store = InfoStore(paths.infos, paths).load()
    ok = store.get("hfinfos", "01012026-1")
    assert ok["status"] == "success" and ok["path"] == "pdfs/2026-01/01012026-1.pdf"
    assert ok["sha1"] == sha1_b32_bytes(contents["01012026-1"]) and ok["commit"] == "c0ffee" and ok["error"] == ""
    assert not paths.pdf("2026-01-01", "01012026-1").exists()  # pushed and the same: removed here
    bad = store.get("hfinfos", "01022026-1")
    assert bad["status"] == "success" and bad["sha1"] is None and bad["error"] == "differs from the PDF here"
    assert paths.pdf("2026-02-01", "01022026-1").exists()  # any doubt: kept
    again = hfinfo.run(paths)
    assert again["on the dataset: as recorded"] == 2 and again["files written"] == 0


def test_hfinfo_compares_a_plain_git_blob_and_sets_back_what_the_listing_lacks(paths):
    contents = _ready(paths, [("01012026-1", "2026-01-01")])
    _listing(paths, {"pdfs/2026-01/01012026-1.pdf": contents["01012026-1"]}, lfs=False)
    hfinfo.run(paths)
    assert InfoStore(paths.infos, paths).load().get("hfinfos", "01012026-1")["error"] == ""
    paths.listing.write_text("(empty)")
    assert hfinfo.run(paths)["marked on the dataset, not in its listing: set to not_attempted"] == 1


def test_archive_reads_a_pushed_pdf_from_the_local_copy_or_asks_for_it(paths, settings):
    contents = _ready(paths, [("01012026-1", "2026-01-01")])
    _listing(paths, {})
    pack.run(paths)
    _listing(paths, {"pdfs/2026-01/01012026-1.pdf": contents["01012026-1"]})
    hfinfo.run(paths, remove_pushed=True)
    assert not paths.pdf("2026-01-01", "01012026-1").exists()
    url = InfoStore(paths.infos, paths).load().get("urlinfos", "01012026-1")
    dl = InfoStore(paths.infos, paths).load().get("downloadinfos", "01012026-1")
    assert archive.file_here(paths, url, dl) == (paths.lfs_pdf("2026-01-01", "01012026-1"), "valid")
    assert archive.needed_from_dataset(paths, settings) == []
    paths.lfs_pdf("2026-01-01", "01012026-1").unlink()  # another machine: only the dataset has it
    assert archive.needed_from_dataset(paths, settings) == ["pdfs/2026-01/01012026-1.pdf"]
    settings["archive"]["max_items_without_collection"] = 0  # no room: nothing to fetch
    assert archive.needed_from_dataset(paths, settings) == []


def test_pack_adds_crawl_runs_to_their_month_zip_once(paths):
    import zipfile

    for run_id in ("2026-12-02T154041Z", "2026-12-07T1010-crawl"):
        (paths.crawl / run_id / "en").mkdir(parents=True)
        (paths.crawl / run_id / "en" / "page-001.html").write_text(f"<html>{run_id}</html>")
        (paths.crawl / run_id / "run.json").write_text("{}")
    _listing(paths, {})
    counts = pack.run(paths)
    assert counts["crawl pages and rows added to their month zip"] == 4
    zf = zipfile.ZipFile(paths.lfs / "crawl" / "2026-12.zip")
    assert sorted(zf.namelist())[0] == "2026-12-02T154041Z/en/page-001.html"
    assert zf.read("2026-12-07T1010-crawl/en/page-001.html") == b"<html>2026-12-07T1010-crawl</html>"
    assert pack.run(paths)["crawl months already packed"] == 1
    # a month zip on the dataset and not here is brought first
    (paths.lfs / "crawl" / "2026-12.zip").unlink()
    _listing(paths, {"crawl/2026-12.zip": b"zip"})
    assert pack.crawl_zips_needed(paths) == ["crawl/2026-12.zip"]


def test_a_newer_crawl_zip_on_the_dataset_is_brought_and_ours_added_to_it(paths):
    import io
    import zipfile

    import pytest

    def zip_bytes(members):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            for name, content in members.items():
                zf.writestr(name, content)
        return buffer.getvalue()

    ours = paths.lfs / "crawl" / "2026-12.zip"
    ours.parent.mkdir(parents=True)
    ours.write_bytes(zip_bytes({"2026-12-02T1/run.json": "first", "2026-12-03T1/run.json": "only in our zip"}))
    (paths.crawl / "2026-12-24T1").mkdir(parents=True)
    (paths.crawl / "2026-12-24T1" / "run.json").write_text("new here")
    theirs = zip_bytes({"2026-12-02T1/run.json": "first", "2026-12-20T1/run.json": "another machine's"})
    _listing(paths, {"crawl/2026-12.zip": theirs})
    assert pack.crawl_zips_needed(paths) == ["crawl/2026-12.zip"]
    with pytest.raises(SystemExit):  # not brought: nothing written over the dataset's
        pack.run(paths)
    fetched = paths.fetched / "crawl" / "2026-12.zip"
    fetched.parent.mkdir(parents=True)
    fetched.write_bytes(theirs)
    pack.run(paths)
    assert sorted(zipfile.ZipFile(ours).namelist()) == [f"2026-12-{d}T1/run.json" for d in ("02", "03", "20", "24")]
    assert not fetched.exists()
    _listing(paths, {"crawl/2026-12.zip": ours.read_bytes()})  # pushed: nothing to bring, nothing to add
    assert pack.crawl_zips_needed(paths) == [] and pack.run(paths)["crawl months already packed"] == 1


def test_a_stale_crawl_zip_with_no_runs_here_is_replaced_by_the_datasets(paths):
    import zipfile

    ours, fetched = paths.lfs / "crawl" / "2026-11.zip", paths.fetched / "crawl" / "2026-11.zip"
    for path, names in ((ours, ["a"]), (fetched, ["a", "b"])):
        path.parent.mkdir(parents=True)
        with zipfile.ZipFile(path, "w") as zf:
            for name in names:
                zf.writestr(name, name)
    theirs = fetched.read_bytes()
    _listing(paths, {"crawl/2026-11.zip": theirs})
    pack.run(paths)
    assert ours.read_bytes() == theirs  # `hf upload` of the folder would else put the old one back
