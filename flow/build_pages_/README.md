# build_pages_

A web page of every decision, `docs/<record_key>_<nn>.html`, and a picture of the PDF's page it starts on,
`docs/t/<record_key>_<nn>.webp` (200 px wide, greyscale). `make` here, or `make flow` at the top. Open a page in a
browser as it is. GitHub Pages is to serve `docs/` of `main` at <https://mahcabdec.orgpedia.in>, as for the departments.

The pages follow those of the departments' GRs (<https://mahadmin.orgpedia.in>): the layout, style, script and way of
drawing the pictures are `mahdept`'s (orgpedia/template.mahdept). `src/mahcabdec/pages.py` adds what a decision needs: only
its own blocks, with its number and its closing rule; the PDF's colours, underlines and bullets; and its facts in the
माहिती panel (date, English subject, department, meeting, pages, archive.org copy: the PDF's item there, else its Wayback Machine copy).

A decision that only the PDF's index names has no page. `docs/` also has what the
site needs: `CNAME`, the sitemap, `robots.txt`, `index.html` (on to the search site) and `404.html`.

For search engines and shared links, as on the departments' pages: title, description, canonical address, Open Graph and
Twitter card with the picture, schema.org `Legislation` and breadcrumbs; `noindex` under 100 characters of text. Clarity and
Cloudflare Web Analytics are in `mahdept`'s `gr.js`, with the departments' ids, and count on the live site only.

Known limits: what the OCR misread is misread here too (mostly 2009 to 2012); a table drawn with double lines can have
narrow empty columns; a word coloured inside a line of another colour is not.
