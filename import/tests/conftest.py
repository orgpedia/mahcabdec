import copy
from pathlib import Path

import pytest

from mahcabdec_import.lib import settings as settings_lib
from mahcabdec_import.lib.http import Response
from mahcabdec_import.lib.paths import Paths

FIXTURES = Path(__file__).parent / "fixtures"
IMPORT_DIR = Path(__file__).parent.parent
_SETTINGS = settings_lib.load(IMPORT_DIR)


@pytest.fixture
def settings():
    s = copy.deepcopy(_SETTINGS)
    s["pause_seconds"] = [0, 0]
    s["second_go_pause_seconds"] = 0
    s["wayback"]["pause_seconds"] = [0, 0]
    s["wayback"]["poll_seconds"] = 0
    s["archive"]["pause_seconds"] = [0, 0]
    return s


@pytest.fixture
def paths(tmp_path, settings):
    return Paths.from_settings(settings, tmp_path / "import")  # LFS/ is beside import/: a test's own


def page(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class FakeSite:
    """The publisher's site from the saved pages: the language set by the culture URLs, pages by ``page=N``."""

    def __init__(self, pages: dict[tuple[str, int], str]):
        self.pages = pages
        self.lang = "mr"
        self.requests: list[str] = []

    def sleep(self, seconds):
        pass

    def get(self, url, **kwargs):
        self.requests.append(url)
        if "ChangeCurrentCulture/1" in url:
            self.lang = "en"
            return Response(200, b"ok", url)
        if "ChangeCurrentCulture/2" in url:
            self.lang = "mr"
            return Response(200, b"ok", url)
        n = int(url.split("page=")[1]) if "page=" in url else 1
        name = self.pages.get((self.lang, n)) or self.pages.get((self.lang, "last"))
        return Response(200, page(name), url) if name else Response(404, None, url, {}, "http 404")

    request = get


@pytest.fixture
def site():
    return FakeSite({("en", 1): "en-page-001.html", ("en", 2): "en-page-040.html",
                     ("mr", 1): "mr-page-001.html", ("mr", "last"): "mr-page-001.html"})
