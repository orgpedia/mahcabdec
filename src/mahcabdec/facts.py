"""What a decision's text says, read by rules: money, posts, acts, districts, the sentence that decides, its kind. Text
in, plain values out. The words are the press notes' own: the same few verbs and units recur from 2009 to 2026.
"""

import re
from decimal import Decimal
from typing import Any, NamedTuple, Union

from govdoc import ascii_digits

N = r"[\d०-९][\d०-९,]*(?:\.[\d०-९]+)?"
L = r"[\u0900-\u0963]"  # a letter or a sign
UNITS = {"कोटी": 10**7, "लाख": 10**5, "हजार": 10**3, "शे": 100}
WORDS = {"एक": 1, "दोन": 2, "तीन": 3, "चार": 4, "पाच": 5, "सहा": 6, "सात": 7, "आठ": 8, "नऊ": 9, "दहा": 10, "अकरा": 11,
         "बारा": 12, "तेरा": 13, "चौदा": 14, "पंधरा": 15, "सोळा": 16, "सतरा": 17, "अठरा": 18, "एकोणीस": 19, "वीस": 20,
         "पंचवीस": 25, "तीस": 30, "चाळीस": 40, "पन्नास": 50, "साठ": 60, "सत्तर": 70, "ऐंशी": 80, "नव्वद": 90, "शंभर": 100,
         "दीड": 1.5, "अडीच": 2.5, "दोनशे": 200, "तीनशे": 300, "चारशे": 400, "पाचशे": 500, "सहाशे": 600, "सातशे": 700,
         "आठशे": 800, "नऊशे": 900}
_W = "|".join(sorted(WORDS, key=len, reverse=True))
_NUM = rf"(?:{N}|(?<!{L})(?:साडे|सव्वा|पावणे)?\s?(?:{_W})(?!{L}))"
_UNIT = r"(?:हजार|लाख|लक्ष|कोटी)"
_RUPEE = r"(?:रुपय[ेांा]|रुपये|रूपय[ेांा]|रु\.|रू\.|₹|रुपयां|रूपयां)"
# "१ हजार २०६ कोटी ८९ लाख ५० हजार ३२० रुपये", "१५ हजार कोटी", "रु. ४५.३० कोटी", "५० हजार रुपये"
_AMOUNT = re.compile(
  rf"(?P<before>(?:{_RUPEE})\s*)?(?P<n>{_NUM}(?:\s*[-–]?\s*{_UNIT}(?:(?={L})(?!\s))?)+(?:\s+{_NUM}\s*{_UNIT}(?:\s*कोटी)?)*"
  rf"(?:\s+{N}(?=\s*(?:रुपय|रूपय|रु\.)))?|{N})(?P<ending>{L}*)\s*(?:/\s?[-–—]+\s*)?(?P<after>{_RUPEE})?")
_MONEY = re.compile(r"खर्च|निधी|अनुदान|कर्ज|किं?मत|महसूल|गुंतवणूक|भांडवल|तरतूद|मान्यता|भार|थकहमी|हमी|मदत|रक्कम|भाग")


class Amount(NamedTuple):
  rupees: Union[int, float, None]  # None when the print makes no sum: "६ कोटी ७ लाख ६५ हजार ८०० कोटी रुपये"
  text: str
  start: int
  end: int


def number(text: str) -> Decimal:
  """"१,२३४.५", "दीड", "साडेतीन"."""
  t = "".join(text.split())
  for word, plus in (("साडे", Decimal("0.5")), ("सव्वा", Decimal("0.25")), ("पावणे", Decimal("-0.25"))):
    if t.startswith(word) and t[len(word):] in WORDS:
      return Decimal(str(WORDS[t[len(word):]])) + plus
  if t in WORDS:
    return Decimal(str(WORDS[t]))
  return Decimal(ascii_digits(t).replace(",", "").strip(".") or "0")


def _rupees(text: str) -> Decimal:
  """The value of "१ हजार २०६ कोटी ८९ लाख": what stands before कोटी is multiplied by it, thousands too."""
  total, group = Decimal(0), Decimal(0)
  for m in re.finditer(rf"({_NUM})|({_UNIT})", text):
    if m[1]:
      group += number(m[1])
      last = number(m[1])
    elif m[2] == "कोटी":
      total += group * UNITS["कोटी"]
      group = Decimal(0)
    else:
      group = group - last + last * (UNITS["लाख"] if m[2] in ("लाख", "लक्ष") else UNITS["हजार"])
      last = Decimal(0)
  return total + group


def amounts(text: str) -> list[Amount]:
  """The sums of money in a text. A number of crores or lakhs with no word for rupees is money only when it is in
  crores, or a word near it says so ("६८ कोटी ९३ लाख खर्चास"): "२ लाख शेतकरी" and "५० हजार हेक्टर" are not."""
  out = []
  for m in _AMOUNT.finditer(text):
    n = m["n"]
    units = re.findall(_UNIT, n)
    if not (m["before"] or m["after"]):
      near = text[m.end():m.end() + 28]
      if re.match(r"\S*\s*(?:एवढ|इतक|खर्च|निधी|अनुदान|अर्थसहाय्य)", near) and ("लाख" in units or "हजार" in units):
        pass
      elif "कोटी" not in units or not (_MONEY.search(near) or m["ending"] in ("च्या", "ची", "चा", "चे", "ंच्या", "ंची", "ंचा", "ंचे")):
        continue
      if re.match(r"\s*(?:लोक|लिटर|घनमीटर|युनिट|वृक्ष|रोप|नागरिक|शेतकरी|शेतकऱ्यां|महिला|हेक्टर|टन|घनफूट|कुटुंब|चौ)", near):
        continue
    value = _rupees(n)
    if value <= 0:
      continue
    start = m.start()
    end = m.end("after") if m["after"] else m.end("n")
    rupees = None if units.count("कोटी") > 1 else int(value) if value == int(value) else float(value)
    out.append(Amount(rupees, " ".join(text[start:end].split()), start, end))
  return out


# ---------------------------------------------------------------- posts

_POSTS = re.compile(rf"(?:एकूण\s+)?({N})\s+(?:(?:नवीन|नियमित|शिक्षक|शिक्षकेतर|अस्थायी|अतिरिक्त|वाढीव|विविध|कंत्राटी|स्थायी|पूर्णवेळ|रिक्त|"
                    rf"पोलीस|शिपाई|अध्यापक|तांत्रिक|प्रशासकीय|व|आणि)\S*\s+){{0,3}}(पद(?:े|ां|ा|निर्मि|ाच्या)\S*)")


def posts(text: str) -> list[dict[str, Any]]:
  """The numbers of posts the text names: "३३९ पदांच्या निर्मितीस"."""
  return [{"count": int(number(m[1])), "text": " ".join(m[0].split())} for m in _POSTS.finditer(text)
          if number(m[1]) == int(number(m[1])) and not text[:m.start()].endswith(("-", "/"))]


# ---------------------------------------------------------------- acts

_ACT = re.compile(r"((?:महाराष्ट्र|मुंबई|भारतीय|केंद्रीय|मध्य\s?प्रांत|हैद(?:्)?राबाद|हैदराबाद|नागपूर|दिवाणी|फौजदारी|राष्ट्रीय|बॉम्बे)"
                  r"(?:\s+(?![।.])[^\s।.]+){0,9}?\s+(?:अधिनियम|कायदा|कायद्या|विधेयक|अध्यादेश|संहिता|संहिते)[\u0900-\u0963]*)"
                  r"(?:\s*[,\-–(]?\s*([\d०-९]{4}))?")


def acts(text: str) -> list[dict[str, str]]:
  """The acts, bills and ordinances named in full, once each."""
  out: dict[str, dict[str, str]] = {}
  for m in _ACT.finditer(text):
    name = re.sub(r"(अधिनियम|विधेयक|अध्यादेश)[\u0900-\u0963]*$", r"\1", " ".join(m[1].split()))
    name = re.sub(r"कायद्या[\u0900-\u0963]*$", "कायदा", re.sub(r"संहिते[\u0900-\u0963]*$", "संहिता", name))
    act = {"name": name} | ({"year": ascii_digits(m[2])} if m[2] else {})
    out.setdefault(name + act.get("year", ""), act)
  return list(out.values())


# ---------------------------------------------------------------- districts

DISTRICTS = {  # English name -> the stems of the Marathi name, before its endings
  "Ahilyanagar": ("अहमदनगर", "अहिल्यानगर"), "Akola": ("अकोला", "अकोल्या"), "Amravati": ("अमरावती",),
  "Chhatrapati Sambhajinagar": ("औरंगाबाद", "छत्रपती संभाजीनगर", "संभाजीनगर"), "Beed": ("बीड",), "Bhandara": ("भंडारा", "भंडाऱ्या"),
  "Buldhana": ("बुलढाणा", "बुलडाणा", "बुलढाण्या", "बुलडाण्या"), "Chandrapur": ("चंद्रपूर", "चंद्रपुरा"), "Dhule": ("धुळे", "धुळ्या"),
  "Gadchiroli": ("गडचिरोली",), "Gondia": ("गोंदिया",), "Hingoli": ("हिंगोली",), "Jalgaon": ("जळगाव",), "Jalna": ("जालना", "जालन्या"),
  "Kolhapur": ("कोल्हापूर", "कोल्हापुरा"), "Latur": ("लातूर", "लातुरा"), "Mumbai City": (), "Mumbai Suburban": ("मुंबई उपनगर",),
  "Nagpur": ("नागपूर", "नागपुरा"), "Nanded": ("नांदेड",), "Nandurbar": ("नंदुरबार", "नंदूरबार"), "Nashik": ("नाशिक",),
  "Dharashiv": ("उस्मानाबाद", "धाराशिव"), "Palghar": ("पालघर",), "Parbhani": ("परभणी",), "Pune": ("पुणे", "पुण्या"),
  "Raigad": ("रायगड",), "Ratnagiri": ("रत्नागिरी",), "Sangli": ("सांगली",), "Satara": ("सातारा", "साताऱ्या"),
  "Sindhudurg": ("सिंधुदुर्ग",), "Solapur": ("सोलापूर", "सोलापुरा"), "Thane": ("ठाणे", "ठाण्या"), "Wardha": ("वर्धा", "वर्ध्या"),
  "Washim": ("वाशिम", "वाशीम"), "Yavatmal": ("यवतमाळ",), "Mumbai": ("मुंबई", "बृहन्मुंबई"),
}
_DISTRICT = {en: re.compile(rf"(?<!{L})(?:{'|'.join(stems)})(?=(?:चे|चा|ची|च्या|त|ातील|तील|मध्ये|येथे|येथील|सह|साठी|ला|स|ास|ात)?(?!{L}))")
             for en, stems in DISTRICTS.items() if stems}
_NOT_PLACE = {"Thane": re.compile(r"(?:पोलीस|पोलिस)\s+(?:ठाणे|ठाण्या)\S*"),
              "Mumbai": re.compile(r"मुंबई\s*,?\s*दि|मुंबई\s+(?:उपनगर|उच्च न्यायालय|विद्यापीठ|\S*\s*(?:\S+\s){0,6}(?:अधिनियम|कायद))")}


def districts(text: str) -> list[str]:
  """The districts (or their towns) named, in the order of the list: English names of today; "Mumbai" is the city as
  such."""
  out = []
  for en, r in _DISTRICT.items():
    if r.search(_NOT_PLACE[en].sub(" ", text) if en in _NOT_PLACE else text):
      out.append(en)
  return sorted(out)


# ---------------------------------------------------------------- the decision

_ABBREVIATED = r"(?<!दि)(?<!डॉ)(?<!रु)(?<!रू)(?<!क्र)(?<!कि)(?<!मी)(?<!मि)(?<!चौ)(?<!श्री)(?<!ता)(?<!जि)(?<!प्रा)(?<!अ)(?<!स)(?<!नं)(?<!सें)(?<!मे)(?<!एम)(?<!पी)"
_SENTENCE = re.compile(rf"{_ABBREVIATED}(?<![\d०-९])[.।]\s+|(?<=[\d०-९])[.।]\s+(?=[\u0904-\u0939])|[।?!]\s+")
_DECIDES = re.compile(r"(?:मान्यता|मंजूरी|मंजुरी|संमती|निर्णय|सहमती|मुदतवाढ|मंजूर)\S*\s+(?:\S+\s+){0,6}?"
                      r"(?:दे(?:ण्यात|ऊन)|घे(?:ण्यात|तला|ऊन)|आली|आला|आले|दिली|दिला|केला|केली|कर(?:ण्यात|ून))|(?:करण्यात|देण्यात) येणार आहे")
_TODAY = re.compile(r"मंत्रिमंडळ|मंत्रीमंडळ|मंत्रिपरिषद|(?<!\S)आज(?!\S)")


def sentences(text: str) -> list[str]:
  out, at = [], 0
  for m in _SENTENCE.finditer(text):
    out.append(text[at:m.start() + 1].strip())
    at = m.end()
  return [s for s in (*out, text[at:].strip()) if s]


def deciding(paragraphs: list[str]) -> list[str]:
  """The sentences that say what was decided: those of the cabinet or of today, or failing them the first that
  approves something."""
  found = [s for p in paragraphs for s in sentences(" ".join(p.split())) if _DECIDES.search(s)]
  own = [s for s in found if _TODAY.search(s)]
  return own[:3] or found[:1]


TOPICS = {
  "legislation": r"अधिनियम|विधेयक|अध्यादेश|कायद्या|कायदा|संहिते",
  "rules": r"नियमावली|नियमां|सेवाप्रवेश",
  "policy": r"धोरण",
  "scheme": r"योजना|योजने|अभियान|मिशन",
  "posts": r"(?<!\S)पदे(?!\S)|पदांच्या|पदांना|पदांस|पदनिर्मिती|पद निर्मिती|पदभरती|(?<!\S)पदां",
  "pay_and_service": r"वेतन|मानधन|निवृत्तिवेतन|निवृत्तीवेतन|सेवानिवृत्त|महागाई भत्ता|सेवेत|भत्त",
  "land": r"जमीन|जमिनी|भूखंड|भूसंपादन|गायरान|जागा",
  "irrigation_project": r"सिंचन|पाटबंधारे|लघु ?पाट|धरण|बंधारा|बंधाऱ्या",
  "infrastructure": r"रस्ते|रस्त्यां|महामार्ग|मेट्रो|रेल्वे|विमानतळ|पूल|उड्डाणपूल|बंदर|पाणी ?पुरवठा योजन|इमारत",
  "new_institution": r"(?:महाविद्यालय|विद्यापीठ|न्यायालय|संस्था|रुग्णालय|महामंडळ|प्राधिकरण|केंद्र|आयोग|कंपनी)\S*\s+(?:\S+\s+){0,3}(?:स्थापन|सुरु|सुरू|निर्माण)",
  "loans_and_guarantees": r"कर्ज|थकहमी|शासन हमी|हमी",
  "grants_and_relief": r"अनुदान|अर्थसहाय्य|अर्थसाहाय्य|नुकसान ?भरपाई|मदत",
  "taxes_and_duties": r"मुद्रांक|जीएसटी|वस्तू व सेवा कर|मालमत्ता कर|उपकर|करमाफी|व्हॅट|स्वामित्वधन|(?<!\S)शुल्क",
  "committee": r"समिती|आयोगाचा अहवाल|अभ्यासगट",
}
_TOPICS = {k: re.compile(v) for k, v in TOPICS.items()}
NEWS = re.compile(r"पाऊस|पावसा|पेरण्या|पेरणी|पाणी ?साठा|जलसाठा|टँकर|चारा छावण|श्रद्धांजली|अभिनंदन|शोक ?प्रस्ताव|आदरांजली|खरीप हंगाम.*आढावा|पीक परिस्थिती|पिक ?-?पाणी|कोरोना.*आढावा")


def topics(subject: str, decided: list[str]) -> list[str]:
  text = " ".join([subject, *decided])
  return [k for k, r in _TOPICS.items() if r.search(text)]


def outcome(subject: str, decided: list[str]) -> str:
  """approved: the text or the subject says that something was; reported: news given to the cabinet or passed on by it
  (rain, sowing, condolences); unstated: neither is said."""
  if NEWS.search(subject) and not re.search(r"मान्यता|मंजुरी|मंजूरी", subject):
    return "reported"
  if decided or re.search(r"मान्यता|मंजुरी|मंजूरी|निर्णय|मंजूर|देणार|करणार|होणार|सुधारणा|मिळणार", subject):
    return "approved"
  return "unstated"
