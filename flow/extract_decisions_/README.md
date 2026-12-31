# extract_decisions_

One JSON file a PDF, `output/<record_key>.json`, and every decision, one a line, in `output/decisions.jsonl` (each line
also has `record_key`, `date` and `source_url`). Made from the GovDoc files by rules (`src/mahcabdec/extract.py`,
`facts.py`, `departments.py`); no paid model. `make` here, or `make flow` at the top.

## The format, `mahcabdec-decisions/1`

| Field | What it is |
|---|---|
| `record_key`, `title.mr`, `title.en`, `date` | the listing's record |
| `meetings[]` | `number`, `date`; when one PDF covers several, also `place` and `decisions_printed` from the cover's table |
| `source`, `govdoc` | the PDF's URL, SHA-256, pages; the GovDoc file and its id |
| `text_from` | `text_layer`, `ocr`, or `text_layer_and_ocr` |
| `counts`, `flags` | of the file |
| `index[]` | the PDF's own table of decisions: `serial`, `subject`, `department` as printed, `departments` (codes), `decision` (the id matched, or null), `likeness` 0 to 1 |
| `decisions[]` | below |

Each decision:

| Field | What it is |
|---|---|
| `number`, `id` | its place in the PDF; its GovDoc document id. `number` 0 and no id: only the index names it |
| `search_id`, `title_mr`, `title_en`, `issue_date`, `kind`, `dept`, `depts`, `landed_at` | the same decision under mahSearch's names (`src/mahcabdec/search.py`): `cab:` and the page's key, the subjects in one line, the meeting's date or else the file's, `A` approved `R` reported `U` not said, its department codes, when the crawl first saw the PDF |
| `left_out` | in place of those eight: why it is not for the search (no page; a heading taken for a decision; a PDF with no decisions yet) |
| `meeting`, `index_serial` | the meeting; the serial in `index` |
| `departments[]`, `department_printed` | `code`, `mr`, `en`; the line as printed |
| `subject_en` | the subject in English, by Gemini 3.8 Flash from the Marathi alone; null when not translated yet |
| `subject`, `subject_in_index`, `kicker` | the heading, or a model's where that will not do as a title; the index's wording; a line above the heading |
| `subject_printed` | only with the flag `subject_inferred`: the heading as printed |
| `outcome` | `approved` when a sentence says so, `reported` for news and reviews, `unstated` otherwise |
| `topics[]` | kinds of decision: posts, legislation, scheme, committee, ... |
| `decision_text[]` | the sentences that decide |
| `amounts[]` | `rupees` as a number (null when the print makes no sum, such as "६ कोटी ७ लाख ६५ हजार ८०० कोटी"), `text` |
| `posts[]`, `acts[]`, `districts[]` | posts counted; acts named, with year; districts named (a city's name counts as its district) |
| `paragraphs[]`, `pages`, `text_from` | the whole text, each with its GovDoc block and page; tables as rows |
| `flags[]` | what to doubt, below |

## Flags

`subject_inferred`, `department_inferred`, `department_unsure` (Gemini's: `src/mahcabdec/fill.py`), `read_by_ocr`, `no_department`, `department_from_index`, `department_differs_from_index`, `not_in_index` (mostly news
printed after the decisions), `index_only` and `text_not_found` (in the index, without text), `no_text`, `no_heading`,
`long_subject`, `weak_index_match`, `subject_en_numbers_differ` (the English has not the same numbers in digits), `subject_corrected`, `subject_en_corrected` (the subject, its English put right against the PDF: `src/mahcabdec/subjects.tsv`). On a file: `no_index`, `index_entries_without_text`, `no_decisions`,
`printed_twice` (the PDF has the same decisions twice, word for word: each is given once).

## Known limits

- 2009 to 2011: no index and mostly no departments, and the fonts give no Unicode, so the text is OCR with spelling
  mistakes, some of them in digits. The split goes by bold headings and there is nothing printed to check it against:
  a long decision's inner headings, and news on rain and sowing, can come out as decisions.
- A meeting's number is null where the PDF's cover and its pages print different dates (16072023-1, 23122015-1).
- `topics` and `outcome` are guesses from set phrases.
