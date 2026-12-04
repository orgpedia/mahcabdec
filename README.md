# mahcabdec

The Maharashtra cabinet decisions: every meeting's decisions as published on
[maharashtra.gov.in](https://maharashtra.gov.in/Site/1603/Government-Decisions) (Cabinet Decisions), their PDFs,
and their copies on HuggingFace (`Orgpedia/mahcabdec`), the Wayback Machine and archive.org. The import part follows
`IMPORT_SPEC.md` (0.4); this repository's own decisions are in `SPEC.md`; the site is described in
`import/README.md`. The import package is `mahcabdec_import`, its command `mahcabdec-import`.

## Running

```
make install     # uv sync
make test
cp .env.example .env   # archive.org keys, for `make wayback` (Save Page Now) and `make archive`

make update            # crawl (stops at known pages) register download pdfinfo wayback check
make archive           # archive.org items: at most 55 until the collection exists (SPEC.md C5)
make crawl FULL=1      # every page, English then Marathi (about 80 pages, ~3 minutes)
```

Each program runs alone too (`make download MAX=5`, `uv run mahcabdec-import pdfinfo --force`). Variables:
`SINCE=`/`DAYS=` (the window), `MAX=`, `BUDGET=`, `MAX_ATTEMPTS=` (this run's limit of tries), `DRY_RUN=1`.
The limits of tries, pauses and the rest are in `import/config/settings.yml`, each with its comment.
