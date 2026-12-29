# build_doc_ (orgpedia/doc specs/docflow.md §N27): the flow, src/flow.yml, reads input/pdfs/ (a link each to the domain's
# sources, ../../import/pdfs/, made by make input from its pdfs.txt) into output/<name>.govdoc.json.zst;
# make export moves each new file to the repository's export/build_doc_/ and leaves a link,
# which later runs read and write through, and writes each source's status record (output/<name>.status.json).
# Answers: cache/ (free, made again), responses/ (paid, a link into export/). Messages go to logs/.

run := uv run --no-sync
docflow := $(run) docflow
flow := src/flow.yml
import := ../../import
# where make review serves Studio
PORT ?= 8800

# what is not asked yet waits here for make batch: make flow itself never pays, unless LIVE=1
defer := $(CURDIR)/review/tmp/defer.jsonl
ifdef LIVE
# asked one by one, now, within a budget of its own for this run (src/mahcabdec/fill.py; MAHCABDEC_BUDGET, else $$1)
export MAHCABDEC_SPENT ?= $(CURDIR)/review/tmp/spent-$(shell date -u +%Y%m%dT%H%M%S).jsonl
else
export DOCFLOW_DEFER ?= $(defer)
endif
GOOGLE_CLOUD_PROJECT ?= $(shell gcloud config get-value project 2>/dev/null)
export GOOGLE_CLOUD_PROJECT
BUCKET ?= gs://indic-gov-bench-mukund/batches/mahcabdec

.PHONY: count batch all input flow validate issues export expect review

# everything the tasks after this one read, and the reports a person reads (§N26 item 6)
all: input flow validate issues

# the domain's listed sources, a link each in input/pdfs/ (never removed), then imported (each one's SHA-256)
input: logs
	$(docflow) input $(flow) --from $(import) > logs/info.input.log
	@head -1 logs/info.input.log

# docflow run exits 1 when some files failed (failed.txt): the rest is kept, and the next make flow runs only them
flow: logs
	@mkdir -p review/tmp
	$(docflow) run $(flow) > logs/info.log; rc=$$?; test $$rc -le 1 || exit $$rc; \
	test $$rc -eq 0 || echo "flow: some files failed (failed.txt; why: grep ERROR logs/info.log); make flow again runs only them"

# what a batch would send to Gemini (free), and the batch itself (paid): its answers are kept in responses/, in git
count:
	$(docflow) batch $(flow) $(defer) --count
batch:
	$(docflow) batch $(flow) $(defer) --bucket $(BUCKET)

validate:
	$(docflow) validate $(flow) > logs/info.validate.log

# every issue, one row each, with its page and details
issues:
	$(docflow) issues $(flow) > logs/info.issues.tsv

# each new GovDoc file moved to export/, a link left; the status records; the issues in README.md and review/
export:
	$(docflow) export $(flow)

# the samples (src/expected/<name>.yml) against their exports, made from their GovDoc files (review/tmp/exports/)
expect:
	$(docflow) expect $(flow)

# Studio on the task's files, edits to conf/; nothing is run (make first). Ctrl+C stops it
review:
	$(run) studio serve --port $(PORT) $(if $(wildcard review/issue_counts.html),--page review/issue_counts.html)

logs:
	mkdir -p logs
