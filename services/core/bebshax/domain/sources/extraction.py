"""Deterministic text extraction and Unicode Source Chunk boundaries."""
from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader

from .html import readable_html

PDF_MEDIA_TYPE = "application/pdf"
# Parser diagnostics can include values from the raw document.
_pdf_logger = logging.getLogger("pypdf")
_pdf_logger.addHandler(logging.NullHandler())
_pdf_logger.propagate = False

MAX_CHUNK_CHARS = 4_000
_BLOCK_ENDS = re.compile(r"\r?\n(?:[^\S\r\n]*\r?\n)+|\r?\n(?=[ \t]{0,3}#{1,6}[ \t])")
_SENTENCE_ENDS = re.compile(r"[.!?।॥]+\s+")
_WHITESPACE_ENDS = re.compile(r"\s+")


class ExtractionError(Exception):
    """A permanent extraction failure with a safe, user-facing message."""


@dataclass(frozen=True, slots=True)
class TextChunk:
    text: str
    char_start: int
    char_end: int


def _read_pdf(content: bytes) -> str:
    try:
        with PdfReader(BytesIO(content)) as reader:
            return "\n\n".join(page.extract_text() for page in reader.pages)
    except Exception:
        # PDF parsing can raise several exceptions containing document data.
        raise ExtractionError("Source PDF could not be read.") from None


def extract_text(
    content: bytes, *, media_type: str = "text/plain", charset: str | None = None,
) -> str:
    """Extract text without loading resources referenced by the document."""
    if media_type == PDF_MEDIA_TYPE:
        extracted = _read_pdf(content)
    else:
        try:
            extracted = content.decode(charset if charset and charset.lower() != "utf-8" else "utf-8-sig")
        except (LookupError, UnicodeError):
            message = "Source text must be encoded as UTF-8." if charset is None else "Source text encoding is unsupported."
            raise ExtractionError(message) from None
    if media_type == "text/html":
        try:
            extracted = readable_html(extracted)
        except (AssertionError, ValueError):
            raise ExtractionError("Source HTML could not be read.") from None
    if "\x00" in extracted or not any(char.isprintable() and not char.isspace() for char in extracted):
        raise ExtractionError("Source contains no readable text.")
    return extracted


def chunk_text(extracted: str) -> Iterator[TextChunk]:
    """Split on the latest suitable boundary without changing the extracted text."""
    start = 0
    while start < len(extracted):
        end = min(start + MAX_CHUNK_CHARS, len(extracted))
        if end < len(extracted):
            for boundaries in (_BLOCK_ENDS, _SENTENCE_ENDS, _WHITESPACE_ENDS):
                boundary = start
                for match in boundaries.finditer(extracted, start, end):
                    boundary = match.end()
                if boundary > start and not extracted[start:boundary].isspace():
                    end = boundary
                    break
        yield TextChunk(extracted[start:end], start, end)
        start = end
