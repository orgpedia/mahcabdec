# The sources: the cabinet decisions on maharashtra.gov.in

Read December 2, 2026.

* **Where:** `https://maharashtra.gov.in/Site/1603/Government-Decisions` → "Cabinet Decisions" → "Click here" opens
  `/Site/ViewPDFList?doctype=<token>`. The token is in `config/settings.yml` (`publisher`); it is the same in both
  languages.
* **The listing:** server-rendered HTML (IIS, ASP.NET MVC), one table `#pdflistgrid`: Sr.No, Subject, Date, View,
  Download, Size(KB). 15 rows a page, newest first. 596 decisions on 40 pages, 12/01/2009 to 25/11/2026.
* **Pages:** plain links, `&page=N`; `>` is the next page. Past the last page the site answers with the last page
  again, so the crawler stops at the page without `>` (or a page that repeats the one before). No JavaScript, no
  form; the captcha is only on the search form, which is not used.
* **Languages:** kept in the server's session, set by `/HeaderMain/ChangeCurrentCulture/1` (English) or `/2`
  (Marathi). Both list the same decisions with the same PDFs; only the Subject is translated. Each decision gets
  `title_en` and `title_mr`.
* **The PDFs:** `/Upload/PDF/<file name>`, named by hand in about six patterns, some with spaces, brackets and dots
  (`…(Meeting No. 200-201)......1.pdf`). The server gives `Content-Length`, `Last-Modified` and `ETag`. On December 3:
  592 of 596 downloaded and all valid; 4 of 2012 answer 404; 35 look scanned (under 30 words a page); one is set in
  an 8-bit font (`DV-TTSurekh`).
* **What to trust:** the Subject over the file name (Meeting No. 37 of 15/09/2026 is in a file named `…No-36.pdf`);
  the Date column for the key, though the Subject's date sometimes differs by a day (both kept). Meeting numbers
  start again with each government (No. 200 in 2018, No. 60 in 2024, No. 45 in 2026), so they are not keys; some rows
  cover two meetings ("19-11-2018 to 30-11-2018 … Meeting No. 200-201"). The Size column is in MB for new rows and
  KB for old ones (1.68 is 1,762,344 bytes; 131 is 134,280): kept as listed, the real size from the download.

## The records

`infos/<kind>/<YYYY>.jsonl` (import.md 1.1 §I3; no domain level, §I2a), the year from `record_date`; a line in a
kind once its program has done something (no line: `not_attempted`). The files in `pdfs/<YYYY-MM>/<record_key>.pdf`
(`.<ext>` for a file that is not a PDF, §I4a), valid ones only: an empty or corrupt download is not kept. urlinfos has:

| Field | |
|---|---|
| `record_key` | `DDMMYYYY-n`: the listed date, and n from 1 for the decisions of that date, oldest first |
| `source_url`, `file_name` | the PDF's URL (path percent-encoded, spaces as `%20`) and its file name |
| `title_en`, `title_mr` | the Subject in each language |
| `record_date` | the listed date when first seen: it files the decision and made its key, never changed (SPEC.md C2) |
| `listed_date` | the Date column, as the site shows it now |
| `listed` | whether the listing shows it (true for every decision so far) |
| `title_date`, `title_date_to`, `meeting_nos` | read from the Subject: its first date, its last if a range, the meeting numbers |
| `size_listed` | the Size column as shown |
| `first_seen_utc`, `last_seen_utc`, `first_seen_run` | when the crawl saw it: the UTC time of the listing page's fetch; the day alone for decisions seen before December 8, 2026 |

| Kind | Its own fields |
|---|---|
| downloadinfos | `http_status`, `size`, `sha1`, `pdf_check` (`valid`, `empty`, `corrupt`, set by `download`), `format` (only when not `pdf`), `url_fetched`, `last_modified`, `etag`, `downloaded_at_utc`, `source` |
| pdfinfos | `page_count`, `word_count`, `pages_with_images`, `pages_with_large_images`, `fonts` (as mahgetNewGRs3's SPEC §6.1) |
| waybackinfos | `url` (the capture; its bytes with `id_` after the timestamp), `archive_time`, `sha1`, `length` (the archived record's, not the PDF's), `mimetype`, `status_code`, `job_id` (while pending), `found_existing` |
| archiveinfos (statuses also `skipped`, `rejected`) | `identifier`, `url`, `collection`, `sha1`, `pdf_check`, `wayback_url_added`, `uploaded_at_utc`, `metadata_updated_at_utc`, `pdf_replaced_at_utc`, `found_existing` |

Every SHA-1 is base32, as the Wayback Machine gives it, so one field compares a file across the services.
