import json

import pytest
from mahcabdec import made


def task(root, names, revision=1):
  out = root / made.TASK / "output"
  out.mkdir(parents=True, exist_ok=True)
  for n in names:
    (out / f"{n}.pdf.govdoc.json.zst").write_bytes(f"{n} {revision}".encode())
    (out / f"{n}.pdf.status.json").write_text(json.dumps({"state": {"last_revision": revision}}))
  (root / made.TASK / "cache/ab").mkdir(parents=True, exist_ok=True)
  (root / made.TASK / "cache/ab/abc.json").write_text("{}")


def test_pack_then_unpack_elsewhere(tmp_path, capsys):
  store, here, there = tmp_path / "store", tmp_path / "here", tmp_path / "there"
  task(here, ["a", "b"])
  made.pack(here, store)
  first = (store / made.TASK / "output.tar").read_bytes()
  made.pack(here, store)
  assert (store / made.TASK / "output.tar").read_bytes() == first and "as before" in capsys.readouterr().out
  task(there, ["a"], revision=5)  # later here than in the archive: kept
  made.unpack(there, store)
  out = there / made.TASK / "output"
  assert (out / "a.pdf.govdoc.json.zst").read_text() == "a 5" and (out / "b.pdf.govdoc.json.zst").read_text() == "b 1"


def test_never_less_for_more(tmp_path):
  store, here, less = tmp_path / "store", tmp_path / "here", tmp_path / "less"
  task(here, ["a", "b"])
  made.pack(here, store)
  task(less, ["a"])
  with pytest.raises(SystemExit):
    made.pack(less, store)


def test_the_decisions_by_year_with_their_list(tmp_path):
  from docflow.util.dataset import read_index, sha1_b32
  store, here = tmp_path / "store", tmp_path / "here"
  task(here, ["a"])
  out = here / made.DECISIONS / "output"
  out.mkdir(parents=True)
  for key in ("18072024-1", "01122026-1", "06122026-1"):
    (out / f"{key}.json").write_text(f'"{key}"\n')
  (out / "decisions.jsonl").write_text("{}")
  made.pack(here, store)
  rows = read_index(store / made.DECISIONS / made.LIST)
  assert [(r.zip, r.member) for r in rows] == [(f"flow/extract_decisions_/{y}.zip", f"{k}.json") for y, k in (
    ("2024", "18072024-1"), ("2026", "01122026-1"), ("2026", "06122026-1"))]
  for r in rows:
    data = (store / r.zip).read_bytes()[r.start:r.end + 1]
    assert data == (out / r.member).read_bytes() and sha1_b32(data) == r.sha1 and r.size == len(data)
  (out / "01122026-1.json").unlink()
  with pytest.raises(SystemExit):
    made.pack(here, store)
