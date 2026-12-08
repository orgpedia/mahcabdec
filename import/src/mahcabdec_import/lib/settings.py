"""import/config/settings.yml, in the shape of import.md 1.1 §I7d (§I7 rule 9), and the keys in .env."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

import yaml

SERVICES = ("download", "wayback", "archive")
REQUIRED = ("domains", "layout", "dataset", "publisher", "download_attempts", "wayback_attempts", "archive_attempts",
            "pause_seconds", "second_go_pause_seconds", "circuit_breaker", "timeout_seconds", "crawl", "wayback",
            "archive", "pdfinfo")


def load(import_dir: str | Path = "import") -> dict:
    path = Path(import_dir) / "config" / "settings.yml"
    settings = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    missing = [name for name in REQUIRED if name not in settings]
    if missing:
        raise SystemExit(f"{path}: missing {missing}")
    low, high = settings["pause_seconds"]
    if low < 1 or high < low:
        raise SystemExit(f"{path}: pause_seconds must be [low, high] with 1 <= low <= high")
    if settings["domains"] not in (None, "none"):
        raise SystemExit(f"{path}: this repository has no domains (domains: none); the code does not read a "
                         f"domains file")
    settings["domains"] = "none"
    if not isinstance(settings["archive"].get("enabled"), bool):
        raise SystemExit(f"{path}: archive.enabled must be true or false")
    settings["pdfinfo"].setdefault("legacy_fonts", [])
    return settings


def attempts(settings: dict, service: str, override: int = 0) -> int:
    """The limit of tries for a service: MAX_ATTEMPTS for this run if given, else the file's."""
    if service not in SERVICES:
        raise ValueError(f"no limit of tries for {service!r}")
    return override or int(settings[f"{service}_attempts"])


def is_legacy_font(settings: dict, font_name: str) -> bool:
    name = font_name.split("+", 1)[1] if "+" in font_name[:8] else font_name
    fonts = (settings.get("pdfinfo") or {}).get("legacy_fonts") or ()
    return any(name.casefold().startswith(prefix.casefold()) for prefix in fonts)


def listing_url(settings: dict) -> str:
    """Page 1 of the listing, its token encoded as the site itself encodes it."""
    pub = settings["publisher"]
    return f"{pub['site']}{pub['listing']}?doctype={quote(pub['doctype'], safe='')}"


def culture_url(settings: dict, language: str) -> str:
    return settings["publisher"]["site"] + settings["publisher"]["culture"][language]


def load_env(path: str | Path = ".env") -> None:
    """KEY=VALUE lines of .env into the environment; a variable already set is left as it is."""
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)
