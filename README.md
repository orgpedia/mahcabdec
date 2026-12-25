# mahcabdec

The Maharashtra cabinet decisions: every meeting's decisions as published on
[maharashtra.gov.in](https://maharashtra.gov.in/Site/1603/Government-Decisions) (Cabinet Decisions), their PDFs,
and their copies on HuggingFace (`Orgpedia/mahcabdec`), the Wayback Machine and archive.org. The import part follows
`import.md` 1.1 (orgpedia/doc, `specs/import.md`); this repository's own decisions are in `SPEC.md`; the site is
described in `import/README.md`. The import package and its command are `mahcabdec_import`.

## Running

```
make install            # uv sync
make test
cp .env.example .env    # archive.org keys (Save Page Now and archive.org), HF_TOKEN

make import             # the dataset's listing; hfinfos set from it
make crawl              # the listing, English then Marathi (stops at known pages; FULL=1 every page), then register
make download           # the files not here nor on the dataset, each checked as it comes; then pdfinfo
make publish            # push_hf, push_wayback, push_archive (at most 55 items until the collection exists, SPEC.md C5)
make daily              # crawl, download, publish, check, status over the last 7 days (weekly: 60 days)
make backfill WHAT=crawl|download|wayback|archive
```

Each step runs alone too (`make push_wayback MAX=5`, `uv run mahcabdec_import pdfinfo --force`); `make help` lists
them. Variables: `SINCE=`/`DAYS=` (the window), `MAX=`, `BUDGET=`, `MAX_ATTEMPTS=` (this run's limit of tries),
`DRY_RUN=1`.
The limits of tries, pauses and the rest are in `import/config/settings.yml`, each with its comment.

## The flow

`make pull_sources` brings the PDFs of the dataset; `make flow` makes a GovDoc file of each (`flow/build_doc_/`, one
document a decision), the decisions as JSON (`flow/extract_decisions_/`, its README has the format), and a web page and
a 200 px picture of each decision in `docs/`, for <https://mahcabdec.orgpedia.in> (`flow/build_pages_/`, its README says how).
`INDEXING.md` tells how to put the decisions in a search index. It needs
Tesseract with `script/Devanagari` for the pages whose fonts give no usable text. Only the English of the
subjects is paid (Gemini, `make batch`; `make flow` never pays), and the answers are kept in git. The code is
`src/mahcabdec/`.

## Status

<!-- status: written by `make status` -->

As of 2026-12-08T11:55:34Z.

| year | decisions | downloaded | on the dataset | on the Wayback Machine | on archive.org | download failed | Wayback pending |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2009 | 3 | 3 | 3 | 3 | 0 | 0 | 0 |
| 2010 | 24 | 24 | 24 | 23 | 0 | 0 | 0 |
| 2011 | 27 | 27 | 27 | 26 | 0 | 0 | 1 |
| 2012 | 31 | 27 | 27 | 27 | 0 | 4 | 2 |
| 2013 | 29 | 29 | 29 | 29 | 0 | 0 | 0 |
| 2014 | 43 | 43 | 43 | 43 | 0 | 0 | 0 |
| 2015 | 35 | 35 | 35 | 35 | 0 | 0 | 0 |
| 2016 | 37 | 37 | 37 | 37 | 0 | 0 | 0 |
| 2017 | 33 | 33 | 33 | 32 | 0 | 0 | 1 |
| 2018 | 37 | 37 | 37 | 37 | 0 | 0 | 0 |
| 2019 | 35 | 35 | 35 | 35 | 0 | 0 | 0 |
| 2020 | 36 | 36 | 36 | 36 | 0 | 0 | 0 |
| 2021 | 42 | 42 | 42 | 42 | 0 | 0 | 0 |
| 2022 | 36 | 36 | 36 | 36 | 0 | 0 | 0 |
| 2023 | 25 | 25 | 25 | 25 | 0 | 0 | 0 |
| 2024 | 31 | 31 | 31 | 31 | 0 | 0 | 0 |
| 2025 | 47 | 47 | 47 | 47 | 11 | 0 | 0 |
| 2026 | 45 | 45 | 45 | 8 | 44 | 0 | 14 |
| **all** | **596** | **592** | **592** | **552** | **55** | **4** | **18** |

<!-- /status -->
