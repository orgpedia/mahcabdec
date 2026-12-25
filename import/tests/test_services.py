"""download, pdfinfo, push_wayback and push_archive, against fakes of the site, the Wayback Machine and archive.org."""

import json
import zlib

import pypdfium2 as pdfium

from mahcabdec_import import download, pdfinfo
from mahcabdec_import import push_archive as archive
from mahcabdec_import import push_wayback as wayback
from mahcabdec_import.lib.hashes import sha1_b32_bytes, sha1_b32_file
from mahcabdec_import.lib.http import Response
from mahcabdec_import.lib.infos import STATUS_KINDS, InfoStore, new_status_row

BASE = "https://maharashtra.gov.in/Upload/PDF/"


def make_png(width, height):
    """A whole grey PNG: where Pillow is installed, the file check opens it."""
    def chunk(kind, data):
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    head = width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x00\x00\x00\x00"
    rows = zlib.compress((b"\x00" + b"\x80" * width) * height)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", rows) + chunk(b"IEND", b"")



def make_pdf(path, pages=1):
    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(595, 842)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    doc.close()
    return path.read_bytes()


def _decision(store, key, listed_date, **status):
    store.put("urlinfos", {"record_key": key, "record_date": listed_date, "listed_date": listed_date,
                           "source_url": f"{BASE}{key}.pdf", "listed": True, "first_seen_utc": listed_date,
                           "last_seen_utc": listed_date, "title_en": f"Cabinet Decisions {key}",
                           "title_mr": f"मंत्रिमंडळ निर्णय {key}", "meeting_nos": [1]}, listed_date[:4])
    for kind in STATUS_KINDS:  # no line means not_attempted (import.md 1.1 §I3)
        if kind in status:
            store.put(kind, new_status_row(key, status[kind]))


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
    assert ok["pdf_check"] == "valid" and "format" not in ok and ok["last_modified"] == "Tue, 01 Dec 2026 10:28:51 GMT"
    assert paths.pdf("2026-02-01", "01022026-1").exists()
    bad = after.get("downloadinfos", "01012026-1")
    assert bad["status"] == "failed" and bad["attempts"] == 1 and bad["http_status"] == 404
    assert bad["next_attempt_after_utc"]  # tomorrow
    assert download.run(paths, settings, dry_run=True)["selected"] == 0  # not twice a day; nothing twice
    # MAX_ATTEMPTS does not override the day: still waiting
    assert download.run(paths, settings, dry_run=True, max_attempts=13)["selected"] == 0


def test_download_keeps_no_invalid_file(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01")
    _decision(store, "01032026-1", "2026-03-01")
    store.save()
    bodies = {"01022026": b"<html>" * 500, "01032026": b"%PDF-1.4\nnot really a pdf\n" * 50}
    download.run(paths, settings, client=FakeClient(lambda url, kw: Response(200, bodies[url[-14:-6]], url)),
                 sleep=lambda s: None)
    after = InfoStore(paths.infos, paths).load()
    for key in ("01022026-1", "01032026-1"):
        assert not list(paths.pdfs.rglob(f"{key}*"))  # nothing kept (import.md 1.1 §I7 rule 4)
        dl = after.get("downloadinfos", key)
        assert dl["status"] == "failed" and dl["pdf_check"] == "corrupt" and dl["error"] == "corrupt"
        assert dl["sha1"] and dl["next_attempt_after_utc"]


def test_download_keeps_an_image_as_it_came(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01")
    store.save()
    png = make_png(10, 20)
    download.run(paths, settings, client=FakeClient(lambda url, kw: Response(200, png, url)), sleep=lambda s: None)
    dl = InfoStore(paths.infos, paths).load().get("downloadinfos", "01022026-1")
    assert dl["status"] == "success" and dl["format"] == "png" and dl["pdf_check"] == "valid"
    assert paths.pdf("2026-02-01", "01022026-1", ext="png").read_bytes() == png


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

def test_pdfinfo_measures_and_decides_nothing(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01012026-1", "2026-01-01", downloadinfos="success")
    _decision(store, "01022026-1", "2026-02-01", downloadinfos="success")
    store.save()
    make_pdf(paths.pdf("2026-01-01", "01012026-1"), pages=2)
    paths.pdf("2026-02-01", "01022026-1").parent.mkdir(parents=True)
    paths.pdf("2026-02-01", "01022026-1").write_bytes(b"%PDF-1.4\nnot really a pdf\n" * 50)
    counts = pdfinfo.run(paths)
    assert counts["measured"] == 1 and counts["not measured: corrupt"] == 1
    after = InfoStore(paths.infos, paths).load()
    assert after.get("pdfinfos", "01012026-1")["page_count"] == 2
    assert after.get("pdfinfos", "01022026-1")["status"] == "failed"
    assert after.get("downloadinfos", "01022026-1")["status"] == "success"  # the download is not pdfinfo's
    assert paths.pdf("2026-02-01", "01022026-1").exists()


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
    after = InfoStore(paths.infos, paths).load()
    assert after.get("waybackinfos", "01022026-1")["status"] == "not_attempted"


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


def test_archive_skips_an_invalid_download_until_a_valid_one_comes(paths, settings):
    store = InfoStore(paths.infos, paths)
    _decision(store, "01022026-1", "2026-02-01", downloadinfos="failed")
    dl = store.get("downloadinfos", "01022026-1")
    dl.update(pdf_check="corrupt", sha1=sha1_b32_bytes(b"<html>"))
    store.put("downloadinfos", dl)
    store.save()
    ia = FakeIA()
    assert archive.run(paths, settings, ia=ia, sleep=lambda s: None)["skipped: the download is empty or corrupt"] == 1
    assert ia.uploads == []
    assert InfoStore(paths.infos, paths).load().get("archiveinfos", "01022026-1")["status"] == "skipped"
    # a valid file comes on a later try: it goes up
    store = InfoStore(paths.infos, paths).load()
    content = make_pdf(paths.pdf("2026-02-01", "01022026-1"))
    dl = store.get("downloadinfos", "01022026-1")
    dl.update(status="success", pdf_check="valid", sha1=sha1_b32_bytes(content))
    store.put("downloadinfos", dl)
    store.save()
    assert archive.run(paths, settings, ia=ia, sleep=lambda s: None)["made"] == 1
    assert ia.uploads[-1][2] == "01022026-1.pdf" and ia.uploads[-1][3]["pdf_check"] == "valid"


def test_archive_refusal_is_final(paths, settings):
    _downloaded(paths, [("01022026-1", "2026-02-01")])

    class Refusing(FakeIA):
        def upload(self, *args):
            raise RuntimeError("Uploaded content is unacceptable")

    assert archive.run(paths, settings, ia=Refusing(), sleep=lambda s: None)["rejected by archive.org (final)"] == 1
    assert InfoStore(paths.infos, paths).load().get("archiveinfos", "01022026-1")["status"] == "rejected"
    assert archive.run(paths, settings, ia=FakeIA(), dry_run=True)["waiting"] == 0


def test_archive_does_nothing_when_disabled(paths, settings):
    _downloaded(paths, [("01022026-1", "2026-02-01")])
    settings["archive"]["enabled"] = False
    assert archive.run(paths, settings, ia=FakeIA())["disabled"] == 1
    assert archive.needed_from_dataset(paths, settings) == []


def test_archive_counts_failed_tries(paths, settings):
    _downloaded(paths, [("01022026-1", "2026-02-01")])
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


def test_download_tries_the_url_with_one_space_on_a_404(paths, settings, tmp_path):
    """The site's typo: 'Cabinet Decision  06-06-12 ( Meeting No.74).pdf' is stored with one space."""
    pdf = make_pdf(tmp_path / "x.pdf")
    store = InfoStore(paths.infos, paths)
    _decision(store, "18062012-1", "2012-06-18")
    url = store.get("urlinfos", "18062012-1")
    listed = f"{BASE}Cabinet%20Decision%20%2006-06-12%20(%20Meeting%20No.74).pdf"
    url["source_url"] = listed
    store.put("urlinfos", url)
    store.save()
    single = f"{BASE}Cabinet%20Decision%2006-06-12%20(%20Meeting%20No.74).pdf"
    assert download.candidate_urls(listed) == [listed, single]
    assert download.candidate_urls(single) == [single]
    client = FakeClient(lambda u, kw: Response(200, pdf, u) if u == single else Response(404, None, u, {}, "http 404"))
    counts = download.run(paths, settings, client=client, sleep=lambda s: None)
    assert counts["downloaded"] == 1 and [u for _, u in client.requests] == [listed, single]
    dl = InfoStore(paths.infos, paths).load().get("downloadinfos", "18062012-1")
    assert dl["status"] == "success" and dl["url_fetched"] == single and dl["attempts"] == 1


def test_archive_subjects_by_ministry():
    from mahcabdec_import.push_archive import ministry_of, subjects

    assert ministry_of("2026-11-25") == ("Third Devendra Fadnavis ministry", "Devendra Fadnavis")
    assert ministry_of("2024-12-05") == ("Third Devendra Fadnavis ministry", "Devendra Fadnavis")  # sworn in that day
    assert ministry_of("2024-12-04") == ("Eknath Shinde ministry", "Eknath Shinde")  # caretaker until then
    assert ministry_of("2019-11-25") == ("Second Devendra Fadnavis ministry", "Devendra Fadnavis")
    assert ministry_of("2014-10-05") == ("President's rule", "")
    assert ministry_of("2009-01-12") == ("First Ashok Chavan ministry", "Ashok Chavan")
    assert ministry_of("2008-01-01") is None
    url = {"record_date": "2026-11-26", "title_date": "2026-11-25"}
    assert subjects(url) == ["Cabinet Decisions", "मंत्रिमंडळ निर्णय", "Maharashtra", "Third Devendra Fadnavis ministry",
                             "Devendra Fadnavis"]
    assert subjects({"record_date": "2014-10-05", "title_date": ""})[-1] == "President's rule"


def test_wayback_a_job_pending_too_long_is_checked_in_the_index(paths, settings):
    from mahcabdec_import import push_wayback as wb_mod

    store = InfoStore(paths.infos, paths)
    _decision(store, "01012026-1", "2026-01-01")
    _decision(store, "01022026-1", "2026-02-01")
    for key in ("01012026-1", "01022026-1"):
        row = store.get("waybackinfos", key)
        row.update(status="pending", attempts=1, job_id=f"spn2-{key}", asked_at_utc="2026-12-03T10:00:00Z")
        store.put("waybackinfos", row)
    store.save()

    def answer(url, kwargs):
        if url.startswith(wb_mod.STATUS):
            return Response(200, b'{"status": "pending"}', url)  # a lost job: pending for ever
        if url.startswith(wb_mod.CDX) and "01012026" in url:
            rows = [["timestamp", "original", "mimetype", "statuscode", "digest", "length"],
                    ["20261203101500", f"{BASE}01012026-1.pdf", "application/pdf", "200", "A" * 32, "99"]]
            return Response(200, json.dumps(rows).encode(), url)
        if url.startswith(wb_mod.CDX):
            return Response(200, b"[]", url)
        raise AssertionError(url)

    counts = wb_mod.run(paths, settings, client=FakeClient(answer), keys=("a", "s"))
    after = InfoStore(paths.infos, paths).load()
    ok, lost = after.get("waybackinfos", "01012026-1"), after.get("waybackinfos", "01022026-1")
    assert ok["status"] == "success" and ok["archive_time"] == "2026-12-03 10:15:00" and ok["job_id"] is None
    assert lost["status"] == "failed" and "lost" in lost["error"] and lost["attempts"] == 1
    assert lost["next_attempt_after_utc"]  # asked again tomorrow


def test_wayback_stops_asking_at_the_limit_of_active_sessions(paths, settings):
    from mahcabdec_import import push_wayback as wb_mod

    store = InfoStore(paths.infos, paths)
    _decision(store, "01012026-1", "2026-01-01")
    _decision(store, "01022026-1", "2026-02-01")
    store.save()
    asked = []

    def answer(url, kwargs):
        if url.startswith(wb_mod.CDX):
            return Response(200, b"[]", url)
        if url == wb_mod.SAVE:
            asked.append(url)
            return Response(429, b'{"status": "error", "message": "You have already reached the limit of active '
                                 b'sessions."}', url, {}, "http 429")
        raise AssertionError(url)

    counts = wb_mod.run(paths, settings, client=FakeClient(answer), keys=("a", "s"))
    assert len(asked) == 1  # stopped asking after the first refusal
    after = InfoStore(paths.infos, paths).load()
    for key in ("01012026-1", "01022026-1"):
        assert after.get("waybackinfos", key)["attempts"] == 0  # no try charged
