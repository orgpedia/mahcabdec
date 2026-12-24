# extract_decisions_: the decisions of every GovDoc file of build_doc_ as JSON (README.md), by rules only, nothing paid.
run := uv run --no-sync
JOBS ?= 6

.PHONY: all
all:
	$(run) mahcabdec extract --link ../build_doc_/output --jobs $(JOBS)
