"""The shared client token: only Kit's own app may call routes that cost money.

See "Decision: a shared token between app and server" in docs/kit-1-design.md.
"""

import hmac
from collections.abc import Callable

from fastapi import Request

from kit_server.api.errors import RequestRejectedError

_UNAUTHORIZED_MESSAGE = (
    "Missing or wrong token. Send 'Authorization: Bearer <KIT_CLIENT_TOKEN>', with the same "
    "value as the server's .env."
)


def token_matches(given: str, expected: str) -> bool:
    """Whether `given` is the client token, compared in constant time.

    compare_digest takes the same time whether the first or last character differs, so response
    timing can't be used to guess the token one character at a time.
    """
    return hmac.compare_digest(given.strip().encode(), expected.encode())


def require_token(expected: str) -> Callable[[Request], None]:
    """A FastAPI dependency that rejects any request without `Authorization: Bearer <expected>`."""

    def check(request: Request) -> None:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token_matches(token, expected):
            raise RequestRejectedError(401, "unauthorized", _UNAUTHORIZED_MESSAGE)

    return check
