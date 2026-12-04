"""Helpers for the explore router."""

from __future__ import annotations

import base64
import json


def user_name_from_token(access_token: str) -> str | None:
    """Read the user name from the claims of a JWT. The token is not verified, it is only used for display
    and for filtering the case list, and Sumo validates it on every request."""
    try:
        payload = access_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        return None

    if not isinstance(claims, dict):
        return None

    for key in ("upn", "email", "preferred_username", "unique_name", "name"):
        value = claims.get(key)
        if isinstance(value, str) and value:
            return value
    return None
