"""Shared keyset pagination cursor and limit helpers for /v1 list endpoints."""
from __future__ import annotations

import base64
import binascii
from datetime import datetime
import json

from bebshax.api.validation import validation_error

DEFAULT_LIMIT = 20
MIN_LIMIT = 1
MAX_LIMIT = 100
MAX_CURSOR_LEN = 512


def parse_limit(raw_limit: str | None) -> int:
    """Parse and validate a list limit query parameter (1..100, default 20)."""
    if raw_limit is None:
        return DEFAULT_LIMIT
    try:
        value = int(raw_limit)
    except ValueError as exc:
        raise validation_error("query.limit", "int_parsing", "limit must be an integer between 1 and 100.") from exc
    if not MIN_LIMIT <= value <= MAX_LIMIT:
        raise validation_error("query.limit", "int_range", "limit must be between 1 and 100.")
    return value


def encode_cursor(
    *,
    collection: str,
    scope_id: str,
    created_at: datetime,
    item_id: str,
) -> str:
    """Encode an opaque keyset pagination cursor bound to collection and scope."""
    payload = {
        "c": collection,
        "s": scope_id,
        "t": created_at.isoformat(),
        "i": item_id,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(
    raw_cursor: str,
    *,
    collection: str,
    scope_id: str,
) -> tuple[datetime, str]:
    """Decode and validate an opaque keyset pagination cursor."""
    if not raw_cursor or len(raw_cursor) > MAX_CURSOR_LEN:
        raise validation_error("query.cursor", "cursor_invalid", "Malformed pagination cursor.")

    padded = raw_cursor + "=" * (-len(raw_cursor) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        payload = json.loads(decoded.decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise validation_error("query.cursor", "cursor_invalid", "Malformed pagination cursor.") from exc

    if not isinstance(payload, dict) or set(payload.keys()) != {"c", "s", "t", "i"}:
        raise validation_error("query.cursor", "cursor_invalid", "Malformed pagination cursor.")

    if payload.get("c") != collection or payload.get("s") != scope_id:
        raise validation_error(
            "query.cursor",
            "cursor_mismatch",
            "Pagination cursor does not belong to this resource.",
        )

    raw_ts = payload.get("t")
    item_id = payload.get("i")
    if not isinstance(raw_ts, str) or not isinstance(item_id, str) or not item_id:
        raise validation_error("query.cursor", "cursor_invalid", "Malformed pagination cursor.")

    try:
        created_at = datetime.fromisoformat(raw_ts)
    except ValueError as exc:
        raise validation_error("query.cursor", "cursor_invalid", "Malformed pagination cursor.") from exc

    if created_at.tzinfo is None:
        raise validation_error("query.cursor", "cursor_invalid", "Malformed pagination cursor.")

    return created_at, item_id
