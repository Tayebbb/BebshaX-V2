"""Firebase ID token verification against Google's securetoken JWKS."""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
from jwt import PyJWKSet

from bebshax.api.errors import ApiError

FIREBASE_JWKS_URL = (
    "https://www.googleapis.com/service_accounts/v1/jwk/"
    "securetoken@system.gserviceaccount.com"
)
_CACHE_MAX_AGE_RE = re.compile(r"max-age=(\d+)", re.IGNORECASE)
_DEFAULT_JWKS_TTL_S = 3600
_MIN_REFRESH_INTERVAL_S = 60.0


@dataclass(frozen=True, slots=True)
class VerifiedIdentity:
    """Authenticated Firebase identity extracted from a verified ID token."""

    uid: str
    email: str
    display_name: str | None


def _unauthenticated(issue: str, message: str = "Valid bearer token is required.") -> ApiError:
    return ApiError(
        401,
        "UNAUTHENTICATED",
        message,
        details=[{"field": "authorization", "issue": issue}],
    )


def _unavailable(message: str = "Authentication verifier is temporarily unavailable.") -> ApiError:
    return ApiError(
        503,
        "UNAVAILABLE",
        message,
        details=[{"field": "auth_verifier", "issue": "verifier_unavailable"}],
    )


def _is_usable_email(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    email = value.strip()
    if not email or len(email) > 320 or "@" not in email:
        return False
    local, _, domain = email.partition("@")
    return bool(local.strip() and domain.strip() and "." in domain)


def _parse_max_age(cache_control: str | None) -> int:
    if not cache_control:
        return _DEFAULT_JWKS_TTL_S
    match = _CACHE_MAX_AGE_RE.search(cache_control)
    if not match:
        return _DEFAULT_JWKS_TTL_S
    return max(int(match.group(1)), 1)


class FirebaseTokenVerifier:
    """Verifies Firebase ID tokens (RS256, iss, aud, exp, sub, email) using cached JWKS."""

    def __init__(
        self,
        project_id: str | None,
        *,
        jwks_url: str = FIREBASE_JWKS_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_s: float = 5.0,
    ) -> None:
        self._project_id = (project_id or "").strip()
        self._jwks_url = jwks_url
        self._transport = transport
        self._timeout_s = timeout_s
        self._lock = asyncio.Lock()
        self._jwk_set: PyJWKSet | None = None
        self._fetched_at: float = 0.0
        self._expires_at: float = 0.0

    async def _fetch_jwks(self) -> tuple[PyJWKSet, int]:
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=self._timeout_s,
            ) as client:
                resp = await client.get(self._jwks_url)
                resp.raise_for_status()
                payload = resp.json()
                jwk_set = PyJWKSet.from_dict(payload)
                ttl = _parse_max_age(resp.headers.get("Cache-Control"))
                return jwk_set, ttl
        except Exception as exc:  # noqa: BLE001
            raise _unavailable() from exc

    async def _get_signing_key(self, kid: str) -> Any:
        now = time.monotonic()
        if self._jwk_set is not None and now < self._expires_at:
            key = self._find_key(self._jwk_set, kid)
            if key is not None:
                return key

        async with self._lock:
            now = time.monotonic()
            if self._jwk_set is not None and now < self._expires_at:
                key = self._find_key(self._jwk_set, kid)
                if key is not None:
                    return key
                # Key not in non-expired cache: only refresh if enough time has elapsed.
                if (now - self._fetched_at) < _MIN_REFRESH_INTERVAL_S:
                    raise _unauthenticated("unknown_key_id")

            jwk_set, ttl = await self._fetch_jwks()
            fetched_at = time.monotonic()
            self._jwk_set = jwk_set
            self._fetched_at = fetched_at
            self._expires_at = fetched_at + ttl

        key = self._find_key(jwk_set, kid)
        if key is None:
            raise _unauthenticated("unknown_key_id")
        return key

    @staticmethod
    def _find_key(jwk_set: PyJWKSet, kid: str) -> Any | None:
        for key in jwk_set.keys:
            if key.key_id == kid:
                return key.key
        return None

    async def verify(self, token: str) -> VerifiedIdentity:
        if not self._project_id:
            raise _unavailable("Authentication verifier is not configured.")

        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise _unauthenticated("malformed_token") from exc

        if header.get("alg") != "RS256":
            raise _unauthenticated("unsupported_algorithm")

        kid = header.get("kid")
        if not isinstance(kid, str) or not kid.strip():
            raise _unauthenticated("missing_key_id")

        signing_key = await self._get_signing_key(kid)
        expected_issuer = f"https://securetoken.google.com/{self._project_id}"

        try:
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256"],
                audience=self._project_id,
                issuer=expected_issuer,
                options={
                    "require": ["exp", "iat", "sub", "aud", "iss"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                },
            )
        except jwt.ExpiredSignatureError as exc:
            raise _unauthenticated("expired_token") from exc
        except jwt.PyJWTError as exc:
            raise _unauthenticated("invalid_token") from exc

        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub.strip() or len(sub.strip()) > 128:
            raise _unauthenticated("invalid_subject")

        email = claims.get("email")
        if not _is_usable_email(email):
            raise _unauthenticated("missing_or_invalid_email")

        raw_name = claims.get("name")
        display_name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else None

        return VerifiedIdentity(
            uid=sub.strip(),
            email=email.strip(),
            display_name=display_name,
        )
