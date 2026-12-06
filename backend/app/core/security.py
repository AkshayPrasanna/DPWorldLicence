"""Browser session identity.

A random, httpOnly, SameSite=Lax cookie scopes every document to the browser that uploaded it.
This is *not authentication* (there are no accounts): it prevents one visitor from reading
another's documents, since ids are unguessable and every lookup is filtered by session.
"""

import re
import secrets

from fastapi import Request, Response

from app.config import Settings

COOKIE_NAME = "sid"
_SID_RE = re.compile(r"^[0-9a-f]{32}$")
_MAX_AGE = 30 * 24 * 3600


def resolve_session(request: Request, response: Response, settings: Settings) -> str:
    """Return the caller's session id, issuing a fresh cookie when absent or malformed."""
    sid = request.cookies.get(COOKIE_NAME)
    if sid and _SID_RE.fullmatch(sid):
        return sid
    sid = secrets.token_hex(16)
    response.set_cookie(
        COOKIE_NAME,
        sid,
        max_age=_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return sid


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
