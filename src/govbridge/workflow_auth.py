"""Local bearer authentication for durable workflow API routes.

Provision GOVBRIDGE_LOCAL_TOKEN in the server process environment with a
random token generated outside the application, such as ``secrets.token_urlsafe(32)``.
The credential never determines the actor: workflow ownership is a server policy.
"""

import os
import re
import secrets

from fastapi import HTTPException, Request, status

LOCAL_ACTOR = "local-owner"
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9._~+/-]{32,256}={0,2}\Z", re.ASCII)
_AUTHENTICATE = {"WWW-Authenticate": "Bearer"}


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers=_AUTHENTICATE,
    )


def get_actor(request: Request) -> str:
    """Return the server-assigned local actor after validating a bearer token."""
    configured = os.environ.get("GOVBRIDGE_LOCAL_TOKEN")
    authorization = request.headers.getlist("authorization")
    if (
        configured is None
        or _TOKEN_PATTERN.fullmatch(configured) is None
        or len(authorization) != 1
    ):
        raise _unauthorized()

    scheme, separator, supplied = authorization[0].partition(" ")
    if (
        scheme != "Bearer"
        or separator != " "
        or _TOKEN_PATTERN.fullmatch(supplied) is None
        or not secrets.compare_digest(supplied, configured)
    ):
        raise _unauthorized()
    return LOCAL_ACTOR
