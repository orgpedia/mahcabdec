from mahcabdec.extract import corrected


def test_the_corrections_are_whole():
  got = corrected()
  assert got and all(key and mr and en for (key, mr), en in got.items())
  assert "2026" in next(en for (key, _), en in got.items() if key == "05032026-1_02")
