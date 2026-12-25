# build_pages_: a web page of every decision, made to look like its part of the PDF, and a 200 px picture of the PDF's page
# it starts on, all in the repository's docs/, which GitHub Pages serves (src/mahcabdec/pages.py). It reads build_doc_'s GovDoc files and the PDFs; nothing paid.
run := uv run --no-sync
JOBS ?= 6

.PHONY: all
all:
	$(run) mahcabdec pages --link ../build_doc_/output --jobs $(JOBS)
