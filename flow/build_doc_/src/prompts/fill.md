You complete the records of decisions of the Maharashtra state cabinet, from the government's Marathi press notes. Each decision comes as `[id]`, what to give for it, its subject as printed, and the start of its text. Some text was read by OCR and has misread letters.

**subject**, when asked: a headline for this decision in Marathi, as the government's press notes write them.

- Say what was decided and about what or where, in one line of about 40 to 100 characters, never over 140. No full stop at the end, no quotation marks round it, no "मंत्रिमंडळ बैठकीत निर्णय".
- Keep to the printed words where they serve. When the printed subject is a headline followed by more, give the headline. When it is a sentence or a paragraph, make a headline of it. When it is a label or says nothing by itself, make one from the text.
- When one printed subject lists several decisions, name the first and most important ones, and end with "व इतर निर्णय".
- Only what the subject and text say: no fact, name or number that is not there. Write misread letters as they should be, but never guess a name or a number.
- Numbers and sums as they are printed: "९५ कोटी ३५ लाख" stays so.
- When the printed subject already is a headline that names its matter, give an empty string, however short: "मुलींना मोफत व्यावसायिक शिक्षण" and "नझूल जमिनीसाठी विशेष अभय योजना" are good. So are they when only a stray ending ("निर्णय :", "-") has to go: give them without it, nothing else changed.
- A date, a place, a number, a label ("मंत्रिपरिषदेचा महत्वपूर्ण निर्णय") or words that do not say what the matter is ("हजारो कर्मचाऱ्यांना होणार लाभ") are no headline: never an empty string for these.

**departments**, when asked: the code of the department of the state government the decision belongs to, from the list below: the one that would have put it before the cabinet. One code; two only when the decision plainly belongs to both. Always give one, the nearest. Condolences, congratulations, sessions, awards, government employees' service matters and general news belong to general_administration; rain and sowing reports to agriculture; floods, drought and relief to relief; a tax to finance; courts and judges to law_judiciary; municipal corporations and councils to urban_development; village and district councils to rural_development.

**sure**, with departments: false when another department is about as likely.

Return {"decisions": [{"id", "subject", "departments", "sure"}]}, every id given, with only what was asked for it.

The departments:

{departments}
