"""``make status``: the counts of each kind's statuses, by year, into README.md between its status markers
(import.md 1.1 §I6); printed too."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from mahcabdec_import.lib.infos import STATUS_KINDS, InfoStore, now_utc
from mahcabdec_import.lib.paths import Paths

START, END = "<!-- status: written by `make status` -->", "<!-- /status -->"
SHOWN = ("success", "failed", "pending", "skipped", "rejected", "not_attempted")


def table(store: InfoStore) -> str:
    by_year: dict[str, Counter] = defaultdict(Counter)
    for key, url in store.rows["urlinfos"].items():
        year = store.where[key][1]
        by_year[year]["decisions"] += 1
        for kind in STATUS_KINDS:
            by_year[year][f"{kind}:{store.get(kind, key)['status']}"] += 1
    columns = ["decisions", "downloadinfos:success", "hfinfos:success", "waybackinfos:success",
               "archiveinfos:success", "downloadinfos:failed", "waybackinfos:pending"]
    heads = ["decisions", "downloaded", "on the dataset", "on the Wayback Machine", "on archive.org",
             "download failed", "Wayback pending"]
    lines = ["| year | " + " | ".join(heads) + " |", "|---|" + "---:|" * len(heads)]
    total = Counter()
    for year in sorted(by_year):
        total.update(by_year[year])
        lines.append(f"| {year} | " + " | ".join(str(by_year[year][c]) for c in columns) + " |")
    lines.append("| **all** | " + " | ".join(f"**{total[c]}**" for c in columns) + " |")
    return "\n".join(lines)


def run(paths: Paths, readme: Path = Path("README.md")) -> str:
    store = InfoStore(paths.infos, paths).load()
    block = f"{START}\n\nAs of {now_utc()}.\n\n{table(store)}\n\n{END}"
    if readme.exists():
        text = readme.read_text(encoding="utf-8")
        if START in text and END in text:
            head, rest = text.split(START, 1)
            text = head + block + rest.split(END, 1)[1]
        else:
            text = text.rstrip("\n") + "\n\n## Status\n\n" + block + "\n"
        readme.write_text(text, encoding="utf-8")
    return block
