"""``make check``: the infos against each other, and the counts a person reviews (import.md 1.1 §I6, §I7).

Offline: every line of a kind belongs to a decision in urlinfos, in the year of its ``record_date``; urlinfos have
the shared fields (§I4); statuses are those of §I3; no domain anywhere (the repository has none); the key is
``DDMMYYYY-n`` of its ``record_date``; no URL on two decisions; a file marked downloaded is here or on the dataset;
SHA-1s are base32; no empty or corrupt file kept. The report lists the decisions past their limit of tries, service
by service; the downloads that came empty or corrupt; archive.org's refusals; the Wayback copies whose SHA-1 differs
from our download (the site changed the file after the capture); the PDFs set in an 8-bit font; and counts by
month: listed, where each file is, and its copies.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from mahcabdec_import.lib.filecheck import ext_of
from mahcabdec_import.lib.hashes import B32_SHA1_RE
from mahcabdec_import.lib.infos import STATUS_KINDS, STATUSES, InfoStore, partition_month, partition_year
from mahcabdec_import.lib.paths import Paths
from mahcabdec_import.lib.settings import attempts, is_legacy_font
from mahcabdec_import.register import KEY_RE, key_stem

COLUMNS = ("listed", "title_en", "title_mr", "on_hf", "here", "missing", "pdfinfo", "on_wayback", "on_archive")
URL_FIELDS = ("record_key", "record_date", "source_url", "first_seen_utc", "last_seen_utc", "listed")
SERVICES = (("download", "downloadinfos"), ("wayback", "waybackinfos"), ("archive", "archiveinfos"))


def run(paths: Paths, settings: dict) -> tuple[list[str], str]:
    store = InfoStore(paths.infos, paths).load()
    problems: list[str] = []
    keys = store.keys()

    orphans = [k for k in keys if not store.has("urlinfos", k)]
    if orphans:
        problems.append(f"{len(orphans)} lines of a decision not in urlinfos (e.g. {orphans[0]})")
        return problems, "\n".join(["# Check", "", "## Problems", ""] + [f"* {p}" for p in problems])
    no_fields = [k for k in keys if any(f not in store.get("urlinfos", k) for f in URL_FIELDS)]
    if no_fields:
        problems.append(f"{len(no_fields)} urlinfos without the shared fields {URL_FIELDS} (e.g. {no_fields[0]}): "
                        f"run `make to_import_1_1`")
        return problems, "\n".join(["# Check", "", "## Problems", ""] + [f"* {p}" for p in problems])
    misfiled = [k for k in keys if store.where[k][1] != partition_year(store.get("urlinfos", k)["record_date"])]
    if misfiled:
        problems.append(f"{len(misfiled)} decisions not in the year file of their record_date (e.g. {misfiled[0]})")
    for kind in STATUS_KINDS:
        bad = Counter(r.get("status") for r in store.rows[kind].values() if r.get("status") not in STATUSES)
        if bad:
            problems.append(f"{kind}: unknown statuses {dict(bad)}")
    domained = [k for k in keys if store.where[k][0] or "domain_code" in store.get("urlinfos", k)]
    if domained:
        problems.append(f"{len(domained)} decisions with a domain, in a repository without (e.g. {domained[0]})")
    bad_keys = [k for k in keys if not (m := KEY_RE.match(k)) or
                m.group(1) != key_stem(store.get("urlinfos", k)["record_date"])]
    if bad_keys:
        problems.append(f"{len(bad_keys)} keys not DDMMYYYY-n of their record_date (e.g. {bad_keys[0]})")
    urls = Counter(store.get("urlinfos", k)["source_url"] for k in keys)
    twice = [u for u, n in urls.items() if n > 1]
    if twice:
        problems.append(f"{len(twice)} URLs on two decisions (e.g. {twice[0]})")
    old_hash = [k for k in keys for kind in ("downloadinfos", "waybackinfos", "archiveinfos")
                if store.get(kind, k).get("sha256") or (store.get(kind, k).get("sha1")
                                                        and not B32_SHA1_RE.match(store.get(kind, k)["sha1"]))]
    if old_hash:
        problems.append(f"{len(old_hash)} hashes not SHA-1 in base32 (e.g. {old_hash[0]}): run convert_0_4")

    kept_bad = sorted(str(p) for p in paths.pdfs.rglob("*.invalid.pdf")) if paths.pdfs.exists() else []
    if kept_bad:
        problems.append(f"{len(kept_bad)} empty or corrupt files kept in import/pdfs (e.g. {kept_bad[0]}): only "
                        f"valid files are kept (§I7 rule 4)")

    by_month: dict[str, Counter] = defaultdict(Counter)
    lost, invalid, changed, legacy, hf_differs, rejected = [], [], [], [], [], []
    past: dict[str, list[str]] = defaultdict(list)
    for key in keys:
        url = store.get("urlinfos", key)
        dl, pdf = store.get("downloadinfos", key), store.get("pdfinfos", key)
        row = Counter(listed=1)
        row["title_en"] += bool(url.get("title_en"))
        row["title_mr"] += bool(url.get("title_mr"))
        hf = store.get("hfinfos", key)
        if hf["status"] == "success":
            row["on_hf"] = 1
            if hf.get("error"):
                hf_differs.append(key)
        elif dl["status"] == "success" and paths.pdf(url["record_date"], key, ext=ext_of(dl)).exists():
            row["here"] = 1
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
        if store.get("archiveinfos", key)["status"] == "rejected":
            rejected.append(key)
        if wb["status"] == "success" and wb.get("sha1") and dl.get("sha1") and wb["sha1"] != dl["sha1"]:
            changed.append(key)
        if pdf["status"] == "success" and any(is_legacy_font(settings, f["name"]) for f in pdf.get("fonts") or ()):
            legacy.append(key)
        for service, kind in SERVICES:
            info = store.get(kind, key)
            if info["status"] not in ("success", "rejected", "skipped") and \
                    info.get("attempts", 0) >= attempts(settings, service):
                past[service].append(key)
        by_month[partition_month(url["record_date"])].update(row)
    if lost:
        problems.append(f"{len(lost)} marked downloaded, not on the dataset, PDF not here (e.g. {lost[0]})")

    total = Counter()
    for c in by_month.values():
        total.update(c)
    lines = ["# Check: the cabinet decisions", "", "## Problems", ""]
    lines += [f"* {p}" for p in problems] or ["None."]
    lines += ["", "## Where the PDFs are", "",
              f"{total['listed']} decisions: {total['on_hf']} on the dataset, {total['here']} here, "
              f"{total['missing']} missing; {total['pdfinfo']} measured by pdfinfo; {total['on_wayback']} on the "
              f"Wayback Machine, {total['on_archive']} on archive.org.", ""]

    def listing(title: str, items: list[str], detail) -> None:
        if items:
            lines.extend([f"### {title} ({len(items)})", ""])
            lines.extend(f"* {k}: {detail(k)}" for k in sorted(items))
            lines.append("")

    lines += ["## For a person", ""]
    for service, kind in SERVICES:
        listing(f"Past the limit: {service} ({attempts(settings, service)} tries)", past[service],
                lambda k, kind=kind: f"{store.get(kind, k).get('error')} — {store.get('urlinfos', k)['source_url']}")
    listing("On the dataset, not the same as our PDF", hf_differs,
            lambda k: f"{store.get('hfinfos', k).get('error')} — {store.get('hfinfos', k).get('path')}")
    listing("Downloads empty or corrupt (not kept; tried again)", invalid,
            lambda k: f"{store.get('downloadinfos', k).get('pdf_check')} — {store.get('urlinfos', k)['source_url']}")
    listing("Refused by archive.org (final)", rejected,
            lambda k: f"{store.get('archiveinfos', k).get('error')} — {store.get('urlinfos', k)['source_url']}")
    listing("Wayback copy differs from our download (the site changed the file)", changed,
            lambda k: f"captured {store.get('waybackinfos', k).get('archive_time')}, "
                      f"{store.get('waybackinfos', k).get('length')} bytes; ours {store.get('downloadinfos', k).get('size')}")
    listing("Set in an 8-bit font (needs OCR or a converter)", legacy,
            lambda k: ", ".join(f["name"] for f in store.get("pdfinfos", k)["fonts"] if is_legacy_font(settings, f["name"])))
    if not (any(past.values()) or invalid or changed or legacy or hf_differs or rejected):
        lines += ["Nothing.", ""]

    lines += ["## By month", "", "| | " + " | ".join(COLUMNS) + " |", "|---|" + "---:|" * len(COLUMNS)]
    for month in sorted(by_month):
        lines.append(f"| {month} | " + " | ".join(str(by_month[month][c]) for c in COLUMNS) + " |")
    lines.append("| **all** | " + " | ".join(f"**{total[c]}**" for c in COLUMNS) + " |")
    return problems, "\n".join(lines)
