"""The departments of the Maharashtra government, as the decisions name them.

`find(text)` gives the departments a printed name stands for: "(महसूल विभाग)", "कृषि", "उच्च व तंत्रशिक्षण विभाग",
"नगर विकास (२)", "सार्व.बांधकाम / महसूल". Names changed over the years and one department's parts are named by themselves
(पणन, वने, क्रीडा): each keeps its own code, with the department it belonged to in `parent`.
"""

import re
from difflib import SequenceMatcher
from functools import lru_cache
from typing import NamedTuple, Optional


class Department(NamedTuple):
  code: str
  mr: str
  en: str
  names: tuple[str, ...] = ()  # other names printed
  parent: Optional[str] = None


DEPARTMENTS = [
  Department("revenue", "महसूल", "Revenue", ("महसूल व वन", "महसूल व पुनर्वसन", "महसूल, नोंदणी व मुद्रांक शुल्क", "नोंदणी व मुद्रांक शुल्क",
                                          "महसूल व नोंदणी व मुद्रांक शुल्क", "मुद्रांक शुल्क")),
  Department("forest", "वने", "Forests", ("वन",), "revenue"),
  Department("relief", "मदत व पुनर्वसन", "Relief and Rehabilitation", ("पुनर्वसन", "आपत्ती व्यवस्थापन",
                                                                  "आपत्ती व्यवस्थापन, मदत व पुनर्वसन"), "revenue"),
  Department("general_administration", "सामान्य प्रशासन", "General Administration", (
    "सामान्य प्रशासन (साविस)", "सामान्य प्रशासन- प्रशासकीय सुधारणा (रचना व कार्यपध्दती)", "सामान्य प्रशासन (विमानचालन)",
    "विमानचालन")),
  Department("information_technology", "माहिती तंत्रज्ञान", "Information Technology", ("माहिती व तंत्रज्ञान", "इलेक्ट्रॉनिक्स, माहिती तंत्रज्ञान व कृत्रिम बुद्धिमत्ता")),
  Department("home", "गृह", "Home", ("गृह (पोलीस)",)),
  Department("transport", "परिवहन", "Transport", ("परिवहन व बंदरे", "गृह (परिवहन)"), "home"),
  Department("ports", "बंदरे", "Ports", ("गृह (बंदरे)",), "home"),
  Department("state_excise", "राज्य उत्पादन शुल्क", "State Excise", ("उत्पादन शुल्क",), "home"),
  Department("finance", "वित्त", "Finance"),
  Department("planning", "नियोजन", "Planning"),
  Department("employment_guarantee", "रोजगार हमी योजना", "Employment Guarantee Scheme", ("रोहयो", "रोजगार हमी"),
             "planning"),
  Department("urban_development", "नगर विकास", "Urban Development", ("नगर विकास (१)", "नगर विकास (२)", "नगर विकास १",
                                                                  "नगर विकास २")),
  Department("housing", "गृहनिर्माण", "Housing"),
  Department("rural_development", "ग्राम विकास", "Rural Development", ("ग्राम विकास व पंचायत राज", "ग्राम विकास व जलसंधारण")),
  Department("water_resources", "जलसंपदा", "Water Resources"),
  Department("soil_water_conservation", "मृद व जलसंधारण", "Soil and Water Conservation", ("जलसंधारण", "मृद् व जलसंधारण")),
  Department("water_supply", "पाणी पुरवठा व स्वच्छता", "Water Supply and Sanitation", ("पाणी पुरवठा",)),
  Department("public_works", "सार्वजनिक बांधकाम", "Public Works", (
    "सार्व. बांधकाम", "सार्वजनिक बांधकाम- रस्ते", "सार्वजनिक बांधकाम (सार्वजनिक उपक्रम)", "बांधकाम")),
  Department("agriculture", "कृषी", "Agriculture", ("कृषी व पदुम",)),
  Department("horticulture", "फलोत्पादन", "Horticulture", (), "agriculture"),
  Department("animal_husbandry", "पशुसंवर्धन, दुग्धव्यवसाय विकास व मत्स्यव्यवसाय", "Animal Husbandry, Dairy Development and Fisheries", (
    "पदुम", "पशुसंवर्धन", "पशुसंवर्धन व दुग्धविकास", "पशुसंवर्धन, दुग्धविकास व मत्स्यव्यवसाय", "पशुसंवर्धन व दुग्धव्यवसाय विकास",
    "दुग्धव्यवसाय विकास", "दुग्धविकास", "पशुसंवर्धन, दुग्धविकास"), "agriculture"),
  Department("fisheries", "मत्स्यव्यवसाय", "Fisheries", ("मत्स्यव्यवसाय विकास", "मत्स्य व्यवसाय", "मत्स्यव्यवसाय व बंदरे",
                                                    "मत्स्य व बंदरे"), "agriculture"),
  Department("cooperation", "सहकार", "Cooperation", ("सहकार, पणन व वस्त्रोद्योग", "सहकार व पणन, वस्त्रोद्योग")),
  Department("marketing", "पणन", "Marketing", (), "cooperation"),
  Department("textiles", "वस्त्रोद्योग", "Textiles", (), "cooperation"),
  Department("industries", "उद्योग", "Industries", ("उद्योग, ऊर्जा व कामगार", "उद्योग (खनिकर्म)",
                                                 "उद्योग, गुंतवणूक, सेवा व खनिकर्म", "उद्योग, गुंतवणूक व सेवा")),
  Department("mining", "खनिकर्म", "Mining", ("उद्योग- खनिकर्म",), "industries"),
  Department("energy", "ऊर्जा", "Energy", ("उर्जा", "अपारंपरिक ऊर्जा")),
  Department("labour", "कामगार", "Labour"),
  Department("skill_development", "कौशल्य विकास", "Skill Development", (
    "कौशल्य विकास व उद्योजकता", "कौशल्य विकास, रोजगार व उद्योजकता", "कौशल्य, रोजगार, उद्योजकता व नाविन्यता",
    "कौशल्य विकास, रोजगार, उद्योजकता व नाविन्यता", "रोजगार व स्वयंरोजगार", "कौशल्य विकास, उद्योजकता", "कौशल्य")),
  Department("higher_technical_education", "उच्च व तंत्र शिक्षण", "Higher and Technical Education", (
    "उच्च शिक्षण", "तंत्र शिक्षण", "उच्च तंत्र शिक्षण")),
  Department("school_education", "शालेय शिक्षण", "School Education", ("शालेय शिक्षण व क्रीडा", "शालेय शिक्षण आणि क्रीडा")),
  Department("sports", "क्रीडा", "Sports", ("क्रीडा व युवक कल्याण",), "school_education"),
  Department("medical_education", "वैद्यकीय शिक्षण", "Medical Education", (
    "वैद्यकीय शिक्षण व औषधी द्रव्ये", "वैद्यकीय शिक्षण व संशोधन", "औषधी द्रव्ये")),
  Department("public_health", "सार्वजनिक आरोग्य", "Public Health", ("सार्वजनिक आरोग्य व कुटुंब कल्याण", "आरोग्य")),
  Department("law_judiciary", "विधि व न्याय", "Law and Judiciary", ("न्याय", "विधि")),
  Department("parliamentary_affairs", "संसदीय कार्य", "Parliamentary Affairs"),
  Department("social_justice", "सामाजिक न्याय", "Social Justice", ("सामाजिक न्याय व विशेष सहाय्य", "विशेष सहाय्य")),
  Department("disability_welfare", "दिव्यांग कल्याण", "Divyang (Disability) Welfare", ("दिव्यांग सक्षमीकरण",)),
  Department("obc_welfare", "इतर मागास बहुजन कल्याण", "Other Backward Bahujan Welfare", (
    "विजाभज, इमाव व विमाप्र कल्याण", "विजाभज, इमाव व विमाप्र", "इमाव कल्याण", "इतर मागास व बहुजन कल्याण",
    "विमुक्त जाती, भटक्या जमाती, इतर मागासवर्ग व विशेष मागास प्रवर्ग कल्याण", "बहुजन कल्याण", "इतर मागासवर्ग कल्याण",
    "इतर मागास प्रवर्ग कल्याण", "इतर मागासवर्ग", "इमाव, साशैमाप्र, विजाभज व विमाप्र",
    "इमाव, साशैमाप्र, विजाभज व विमाप्र कल्याण")),
  Department("minorities", "अल्पसंख्याक विकास", "Minorities Development", ("अल्पसंख्यांक विकास", "अल्पसंख्याक")),
  Department("tribal_development", "आदिवासी विकास", "Tribal Development", ("आदिवासी",)),
  Department("women_child", "महिला व बालविकास", "Women and Child Development", ("महिला व बाल", "महिला व बालकल्याण", "महिला बाल विकास")),
  Department("food_civil_supplies", "अन्न व नागरी पुरवठा", "Food and Civil Supplies", (
    "अन्न, नागरी पुरवठा", "अन्न नागरी पुरवठा", "अन्न, नागरी पुरवठा व ग्राहक संरक्षण", "अन्न, नागरी पुरवठा व ग्राहक संरक्षण")),
  Department("food_drugs", "अन्न व औषध प्रशासन", "Food and Drug Administration", ("अन्न व औषध",)),
  Department("environment", "पर्यावरण", "Environment", ("पर्यावरण व वातावरणीय बदल",)),
  Department("tourism", "पर्यटन", "Tourism", ("पर्यटन व सांस्कृतिक कार्य",)),
  Department("cultural_affairs", "सांस्कृतिक कार्य", "Cultural Affairs", ("सांस्कृतिक",), "tourism"),
  Department("marathi_language", "मराठी भाषा", "Marathi Language"),
]
BY_CODE = {d.code: d for d in DEPARTMENTS}


def key(name: str) -> str:
  """A name's letters, with the spellings that vary made one."""
  t = re.sub(r"[\d०-९]+", "", name).replace("विभागाचे", "").replace("विभाग", "")
  t = t.replace("विधी", "विधि").replace("कृषि", "कृषी").replace("पदूम", "पदुम").replace("़", "").replace("वैद्यकिय", "वैद्यकीय")
  t = re.sub(r"[^\u0900-\u0963]+", "", t)
  return re.sub(r"(?<=.)व(?=.)|्$", "", t) if len(t) > 8 else t  # "X व Y", "X, Y"


_KEYS = {key(n): d.code for d in DEPARTMENTS for n in (d.mr, *d.names)}


@lru_cache(maxsize=None)
def _one(k: str, fuzzy: float) -> Optional[str]:
  if k in _KEYS:
    return _KEYS[k]
  if len(k) < 4:
    return None
  best, code = max((SequenceMatcher(None, k, n, autojunk=False).ratio(), c) for n, c in _KEYS.items())
  return code if best >= fuzzy else None


def find(text: str, fuzzy: float = 0.84) -> list[str]:
  """The codes of the departments `text` names, [] when it is not a department's name."""
  text = re.sub(r"^[\s\-_=.*~—–०oO0Q॥।•]{4,}", "", " ".join(text.split()))  # a rule on the same line
  text = re.sub(r"^\W*[\d०-९]{0,2}\s*[).]\s*", "", text)
  if not text or len(text) > 90:
    return []
  whole = _one(key(text), min(fuzzy, 0.79) if "विभाग" in text else fuzzy)
  if whole:
    return [whole]
  for cut in (r"\s*[/,]\s*", r"\s*[/,]\s*|\s+(?:व|आणि)\s+"):
    parts = [p for p in re.split(cut, text.strip("() ")) if key(p)]
    codes = [_one(key(p), max(fuzzy, 0.9)) for p in parts]
    if len(parts) > 1 and all(codes):
      return list(dict.fromkeys(codes))  # type: ignore[arg-type]
  return []
