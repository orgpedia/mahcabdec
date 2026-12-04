# mahcabdec: the Maharashtra cabinet decisions

**Version:** 0.2 (December 3, 2026) · @Mukund
0.2: brought to `IMPORT_SPEC.md` 0.4: no domains, single files on the dataset, the package `mahcabdec_import`, a try
a day with limits, files checked by `pdfinfo`, SHA-1 in base32; the records of 0.1 converted (C7 to C10).
0.1 (December 2): the import part built; the first crawl, downloads, Wayback copies and 55 archive.org items.

A repository of both kinds (IMPORT_SPEC.md §I1): it fetches its own sources, as a fetcher does, and processes
them in `flow/`, as the repository is small. This spec says what it decides beyond `IMPORT_SPEC.md`; the site is
described in `import/README.md`.

## 1. Sources

One publisher, `maharashtra.gov.in`, one listing (Cabinet Decisions). The PDF is the source; each holds the
decisions of one meeting (sometimes two). The sources have no domain (C7).

## 2. The import part

| Target | Here |
|---|---|
| `crawl` | Plain HTTP (no browser): the language set, then page 1, then `>` until the last page. English then Marathi. Stops after 2 pages with nothing new, unless `FULL=1`; or at a page older than `SINCE`/`DAYS` |
| `register` | One decision a PDF URL, both languages merged; `record_key` `DDMMYYYY-n` |
| `download` | From the site only, 1-4 s before each request, a try a day with a second go, 10 tries |
| `pdfinfo` | Every PDF downloaded opened (pypdfium2, as mahgetNewGRs3): `valid`, `empty` or `corrupt` |
| `wayback` | The CDX index first; else Save Page Now 2 (with the archive.org keys), polled; 5 tries |
| `archive` | An item a decision, `in.gov.maharashtra.cabinet.<record_key>`; at most 55 before the collection exists (C5); 3 tries |
| `check` | The infos checked; for a person: past the limits, invalid files, Wayback copies that differ, 8-bit fonts; counts by month |

Still to come: `pull`/`hfinfo`, `pack`/`push` to `Orgpedia/mahcabdec` (single files, C8), `status`, the jobs (§I7a).

## 3. Decisions

| # | Question | Decided |
|---|---|---|
| C1 | The `record_key` | December 2: `DDMMYYYY-n`, from the listed date, n from 1 for every decision (so `25112026-1`); a later decision of the same date gets the next n. Given once, never changed |
| C2 | Which date | The listed date (the Date column) files the decision and makes its key; the Subject's date is kept as `title_date` |
| C3 | The languages | Both crawled; `title_en` and `title_mr` on one record |
| C4 | The Wayback Machine | In the first cut |
| C5 | archive.org | At most 55 items in `opensource` until archive.org makes our collection; then `archive.collection` is set in `settings.yml`, new items go there and the 55 are moved into it |
| C6 | Where it runs | On the Mac: the site is not reachable from the sandbox |
| C7 | Domains (IMPORT_SPEC §I2a) | December 3: `domains: none`. The cabinet decisions have no department or other grouping: `import/pdfs/<YYYY-MM>/<key>.pdf`, `import/infos/<kind>/<YYYY>.jsonl`, and the same on the dataset |
| C8 | The dataset's layout (§I7c) | December 3: `layout: files`, one file a PDF (`pdfs/<YYYY-MM>/<key>.pdf`): 596 PDFs, far under HuggingFace's advice |
| C9 | The import package (§I2) | `mahcabdec_import`, command `mahcabdec-import`; `mahcabdec` is left for the flow |
| C10 | The records of 0.1 | Converted once by `make convert_0_4` (December 3): moved out of `cabinet/`, `domain_code` and `content_url` dropped, `sha256` replaced by SHA-1 in base32 from the PDFs; the 55 archive.org items given the SHA-1 of the PDF they were made from. The old infos kept in `import/logs/before-0.4/` |
