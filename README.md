# mahcabdec

The Maharashtra cabinet decisions: every meeting's decisions as published on
[maharashtra.gov.in](https://maharashtra.gov.in/Site/1603/Government-Decisions) (Cabinet Decisions), their PDFs,
and their copies on HuggingFace (`Orgpedia/mahcabdec`), the Wayback Machine and archive.org. The import part follows
`import.md` 1.4 (orgpedia/doc, `specs/import.md`); this repository's own decisions are in `SPEC.md`; the site is
described in `import/README.md`. The import package and its command are `mahcabdec_import`.

## Running

```
make install            # uv sync
make test
cp .env.example .env    # HF_TOKEN; the archive.org keys (Save Page Now and archive.org)

make import             # the dataset's listing; hfinfos set from it
make crawl              # the listing, English then Marathi (stops at known pages; FULL=1 every page), then register
make download           # the files not here nor on the dataset, each checked as it comes; then pdfinfo
make publish            # push_hf, push_wayback, push_archive (at most 55 items until the collection exists, SPEC.md C5)
make daily              # crawl, download, push_hf, check, status over the last 30 days (weekly: 60 days)
make backfill WHAT=crawl|download|wayback|archive
```

Each step runs alone too (`make push_wayback MAX=5`, `uv run mahcabdec_import pdfinfo --force`); `make help` lists
them. Variables: `SINCE=`/`DAYS=` (the window), `MAX=`, `BUDGET=`, `MAX_ATTEMPTS=` (this run's limit of tries),
`DRY_RUN=1`.
The limits of tries, pauses and the rest are in `import/config/settings.yml`, each with its comment.

## On another machine

It needs git, make and [uv](https://docs.astral.sh/uv/) (which brings Python 3.12). Git has the code, the settings and
every record (`import/infos/`); the PDFs (about 143 MB) are on the dataset.

```
git clone https://github.com/orgpedia/mahcabdec.git && cd mahcabdec
make install
cp .env.example .env    # then fill in HF_TOKEN: without one HuggingFace may refuse so many files
make import             # the dataset's listing
make pull_pdfs          # only if the PDFs are needed: all of them into LFS/mahcabdec/pdfs/, each checked
make test && make check
```

A read token is enough here; a token that can write the dataset only for `make push_hf`, the archive.org keys only for
`make push_wayback` and `make push_archive`. `make setup` is not for this: it crawls and publishes. One machine at a
time writes: once the jobs are on, only they push (import.md §I7a).

## The flow

`make pull_sources` brings the PDFs of the dataset; `make flow` makes a GovDoc file of each (`flow/build_doc_/`, one
document a decision), the decisions as JSON (`flow/extract_decisions_/`, its README has the format), and a web page and
a 200 px picture of each decision in `docs/`, for <https://mahcabdec.orgpedia.in> (`flow/build_pages_/`, its README says how).
`INDEXING.md` tells how to put the decisions in a search index. It needs
Tesseract with `script/Devanagari` for the pages whose fonts give no usable text. The code is `src/mahcabdec/`.

Paid (Gemini) are a subject where the print has none that will do as a title, a department where it names none, and the
subjects' English. `make flow` alone never pays; `make flow LIVE=1` asks at once, up to $1 a run (`MAHCABDEC_BUDGET=`).
The answers are kept in git and never asked again.

On a new machine, `make pull_sources pull_made` before `make flow`: the PDFs, and from the dataset's `flow/` the GovDoc
files with their status records and Tesseract's answers. Then only what is new or changed is made. `make push_made`
sends them back; it refuses to send fewer files than the dataset has. The private packages (orgpedia/doc,
orgpedia/template.mahdept) need a GitHub login that can read them.

## Status

<!-- status: written by `make status` -->

As of 2026-12-31T10:13:52Z.

| year | decisions | downloaded | on the dataset | on the Wayback Machine | on archive.org | download failed | Wayback pending |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2009 | 3 | 3 | 3 | 3 | 0 | 0 | 0 |
| 2010 | 24 | 24 | 24 | 23 | 0 | 0 | 1 |
| 2011 | 27 | 27 | 27 | 27 | 0 | 0 | 0 |
| 2012 | 31 | 29 | 29 | 27 | 0 | 2 | 0 |
| 2013 | 29 | 29 | 29 | 29 | 0 | 0 | 0 |
| 2014 | 43 | 43 | 43 | 43 | 0 | 0 | 0 |
| 2015 | 35 | 35 | 35 | 35 | 0 | 0 | 0 |
| 2016 | 37 | 37 | 37 | 37 | 0 | 0 | 0 |
| 2017 | 33 | 33 | 33 | 33 | 0 | 0 | 0 |
| 2018 | 37 | 37 | 37 | 37 | 0 | 0 | 0 |
| 2019 | 35 | 35 | 35 | 35 | 0 | 0 | 0 |
| 2020 | 36 | 36 | 36 | 36 | 0 | 0 | 0 |
| 2021 | 42 | 42 | 42 | 42 | 0 | 0 | 0 |
| 2022 | 36 | 36 | 36 | 36 | 0 | 0 | 0 |
| 2023 | 25 | 25 | 25 | 25 | 0 | 0 | 0 |
| 2024 | 31 | 31 | 31 | 31 | 0 | 0 | 0 |
| 2025 | 47 | 47 | 47 | 47 | 11 | 0 | 0 |
| 2026 | 50 | 49 | 49 | 41 | 44 | 0 | 3 |
| **all** | **601** | **598** | **598** | **587** | **55** | **2** | **4** |

<!-- /status -->
