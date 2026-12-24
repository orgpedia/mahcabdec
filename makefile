.DEFAULT_GOAL := help

include import/makefile

# -- the flow (orgpedia/doc specs/docflow.md Part N): build_doc_ makes the GovDoc files, extract_decisions_ their JSON

.PHONY: help_flow pull_sources flow review

help: help_flow
help_flow:
	@echo 'The flow, from the PDFs to the decisions:'
	@echo '  make pull_sources      the PDFs of the dataset not here yet, into import/pdfs/; import/pdfs.txt lists them'
	@echo '  make flow              the GovDoc files (flow/build_doc_/output/), then the decisions as JSON'
	@echo '                         (flow/extract_decisions_/output/); only what is new or changed is made again'
	@echo '  make review            Studio on the GovDoc files'

pull_sources:
	@mkdir -p $(LFS)
	$(LOAD_ENV) $(HF) download $(DATASET) --repo-type dataset --include 'pdfs/*' --local-dir $(LFS)
	uv run --no-sync mahcabdec sources

flow:
	$(MAKE) -C flow/build_doc_
	$(MAKE) -C flow/extract_decisions_

review:
	$(MAKE) -C flow/build_doc_ review
