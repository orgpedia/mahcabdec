"""`mahcabdec <program>`: the flow's own programs beside docflow's (`make flow`).

  sources   the dataset's PDFs (LFS/mahcabdec/pdfs/, brought by `make pull_sources`) into import/pdfs/, hard links;
            import/pdfs.txt then lists every PDF here (docflow.md §N25: the sources to process)
  extract   the decisions of each GovDoc file in input/ as output/<key>.json, and all of them, one a line, in
            output/decisions.jsonl (run in flow/extract_decisions_/)
  pages     a web page of each decision and a picture of the PDF's page it starts on (run in flow/build_pages_/)
  pack      what the flow made that is not in git, and the decisions by year with their list, in LFS/mahcabdec/flow/ for the dataset (made.py)
  unpack    those archives' files into flow/build_doc_/, only what is new here
"""

import argparse
import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any, Optional

import zstandard

SUFFIX = ".pdf.govdoc.json.zst"


def sources(root: Path) -> int:
  lfs, pdfs = root / "LFS/mahcabdec/pdfs", root / "import/pdfs"
  new = 0
  for src in sorted(lfs.glob("*/*.pdf")):
    dst = pdfs / src.parent.name / src.name
    if dst.exists():
      continue
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.link(src, dst)
    new += 1
  names = sorted(f"{p.parent.name}/{p.stem}" for p in pdfs.glob("*/*.pdf"))
  (root / "import/pdfs.txt").write_text("".join(f"{n}\n" for n in names), encoding="utf-8")
  print(f"sources: {len(names)} PDFs in import/pdfs/, {new} new")
  return 0


def _extract(path: Path, infos: Path) -> dict[str, Any]:
  from govdoc import GovFile
  from mahcabdec import search
  from mahcabdec.extract import extract

  with path.open("rb") as f:
    file = GovFile.model_validate_json(zstandard.ZstdDecompressor().stream_reader(f).read())
  out, key = extract(file, path.name), path.name.removesuffix(SUFFIX)
  if out["record_key"] != key:  # its pages would get another address
    raise SystemExit(f"{key}: imported without its record of import/infos/urlinfos/ (it says {out['record_key']})")
  search.add(out, search.landed(infos)[key])
  return out


def _order(name: str) -> tuple[str, str]:
  """A record's key by its date: "18062012-2" as 20120618, 2."""
  day, _, n = name.partition("-")
  return day[4:] + day[2:4] + day[:2], n


def link_files(link: Optional[Path], source: Path) -> None:
  """A link in the source folder to each GovDoc file of another task's output."""
  if link:
    source.mkdir(parents=True, exist_ok=True)
    for path in link.glob(f"*{SUFFIX}"):
      if not (source / path.name).is_symlink():
        (source / path.name).symlink_to(os.path.relpath(path.absolute(), source.absolute()))


def extract_all(source: Path, target: Path, infos: Path, jobs: int, link: Optional[Path] = None) -> int:
  link_files(link, source)
  files = sorted(source.glob(f"*{SUFFIX}"), key=lambda p: _order(p.name.removesuffix(SUFFIX)))
  target.mkdir(parents=True, exist_ok=True)
  counts: Counter[str] = Counter()
  flags: Counter[str] = Counter()
  with ProcessPoolExecutor(jobs) as pool, (target / "decisions.jsonl").open("w", encoding="utf-8") as lines:
    for path, out in zip(files, pool.map(partial(_extract, infos=infos), files, chunksize=4)):
      key = path.name.removesuffix(SUFFIX)
      (target / f"{key}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
      for d in out["decisions"]:
        lines.write(json.dumps({"record_key": key, "date": out["date"], "source_url": out["source"]["url"], **d},
                               ensure_ascii=False) + "\n")
        flags.update(d["flags"])
      counts.update(files=1, **out["counts"])
      flags.update(f"file: {x}" for x in out["flags"])
  print("extract: " + ", ".join(f"{n:,} {k.replace('_', ' ')}" for k, n in counts.items()))
  for k, n in flags.most_common():
    print(f"  {n:5} {k}")
  return 0 if files else 1


def main() -> int:
  ap = argparse.ArgumentParser(prog="mahcabdec", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
  sub = ap.add_subparsers(dest="program", required=True)
  for name in ("sources", "pack", "unpack"):
    sub.add_parser(name)
  ex = sub.add_parser("extract")
  ex.add_argument("--source", type=Path, default=Path("input"))
  ex.add_argument("--link", type=Path, help="first link this folder's GovDoc files into the source folder")
  ex.add_argument("--target", type=Path, default=Path("output"))
  ex.add_argument("--infos", type=Path, default=Path("../../import/infos"))
  ex.add_argument("--jobs", type=int, default=6)
  pg = sub.add_parser("pages")
  pg.add_argument("--source", type=Path, default=Path("input"))
  pg.add_argument("--link", type=Path, help="first link this folder's GovDoc files into the source folder")
  pg.add_argument("--target", type=Path, default=Path("../../docs"))
  pg.add_argument("--pdfs", type=Path, default=Path("../../import/pdfs"))
  pg.add_argument("--infos", type=Path, default=Path("../../import/infos"))
  pg.add_argument("--jobs", type=int, default=6)
  args = ap.parse_args()
  if args.program == "pages":
    from mahcabdec.pages import make

    link_files(args.link, args.source)
    return make(args.source, args.target, args.pdfs, args.infos, args.jobs)
  if args.program in ("pack", "unpack"):
    from mahcabdec.made import COMMANDS

    return COMMANDS[args.program](Path.cwd(), Path("LFS/mahcabdec"))
  return sources(Path.cwd()) if args.program == "sources" else extract_all(args.source, args.target, args.infos, args.jobs, args.link)
