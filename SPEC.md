# mahcabdec: the Maharashtra cabinet decisions

**Version:** 0.4 (December 24, 2026) · @Mukund
0.4: brought to `import.md` 1.4: the jobs' workflow and targets (C12, C13), the daily window 30 days, `pull_pdfs` for
another machine, and a crawl zip that is newer on the dataset merged, not written over (C14).
0.3: brought to `import.md` 1.1 (orgpedia/doc, `specs/import.md`): the targets renamed to the story (§2), the
command `mahcabdec_import`, settings in blocks, `record_date` and the shared urlinfos fields, one writer a kind,
files checked by `download` (empty and corrupt ones not kept), `pdfinfo` measuring only, archive.org `skipped` and
`rejected`, `status`; the records of 0.4 converted (C11).
0.2: brought to `import.md` 0.4: no domains, single files on the dataset, the package `mahcabdec_import`, a try
a day with limits, files checked by `pdfinfo`, SHA-1 in base32; the records of 0.1 converted (C7 to C10).
0.1 (December 2): the import part built; the first crawl, downloads, Wayback copies and 55 archive.org items.

**Builds on** `import.md` 1.4 (orgpedia/doc, `specs/import.md`). A processing repository (import.md §I1): it
fetches its own sources and processes them in `flow/`. This spec says only what it decides beyond `import.md`; the
site is described in `import/README.md`.

## 1. Sources

One publisher, `maharashtra.gov.in`, one listing (Cabinet Decisions). The PDF is the source; each holds the
decisions of one meeting (sometimes two). The sources have no domain (C7).

## 2. The import part

The targets are import.md §I6's, in `import/makefile`; `make help` lists them. What is this repository's own:

| Target | Here |
|---|---|
| `crawl` | Plain HTTP (no browser): the language set, then page 1, then `>` until the last page. English then Marathi. Stops after 2 pages with nothing new, unless `FULL=1` (`make backfill WHAT=crawl`); or at a page older than `SINCE`/`DAYS`. Then `register`: one decision a PDF URL, both languages merged; `record_key` `DDMMYYYY-n` (C1) |
| `download` | From the site only, 1-4 s before each request, a try a day with a second go, 10 tries; each file checked as it comes |
| `push_hf` | Single files (no `hf_zip`): the valid files linked into `LFS/mahcabdec/pdfs/` and uploaded to `pdfs/<YYYY-MM>/`; the crawl runs into `crawl/<YYYY-MM>.zip`; the listing again, hfinfo, the pushed files removed from `import/pdfs/`; the infos uploaded to `infos/` |
| `push_wayback` | The CDX index first; else Save Page Now 2 (with the archive.org keys), polled; 5 tries |
| `push_archive` | An item a decision, `in.gov.maharashtra.cabinet.<record_key>`; at most 55 before the collection exists (C5); 3 tries |
| `check` | The infos checked; for a person: past the limits, empty or corrupt downloads, archive.org's refusals, Wayback copies that differ, 8-bit fonts; counts by month |

Its own, beside them: `pull_pdfs` (every PDF on the dataset into `LFS/mahcabdec/`, for another machine; C14), `to_import_1_1` and `convert_0_4` (once). The jobs: `.github/workflows/mahcabdec.yml` (§I7e; C12, C13), with `daily`, `weekly`, `daily_archive`, `weekly_archive` and `ci_commit`.

**Every file is in one of three places:** in git (code, config, tests, docs, `import/infos/`); on the dataset at the
same path (`pdfs/`, `infos/`, `crawl/<YYYY-MM>.zip`; their local copy in `LFS/mahcabdec/`); or made again by a target
(`.venv`, `LFS/mahcabdec/files.json`, `import/pdfs.txt`, `import/logs/`). `.env` alone is kept by hand.

## 3. Decisions

| # | Question | Decided |
|---|---|---|
| C1 | The `record_key` | December 2: `DDMMYYYY-n`, from the listed date, n from 1 for every decision (so `25112026-1`); a later decision of the same date gets the next n. Given once, never changed |
| C2 | Which date | The listed date (the Date column) files the decision and makes its key; the Subject's date is kept as `title_date` |
| C3 | The languages | Both crawled; `title_en` and `title_mr` on one record |
| C4 | The Wayback Machine | In the first cut |
| C5 | archive.org | At most 55 items in `opensource` until archive.org makes our collection; then `archive.collection` is set in `settings.yml`, new items go there and the 55 are moved into it |
| C6 | Where it runs | On the Mac: the site is not reachable from the sandbox |
| C7 | Domains (import.md §I2a) | December 3: `domains: none`. The cabinet decisions have no department or other grouping: `import/pdfs/<YYYY-MM>/<key>.pdf`, `import/infos/<kind>/<YYYY>.jsonl`, and the same on the dataset |
| C8 | The dataset's layout (§I7c) | December 3: `layout: files`, one file a PDF (`pdfs/<YYYY-MM>/<key>.pdf`): 596 PDFs, far under HuggingFace's advice |
| C9 | The import package (§I2) | `mahcabdec_import`, its command the same (December 8; was `mahcabdec-import`); `mahcabdec` is left for the flow |
| C10 | The records of 0.1 | Converted once by `make convert_0_4` (December 3): moved out of `cabinet/`, `domain_code` and `content_url` dropped, `sha256` replaced by SHA-1 in base32 from the PDFs; the 55 archive.org items given the SHA-1 of the PDF they were made from. The old infos kept in `import/logs/before-0.4/` |
| C11 | The records of 0.4 | Converted once by `make to_import_1_1` (December 8): urlinfos given `record_date` (the listed date, C2), `listed`, and `first_seen_utc`, `last_seen_utc` from the crawl days (the day alone, no time); the `not_attempted` lines of the other kinds dropped (540 archiveinfos, 4 hfinfos, 4 pdfinfos); no `.invalid.pdf` file was kept |
| C12 | The jobs' schedule (§I9 question 6) | December 12: to start, every day, to learn when the PDFs show up (about one a week; meetings mostly on Tuesdays, the file on the site 6 or more days later, most often dated a Wednesday or Thursday): `daily` Monday to Friday at 21:17 IST (`47 15 * * 1-5`), `weekly` Saturday and Sunday at 09:17 IST (`47 3 * * 6,0`), ten minutes after the GRs. Slower once the days are known. Windows from `settings.yml`: 30 and 60 days (not the spec's 7 and 21: a decision can reach the listing weeks after its date, and the windows go by the date; 30 since December 24, when the one of December 1 was newly listed and outside the 7 days) |
| C13 | The Wayback Machine and archive.org in the jobs | December 12: the Wayback Machine never (`make push_wayback` by hand, §I7a). The `archive` job is in the workflow, commented out, until archive.org makes the collection (C5): then `archive.collection` is set and the job's `# ` taken off |
| C14 | More than one machine | December 24: git and the dataset hold everything a new machine needs: `make install`, `make import`, and `make pull_pdfs` when the PDFs are wanted (README.md). `push_hf` brings a month's crawl zip from the dataset whenever it differs from the one here, and adds this machine's runs to it, so no machine's runs are lost. Still one machine at a time pushes: the infos are sent as they are here |
| C15 | The flow's outputs | In git: the decisions (`flow/extract_decisions_/output/<record_key>.json`), their pages and pictures (`docs/`, served by GitHub Pages as the departments' sites are) and the answers Gemini was paid for (`export/build_doc_/responses/`). Not in git: the GovDoc files, and `decisions.jsonl`, which is the same decisions again; `make flow` makes them from the PDFs |
| C16 | One document a decision | The splitter's ids are `MAHCABDEC_<record_key>` (the cover and the index) and `MAHCABDEC_<record_key>_<nn>`; `nn` follows the order in the PDF and can change when the split does |
| C17 | The flow on GitHub Actions | December 29: the job `flow` after `fetch`. Git has the code, the records, the decisions, the pages and Gemini's answers; the dataset has the PDFs and, in `flow/build_doc_/`, `output.tar` (the GovDoc files, their status records) and `cache.tar.zst` (Tesseract's answers), by `make push_made` and `pull_made`: sent before the commit, never fewer files than before. Secrets: `HF_WRITE_TOKEN`; `CODE_READ_TOKEN`, which reads orgpedia/doc and orgpedia/template.mahdept; `GOOGLE_CREDENTIALS`, a Google service account's key that may call Vertex AI (without it nothing is asked of Gemini) |
| C18 | What a model gives | December 29 (the person): a subject where the print has none that will do as a title, and a department where it names none, by Gemini 3.8 Flash, live, within $1 a run (`MAHCABDEC_BUDGET`); flagged, and said so on the page. On 96 decisions whose department is printed the model gave the same for 88 |
| C19 | Private data | December 29 (the person): level 1 masked in the GovDoc file (Aadhaar, PAN, a person's bank account; docflow's `personal_tagger` and `masker`); none found so far. A person's mobile number is masked too |
| C20 | For mahSearch | December 31 (Mukund): each decision also has the fields of mahSearch's `docs/INPUT.md` under its names (`src/mahcabdec/search.py`), or `left_out` and why. `make push_made` sends the decisions to the dataset too, `flow/extract_decisions_/<YYYY>.zip` with `extract_decisions__index.tsv`. Departments a model gave stay, the unsure ones too |
