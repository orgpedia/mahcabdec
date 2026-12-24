"""Where decisions start, on small PDFs written as items."""

from mahcabdec.parts import Item, find_parts

RULE = Item("-----०-----", "separator", 2)
BODY = "राज्यातील नागरिकांना लाभ देण्यासाठी हा निर्णय आज झालेल्या मंत्रिमंडळ बैठकीत घेण्यात आला. " * 4
ONE, TWO = "जळगाव महाविद्यालयासाठी ५२ पदांना मान्यता", "महाराष्ट्र सावकारी विधेयकात सुधारणा करण्यास मान्यता"


def table(*rows, page=1):
  cells = [(r, c, 1, t, f"r{r}c{c}") for r, row in enumerate(rows, 1) for c, t in enumerate(row, 1) if t]
  return Item("", "table", page, "t", cells)


def starts(items):
  entries, _, parts = find_parts(items)
  return entries, [(p.start, p.end) for p in parts]


def test_index_department_rule():
  items = [Item("मंत्रिमंडळ निर्णय ३० ऑक्टोबर २०१३", "heading"),
           table(("क्र.", "विषय", "विभाग"), ("१", ONE, "उच्च व तंत्रशिक्षण"), ("२", TWO, "सहकार")),
           Item("उच्च व तंत्रशिक्षण", page=2), Item(ONE, "heading", 2), Item(BODY, page=2), RULE,
           Item("सहकार", page=2), Item(TWO, "heading", 2), Item(BODY, page=2)]
  entries, at = starts(items)
  assert at == [(2, 6), (6, 9)]
  assert [(e.serial, e.part) for e in entries] == [(1, 0), (2, 1)]


def test_entry_over_two_rows():
  items = [table(("क्र.", "विषय", "विभाग"), ("१", "जळगाव महाविद्यालयासाठी", "वैद्यकीय शिक्षण"),
                 ("", "५२ पदांना मान्यता", "व औषधी द्रव्ये"), ("२", TWO, "सहकार"))]
  entries, _ = starts(items)
  assert [e.subject for e in entries] == [ONE, TWO]
  assert entries[0].department == "वैद्यकीय शिक्षण व औषधी द्रव्ये"


def test_serials_lost():
  """The numbers of 2025 are shapes: each row with a subject and a department is an entry."""
  entries, _ = starts([table(("अ.क्र", "विषय", "विभाग"), ("", ONE, "महसूल"), ("", TWO, "सहकार"))])
  assert len(entries) == 2


def test_heading_inside_a_decision():
  items = [table(("क्र.", "विषय", "विभाग"), ("१", ONE, "महसूल")), Item("महसूल विभाग", page=2), Item(ONE, "heading", 2),
           Item(BODY, page=2), Item("योजनेची वैशिष्ट्ये", "heading", 2), Item(BODY, page=2)]
  assert starts(items)[1] == [(1, 6)]


def test_no_index():
  items = [Item("मंत्रिमंडळ निर्णय ४ मे २०११"), Item(ONE, "heading"), Item(BODY), Item("-----०-----", "separator"),
           Item(TWO, "heading"), Item(BODY)]
  assert starts(items) == ([], [(1, 4), (4, 6)])


def test_meetings_of_one_pdf():
  items = [Item("५ मार्च २०१७", page=2), Item("वन विभाग", page=2), Item(ONE, "heading", 2), Item(BODY, page=2), RULE,
           Item("९ मार्च २०१७", page=2), Item("महसूल विभाग", page=2), Item(TWO, "heading", 2), Item(BODY, page=2)]
  _, _, parts = find_parts(items)
  assert [(p.start, p.date) for p in parts] == [(0, "2017-03-05"), (5, "2017-03-09")]


def test_kicker_and_date_with_department():
  items = [RULE, Item("२० मार्च २०१८/ गृह विभाग", page=2), Item("राज्यातील पोलिसांना दिलासा", page=2), Item(ONE, "heading", 2),
           Item(BODY, page=2)]
  _, _, parts = find_parts(items)
  assert [(p.start, p.subject, p.date) for p in parts] == [(1, 3, "2018-03-20")]


def test_label_over_news():
  items = [Item("महसूल विभाग", page=2), Item(ONE, "heading", 2), Item(BODY, page=2), RULE, Item("इतर वृत्त :", "heading", 2),
           Item("राज्यात ६२ टक्के पाऊस", "heading", 2), Item(BODY, page=2)]
  _, _, parts = find_parts(items)
  assert [(p.start, p.subject) for p in parts] == [(0, 1), (4, 5)]


def test_bare_press_note():
  """2009 to 2011: no index, no departments, no rules; only bold subjects."""
  items = [Item("मंत्रिमंडळ निर्णय :", "heading"), Item("मुंबई, दि. ८ : आज झालेल्या मंत्रिमंडळ बैठकीत पुढील निर्णय घेण्यात आले."),
           Item(ONE, "heading"), Item(BODY), Item("योजनेची वैशिष्ट्ये", "heading"), Item(BODY), Item(TWO, "heading"), Item(BODY)]
  assert starts(items)[1] == [(2, 6), (6, 8)]
