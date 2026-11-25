"""Helpers for the API token the user pastes."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re

_BEARER = re.compile(r"^bearer(\s+|$)", re.IGNORECASE)
_WHITESPACE = re.compile(r"\s+")


def normalize_token(token: str) -> str:
    """Strip a leading 'Bearer ', spaces and line breaks from a pasted token."""
    token = _BEARER.sub("", token.strip())
    return _WHITESPACE.sub("", token)


def account_id(token: str) -> str:
    """Return a stable account ID for a token.

    The JWT `sub` claim is read without verifying the signature: it is only
    used to spot the same account being added twice. Tokens that are not a
    JWT fall back to a SHA-256 prefix of the token.
    """
    parts = token.split(".")
    if len(parts) == 3:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        try:
            claims = json.loads(base64.urlsafe_b64decode(payload))
        except (binascii.Error, ValueError, UnicodeDecodeError):
            claims = None
        if isinstance(claims, dict):
            sub = claims.get("sub")
            if isinstance(sub, str | int) and not isinstance(sub, bool) and str(sub):
                return str(sub)
    return hashlib.sha256(token.encode()).hexdigest()[:16]
