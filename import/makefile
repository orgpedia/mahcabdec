# The import part's make targets (doc/specs/import.md 1.1 §I6), included by the top makefile and run from the
# repository's top. The story: install, import, crawl, download, publish (push_hf, push_wayback, push_archive).
# Beside it: help, test, check, status, setup, daily, weekly, backfill WHAT=, archive_metadata.
# Variables: SINCE=YYYY-MM-DD or DAYS=n (the window), MAX=n, BUDGET=seconds, MAX_ATTEMPTS=n (this run's limit of
# tries in place of import/config/settings.yml's), DRY_RUN=1, FULL=1 (crawl every page). No DOMAIN: this
# repository has none (§I2a). HuggingFace is reached only here, through `hf` (pinned in uv.lock); HF_TOKEN from .env.

MI := uv run mahcabdec_import
HF := uv run hf
DATASET := Orgpedia/mahcabdec
LFS := LFS/mahcabdec
LISTING := $(LFS)/files.json
LOAD_ENV := set -a; [ -f .env ] && . ./.env; set +a;
DAILY_DAYS := 7
WEEKLY_DAYS := 60

ifdef DOMAIN
$(error DOMAIN= is refused: this repository has no domains (import/config/settings.yml, import.md §I2a))
endif

WINDOW = $(if $(SINCE),--since $(SINCE),) $(if $(DAYS),--days $(DAYS),)
LIMITS = $(if $(MAX),--max $(MAX),) $(if $(BUDGET),--budget $(BUDGET),)
TRIES = $(if $(MAX_ATTEMPTS),--max-attempts $(MAX_ATTEMPTS),) $(if $(DRY_RUN),--dry-run,)

.PHONY: help install test import pull_hf crawl register download pdfinfo publish push_hf push_wayback push_archive \
        archive_metadata backfill check status setup daily weekly to_import_1_1 convert_0_4

help:
	@echo 'The story (import.md §I6):'
	@echo '  make install           uv sync'
	@echo '  make import            pull_hf: the dataset'"'"'s listing into $(LISTING); hfinfos set from it'
	@echo '  make crawl             the listing, English then Marathi, into import/crawl/<run_id>/; then register'
	@echo '                         (stops after 2 pages of known decisions; FULL=1 every page; SINCE=/DAYS=; LANGS=en|mr)'
	@echo '  make download          the files not here nor on the dataset, a try a decision a day, each checked as it'
	@echo '                         comes; then pdfinfo'
	@echo '  make publish           push_hf, push_wayback, push_archive; one failing does not stop the rest'
	@echo 'Beside it:'
	@echo '  make push_hf           the valid files and the crawl runs to the dataset, then the infos'
	@echo '  make push_wayback      Wayback copies of the decisions'"'"' URLs'
	@echo '  make push_archive      archive.org items (at most 55 until settings.yml sets archive.collection)'
	@echo '  make archive_metadata  archive.org items'"'"' details written again where they changed'
	@echo '  make backfill WHAT=crawl|download|wayback|archive   the backlog, every page or every decision'
	@echo '  make check             the infos checked; a report in import/logs/'
	@echo '  make status            the counts, into README.md'
	@echo '  make daily | weekly    crawl, download, publish, check, status over the last $(DAILY_DAYS) | $(WEEKLY_DAYS) days'
	@echo '  make test              the tests'
	@echo 'Steps run alone: register, pdfinfo, pull_hf. Once: to_import_1_1, convert_0_4.'
	@echo 'Variables: SINCE= DAYS= MAX= BUDGET= MAX_ATTEMPTS= DRY_RUN=1 FULL=1'

install:
	uv sync

test:
	uv run pytest -q

# -- the story

import: pull_hf

# The dataset's own listing (layout files, §I7c): written through .part, so a failed call leaves the last one.
pull_hf:
	@mkdir -p $(LFS)
	$(LOAD_ENV) $(HF) datasets ls $(DATASET) -R --json > $(LISTING).part && mv $(LISTING).part $(LISTING)
	$(MI) hfinfo

crawl:
	$(MI) crawl $(if $(FULL),--full,) $(if $(LANGS),--langs $(LANGS),) $(WINDOW) $(if $(MAX_PAGES),--max-pages $(MAX_PAGES),) $(if $(BUDGET),--budget $(BUDGET),)
	$(MI) register

register:
	$(MI) register $(if $(RUN_ID),--run-id $(RUN_ID),)

download:
	$(MI) download $(WINDOW) $(LIMITS) $(TRIES)
	$(MI) pdfinfo $(WINDOW)

pdfinfo:
	$(MI) pdfinfo $(WINDOW) $(LIMITS) $(if $(FORCE),--force,)

publish:
	@rc=0; for t in push_hf push_wayback push_archive; do $(MAKE) --no-print-directory $$t || rc=1; done; exit $$rc

# The valid files linked into the dataset's local copy (its crawl zips brought first), uploaded, then the listing
# read again, so hfinfo records only what the dataset has; the local files removed only once their copy there is the
# same bytes; then the infos, as they are, under the git commit they follow.
push_hf:
	@mkdir -p $(LFS)
	$(LOAD_ENV) $(HF) datasets ls $(DATASET) -R --json > $(LISTING).part && mv $(LISTING).part $(LISTING)
	$(MI) push_hf --crawl-zips-needed > $(LFS)/crawl-needed.txt
	@if [ -s $(LFS)/crawl-needed.txt ]; then $(LOAD_ENV) xargs $(HF) download $(DATASET) --repo-type dataset \
	    --local-dir $(LFS) < $(LFS)/crawl-needed.txt; fi
	$(MI) push_hf
	if [ -d $(LFS)/pdfs ]; then $(LOAD_ENV) $(HF) upload $(DATASET) $(LFS)/pdfs pdfs --repo-type dataset \
	    --commit-message "sources: $$(date -u +%Y-%m-%d)"; else echo 'push_hf: no files to push'; fi
	if [ -d $(LFS)/crawl ]; then $(LOAD_ENV) $(HF) upload $(DATASET) $(LFS)/crawl crawl --repo-type dataset \
	    --include '*.zip' --commit-message "crawl: listing pages to $$(date -u +%Y-%m-%d)"; fi
	$(LOAD_ENV) $(HF) datasets ls $(DATASET) -R --json > $(LISTING).part && mv $(LISTING).part $(LISTING)
	$(MI) hfinfo --remove-pushed
	$(LOAD_ENV) $(HF) upload $(DATASET) import/infos infos --repo-type dataset --include '*.jsonl' \
	    --commit-message "infos: after git $$(git rev-parse --short HEAD)$$(git diff --quiet -- import/infos || echo ' + uncommitted')"

push_wayback:
	$(MI) push_wayback $(LIMITS) $(TRIES)

# A file archive.org needs that is neither here nor in the dataset's local copy is brought from the dataset first
# (never from the site again, §I7b). LOCAL_ONLY=1: only the files here.
push_archive:
	@mkdir -p $(LFS)
	$(if $(LOCAL_ONLY),@true,$(MI) push_archive --list-needed > $(LFS)/archive-needed.txt)
	@if [ -z "$(LOCAL_ONLY)" ] && [ -s $(LFS)/archive-needed.txt ]; then $(LOAD_ENV) xargs $(HF) download $(DATASET) \
	    --repo-type dataset --local-dir $(LFS) < $(LFS)/archive-needed.txt; fi
	$(MI) push_archive $(LIMITS) $(TRIES)

# -- beside the story

archive_metadata:
	$(MI) archive_metadata $(LIMITS) $(TRIES)

backfill:
ifeq ($(WHAT),crawl)
	$(MAKE) --no-print-directory crawl FULL=1
else ifeq ($(WHAT),download)
	$(MAKE) --no-print-directory download SINCE= DAYS=
else ifeq ($(WHAT),wayback)
	$(MAKE) --no-print-directory push_wayback
else ifeq ($(WHAT),archive)
	$(MAKE) --no-print-directory push_archive
else
	@echo 'backfill: WHAT=crawl|download|wayback|archive'; exit 2
endif

check:
	$(MI) check

status:
	$(MI) status

daily:
	@rc=0; for t in "crawl DAYS=$(DAILY_DAYS)" "download DAYS=$(DAILY_DAYS)" publish check status; do \
	    $(MAKE) --no-print-directory $$t || rc=1; done; exit $$rc

weekly:
	@rc=0; for t in "crawl DAYS=$(WEEKLY_DAYS)" "download DAYS=$(WEEKLY_DAYS)" publish archive_metadata check status; do \
	    $(MAKE) --no-print-directory $$t || rc=1; done; exit $$rc

setup:
	@rc=0; for t in import "crawl FULL=1" "download SINCE= DAYS=" publish check status; do \
	    $(MAKE) --no-print-directory $$t || rc=1; done; exit $$rc

# -- once

to_import_1_1:
	$(MI) to_import_1_1

convert_0_4:
	$(MI) convert_0_4
