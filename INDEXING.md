# Indexing the Maharashtra cabinet decisions

For the coding agent that adds this data to a search index. December 25, 2026.

You need nothing but this file and the repository [orgpedia/mahcabdec](https://github.com/orgpedia/mahcabdec), branch
`main`. If your index is mahSearch's, read section 6 first.

## 1. What the data is

The Government of Maharashtra publishes a press note in Marathi after its cabinet meetings: one PDF, usually of one
meeting, listing several decisions. We split each PDF into its decisions. **Index one document per decision, not per PDF.**

| | |
|---|---|
| PDFs | 599, listed from January 2009 to December 2026 |
| Decisions | 4,104, of which 4,073 have an id and a web page |
| Language | Marathi; each decision's subject is also in English |
| Text length | median about 1,000 characters, 90% under 2,400, longest about 16,000; 5.2 million in all |
| Size | 26 MB of JSON |

## 2. Where it is

| What | Where |
|---|---|
| The decisions | `flow/extract_decisions_/output/<record_key>.json`, one file a PDF. **This is your input** |
| The format in full | `flow/extract_decisions_/README.md` |
| A decision's web page | `https://mahcabdec.orgpedia.in/<page key>.html` |
| Its picture, 200 px wide | `https://mahcabdec.orgpedia.in/t/<page key>.webp` |

The same files are in the repository's `docs/`, which the site is served from.

`output/decisions.jsonl` has the same decisions, one a line. It is not in git; `make flow` writes it locally.

Read-only: do not edit the JSON files. They are made again by the pipeline. Report a mistake in the data instead.

## 3. Keys

- `record_key` names the PDF: `DDMMYYYY-n`, day first (`18072024-1`). It does **not** sort by date; use the date fields.
- `id` names the decision: `MAHCABDEC_18072024-1_33`. The **page key** is the `id` without `MAHCABDEC_`: `18072024-1_33`.
- `id` is `null` for 31 decisions that only the PDF's table of contents names. They have a subject and no text or page.
- **An id can change.** The last part is the decision's place in the PDF, so a better split of that PDF renumbers what
  follows. Handle updates a PDF at a time (section 7).

## 4. The fields to use

A file has `record_key`, `title.mr`, `title.en`, `date`, `source.url` (the PDF), `text_from`, and `decisions[]`. In each decision:

| Field | Use | Notes |
|---|---|---|
| `subject` | title, searched and shown | Marathi, always present. For 98 it is a machine's (flag `subject_inferred`), and `subject_printed` has the print's words |
| `subject_en` | English title, searched and shown | Always present today. **Made by a machine** (Gemini), so label it so where you show it |
| `paragraphs[]` | the text | In reading order. Each has `block`, `page` and exactly one of `text`, `heading` or `table` (a list of rows, each a list of cells) |
| `meeting.date` | the date, for filters and sorting | `null` for 116: use the file's `date` instead |
| `meeting.number` | shown | `null` for some |
| `departments[]` | filter | `code`, `mr`, `en`. Always present. For 380 it is a machine's (flag `department_inferred`; `department_unsure` for 28): label it so. 49 codes in all |
| `topics[]` | filter or facet | 14 codes such as `scheme`, `legislation`, `land`, `posts`. Guessed from set phrases |
| `districts[]` | filter or facet | English names. A city's name counts as its district |
| `outcome` | label | `approved`, `reported` (news, reviews), `unstated`. Guessed from set phrases |
| `amounts[]` | shown, or a number filter | `rupees` (a number, or `null` when it could not be read) and `text` as printed |
| `acts[]`, `posts[]` | optional | acts named, with year; posts counted |
| `decision_text[]` | a good snippet | the sentences that decide |
| `pages` | links | `[first, last]` in the PDF, from 1. Link to the PDF as `<source.url>#page=<first>` |
| `text_from` | quality label | `text_layer` 2,972, `text_layer_and_ocr` 569, `ocr` 532, `null` 31 |
| `flags[]` | what to doubt | section 5 |

The file's `date` is the listing's. When a PDF covers several meetings, `meeting.date` can be weeks away from it.

The text of a decision:

```python
import json
from pathlib import Path

def text_of(d):
    parts = []
    for p in d["paragraphs"]:
        if "table" in p:
            parts += [" | ".join(c for c in row if c) for row in p["table"]]
        else:
            parts.append(p.get("heading") or p["text"])
    return "\n".join(parts)

for path in sorted(Path("flow/extract_decisions_/output").glob("*-*.json")):
    record = json.loads(path.read_text(encoding="utf-8"))
    for d in record["decisions"]:
        date = d["meeting"]["date"] or record["date"]
        key = (d["id"] or "").removeprefix("MAHCABDEC_")  # empty: no page
```

An example, shortened:

```json
{"number": 33, "id": "MAHCABDEC_18072024-1_33",
 "meeting": {"number": 75, "date": "2024-07-11"},
 "departments": [{"code": "energy", "mr": "ऊर्जा", "en": "Energy"}],
 "subject": "मुख्यमंत्री बळीराजा वीज सवलत योजना",
 "subject_en": "Mukhyamantri Baliraja Electricity Concession Scheme",
 "outcome": "approved", "topics": ["scheme"],
 "amounts": [{"rupees": 147610000000, "text": "१४ हजार ७६१ कोटी रुपये"}],
 "paragraphs": [{"block": "r84.b227", "page": 16, "text": "राज्यातील कृषी पंपधारक शेतकऱ्यांना …"}],
 "pages": [16, 16], "text_from": "text_layer", "flags": []}
```

## 5. What to be careful of

- **2009 to 2011 is the weakest part.** The text there is OCR, with misspelt words and some wrong digits, and most
  departments are a machine's (`department_inferred`). Some entries are news (rain, sowing) and not decisions. Do not hide them, but label them.
- **71 decisions have no text** (the 31 without an id among them). Index them by subject only.
- **`subject_en_corrected`, `subject_corrected`**: the English, or the Marathi, was put right against the PDF. Without the second the Marathi may keep a misread digit.
- **`subject_en_numbers_differ` (36)**: the numbers in the Marathi and the English differ. Usually the Marathi was misread.
- **Digits are Devanagari** in the text (`२०२४`). Fold them to 0–9 for both the text and the query.
- **Marathi joins endings to words** (`योजना`, `योजनेच्या`, `योजनेसाठी`), so plain whole-word matching misses most forms.
- **Department codes are ours**, taken from the printed names. They are not the codes of the departments' GR sites.
- Three PDFs of October 2025 print the whole note twice; each decision is given once (`printed_twice` in the file's `flags`).
- We searched the texts for Aadhaar and PAN numbers by pattern and found none. The texts do name some people, such as
  award winners and those paid tribute to.

## 6. If the index is mahSearch's

This is a proposal, from `INDEX.md` 0.5 and `SITE_DATA.md` of orgpedia/mahSearch. That repository's rules win where they differ.

Each decision has the fields under mahSearch's own names (its `docs/INPUT.md`): `search_id` (`cab:18072024-1_33`),
`title_mr`, `title_en`, `issue_date`, `kind` (`A` approved, `R` reported, `U` not said), `dept`, `depts` when there are
more, and `landed_at` (UTC). Beside them, as in section 4: `topics`, `paragraphs`, `pages`, `flags`.

- **The files with their list are on HuggingFace**, `Orgpedia/mahcabdec`: `flow/extract_decisions_/extract_decisions__index.tsv`
  (`zip`, `member`, `start`, `end`, `size`, `sha1` in base32; `end` is the last byte), a stored zip a year beside it.
- **Skip a decision with `left_out`** (it says why). It has no `search_id`: 31 without a page, three headings taken for
  decisions, and the monsoon session's PDF of 2026, which has no decisions yet.
- Departments with the flag `department_inferred` are a machine's; they stay, the unsure ones too (Mukund, December 31).
- The codes of departments are made in `src/mahcabdec/search.py`. A department split in 2026 is under its older code.

## 7. Keeping it up to date

New PDFs come with each cabinet meeting, and a pipeline fix can change old files. Each run:

1. Compare each JSON file's SHA-256 with the one you indexed last. Skip the files that are the same.
2. For a changed or new file, write the rows of all its decisions, then delete the rows of that `record_key` whose key is
   no longer there. This handles renumbering.
3. Embed only texts that changed: key each vector by a hash of the embedded text.

## 8. Checks before you call it done

- 4,073 rows with a page key, plus 31 without if you choose to index those (use `<record_key>#<number>` as their key).
- Every row has a title in both languages and a date from 2009 to 2026.
- Every page key has a file `docs/<page key>.html` and `docs/t/<page key>.webp`.
- These searches find `18072024-1_33`: `बळीराजा वीज सवलत`, `Baliraja electricity concession`.
- A search for `2024` also matches text that has `२०२४`.

A person's mobile number in a decision is replaced with `XXXX`, in the JSON and on the page (one decision, `19062013-1_01`).
