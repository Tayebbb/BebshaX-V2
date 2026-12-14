"""Deterministic text extraction and Unicode Source Chunk boundaries."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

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


def extract_text(content: bytes) -> str:
    """Read UTF-8, omitting the optional BOM while preserving the document's other characters."""
    try:
        extracted = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ExtractionError("Source text must be encoded as UTF-8.") from None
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
