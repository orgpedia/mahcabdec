"""convert_0_4 on records of the 0.1 shape, to_import_1_1 after it, then check."""

import json

from mahcabdec_import import check
from mahcabdec_import.lib.hashes import sha1_b32_file
from mahcabdec_import.lib.infos import InfoStore
from mahcabdec_import.onetime import convert_0_4, to_import_1_1


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def _old_repo(paths):
    key, old = "25112026-1", paths.infos / "cabinet"
    status = {"record_key": key, "status": "not_attempted", "attempts": 0, "error": "", "next_attempt_after_utc": None,
              "updated_at_utc": "2026-12-02T15:00:00Z"}
    _write(old / "urlinfos" / "2026.jsonl", [{"record_key": key, "domain_code": "cabinet", "listed_date": "2026-11-25",
                                              "source_url": "https://maharashtra.gov.in/Upload/PDF/a.pdf",
                                              "title_en": "Cabinet Decisions 25/11/2026", "title_mr": "x",
                                              "first_seen_crawl_date": "2026-12-02",
                                              "last_seen_crawl_date": "2026-12-02"}])
    _write(old / "downloadinfos" / "2026.jsonl", [status | {"status": "success", "attempts": 1, "sha256": "ab" * 32}])
    _write(old / "pdfinfos" / "2026.jsonl", [status])
    _write(old / "hfinfos" / "2026.jsonl", [status])
    _write(old / "waybackinfos" / "2026.jsonl", [status | {"status": "success", "url": "https://web.archive.org/web/1/a",
                                                           "content_url": "https://web.archive.org/web/1id_/a"}])
    _write(old / "archiveinfos" / "2026.jsonl", [status | {"status": "success", "found_existing": False,
                                                           "identifier": "in.gov.maharashtra.cabinet." + key}])
    pdf = paths.pdfs / "cabinet" / "2026-11" / f"{key}.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1.4 x")
    return key


def test_convert_then_check(paths, settings):
    key = _old_repo(paths)
    counts = convert_0_4.run(paths)
    assert counts["PDF months moved"] == 1 and counts["info files written"] == 6
    pdf = paths.pdf("2026-11-25", key)
    assert pdf.exists() and not (paths.pdfs / "cabinet").exists()
    assert (paths.logs / "before-0.4" / "infos-cabinet" / "urlinfos" / "2026.jsonl").exists()
    store = InfoStore(paths.infos, paths).load()
    assert "domain_code" not in store.get("urlinfos", key)
    dl = store.get("downloadinfos", key)
    assert "sha256" not in dl and dl["sha1"] == sha1_b32_file(pdf)
    assert "content_url" not in store.get("waybackinfos", key)
    assert store.get("archiveinfos", key)["sha1"] == dl["sha1"]
    assert convert_0_4.run(paths)["infos already in the 0.4 layout"] == 1  # once
    problems, _ = check.run(paths, settings)
    assert any("shared fields" in p for p in problems)  # 0.4, not 1.1 yet
    counts = to_import_1_1.run(paths)
    assert counts["urlinfos converted"] == 1
    url = InfoStore(paths.infos, paths).load().get("urlinfos", key)
    assert url["record_date"] == url["listed_date"] and url["listed"] is True and "first_seen_crawl_date" not in url
    assert to_import_1_1.run(paths)["nothing to do"] == 1  # once
    problems, report = check.run(paths, settings)
    assert problems == [] and "| 2026-11 |" in report


def test_check_finds_the_old_shape(paths, settings):
    _old_repo(paths)
    (paths.infos / "cabinet").rename(paths.infos / "tmp")
    for kind_dir in (paths.infos / "tmp").iterdir():
        kind_dir.rename(paths.infos / kind_dir.name)
    to_import_1_1.run(paths)
    problems, _ = check.run(paths, settings)
    assert any("with a domain" in p for p in problems) and any("SHA-1 in base32" in p for p in problems)
