"""``mahcabdec_import <program> [options]``: one subcommand a program, named as its make target (import.md 1.1 §I6).
Run from the repository's top."""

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
    parser = argparse.ArgumentParser(prog="mahcabdec_import", description=__doc__)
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

    common(sub.add_parser("download", help="the files not yet here, a try a decision a day, each checked as it comes"))
    p = sub.add_parser("pdfinfo", help="every PDF downloaded measured (pypdfium2); decides nothing")
    p.add_argument("--since", default="")
    p.add_argument("--days", type=int, default=0)
    p.add_argument("--max", type=int, default=0)
    p.add_argument("--budget", type=float, default=0)
    p.add_argument("--force", action="store_true", help="measure again PDFs already measured")
    common(sub.add_parser("push_wayback", help="Wayback copies of the files' URLs"), window=False)
    p = sub.add_parser("push_archive", help="archive.org items (at most 55 before the collection exists)")
    common(p)
    p.add_argument("--list-needed", action="store_true",
                   help="only print the dataset's paths of the files to bring from it first (for hf download)")
    common(sub.add_parser("archive_metadata", help="archive.org items' details written again where they changed"),
           window=False)

    p = sub.add_parser("push_hf", help="the valid files not yet on the dataset into its local copy, for hf upload")
    p.add_argument("--crawl-zips-needed", action="store_true",
                   help="only print the month zips of crawl/ to bring from the dataset first (for hf download)")
    p = sub.add_parser("hfinfo", help="hfinfos from the dataset's listing (after make import or the upload)")
    p.add_argument("--remove-pushed", action="store_true", help="remove from import/pdfs the PDFs on the dataset")

    p = sub.add_parser("check", help="the infos checked; a report in import/logs/")
    p.add_argument("--report", type=Path)
    sub.add_parser("status", help="the counts by year, into README.md")

    sub.add_parser("to_import_1_1", help="(once) the infos and files of import.md 0.4 brought to 1.1")
    sub.add_parser("convert_0_4", help="(once) the records and PDFs of import.md 0.1 brought to 0.4")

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
    elif args.program == "push_wayback":
        from mahcabdec_import import push_wayback
        _print_counts("push_wayback", push_wayback.run(paths, settings, args.max, args.budget, args.max_attempts,
                                                       args.dry_run))
    elif args.program == "push_archive" and args.list_needed:
        from mahcabdec_import import push_archive
        for needed in push_archive.needed_from_dataset(paths, settings, _window(args)):  # nothing printed when none is needed
            print(needed)
    elif args.program in ("push_archive", "archive_metadata"):
        from mahcabdec_import import push_archive
        _print_counts(args.program, push_archive.run(paths, settings, args.max, args.budget, args.max_attempts,
                                                     args.dry_run, metadata_only=args.program == "archive_metadata",
                                                     since=_window(args) if args.program == "push_archive" else ""))
    elif args.program == "push_hf":
        from mahcabdec_import import push_hf
        if args.crawl_zips_needed:
            for needed in push_hf.crawl_zips_needed(paths):
                print(needed)
        else:
            _print_counts("push_hf", push_hf.run(paths))
    elif args.program == "hfinfo":
        from mahcabdec_import import hfinfo
        _print_counts("hfinfo", hfinfo.run(paths, args.remove_pushed))
    elif args.program == "status":
        from mahcabdec_import import status
        print(status.run(paths))
    elif args.program == "to_import_1_1":
        from mahcabdec_import.onetime import to_import_1_1
        _print_counts("to_import_1_1", to_import_1_1.run(paths))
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
