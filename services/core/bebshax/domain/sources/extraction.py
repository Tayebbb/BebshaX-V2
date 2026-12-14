"""Deterministic text extraction and Unicode Source Chunk boundaries."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .html import readable_html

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


def extract_text(
    content: bytes, *, media_type: str = "text/plain", charset: str | None = None,
) -> str:
    """Decode text and extract readable blocks for HTML documents."""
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
