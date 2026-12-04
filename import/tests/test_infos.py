import json
from datetime import datetime, timezone

import pytest

from mahcabdec_import.lib.infos import (
    InfoError, InfoStore, may_try, new_status_row, next_day_utc, partition_month, partition_year,
)
from mahcabdec_import.lib.paths import Paths


def test_dates():
    assert partition_year("2026-09-29") == "2026"
    assert partition_month("2026-09-29") == "2026-09"
    assert partition_year("") == "unknown"


def test_paths_without_domains(tmp_path):
    p = Paths(tmp_path, with_domains=False)
    assert p.pdf("2026-11-25", "25112026-1") == tmp_path / "pdfs" / "2026-11" / "25112026-1.pdf"
    assert p.invalid_pdf("2026-11-25", "k").name == "k.invalid.pdf"
    assert p.pdfs_txt_line("2026-11-25", "25112026-1") == "2026-11/25112026-1"
    assert p.dataset_pdf("2026-11-25", "25112026-1") == "pdfs/2026-11/25112026-1.pdf"
    assert p.info_file(tmp_path, "", "urlinfos", "2026") == tmp_path / "urlinfos" / "2026.jsonl"
    with pytest.raises(ValueError):
        p.pdf("2026-11-25", "k", domain="cabinet")


def test_paths_with_domains(tmp_path):
    p = Paths(tmp_path, with_domains=True, layout="zips")
    assert p.pdf("2026-11-25", "k", "mahfin") == tmp_path / "pdfs" / "mahfin" / "2026-11" / "k.pdf"
    assert p.pdfs_txt_line("2026-11-25", "k", "mahfin") == "mahfin/2026-11/k"
    assert p.dataset_pdf("2026-11-25", "k", "mahfin") == "pdfs/mahfin/2026-11.zip"
    assert p.info_file(tmp_path, "", "urlinfos", "2026") == tmp_path / "unknown" / "urlinfos" / "2026.jsonl"


def test_put_save_load(tmp_path):
    paths = Paths(tmp_path, with_domains=False)
    store = InfoStore(tmp_path, paths)
    store.put("downloadinfos", new_status_row("k1"), "2026")
    store.put("downloadinfos", new_status_row("k0"), "2026")
    assert store.save() == 1
    path = tmp_path / "downloadinfos" / "2026.jsonl"
    assert [json.loads(line)["record_key"] for line in path.read_text().splitlines()] == ["k0", "k1"]
    again = InfoStore(tmp_path, paths).load()
    assert again.get("downloadinfos", "k1")["status"] == "not_attempted"
    assert again.where["k1"] == ("", "2026")


def test_partial_load_keeps_other_lines(tmp_path):
    paths = Paths(tmp_path, with_domains=False)
    store = InfoStore(tmp_path, paths)
    store.put("hfinfos", new_status_row("a"), "2025")
    store.put("hfinfos", new_status_row("b"), "2025")
    store.save()
    partial = InfoStore(tmp_path, paths)  # nothing loaded
    partial.put("hfinfos", new_status_row("c"), "2025")
    partial.save()
    assert sorted(InfoStore(tmp_path, paths).load().rows["hfinfos"]) == ["a", "b", "c"]


def test_a_record_stays_in_its_year_and_a_domain_store_needs_one(tmp_path):
    store = InfoStore(tmp_path, Paths(tmp_path, with_domains=False))
    store.put("urlinfos", {"record_key": "a"}, "2025")
    with pytest.raises(InfoError):
        store.put("hfinfos", new_status_row("a"), "2026")
    with pytest.raises(InfoError):
        store.put("hfinfos", new_status_row("z"))
    with pytest.raises(InfoError):
        InfoStore(tmp_path, Paths(tmp_path, with_domains=True)).put("urlinfos", {"record_key": "b"}, "2025")


def test_a_try_a_day():
    noon_ist = datetime(2026, 12, 3, 6, 30, tzinfo=timezone.utc)
    assert next_day_utc(noon_ist) == "2026-12-03T18:30:00Z"  # midnight in India
    row = new_status_row("k")
    assert may_try(row, 10)
    row.update(attempts=1, next_attempt_after_utc="2026-12-03T18:30:00Z")
    assert not may_try(row, 10, now="2026-12-03T10:00:00Z")
    assert may_try(row, 10, now="2026-12-03T18:30:00Z")
    row["attempts"] = 10
    assert not may_try(row, 10, now="2026-12-04T00:00:00Z") and may_try(row, 13, now="2026-12-04T00:00:00Z")
