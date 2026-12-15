"""Firebase authentication and identity dependencies."""

from .dependencies import get_token_verifier, require_identity
from .verifier import FirebaseTokenVerifier, VerifiedIdentity

__all__ = ["FirebaseTokenVerifier", "VerifiedIdentity", "get_token_verifier", "require_identity"]
