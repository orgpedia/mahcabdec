.DEFAULT_GOAL := help

include import/makefile

# -- the flow (orgpedia/doc specs/docflow.md Part N): build_doc_ makes the GovDoc files, extract_decisions_ their JSON

.PHONY: help_flow pull_sources pull_made push_made flow review

help: help_flow
help_flow:
	@echo 'The flow, from the PDFs to the decisions:'
	@echo '  make pull_sources      the PDFs of the dataset not here yet, into import/pdfs/; import/pdfs.txt lists them'
	@echo '  make flow              the GovDoc files (flow/build_doc_/output/), then the decisions as JSON'
	@echo '                         (flow/extract_decisions_/output/); only what is new or changed is made again'
	@echo '                         and a web page and a picture of each decision (docs/)'
	@echo '  make flow LIVE=1       the same, and asks Gemini one by one for what is missing (subjects, departments, English),'
	@echo '                         up to $$1 a run (MAHCABDEC_BUDGET=); without it nothing is paid'
	@echo '  make pull_made         what earlier runs made (GovDoc files, OCR answers), from the dataset'
	@echo '  make push_made         the same, and the decisions with their list, to the dataset, when it changed'
	@echo '  make count | batch     subjects not in English yet: what Gemini would be sent (free) | sent (paid)'
	@echo '  make review            Studio on the GovDoc files'

pull_sources:
	@mkdir -p $(LFS)
	$(LOAD_ENV) $(HF) download $(DATASET) --repo-type dataset --include 'pdfs/*' --local-dir $(LFS)
	uv run --no-sync mahcabdec sources

# what the flow made that is not in git (src/mahcabdec/made.py): a runner pulls it and makes nothing again
pull_made:
	@mkdir -p $(LFS)
	$(LOAD_ENV) $(HF) download $(DATASET) --repo-type dataset --include 'flow/**' --local-dir $(LFS)
	uv run --no-sync mahcabdec unpack
push_made:
	uv run --no-sync mahcabdec pack
	@if [ -n "$(DRY_RUN)" ]; then echo 'push_made: dry run, nothing sent'; else $(LOAD_ENV) \
	  $(HF) upload $(DATASET) $(LFS)/flow flow --repo-type dataset --commit-message "flow: $$(date -u +%Y-%m-%d)"; fi

flow:
	$(MAKE) -C flow/build_doc_
	$(MAKE) -C flow/extract_decisions_
	$(MAKE) -C flow/build_pages_

.PHONY: count batch
count batch:
	$(MAKE) -C flow/build_doc_ $@

review:
	$(MAKE) -C flow/build_doc_ review
