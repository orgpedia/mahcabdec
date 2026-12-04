"""One hash everywhere: SHA-1, written in base32 as the Wayback Machine gives it (IMPORT_SPEC.md §I7 rule 5).

From mahgetNewGRs3 (``lib/hashes.py``).
"""

from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

HEX_SHA1_RE = re.compile(r"^[0-9a-fA-F]{40}$")
B32_SHA1_RE = re.compile(r"^[A-Z2-7]{32}$")


def sha1_b32_bytes(content: bytes) -> str:
    return base64.b32encode(hashlib.sha1(content).digest()).decode("ascii")


def sha1_b32_file(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return base64.b32encode(digest.digest()).decode("ascii")


def to_b32(value: str | None) -> str | None:
    """A SHA-1 in hex (archive.org) or base32 → base32; anything else → None."""
    if not value:
        return None
    if B32_SHA1_RE.match(value):
        return value
    if HEX_SHA1_RE.match(value):
        return base64.b32encode(bytes.fromhex(value)).decode("ascii")
    return None
