"""FastAPI dependencies for bearer token extraction and verification."""
from __future__ import annotations

import os
from typing import Annotated

from fastapi import Depends, Request

from bebshax.api.errors import ApiError

from .verifier import FirebaseTokenVerifier, VerifiedIdentity


def get_token_verifier(request: Request) -> FirebaseTokenVerifier:
    """Return the app-scoped FirebaseTokenVerifier, initializing lazily if needed."""
    verifier = getattr(request.app.state, "token_verifier", None)
    if verifier is None:
        verifier = FirebaseTokenVerifier(os.environ.get("FIREBASE_PROJECT_ID"))
        request.app.state.token_verifier = verifier
    return verifier


async def require_identity(
    request: Request,
    verifier: Annotated[FirebaseTokenVerifier, Depends(get_token_verifier)],
) -> VerifiedIdentity:
    """Require a valid Firebase Bearer ID token on the Authorization header."""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise ApiError(
            401,
            "UNAUTHENTICATED",
            "Valid bearer token is required.",
            details=[{"field": "authorization", "issue": "missing_bearer_token"}],
        )

    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise ApiError(
            401,
            "UNAUTHENTICATED",
            "Valid bearer token is required.",
            details=[{"field": "authorization", "issue": "invalid_authorization_header"}],
        )

    return await verifier.verify(token.strip())
