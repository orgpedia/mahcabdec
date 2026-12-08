"""A downloaded file's type and its check, before it is kept (import.md 1.1 §I4a, §I7 rule 4).

The type comes from the file's first bytes, never from its name: ``pdf``, ``jpg``, ``png``, ``tif``, ``doc``,
``docx``. The check, by type: a PDF opens with pypdfium2 and has a page; an image has a size (read with Pillow when
it is installed, else from its header); a ``.docx`` is a zip holding ``word/document.xml``; a ``.doc`` is an OLE
file. The result is ``valid``, ``empty`` or ``corrupt`` (``pdf_check`` in downloadinfos, whatever the type).
"""

from __future__ import annotations

import io
import struct
import zipfile

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def file_format(content: bytes) -> str:
    """The type by the first bytes; '' when it is none this repository keeps."""
    head = content[:16]
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "tif"
    if head.startswith(OLE_MAGIC):
        return "doc"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return ""
    return ""


def _pdf_ok(content: bytes) -> str:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(content)
    except pdfium.PdfiumError as exc:
        return "empty" if getattr(exc, "err_code", None) == 0 else "corrupt"
    try:
        return "valid" if len(pdf) > 0 else "empty"
    finally:
        pdf.close()


def _image_ok(content: bytes, fmt: str) -> str:
    try:
        from PIL import Image  # optional
    except ImportError:
        Image = None
    if Image is not None:
        try:
            with Image.open(io.BytesIO(content)) as img:
                img.verify()
                return "valid" if img.size[0] > 0 and img.size[1] > 0 else "corrupt"
        except Exception:
            return "corrupt"
    if fmt == "png":
        width, height = struct.unpack(">II", content[16:24]) if len(content) >= 24 else (0, 0)
        return "valid" if width and height else "corrupt"
    return "valid" if len(content) > 100 else "corrupt"  # jpg, tif without Pillow: the header and some bytes


def _docx_ok(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            return "valid" if zf.testzip() is None else "corrupt"
    except zipfile.BadZipFile:
        return "corrupt"


def check(content: bytes | None) -> tuple[str, str]:
    """(pdf_check, format): ('valid', 'pdf'), ('empty', ''), ('corrupt', '')…"""
    if not content:
        return "empty", ""
    fmt = file_format(content)
    if not fmt:
        return "corrupt", ""
    if fmt == "pdf":
        return _pdf_ok(content), fmt
    if fmt in ("jpg", "png", "tif"):
        return _image_ok(content, fmt), fmt
    if fmt == "docx":
        return _docx_ok(content), fmt
    return ("valid" if len(content) > 512 else "corrupt"), fmt  # doc: an OLE file with something in it


def ext_of(dl: dict | None) -> str:
    """A source's file extension, from downloadinfos' format (none: a PDF)."""
    return (dl or {}).get("format") or "pdf"
