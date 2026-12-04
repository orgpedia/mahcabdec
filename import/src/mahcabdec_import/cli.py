"""``mahcabdec-import <program> [options]``: one subcommand a program (IMPORT_SPEC.md §I6). Run from the
repository's top."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from mahcabdec_import.lib import settings as settings_lib
from mahcabdec_import.lib.paths import Paths


def _print_counts(title: str, counts) -> None:
    print(title)
    for key, value in sorted(counts.items()):
        print(f"  {key}: {value}")


def _window(args) -> str:
    """--since, or --days back from today; '' for no window."""
    if getattr(args, "days", 0):
        return (date.today() - timedelta(days=args.days)).isoformat()
    return getattr(args, "since", "") or ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mahcabdec-import", description=__doc__)
    parser.add_argument("--import-dir", default="import", type=Path, help="the import part's folder")
    sub = parser.add_subparsers(dest="program", required=True)

    def common(p, window=True, tries=True):
        if window:
            p.add_argument("--since", default="", help="only decisions listed on or after this date (YYYY-MM-DD)")
            p.add_argument("--days", type=int, default=0, help="only the last N days (in place of --since)")
        p.add_argument("--max", type=int, default=0, help="at most this many decisions (0: all)")
        p.add_argument("--budget", type=float, default=0, help="seconds; no new decision after them (0: no limit)")
        if tries:
            p.add_argument("--max-attempts", type=int, default=0, help="this run's limit of tries (0: settings.yml's)")
        p.add_argument("--dry-run", action="store_true", help="only count what would be done")

    p = sub.add_parser("crawl", help="the listing, English then Marathi, into import/crawl/<run_id>/")
    p.add_argument("--full", action="store_true", help="every page, not stopping at known ones")
    p.add_argument("--langs", default="en,mr", help="en, mr or en,mr")
    p.add_argument("--since", default="")
    p.add_argument("--days", type=int, default=0)
    p.add_argument("--max-pages", type=int, default=0)
    p.add_argument("--budget", type=float, default=0)

    p = sub.add_parser("register", help="a crawl's rows into the infos and import/pdfs.txt")
    p.add_argument("--run-id", help="the crawl to register (default: the newest)")

    common(sub.add_parser("download", help="the PDFs not yet here, a try a decision a day, newest first"))
    p = sub.add_parser("pdfinfo", help="every PDF downloaded measured (pypdfium2): valid, empty or corrupt")
    p.add_argument("--since", default="")
    p.add_argument("--days", type=int, default=0)
    p.add_argument("--max", type=int, default=0)
    p.add_argument("--budget", type=float, default=0)
    p.add_argument("--force", action="store_true", help="measure again PDFs already measured")
    common(sub.add_parser("wayback", help="Wayback copies of the PDFs' URLs"), window=False)
    common(sub.add_parser("archive", help="archive.org items (at most 55 before the collection exists)"), window=False)

    p = sub.add_parser("check", help="the infos checked; a report in import/logs/")
    p.add_argument("--report", type=Path)

    sub.add_parser("convert_0_4", help="(once) the records and PDFs of IMPORT_SPEC 0.1 brought to 0.4")

    args = parser.parse_args(argv)
    settings = settings_lib.load(args.import_dir)
    settings_lib.load_env()
    paths = Paths.from_settings(settings, args.import_dir)

    if args.program == "crawl":
        from mahcabdec_import import crawl
        langs = tuple(lang.strip() for lang in args.langs.split(",") if lang.strip())
        _print_counts("crawl", crawl.run(settings, paths, langs, args.full, _window(args), args.max_pages,
                                         args.budget))
    elif args.program == "register":
        from mahcabdec_import import register
        _print_counts("register", register.run(paths, args.run_id))
    elif args.program == "download":
        from mahcabdec_import import download
        _print_counts("download", download.run(paths, settings, _window(args), args.max, args.budget,
                                               args.max_attempts, args.dry_run))
    elif args.program == "pdfinfo":
        from mahcabdec_import import pdfinfo
        _print_counts("pdfinfo", pdfinfo.run(paths, _window(args), args.max, args.budget, args.force))
    elif args.program == "wayback":
        from mahcabdec_import import wayback
        _print_counts("wayback", wayback.run(paths, settings, args.max, args.budget, args.max_attempts, args.dry_run))
    elif args.program == "archive":
        from mahcabdec_import import archive
        _print_counts("archive", archive.run(paths, settings, args.max, args.budget, args.max_attempts, args.dry_run))
    elif args.program == "convert_0_4":
        from mahcabdec_import.onetime import convert_0_4
        _print_counts("convert_0_4", convert_0_4.run(paths))
    elif args.program == "check":
        from mahcabdec_import import check
        problems, report = check.run(paths, settings)
        path = args.report or paths.logs / f"check-{datetime.now(timezone.utc):%Y-%m-%dT%H%M}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report + "\n", encoding="utf-8")
        print(report)
        print(f"\nreport: {path}")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
