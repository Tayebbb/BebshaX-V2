"""Multipart file upload parsing and streaming size validation for Sources."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from fastapi import Request
from starlette.datastructures import UploadFile

from bebshax.api.errors import ApiError
from bebshax.api.validation import strip_html_and_trim, validation_error

MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MiB (10,485,760 bytes)
_MULTIPART_OVERHEAD_ALLOWANCE = 1024 * 1024
_READ_CHUNK_BYTES = 64 * 1024

_ALLOWED_MIME_BY_EXTENSION: dict[str, set[str]] = {
    ".pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"},
}

_DEFAULT_MIME_BY_EXTENSION: dict[str, str] = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


@dataclass(frozen=True, slots=True)
class ParsedFileUpload:
    """Validated multipart upload ready for transactional persistence."""

    filename: str
    media_type: str
    content: bytes
    title: str | None


def derive_file_title(filename: str) -> str:
    """Derive a safe plain-text fallback title (1..300 chars) from a sanitized filename."""
    cleaned = strip_html_and_trim(filename)[:300].strip()
    return cleaned or "Untitled File Source"


def _safe_basename(raw_filename: str | None) -> str:
    if not raw_filename:
        return ""
    cleaned = strip_html_and_trim(raw_filename).replace("\\", "/")
    return PurePosixPath(cleaned).name


def _validate_file_type(filename: str, raw_content_type: str | None) -> tuple[str, str]:
    safe_name = _safe_basename(filename)
    ext = PurePosixPath(safe_name).suffix.lower()
    if not safe_name or ext not in _ALLOWED_MIME_BY_EXTENSION:
        raise validation_error(
            "file",
            "unsupported_file_type",
            "Only .pdf, .txt, and .md files are supported.",
        )

    mime = (raw_content_type or "").split(";", 1)[0].strip().lower()
    if mime and mime not in _ALLOWED_MIME_BY_EXTENSION[ext]:
        raise validation_error(
            "file",
            "unsupported_media_type",
            f"Unsupported content type '{mime}' for {ext} file.",
        )
    return safe_name, mime or _DEFAULT_MIME_BY_EXTENSION[ext]


async def _read_bounded(upload: UploadFile) -> bytes:
    buf = bytearray()
    try:
        while True:
            chunk = await upload.read(_READ_CHUNK_BYTES)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > MAX_FILE_BYTES:
                raise ApiError(
                    413,
                    "PAYLOAD_TOO_LARGE",
                    f"Uploaded file exceeds the {MAX_FILE_BYTES} byte limit.",
                )
    finally:
        await upload.close()
    return bytes(buf)


async def parse_multipart_source_upload(request: Request) -> ParsedFileUpload:
    """Parse and validate a multipart/form-data file upload with a 10 MiB intake cap."""
    raw_len = request.headers.get("content-length")
    if raw_len is not None:
        try:
            content_length = int(raw_len)
        except ValueError:
            content_length = None
        if content_length is not None and content_length > MAX_FILE_BYTES + _MULTIPART_OVERHEAD_ALLOWANCE:
            raise ApiError(
                413,
                "PAYLOAD_TOO_LARGE",
                f"Uploaded file exceeds the {MAX_FILE_BYTES} byte limit.",
            )

    try:
        form = await request.form()
    except Exception as exc:
        raise validation_error("body", "multipart_invalid", "Malformed multipart/form-data body.") from exc

    upload_file: UploadFile | None = None
    raw_title: str | None = None
    seen_title = False

    try:
        for key, value in form.multi_items():
            if key == "file":
                if upload_file is not None or not isinstance(value, UploadFile):
                    raise validation_error("file", "invalid_file", "Exactly one uploaded file is required.")
                upload_file = value
            elif key == "title":
                if seen_title or not isinstance(value, str):
                    raise validation_error("title", "invalid_title", "Title must be a single text field.")
                seen_title = True
                raw_title = value
            else:
                raise validation_error(key, "extra_forbidden", f"Extra inputs are not permitted: {key}.")

        if upload_file is None:
            raise validation_error("file", "missing", "Field 'file' is required.")

        safe_name, media_type = _validate_file_type(
            upload_file.filename or "",
            upload_file.content_type,
        )

        cleaned_title: str | None = None
        if raw_title is not None:
            cleaned = strip_html_and_trim(raw_title)
            if not cleaned:
                raise validation_error("title", "string_too_short", "Title must be at least 1 character.")
            if len(cleaned) > 300:
                raise validation_error("title", "string_too_long", "Title must be at most 300 characters.")
            cleaned_title = cleaned

        content = await _read_bounded(upload_file)
    finally:
        await form.close()

    return ParsedFileUpload(
        filename=safe_name,
        media_type=media_type,
        content=content,
        title=cleaned_title,
    )
