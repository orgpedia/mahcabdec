import json

from mahcabdec_import import crawl, register
from mahcabdec_import.lib.infos import STATUS_KINDS, InfoStore


def _crawl(paths, settings, site, **kwargs):
    return crawl.run(settings, paths, client=site, **kwargs)


def test_crawl_follows_next_and_stops(paths, settings, site):
    counts = _crawl(paths, settings, site)
    assert counts["en pages"] == 2 and counts["en rows"] == 26
    # Marathi: page 2 comes back as page 1 again (as the site does past the end): stopped, not looped
    assert counts["mr pages"] == 1 and counts["mr rows"] == 15
    run_dir = next(paths.crawl.iterdir())
    assert run_dir.name.endswith("-crawl")
    info = json.loads((run_dir / "run.json").read_text())
    assert info["languages"]["en"]["stopped"] == "page 2 is the last (no '>')"
    assert "repeats" in info["languages"]["mr"]["stopped"] and info["complete"]
    assert (run_dir / "en" / "page-001.html").exists() and (run_dir / "en" / "page-002.html").exists()
    assert "ChangeCurrentCulture/1" in site.requests[0]


def test_crawl_stops_at_a_page_older_than_the_window(paths, settings, site):
    counts = _crawl(paths, settings, site, languages=("en",), since="2026-12-01")
    assert counts["en pages"] == 1


def test_wrong_language_marks_the_run_incomplete(paths, settings, site):
    site.pages[("en", 1)] = "mr-page-001.html"
    counts = _crawl(paths, settings, site, languages=("en",))
    assert counts["incomplete"] == 1 and counts["en rows"] == 0


def test_register_merges_languages_and_keys_without_a_domain(paths, settings, site):
    _crawl(paths, settings, site)
    counts = register.run(paths)
    assert counts["new decisions"] == 26
    store = InfoStore(paths.infos, paths).load()
    first = store.get("urlinfos", "25112026-1")
    assert first["title_en"] == "Cabinet Decisions 25/11/2026 (Meeting No. 45)"
    assert first["title_mr"] == "मंत्रिमंडळाचे निर्णय 25/11/2026 (बैठक क्रमांक 45)"
    assert first["meeting_nos"] == [45] and first["listed_date"] == "2026-11-25"
    assert "domain_code" not in first and store.where["25112026-1"] == ("", "2026")
    old = store.get("urlinfos", "12012009-1")
    assert old["title_en"] == "Cabinet Decision (12.01.2009)" and old["title_mr"] == ""
    assert first["record_date"] == "2026-11-25" and first["listed"] is True
    assert first["first_seen_utc"].endswith("Z") and first["first_seen_utc"] == first["last_seen_utc"]
    for kind in STATUS_KINDS:  # register writes urlinfos only; no line means not_attempted
        assert not store.has(kind, "25112026-1") and store.get(kind, "25112026-1")["status"] == "not_attempted"
        assert not (paths.infos / kind).exists()
    lines = paths.pdfs_txt.read_text().splitlines()
    assert len(lines) == 26 and lines[0] == "2026-11/25112026-1" and lines[-1] == "2009-01/12012009-1"
    assert (paths.infos / "urlinfos" / "2009.jsonl").exists()
    assert not (paths.infos / "cabinet").exists()


def test_register_again_changes_nothing(paths, settings, site):
    _crawl(paths, settings, site)
    register.run(paths)
    path = paths.infos / "urlinfos" / "2026.jsonl"
    before = path.read_text()
    counts = register.run(paths)
    assert counts["new decisions"] == 0 and counts["files written"] == 0
    assert path.read_text() == before


def _rows(run_dir, lang, rows):
    (run_dir / lang).mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text("{}")
    with (run_dir / lang / "rows.jsonl").open("w") as handle:
        for sr, url, d in rows:
            handle.write(json.dumps({"sr_no": sr, "title": f"t {sr}", "listed_date": d, "size_listed": "1",
                                     "source_url": url, "file_name": url.rsplit("/", 1)[-1],
                                     "crawl_date": "2026-12-02", "run_id": run_dir.name}) + "\n")


def test_two_decisions_on_one_date_numbered_oldest_first_and_kept(paths):
    base = "https://maharashtra.gov.in/Upload/PDF/"
    _rows(paths.crawl / "r1", "en", [(10, base + "b.pdf", "2024-01-11"), (11, base + "a.pdf", "2024-01-11")])
    register.run(paths, "r1")
    store = InfoStore(paths.infos, paths).load()
    assert store.get("urlinfos", "11012024-1")["source_url"] == base + "a.pdf"  # listed lower: the older
    assert store.get("urlinfos", "11012024-2")["source_url"] == base + "b.pdf"
    _rows(paths.crawl / "r2", "en", [(1, base + "c.pdf", "2024-01-11"), (11, base + "b.pdf", "2024-01-11"),
                                     (12, base + "a.pdf", "2024-01-11")])
    register.run(paths, "r2")
    store = InfoStore(paths.infos, paths).load()
    assert store.get("urlinfos", "11012024-3")["source_url"] == base + "c.pdf"
    assert store.get("urlinfos", "11012024-1")["source_url"] == base + "a.pdf"
