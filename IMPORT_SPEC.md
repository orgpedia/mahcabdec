# The Import Part of a Data Repository

**Version:** 0.4 (December 3, 2026; proposed) · @Mukund

**What it is:** the part of a repository that gets source files from a publisher, keeps a record of each, and lays
them out where the rest of the repository can read them: `import/`, with its own code, settings and tests. It is the
same in every repository that has one, so it is copied from one repository to the next.

**Builds on:** `docflow.md` Part N (§N22 names, §N23 the repository, §N24 levels, §N25 import, §N27 the task's
folder). Where §N25 and this spec differ, this spec wins for `import/` (§I10). **Reference implementation:**
`orgpedia/mahgetNewGRs3` (the Maharashtra GRs; its `SPEC.md`).

Sections are numbered §I1, §I2…

---

### I1. Two kinds of repository

| Kind | Has | Example |
|---|---|---|
| **fetcher** | `import/` only: it crawls the publisher, downloads, and keeps the sources and their copies (HuggingFace, archive.org, the Wayback Machine) | `mahgetNewGRs3`: every Maharashtra GR |
| **processing** | `import/`, then `flow/` and `export/` as `docflow.md` Part N says (§N26 to §N30) | a department's repository; the Allocation of Business Rules |

The `import/` of both is laid out alike and run by the same make targets, so a processing repository takes its
import part from a fetcher and adds its flow. A fetcher is a processing repository with no tasks.

### I2. Layout

```
<repo>/
  README.md                what the repository is; the status table (written by `make status`)
  SPEC.md                  the repository's own spec: its sources, its domains if any, what it decides differently
  LICENSE
  makefile                 the repository's targets; `include import/import.mk` brings the import part's (§I6)
  pyproject.toml, uv.lock  one environment for import and flow; the import package from import/src/
  .gitignore, .env.example
  import/
    README.md              the sources: the publisher, its site, how they are found and named
    import.mk              the import part's make targets (§I6)
    config/
      <domains>.yml        the domains by their code, when the sources have domains (§I2a)
                           (the Maharashtra departments: depts.yml, depts-new.yml)
      settings.yml         the domains file, or none (§I2a); the limits of tries, a service each (§I7), the
                           dataset's layout (§I7c), windows, pauses, budgets, artifacts' retention; each value with
                           a comment a person can act on
    src/<name>_import/     the code that fetches and records (§I6); one module a program
      cli.py               `<name>-import <program> [options]`
      lib/                 paths.py, infos.py, <domains>.py, http.py, zips.py, budget.py, runlog.py
      onetime/             imports run once, from older repositories
    tests/                 the import part's tests, with saved pages and files in tests/fixtures/
    crawl/<run_id>/        the publisher's listing pages as fetched, and the rows read from them     not in git
    pdfs.txt               the sources to download now: [<domain>/]<partition>/<key>, a line each    not in git
    pdfs/[<domain>/]<YYYY-MM>/<key>.pdf    the sources, until on the dataset (§I7c)             never in git
    infos/[<domain>/]<kind>/<YYYY>.jsonl   what is known of each source (§I3)                  in git
    logs/                  what each run did: <run_id>.jsonl, check reports                          not in git
  flow/<task>_/            processing repositories only: docflow.md §N26, §N27
  export/<task>/           processing repositories only: docflow.md §N29
  LFS/<dataset>/           the dataset's local copy, at the dataset's paths                          not in git
```

* **Everything of the import part is under `import/`:** its code, settings, tests, make targets and data. Copying the
  folder, with the lines of `pyproject.toml` that name its package and dependencies, copies the import part.
* **`[<domain>/]`** is there when the repository's sources have domains, and left out when they do not (§I2a).
* **Kind first, then domain:** `import/pdfs/<domain>/`, `import/infos/<domain>/`, as the dataset is
  (`pdfs/<domain>/<YYYY-MM>/` or its zip, `infos/<domain>/<kind>/<YYYY>.jsonl`). A path is never translated
  between the two: a folder here is the same folder there, or its zip (§I7c).
* **`<name>_import`** is the repository's import package: the repository's short name in lowercase, with
  `_import` (`mahgetgrs_import`, its command `mahgetgrs-import`). The suffix leaves `<name>` for the flow's own
  code; lowercase, as Python names packages, so it is the same on a disk that ignores case.

### I2a. Domains, or none

A **domain** is the group the publisher files a source under (a GR's department). Not every publisher has one.

* **A repository's setting:** `domains:` in `import/config/settings.yml` names the domains file
  (`domains: depts.yml`), or is `none`. It is set when the repository starts and not changed after: changing it
  moves every path, here and on the dataset.
* **With domains,** every path has the domain level, even in a repository of one domain: `import/pdfs/<domain>/
  <YYYY-MM>/<key>.pdf`, `import/infos/<domain>/<kind>/<YYYY>.jsonl`. A source whose domain is not known yet is
  under `unknown` (§I4).
* **Without domains,** no path has it: `import/pdfs/<YYYY-MM>/<key>.pdf`, `import/infos/<kind>/<YYYY>.jsonl`; on the
  dataset `pdfs/<YYYY-MM>/` or `pdfs/<YYYY-MM>.zip`, `infos/<kind>/<YYYY>.jsonl`. There is no `unknown`, no domains
  file, no `domain` field in the infos, and `DOMAIN=` is refused.
* **Built in one place:** every path is made by `lib/paths.py` from the setting; no other module joins a domain into
  a path, so the code is the same either way.
* **All or none:** a repository's sources all have the domain level, or none has it. The month level is always there.

### I3. The infos

A record of what is known of each source, one line a source in each kind, joined by `record_key`:

| Kind | Says | Written by |
|---|---|---|
| `urlinfos` | where the source came from: what the publisher's listing says (title, domain as listed, date, URL, first and last seen) | `register` |
| `downloadinfos` | the download: status, HTTP code, size, SHA-1, `pdf_check` (valid, empty, corrupt), the URL that answered | `download` |
| `pdfinfos` | what is in the file: pages, pages with images, fonts and their scripts, language | `pdfinfo` |
| `hfinfos` | the copy on the dataset: its path (the file, or the zip and the member), size, SHA-1 | `hfinfo`, from the dataset's listing or files lists |
| `waybackinfos` | the copy on the Wayback Machine | `wayback` |
| `archiveinfos` | the copy on archive.org | `archive` |

* **Every source has a line in every kind,** from the moment it is registered (`status: not_attempted`), in the same
  domain (if any) and year. Every kind but urlinfos has `status` (`not_attempted`, `pending`, `success`, `failed`),
  `attempts`, `error`, `next_attempt_after_utc`, `updated_at_utc`.
* **One program a kind:** a program writes only its own kind's files, so two jobs can run apart.
* **Facts, not summaries:** no field sums up others (§N25): no `state`.
* **Text, in git:** made to be committed (the Maharashtra GRs: 8,670 files, 474 MB, none over 20 MB). Written only by
  the programs, a file at a time, atomically, lines sorted by `record_key`; a program writes only the files it
  changed, so a run that changes nothing changes nothing in git.
* **The services are the truth:** what a kind says of a service is set right from the service (the dataset's files
  lists, archive.org, the Wayback Machine) by `hfinfo` and `check`, never the other way.
* **A source's partition** comes from urlinfo's date (a GR's `gr_date`): the year files its infos, the month its PDF.
  Set once, never changed; no date: `unknown`.

### I4. Names

* **`record_key`:** the source's name, unique within the repository: the publisher's own code (a GR's 18 digits)
  where it has one, else a name the import part makes and keeps. The PDF is `<record_key>.pdf`.
* **`<domain>`** (repositories with domains, §I2a): a code of `import/config/<domains>.yml`, or `unknown` for a
  source whose domain is not known yet, which `check` reports until a person decides.
* **A publisher's names are mapped, never guessed:** each domain lists every spelling the publisher has used for it;
  a spelling on two domains, or on none, goes to `unknown`. A form's options are chosen by their codes, never their
  text.

### I5. Git, the dataset, and the disk

| | Git | Dataset | Disk only |
|---|---|---|---|
| `import/src/`, `config/`, `tests/`, `import.mk` | yes | | |
| `import/infos/` | yes | copied at each push | |
| `import/pdfs/` | **never**; between jobs, artifacts (§I7b) | single files, or zips with files lists and indexes (§I7c) | until on the dataset |
| `import/crawl/` | | `crawl/<YYYY-MM>.zip`, if the repository keeps them | |
| `import/logs/`, `import/pdfs.txt`, `LFS/` | | | yes |

Only the fetcher writes `pdfs/` and `infos/` on the dataset; a processing repository reads them (§N24: one writer).

### I6. The make targets

In `import/import.mk`, run from the repository's top. The same names in every repository; a repository leaves out
what it does not do (a processing repository fed by a fetcher has `pull` and `check`, and no `crawl`).

| Target | Program | Does |
|---|---|---|
| `install`, `test` | | `uv sync`; the tests |
| `pull` | `hf download`, `hfinfo` | the dataset's files lists (and the infos, when not in git) into `LFS/`; hfinfos set from them |
| `crawl` | `crawl.py`, `parse.py` | the publisher's listing, page after page, into `import/crawl/<run_id>/` |
| `register` | `register.py` | the rows into urlinfos; a line in every other kind; `import/pdfs.txt` |
| `download` | `download.py` | the sources neither on the dataset nor here, from the publisher's site |
| `pdfinfo` | `pdfinfo.py` | pdfinfos of the sources downloaded |
| `pack`, `push` | `pack.py`, `hf upload`, `hfinfo` | the valid sources uploaded (with zips: packed into their month zips, files lists and indexes); then removed from `import/pdfs/` |
| `wayback`, `archive` | `wayback.py`, `archive.py` | the copies on the Wayback Machine and archive.org |
| `check` | `check.py` | the infos against each other and the services; a report by domain (if any) and month in `import/logs/` |
| `status` | `status.py` | the README's table |

Common variables: `SINCE`, `DAYS`, `DOMAIN` (repositories with domains), `MAX`, `BUDGET`, `MAX_ATTEMPTS`,
`DRY_RUN=1`. HuggingFace is reached only through the `hf` command line in the targets; no program of `import/src/`
talks to it.

### I7. Rules for every import program

1. **The publisher is never pressed:** one request at a time, a random pause of 1 to 4 seconds before each (a
   download, a click on Next).
2. **Nothing twice:** a source on the dataset, or here, is not downloaded again; a file on the dataset is never
   rewritten.
3. **A try a day, every try counted:** a source is tried at most once a day by each program (a download with one
   second go within the try), and every try counts whatever went wrong. Each service has its limit of tries in
   `import/config/settings.yml` (the GRs: download 10, Wayback 5, archive.org 3); past it, no program tries the source
   again and `check` lists it. `MAX_ATTEMPTS=<n>` raises the limit for one run. A limit of 10 is at least 10 days,
   so a day the site is down costs one try.
4. **A downloaded file is checked by opening it:** `valid` (it opens, it has a page), `empty` or `corrupt`, recorded
   as `pdf_check`. Only a valid file is the source: it goes to the dataset. An empty or corrupt file counts as a
   failed try, is tried again, and is kept for archive.org, never for the dataset. When a valid file comes on a
   later try, it goes to the dataset, and replaces the invalid one on archive.org; the Wayback Machine keeps its own
   snapshots.
5. **One hash everywhere: SHA-1 in base32,** the form the Wayback Machine gives (`OXNIHN3R6IOLFJXW2DCEV2AEH6NK63TT`).
   Other services' SHA-1 (hex) is stored converted, so one field compares a file across services.
6. **Stopped at any point, run again:** the infos are saved every 50 sources and at the end; a file is written to
   `.part`, then renamed; `--budget` stops starting new work; ten failures in a row and the program takes the service
   as down, stops, and the next run starts afresh.
7. **Results come only from code:** nothing in `import/infos/` or `import/pdfs/` is edited by hand; a person's
   decision goes in `import/config/`.
8. **Sources only from the publisher:** a source is downloaded from the publisher's site, never from a copy
   (archive.org, the Wayback Machine); a source the site no longer serves is listed by `check` for a person.
9. **Settings read in a hurry:** `import/config/settings.yml` says, beside each value, what it counts, what happens at
   the limit and how to change it for one run, so a person acts on it during an incident without reading the code.

### I7a. Three scenarios

| Scenario | When | What |
|---|---|---|
| **Setup** | once | the sources brought in (from older repositories, then the publisher), the infos made right, the copies made; then the jobs switched on |
| **Daily** | every day but the weekly job's | the last few days: crawl, download and push to the dataset first and fast; the Wayback Machine and archive.org for the day's downloads only, a best attempt |
| **Weekly** | once a week | a longer window, every try left, and long budgets for the Wayback Machine and archive.org |

The constraints the jobs are built for:

* **No source file in git, ever.** Between jobs, and on a night the dataset cannot be written, files travel as
  GitHub Actions artifacts (§I7b).
* **The dataset first:** the processing repositories start from it.
* **archive.org and the Wayback Machine may lag:** the daily job sends them only the day's downloads, so as not to
  load them on weekdays; the rest waits for the weekly job. An upload days after the download is normal.
* **A GitHub job stops at 6 hours:** each service has its own job, in the order dataset, Wayback Machine, archive.org
  (archive.org's items carry the Wayback URL when there is one, and are created without it otherwise; the weekly job
  adds it later).

### I7b. Between jobs: small facts in git, files in artifacts

* **Facts** a job hands to the next (the Wayback URLs for archive.org's job) go through the infos: committed by one
  job, pulled by the next before it starts.
* **Files** go through a GitHub Actions artifact, `pdfs-<run_id>`: the sources a run downloaded (valid and invalid)
  and any it could not push to the dataset. A later job of the run reads them without fetching them again; a night the
  dataset fails, the next run takes them from the artifact and pushes them.
* **Deleted as soon as done:** an artifact is deleted once every file in it is on the dataset (the valid ones) and on
  archive.org (all), by the job that makes it so; retention 14 days as a safety net, not 90.
* **A file no longer here or in an artifact** is read from the dataset: a single file as it is, or one member of a zip
  by a range request (§I7c). Never from the publisher again.

### I7c. On the dataset: single files, or zips with an index

| | Single files | Zips (the dataset's level 3, `docflow.md` §N24) |
|---|---|---|
| For | a dataset under HuggingFace's advice on files (well under 100,000) | more (the Maharashtra GRs: 184,000) |
| A source | `pdfs/[<domain>/]<YYYY-MM>/<key>.pdf` | a member of `pdfs/[<domain>/]<YYYY-MM>.zip`, stored (not compressed), names sorted, times fixed |
| What is there | the dataset's own listing | `pdfs/<domain>/<domain>_files.txt` (without domains: `pdfs/files.txt`), a line a member |
| One file read | its URL | a range request, with `pdfs/<domain>/<domain>_index.tsv` (without domains: `pdfs/index.tsv`): a line a member, its zip, its name, its first and last byte, size and SHA-1 |

The setting is the repository's (`import/config/settings.yml`, `layout: files` or `zips`); the code reads it, and
the rest of this spec is the same for both. With zips, the index is rewritten in the same commit as the files list,
and a zip's members are never rewritten, so an unchanged month packs to the same bytes.

### I8. How `flow/` reads `import/`

As `docflow.md` Part N says: a task links what it reads, file by file (§N27 rules 2, 3, 9, 10). The first task
links each source it processes from `import/pdfs/[<domain>/]<YYYY-MM>/<key>.pdf` into its `input/`; the infos stay in
`import/`, and what a task needs of them is made into a file by the import part (a `sources.json`) and linked. No
task reads `import/infos/`, `LFS/` or `import/crawl/` directly.

### I9. Starting a repository from another's import part

1. Copy `import/` (without `pdfs/`, `crawl/`, `logs/`), and the import package's lines of `pyproject.toml`; add
   `include import/import.mk` to the makefile; rename `<name>_import` for the new repository.
2. Set `import/config/`: the domains (a domains file, or `domains: none`, §I2a), the publisher's site, the dataset.
3. The infos: pulled from the dataset (a processing repository fed by a fetcher), or started empty (a new fetcher).
4. `make test`, then `make check`.

### I10. Where this differs from `docflow.md` §N25

| §N25 | Here |
|---|---|
| `import/<domain>/{pdfs,infos}/`, domain first | `import/{pdfs,infos}/[<domain>/]`, kind first, as the dataset; no domain level when the sources have none |
| the code in `import/<domain>/src/` | the code, settings and tests in `import/src/`, `import/config/`, `import/tests/`, shared by the domains |
| three kinds: urlinfo, uploadinfo, pdfinfo | six: uploadinfo split into download, hf, wayback and archive, a program each |
| infos on the dataset beyond GitHub's limits | infos in git; the dataset gets a copy |
| `website/`, then moved to `pdfs/` | written to `.part` beside the PDF, then renamed |

### I11. Decisions log

#### 0.4 (December 3): the import package is `<name>_import`
The import package and its command take the repository's short name with `_import` (`mahgetgrs_import`), so the
plain name stays free for the flow's code; lowercase (§I2). "Collection" is not used: `docflow.md` §N22 retired it
for "repository".

#### 0.3 (December 3): domains are optional
A publisher may file its sources under no domain. `domains:` in `settings.yml` names the domains file or is `none`;
with none, no path has the domain level (`import/pdfs/<YYYY-MM>/<key>.pdf`), there is no `unknown`, and the dataset
is laid out the same way. All paths are made by `lib/paths.py`, so the code is the same either way (§I2a). The month
level stays in both cases.

#### 0.2 (December 3): the scenarios, tries, file checks, one hash, artifacts, zips as an option
Three scenarios (setup, daily, weekly) and their constraints (§I7a); a try a day, every one counted, limits a service
in `settings.yml` (§I7 rule 3); a downloaded file opened and checked, invalid ones kept for archive.org only (rule
4); SHA-1 in base32 everywhere (rule 5); files between jobs as artifacts, deleted when done, never in git (§I7b);
single files or zips with a byte index, a repository's setting (§I7c).

#### 0.1 (December 2): first draft
From building `mahgetNewGRs3`: the import part laid out as the dataset is; its code and settings inside `import/`;
six kinds of info, in git; PDFs never in git; sources only from the publisher, with a pause of 1 to 4 seconds.
