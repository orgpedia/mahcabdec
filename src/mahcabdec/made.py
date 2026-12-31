"""What the flow made that is not in git, as two files for the dataset (`make push_made`, `make pull_made`), so a new
machine or a GitHub runner makes nothing again:

  flow/build_doc_/output.tar     each PDF's GovDoc file and its status record (which steps ran, with what)
  flow/build_doc_/cache.tar.zst  the free answers (Tesseract's, unipdf's): a step that reads a page again gets the same
                                 words. Tesseract's are kept by its version: another version reads the page itself

  flow/extract_decisions_/<YYYY>.zip    the decisions (in git too), a JSON file a PDF, by the year of the listing's date
  flow/extract_decisions_/extract_decisions__index.tsv    each file's place in its zip and its SHA-1: a reader (mahSearch)
                                 finds what is new by it, and fetches one file by its bytes (docflow.util.dataset)

The paid answers (export/build_doc_/responses/) are in git. The same files make the same archive, byte for byte, so
nothing is sent when nothing changed. Never less for more: an archive that would lose a file of the last is not made.
"""

import io
import json
import tarfile
import zipfile
from pathlib import Path
from typing import Callable, Optional

import zstandard
from docflow.util.dataset import read_index, write_index

TASK = Path("flow/build_doc_")
DECISIONS = Path("flow/extract_decisions_")
LIST = "extract_decisions__index.tsv"
STATUS, GOVDOC = ".status.json", ".govdoc.json.zst"


def _members(raw: bytes) -> dict[str, bytes]:
  with tarfile.open(fileobj=io.BytesIO(raw)) as t:
    return {m.name: t.extractfile(m).read() for m in t if m.isfile()}  # type: ignore[union-attr]


def read(path: Path) -> dict[str, bytes]:
  if not path.exists():
    return {}
  raw = path.read_bytes()
  if path.suffix == ".zst":
    raw = zstandard.ZstdDecompressor().stream_reader(raw).read()
  return _members(raw)


def write(path: Path, files: dict[str, bytes]) -> bool:
  """The archive written if it is another one. Names in order, no times nor owners."""
  if lost := sorted(set(read(path)) - set(files)):
    raise SystemExit(f"{path}: would lose {len(lost)} files it has ({', '.join(lost[:3])}); make pull_made first")
  buf = io.BytesIO()
  with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as t:
    for name in sorted(files):
      info = tarfile.TarInfo(name)
      info.size = len(files[name])
      t.addfile(info, io.BytesIO(files[name]))
  raw = buf.getvalue()
  if path.suffix == ".zst":
    raw = zstandard.ZstdCompressor(level=10).compress(raw)
  if path.exists() and path.read_bytes() == raw:
    return False
  path.parent.mkdir(parents=True, exist_ok=True)
  part = path.with_name(path.name + ".part")
  part.write_bytes(raw)
  part.replace(path)
  return True


def _revision(raw: Optional[bytes]) -> int:
  return json.loads(raw)["state"].get("last_revision") or 0 if raw else -1


def pack(root: Path, store: Path) -> int:
  out = root / TASK / "output"
  output = {p.name: p.read_bytes() for p in out.glob("*") if p.name.endswith((STATUS, GOVDOC))}
  alone = [n for n in output if n.endswith(STATUS) and n.removesuffix(STATUS) + GOVDOC not in output]
  if alone:
    raise SystemExit(f"{len(alone)} status records have no GovDoc file ({alone[0]}): nothing packed")
  cache = {str(p.relative_to(root / TASK / "cache")): p.read_bytes() for p in (root / TASK / "cache").glob("*/*.json")}
  new = [write(store / TASK / "output.tar", output), write(store / TASK / "cache.tar.zst", cache)]
  print(f"pack: {sum(n.endswith(GOVDOC) for n in output)} GovDoc files{'' if new[0] else ' (as before)'}, "
        f"{len(cache)} answers{'' if new[1] else ' (as before)'}")
  print(f"pack: {pack_decisions(root, store)} files of decisions")
  return 0


def pack_decisions(root: Path, store: Path) -> int:
  """A zip a year, stored and made the same way every time, and the list of what is in them."""
  years: dict[str, list[Path]] = {}
  for p in sorted((root / DECISIONS / "output").glob("*-*.json")):
    years.setdefault(p.name[4:8], []).append(p)
  out = store / DECISIONS
  here = {p.name for ps in years.values() for p in ps}
  if (out / LIST).exists() and (lost := sorted({m.member for m in read_index(out / LIST)} - here)):
    raise SystemExit(f"{LIST}: would lose {len(lost)} files it has ({', '.join(lost[:3])})")
  if not here:
    return 0
  out.mkdir(parents=True, exist_ok=True)
  for year, paths in years.items():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
      for p in paths:
        info = zipfile.ZipInfo(p.name, (1980, 1, 1, 0, 0, 0))
        info.external_attr, info.create_system = 0o644 << 16, 3
        z.writestr(info, p.read_bytes())
    path = out / f"{year}.zip"
    if not path.exists() or path.read_bytes() != buf.getvalue():
      part = path.with_name(path.name + ".part")
      part.write_bytes(buf.getvalue())
      part.replace(path)
  return write_index(out, DECISIONS.as_posix(), out / LIST)


def unpack(root: Path, store: Path) -> int:
  """The archives' files into the task's folders: those not here, and a GovDoc file with its record where the
  archive's is a later revision than the one here."""
  out, cache = root / TASK / "output", root / TASK / "cache"
  output = read(store / TASK / "output.tar")
  put = 0
  for name in sorted(n.removesuffix(STATUS) for n in output if n.endswith(STATUS)):
    here = out / (name + STATUS)
    if _revision(output[name + STATUS]) > _revision(here.read_bytes() if here.exists() else None) \
        or not (out / (name + GOVDOC)).exists():
      _put(out, {name + GOVDOC: output[name + GOVDOC], name + STATUS: output[name + STATUS]})
      put += 1
  answers = {n: b for n, b in read(store / TASK / "cache.tar.zst").items() if not (cache / n).exists()}
  _put(cache, answers)
  print(f"unpack: {put} GovDoc files and {len(answers)} answers new here, of {len(output) // 2} GovDoc files")
  return 0


def _put(folder: Path, files: dict[str, bytes]) -> None:
  for name, raw in files.items():
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
      raise SystemExit(f"{name}: outside {folder}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


COMMANDS: dict[str, Callable[[Path, Path], int]] = {"pack": pack, "unpack": unpack}
