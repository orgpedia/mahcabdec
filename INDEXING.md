# Indexing the Maharashtra cabinet decisions

For the coding agent that adds this data to a search index. December 25, 2026.

You need nothing but this file and the repository [orgpedia/mahcabdec](https://github.com/orgpedia/mahcabdec), branch
`main`. If your index is mahSearch's, section 6 maps the data to its fields.

## 1. What the data is

The Government of Maharashtra publishes a press note in Marathi after its cabinet meetings: one PDF, usually of one
meeting, listing several decisions. We split each PDF into its decisions. **Index one document per decision, not per PDF.**

| | |
|---|---|
| PDFs | 598, listed from January 2009 to December 2026 |
| Decisions | 4,103, of which 4,072 have an id and a web page |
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
- `id` is `null` for 29 decisions that only the PDF's table of contents names. They have a subject and no text or page.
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
| `text_from` | quality label | `text_layer` 2,972, `text_layer_and_ocr` 531, `ocr` 531, `null` 29 |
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
- **69 decisions have no text** (the 29 without an id among them). Index them by subject only.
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

**Rows.** One `docs_v1` row a decision. Most decisions fit in one to three chunks for `chunks_v1`. Nothing goes in `annex_v1`.

| mahSearch field | From |
|---|---|
| `id` | `cabdec:<page key>`, e.g. `cabdec:18072024-1_33` |
| `type` | a new type, `cabdec` |
| `dept` | `mahcabdec` for every decision: the site makes its links as `https://<dept>.orgpedia.in/<key>.html` and `/t/<key>.webp`, and both then work |
| `title`, `title_en` | `subject`, `subject_en`; `title_by` is `portal` for `mr`, `orgpedia` for `en` |
| `issue_date`, `year` | `meeting.date`, else the file's `date` |
| `month` | the same date's month |
| `kind` | `U`, or new kinds for this type |
| `lang` | `mr` |
| `page_count` | `pages[1] - pages[0] + 1` |
| `has_annexure`, `annex_count` | `false`, 0 |
| `number`, `number_key` | leave out: a decision has no order number |
| `pdf_url` | `source.url` |
| `text_status` | `none` when it has no text, else `good`, or `bad` if your own quality test says so |
| `tags` | `quality:Read by OCR` when `flags` has `read_by_ocr` |
| the embedded text | as for the GRs, `title: <subject_en> \| text: <Marathi text>` |
| `page` (chunks) | the first paragraph's `page` |

Use mahSearch's own folding, tokens and endings (`INDEX.md` 5) and not new ones.

**Departments.** To let the reader filter decisions by the department they concern, add a list field (say `depts`), with
these codes. Where a department was split in 2026, the code is the older one, which covers all years:

| mahSearch code | Our `code` |
|---|---|
| `mahadmin` | `general_administration` |
| `mahagri` | `agriculture`, `animal_husbandry`, `fisheries`, `horticulture` |
| `mahbah` | `obc_welfare` |
| `mahcoop` | `cooperation`, `marketing`, `textiles` |
| `mahdis` | `disability_welfare` |
| `mahedu` | `school_education`, `sports` |
| `mahenv` | `environment` |
| `mahfin` | `finance` |
| `mahfood` | `food_civil_supplies` |
| `mahhea` | `public_health` |
| `mahhome` | `home`, `transport`, `state_excise`, `ports` |
| `mahhouse` | `housing` |
| `mahind` | `industries`, `energy`, `labour`, `mining` |
| `mahit` | `information_technology` |
| `mahlaw` | `law_judiciary` |
| `mahmar` | `marathi_language` |
| `mahmed` | `medical_education` |
| `mahmin` | `minorities` |
| `mahpar` | `parliamentary_affairs` |
| `mahplan` | `planning`, `employment_guarantee` |
| `mahpwd` | `public_works` |
| `mahrev` | `revenue`, `forest`, `relief` |
| `mahrural` | `rural_development` |
| `mahsanit` | `water_supply` |
| `mahskill` | `skill_development` |
| `mahsoc` | `social_justice` |
| `mahsoil` | `soil_water_conservation` |
| `mahtech` | `higher_technical_education` |
| `mahtour` | `tourism`, `cultural_affairs` |
| `mahtrib` | `tribal_development` |
| `mahurb` | `urban_development` |
| `mahwater` | `water_resources` |
| `mahwom` | `women_child` |

The table was made by matching names. Check `state_excise`, `ports`, `horticulture` and `employment_guarantee`, whose
parent department is not in the names we matched.

**`site-data.json`** needs `mahcabdec` among its `departments` and `cabdec` among its `types`.

**Ask Mukund before you build:** the type's name, whether decisions show in the same results as GRs or apart from them,
whether to add `depts`, and any paid embedding run. For its cost, count the tokens first: the text is 5.2 million characters.

## 7. Keeping it up to date

New PDFs come with each cabinet meeting, and a pipeline fix can change old files. Each run:

1. Compare each JSON file's SHA-256 with the one you indexed last. Skip the files that are the same.
2. For a changed or new file, write the rows of all its decisions, then delete the rows of that `record_key` whose key is
   no longer there. This handles renumbering.
3. Embed only texts that changed: key each vector by a hash of the embedded text.

## 8. Checks before you call it done

- 4,072 rows with a page key, plus 31 without if you choose to index those (use `<record_key>#<number>` as their key).
- Every row has a title in both languages and a date from 2009 to 2026.
- Every page key has a file `docs/<page key>.html` and `docs/t/<page key>.webp`.
- These searches find `18072024-1_33`: `बळीराजा वीज सवलत`, `Baliraja electricity concession`.
- A search for `2024` also matches text that has `२०२४`.

A person's mobile number in a decision is replaced with `XXXX`, in the JSON and on the page (one decision, `19062013-1_01`).
