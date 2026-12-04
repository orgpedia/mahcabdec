# The import part's make targets (IMPORT_SPEC.md §I6), run from the repository's top.
# Variables: SINCE=YYYY-MM-DD or DAYS=n (the window), MAX=n, BUDGET=seconds, MAX_ATTEMPTS=n (this run's limit of
# tries in place of import/config/settings.yml's), DRY_RUN=1. No DOMAIN: this repository has none (§I2a).

MI := uv run mahcabdec-import
DATASET := Orgpedia/mahcabdec
LFS := LFS/mahcabdec

ifdef DOMAIN
$(error DOMAIN= is refused: this repository has no domains (import/config/settings.yml, IMPORT_SPEC.md §I2a))
endif

WINDOW = $(if $(SINCE),--since $(SINCE),) $(if $(DAYS),--days $(DAYS),)
LIMITS = $(if $(MAX),--max $(MAX),) $(if $(BUDGET),--budget $(BUDGET),)
TRIES = $(if $(MAX_ATTEMPTS),--max-attempts $(MAX_ATTEMPTS),) $(if $(DRY_RUN),--dry-run,)

.PHONY: help install test crawl register download pdfinfo wayback archive check update convert_0_4

help:
	@echo 'make install      uv sync'
	@echo 'make test         the tests'
	@echo 'make crawl        the listing, English then Marathi, into import/crawl/<run_id>/'
	@echo '                  stops after 2 pages of known decisions; FULL=1 every page; SINCE=/DAYS=; LANGS=en|mr'
	@echo 'make register     the newest crawl (or RUN_ID=) into import/infos/ and import/pdfs.txt'
	@echo 'make download     the PDFs not yet here, a try a decision a day, newest first'
	@echo 'make pdfinfo      every PDF downloaded measured: valid, empty or corrupt (FORCE=1 again)'
	@echo 'make wayback      Wayback copies of the PDF URLs (IA keys in .env to ask for new ones)'
	@echo 'make archive      archive.org items: at most 55 until a collection is set in settings.yml'
	@echo 'make check        the infos checked; a report in import/logs/'
	@echo 'make update       crawl register download pdfinfo wayback check'
	@echo 'make convert_0_4  (once) the records and PDFs of IMPORT_SPEC 0.1 brought to 0.4'
	@echo 'Variables: SINCE= DAYS= MAX= BUDGET= MAX_ATTEMPTS= DRY_RUN=1'

install:
	uv sync

test:
	uv run pytest -q

crawl:
	$(MI) crawl $(if $(FULL),--full,) $(if $(LANGS),--langs $(LANGS),) $(WINDOW) $(if $(MAX_PAGES),--max-pages $(MAX_PAGES),) $(if $(BUDGET),--budget $(BUDGET),)

register:
	$(MI) register $(if $(RUN_ID),--run-id $(RUN_ID),)

download:
	$(MI) download $(WINDOW) $(LIMITS) $(TRIES)

pdfinfo:
	$(MI) pdfinfo $(WINDOW) $(LIMITS) $(if $(FORCE),--force,)

wayback:
	$(MI) wayback $(LIMITS) $(TRIES)

archive:
	$(MI) archive $(LIMITS) $(TRIES)

check:
	$(MI) check

update: crawl register download pdfinfo wayback check

convert_0_4:
	$(MI) convert_0_4
