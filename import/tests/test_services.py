"""download, pdfinfo, wayback and archive, against fakes of the site, the Wayback Machine and archive.org."""

import json

import pypdfium2 as pdfium

from mahcabdec_import import archive, download, pdfinfo, wayback
from mahcabdec_import.lib.hashes import sha1_b32_bytes, sha1_b32_file
from mahcabdec_import.lib.http import Response
from mahcabdec_import.lib.infos import STATUS_KINDS, InfoStore, new_status_row

BASE = "https://maharashtra.gov.in/Upload/PDF/"


def make_pdf(path, pages=1):
    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(595, 842)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    doc.close()
    return path.read_bytes()


def _decision(store, key, listed_date, **status):
    store.put("urlinfos", {"record_key": key, "listed_date": listed_date, "source_url": f"{BASE}{key}.pdf",
                           "title_en": f"Cabinet Decisions {key}", "title_mr": f"मंत्रिमंडळ निर्णय {key}",
                           "meeting_nos": [1]}, listed_date[:4])
    for kind in STATUS_KINDS:
        store.put(kind, new_status_row(key, status.get(kind, "not_attempted")))


class FakeClient:
    def __init__(self, answer):
        self.answer, self.requests = answer, []

    def sleep(self, seconds):
        pass

    def get(self, url, **kwargs):
        self.requests.append((kwargs.get("method", "GET"), url))
        return self.answer(url, kwargs)

    request = get


# -- download

def test_download_a_try_a_day_with_a_second_go(paths, settings, tmp_path):
    pdf = make_pdf(tmp_path / "x.pdf")
    store = InfoStore(paths.infos, paths)
    _decision(store, "01012026-1", "2026-01-01")
    _decision(store, "01022026-1", "2026-02-01")
    _decision(store, "01032026-1", "2026-03-01", hfinfos="success")  # on the dataset: skipped
    store.save()

    def answer(url, kwargs):
        if "01012026" in url:
            return Response(404, None, url, {}, "http 404")
        return Response(200, pdf, url, {"last-modified": "Tue, 01 Dec 2026 10:28:51 GMT", "etag": '"abc"'})

    client = FakeClient(answer)
    counts = download.run(paths, settings, client=client, sleep=lambda s: None)
    assert counts["selected"] == 2 and counts["downloaded"] == 1 and counts["failed"] == 1
    assert "01022026-1" in client.requests[0][1]  # newest first
    assert sum("01012026" in u for _, u in client.requests) == 2  # the second go, in the same try
    after = InfoStore(paths.infos, paths).load()
    ok = after.get("downloadinfos", "01022026-1")
    assert ok["status"] == "success" and ok["size"] == len(pdf) and ok["sha1"] == sha1_b32_bytes(pdf)
    assert ok["pdf_check"] is None and ok["last_modified"] == "Tue, 01 Dec 2026 10:28:51 GMT"
    assert paths.pdf("2026-02-01", "01022026-1").exists()
    bad = after.get("downloadinfos", "01012026-1")
    assert bad["status"] == "failed" and bad["attempts"] == 1 and bad["http_status"] == 404
    assert bad["next_attempt_after_utc"]  # tomorrow
    assert download.run(paths, settings, dry_run=True)["selected"] == 0  # not twice a day; nothing twice
    # MAX_ATTEMPTS does not override the day: still waiting
    assert download.run(paths, settings, dry_run=True, max_attempts=13)["selected"] == 0


def test_download_keeps_an_invalid_file_for_archive_org(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01")
    store.save()
    download.run(paths, settings, client=FakeClient(lambda url, kw: Response(200, b"<html>" * 500, url)),
                 sleep=lambda s: None)
    assert not paths.pdf("2026-02-01", "01022026-1").exists()
    assert paths.invalid_pdf("2026-02-01", "01022026-1").exists()
    dl = InfoStore(paths.infos, paths).load().get("downloadinfos", "01022026-1")
    assert dl["status"] == "failed" and dl["pdf_check"] == "corrupt" and dl["error"] == "corrupt"


def test_download_limit_of_tries(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01")
    dl = store.get("downloadinfos", "01022026-1")
    dl["attempts"] = 10
    store.put("downloadinfos", dl)
    store.save()
    assert download.run(paths, settings, dry_run=True)["selected"] == 0
    assert download.run(paths, settings, dry_run=True, max_attempts=13)["selected"] == 1


# -- pdfinfo

def test_pdfinfo_valid_and_corrupt(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01012026-1", "2026-01-01", downloadinfos="success")
    _decision(store, "01022026-1", "2026-02-01", downloadinfos="success")
    store.save()
    make_pdf(paths.pdf("2026-01-01", "01012026-1"), pages=2)
    paths.pdf("2026-02-01", "01022026-1").parent.mkdir(parents=True)
    paths.pdf("2026-02-01", "01022026-1").write_bytes(b"%PDF-1.4\nnot really a pdf\n" * 50)
    counts = pdfinfo.run(paths)
    assert counts["valid"] == 1 and counts["invalid: corrupt"] == 1
    after = InfoStore(paths.infos, paths).load()
    assert after.get("pdfinfos", "01012026-1")["page_count"] == 2
    assert after.get("downloadinfos", "01012026-1")["pdf_check"] == "valid"
    bad = after.get("downloadinfos", "01022026-1")
    assert bad["status"] == "failed" and bad["pdf_check"] == "corrupt" and bad["next_attempt_after_utc"]
    assert paths.invalid_pdf("2026-02-01", "01022026-1").exists()
    assert not paths.pdf("2026-02-01", "01022026-1").exists()
    assert pdfinfo.run(paths)["selected"] == 0


# -- wayback

def test_wayback_found_or_saved(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01012026-1", "2026-01-01")
    _decision(store, "01022026-1", "2026-02-01")
    store.save()

    def answer(url, kwargs):
        if url.startswith(wayback.CDX):
            if "01012026" in url:
                rows = [["timestamp", "original", "mimetype", "statuscode", "digest", "length"],
                        ["20260105101010", f"{BASE}01012026-1.pdf", "application/pdf", "200",
                         "CY65WXDM4VPAR5ITJIHHD2G7QPPSDAHX", "1234"]]
                return Response(200, json.dumps(rows).encode(), url)
            return Response(200, b"[]", url)
        if url == wayback.SAVE:
            assert kwargs["headers"]["Authorization"] == "LOW a:s"
            return Response(200, b'{"url": "x", "job_id": "spn2-1"}', url)
        if url.startswith(wayback.STATUS):
            return Response(200, json.dumps({"status": "success", "timestamp": "20261202120000",
                                             "original_url": f"{BASE}01022026-1.pdf"}).encode(), url)
        raise AssertionError(url)

    counts = wayback.run(paths, settings, client=FakeClient(answer), keys=("a", "s"))
    assert counts["found existing"] == 1 and counts["asked for"] == 1 and counts["saved: success"] == 1
    after = InfoStore(paths.infos, paths).load()
    found = after.get("waybackinfos", "01012026-1")
    assert found["status"] == "success" and found["found_existing"] and found["sha1"] == "CY65WXDM4VPAR5ITJIHHD2G7QPPSDAHX"
    assert "content_url" not in found and found["url"] == f"https://web.archive.org/web/20260105101010/{BASE}01012026-1.pdf"
    saved = after.get("waybackinfos", "01022026-1")
    assert saved["status"] == "success" and saved["found_existing"] is False and saved["job_id"] is None
    assert saved["archive_time"] == "2026-12-02 12:00:00"


def test_wayback_a_failed_save_waits_for_tomorrow_and_the_limit(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01")
    store.save()

    def answer(url, kwargs):
        if url.startswith(wayback.CDX):
            return Response(200, b"[]", url)
        return Response(429, b'{"message": "too many"}', url, {}, "http 429")

    counts = wayback.run(paths, settings, client=FakeClient(answer), keys=("a", "s"))
    assert counts["failed: save"] == 1
    row = InfoStore(paths.infos, paths).load().get("waybackinfos", "01022026-1")
    assert row["status"] == "failed" and row["attempts"] == 1 and row["error"] == "save: too many"
    assert wayback.run(paths, settings, dry_run=True)["selected"] == 0


def test_wayback_without_keys_only_looks_up(paths, settings, monkeypatch):
    monkeypatch.delenv("IA_ACCESS_KEY", raising=False)
    monkeypatch.delenv("IA_SECRET_KEY", raising=False)
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01")
    store.save()
    client = FakeClient(lambda url, kw: Response(200, b"[]", url))
    counts = wayback.run(paths, settings, client=client)
    assert counts["no copy; not asked for (no keys)"] == 1
    assert all(method == "GET" for method, _ in client.requests)
    assert InfoStore(paths.infos, paths).load().get("waybackinfos", "01022026-1")["status"] == "not_attempted"


# -- archive

class FakeIA:
    def __init__(self, existing=(), fail=False):
        self.existing, self.uploads, self.changes, self.fail = set(existing), [], [], fail

    def exists(self, identifier):
        return identifier in self.existing

    def upload(self, identifier, path, name, metadata):
        if self.fail:
            raise RuntimeError("upload: http 503")
        assert path.exists()
        self.uploads.append((identifier, path.name, name, metadata))
        self.existing.add(identifier)

    def modify(self, identifier, metadata):
        self.changes.append((identifier, metadata))


def _downloaded(paths, keys):
    store = InfoStore(paths.infos, paths)
    for key, listed_date in keys:
        _decision(store, key, listed_date, downloadinfos="success")
        content = make_pdf(paths.pdf(listed_date, key))
        dl = store.get("downloadinfos", key)
        dl.update(pdf_check="valid", sha1=sha1_b32_bytes(content))
        store.put("downloadinfos", dl)
    store.save()


def test_archive_stops_at_the_limit_until_the_collection_is_set(paths, settings):
    _downloaded(paths, [("01012026-1", "2026-01-01"), ("01022026-1", "2026-02-01"), ("01032026-1", "2026-03-01")])
    settings["archive"]["max_items_without_collection"] = 2
    ia = FakeIA()
    counts = archive.run(paths, settings, ia=ia, sleep=lambda s: None)
    assert counts["made"] == 2 and [u[0] for u in ia.uploads] == [
        "in.gov.maharashtra.cabinet.01032026-1", "in.gov.maharashtra.cabinet.01022026-1"]  # newest first
    meta = ia.uploads[0][3]
    assert meta["collection"] == "opensource" and meta["mediatype"] == "texts" and meta["date"] == "2026-03-01"
    assert meta["pdf_check"] == "valid" and meta["title_mr"] == "मंत्रिमंडळ निर्णय 01032026-1"
    store = InfoStore(paths.infos, paths).load()
    made = store.get("archiveinfos", "01032026-1")
    assert made["sha1"] == sha1_b32_file(paths.pdf("2026-03-01", "01032026-1")) and made["pdf_check"] == "valid"
    assert store.get("archiveinfos", "01012026-1")["status"] == "not_attempted"
    assert archive.run(paths, settings, ia=ia, sleep=lambda s: None)["made"] == 0
    settings["archive"]["collection"] = "mahcabdec"
    counts = archive.run(paths, settings, ia=ia, sleep=lambda s: None)
    assert counts["made"] == 1 and counts["updated"] == 2
    assert ia.uploads[-1][3]["collection"] == "mahcabdec"
    assert all(change == {"collection": "mahcabdec"} for _, change in ia.changes)


def test_archive_takes_an_invalid_file_and_replaces_it_later(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01", downloadinfos="failed")
    dl = store.get("downloadinfos", "01022026-1")
    dl.update(pdf_check="corrupt", sha1=sha1_b32_bytes(b"<html>"))
    store.put("downloadinfos", dl)
    store.save()
    paths.invalid_pdf("2026-02-01", "01022026-1").parent.mkdir(parents=True, exist_ok=True)
    paths.invalid_pdf("2026-02-01", "01022026-1").write_bytes(b"<html>")
    ia = FakeIA()
    assert archive.run(paths, settings, ia=ia, sleep=lambda s: None)["made with a file corrupt"] == 1
    assert ia.uploads[0][1] == "01022026-1.invalid.pdf" and ia.uploads[0][2] == "01022026-1.pdf"
    assert ia.uploads[0][3]["pdf_check"] == "corrupt"
    # a good PDF comes on a later try: it takes the bad one's place in the same item
    store = InfoStore(paths.infos, paths).load()
    content = make_pdf(paths.pdf("2026-02-01", "01022026-1"))
    dl = store.get("downloadinfos", "01022026-1")
    dl.update(status="success", pdf_check="valid", sha1=sha1_b32_bytes(content))
    store.put("downloadinfos", dl)
    store.save()
    counts = archive.run(paths, settings, ia=ia, sleep=lambda s: None)
    assert counts["bad file replaced by a good PDF"] == 1
    assert ia.uploads[-1][1] == "01022026-1.pdf" and ia.uploads[-1][3]["pdf_check"] == "valid"
    row = InfoStore(paths.infos, paths).load().get("archiveinfos", "01022026-1")
    assert row["pdf_check"] == "valid" and row["pdf_replaced_at_utc"] and row["sha1"] == sha1_b32_bytes(content)


def test_archive_waits_for_pdfinfo_and_counts_failed_tries(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01", downloadinfos="success")
    store.save()
    make_pdf(paths.pdf("2026-02-01", "01022026-1"))
    assert archive.run(paths, settings, ia=FakeIA(), dry_run=True)["waiting"] == 0  # not read by pdfinfo yet
    pdfinfo.run(paths)
    counts = archive.run(paths, settings, ia=FakeIA(fail=True), sleep=lambda s: None)
    assert counts["failed"] == 1
    row = InfoStore(paths.infos, paths).load().get("archiveinfos", "01022026-1")
    assert row["attempts"] == 1 and row["next_attempt_after_utc"]
    assert archive.run(paths, settings, ia=FakeIA(), dry_run=True)["waiting"] == 0  # tomorrow


def test_archive_records_an_existing_item_and_adds_the_wayback_url_later(paths, settings):
    _downloaded(paths, [("01012026-1", "2026-01-01"), ("01022026-1", "2026-02-01")])
    ia = FakeIA(existing={"in.gov.maharashtra.cabinet.01012026-1"})
    counts = archive.run(paths, settings, ia=ia, sleep=lambda s: None)
    assert counts["found existing"] == 1 and counts["made"] == 1
    store = InfoStore(paths.infos, paths).load()
    assert store.get("archiveinfos", "01012026-1")["found_existing"] is True
    assert store.get("archiveinfos", "01022026-1")["wayback_url_added"] is False
    wb = store.get("waybackinfos", "01022026-1")
    wb.update(status="success", url=f"https://web.archive.org/web/20261202120000/{BASE}01022026-1.pdf")
    store.put("waybackinfos", wb)
    store.save()
    counts = archive.run(paths, settings, ia=ia, sleep=lambda s: None)
    assert counts["updated"] == 1 and ia.changes[0][1]["wayback_url"].startswith("https://web.archive.org/")
    assert InfoStore(paths.infos, paths).load().get("archiveinfos", "01022026-1")["wayback_url_added"] is True
