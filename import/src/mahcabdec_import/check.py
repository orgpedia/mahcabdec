"""``make check``: the infos against each other, and the counts a person reviews (IMPORT_SPEC.md §I6, §I7).

Offline: every decision has a line in every kind, in one year; statuses are known ones; no domain anywhere (the
repository has none); the key is ``DDMMYYYY-n`` of its listed date; no URL on two decisions; a PDF marked
downloaded is here; SHA-1s are base32. The report lists the decisions past their limit of tries, service by
service; the files that are not valid PDFs; the Wayback copies whose SHA-1 differs from our download (the site
changed the file after the capture); the PDFs set in an 8-bit font; and counts by month: listed, where each PDF
is, and its copies.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from mahcabdec_import.lib.hashes import B32_SHA1_RE
from mahcabdec_import.lib.infos import KINDS, STATUS_KINDS, STATUSES, InfoStore, partition_month
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.lib.settings import attempts, is_legacy_font
from mahcabdec_import.register import KEY_RE, key_stem

COLUMNS = ("listed", "title_en", "title_mr", "on_hf", "here", "invalid", "missing", "pdfinfo", "on_wayback",
           "on_archive")
SERVICES = (("download", "downloadinfos"), ("wayback", "waybackinfos"), ("archive", "archiveinfos"))


def run(paths: Paths, settings: dict) -> tuple[list[str], str]:
    store = InfoStore(paths.infos, paths).load()
    problems: list[str] = []
    keys = store.keys()

    for kind in KINDS:
        absent = [k for k in keys if store.get(kind, k) is None]
        if absent:
            problems.append(f"{len(absent)} decisions without a line in {kind} (e.g. {absent[0]})")
    if problems:
        return problems, "\n".join(["# Check", "", "## Problems", ""] + [f"* {p}" for p in problems])
    for kind in STATUS_KINDS:
        bad = Counter(r.get("status") for r in store.rows[kind].values() if r.get("status") not in STATUSES)
        if bad:
            problems.append(f"{kind}: unknown statuses {dict(bad)}")
    domained = [k for k in keys if store.where[k][0] or "domain_code" in store.get("urlinfos", k)]
    if domained:
        problems.append(f"{len(domained)} decisions with a domain, in a repository without (e.g. {domained[0]})")
    bad_keys = [k for k in keys if not (m := KEY_RE.match(k)) or
                m.group(1) != key_stem(store.get("urlinfos", k)["listed_date"])]
    if bad_keys:
        problems.append(f"{len(bad_keys)} keys not DDMMYYYY-n of their listed date (e.g. {bad_keys[0]})")
    urls = Counter(store.get("urlinfos", k)["source_url"] for k in keys)
    twice = [u for u, n in urls.items() if n > 1]
    if twice:
        problems.append(f"{len(twice)} URLs on two decisions (e.g. {twice[0]})")
    old_hash = [k for k in keys for kind in ("downloadinfos", "waybackinfos", "archiveinfos")
                if store.get(kind, k).get("sha256") or (store.get(kind, k).get("sha1")
                                                        and not B32_SHA1_RE.match(store.get(kind, k)["sha1"]))]
    if old_hash:
        problems.append(f"{len(old_hash)} hashes not SHA-1 in base32 (e.g. {old_hash[0]}): run convert_0_4")

    by_month: dict[str, Counter] = defaultdict(Counter)
    lost, invalid, changed, legacy = [], [], [], []
    past: dict[str, list[str]] = defaultdict(list)
    for key in keys:
        url = store.get("urlinfos", key)
        dl, pdf = store.get("downloadinfos", key), store.get("pdfinfos", key)
        row = Counter(listed=1)
        row["title_en"] += bool(url.get("title_en"))
        row["title_mr"] += bool(url.get("title_mr"))
        if store.get("hfinfos", key)["status"] == "success":
            row["on_hf"] = 1
        elif dl["status"] == "success" and paths.pdf(url["listed_date"], key).exists():
            row["here"] = 1
        elif paths.invalid_pdf(url["listed_date"], key).exists():
            row["invalid"] = 1
        else:
            row["missing"] = 1
            if dl["status"] == "success":
                lost.append(key)
        if dl.get("pdf_check") in ("empty", "corrupt"):
            invalid.append(key)
        row["pdfinfo"] += pdf["status"] == "success"
        wb = store.get("waybackinfos", key)
        row["on_wayback"] += wb["status"] == "success"
        row["on_archive"] += store.get("archiveinfos", key)["status"] == "success"
        if wb["status"] == "success" and wb.get("sha1") and dl.get("sha1") and wb["sha1"] != dl["sha1"]:
            changed.append(key)
        if pdf["status"] == "success" and any(is_legacy_font(settings, f["name"]) for f in pdf.get("fonts") or ()):
            legacy.append(key)
        for service, kind in SERVICES:
            info = store.get(kind, key)
            if info["status"] != "success" and info.get("attempts", 0) >= attempts(settings, service):
                past[service].append(key)
        by_month[partition_month(url["listed_date"])].update(row)
    if lost:
        problems.append(f"{len(lost)} marked downloaded, not on the dataset, PDF not here (e.g. {lost[0]})")

    total = Counter()
    for c in by_month.values():
        total.update(c)
    lines = ["# Check: the cabinet decisions", "", "## Problems", ""]
    lines += [f"* {p}" for p in problems] or ["None."]
    lines += ["", "## Where the PDFs are", "",
              f"{total['listed']} decisions: {total['on_hf']} on the dataset, {total['here']} here, "
              f"{total['invalid']} here but not valid PDFs, {total['missing']} missing; {total['pdfinfo']} read by "
              f"pdfinfo; {total['on_wayback']} on the Wayback Machine, {total['on_archive']} on archive.org.", ""]

    def listing(title: str, items: list[str], detail) -> None:
        if items:
            lines.extend([f"### {title} ({len(items)})", ""])
            lines.extend(f"* {k}: {detail(k)}" for k in sorted(items))
            lines.append("")

    lines += ["## For a person", ""]
    for service, kind in SERVICES:
        listing(f"Past the limit: {service} ({attempts(settings, service)} tries)", past[service],
                lambda k, kind=kind: f"{store.get(kind, k).get('error')} — {store.get('urlinfos', k)['source_url']}")
    listing("Not valid PDFs (kept for archive.org)", invalid,
            lambda k: f"{store.get('downloadinfos', k).get('pdf_check')} — {store.get('urlinfos', k)['source_url']}")
    listing("Wayback copy differs from our download (the site changed the file)", changed,
            lambda k: f"captured {store.get('waybackinfos', k).get('archive_time')}, "
                      f"{store.get('waybackinfos', k).get('length')} bytes; ours {store.get('downloadinfos', k).get('size')}")
    listing("Set in an 8-bit font (needs OCR or a converter)", legacy,
            lambda k: ", ".join(f["name"] for f in store.get("pdfinfos", k)["fonts"] if is_legacy_font(settings, f["name"])))
    if not (any(past.values()) or invalid or changed or legacy):
        lines += ["Nothing.", ""]

    lines += ["## By month", "", "| | " + " | ".join(COLUMNS) + " |", "|---|" + "---:|" * len(COLUMNS)]
    for month in sorted(by_month):
        lines.append(f"| {month} | " + " | ".join(str(by_month[month][c]) for c in COLUMNS) + " |")
    lines.append("| **all** | " + " | ".join(f"**{total[c]}**" for c in COLUMNS) + " |")
    return problems, "\n".join(lines)
