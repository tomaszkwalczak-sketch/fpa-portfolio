"""Cloudflare Turnstile verification (the check that a new visitor is a person, done once per session).

The secret comes from settings (Key Vault in Azure). The check fails closed: if Cloudflare cannot be reached, no session is made.
Standard library only (no extra package in the image).
"""

from __future__ import annotations

import json
import logging
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import settings
from .errors import ApiError

log = logging.getLogger("forecast-api")
TIMEOUT_SECONDS = 5


def verify(token: str) -> None:
    """Returns when Cloudflare accepts the token; raises an ApiError otherwise."""
    secret = settings.turnstile_secret()
    if not secret:
        log.error("TURNSTILE_SECRET is not set: no session can be started")
        raise ApiError(503, "sessions_unavailable", "Starting a session is not possible right now. Please try again later.")
    data = urlencode({"secret": secret, "response": token}).encode()
    request = Request(
        settings.turnstile_verify_url(), data=data, method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310  (the URL is a setting; https by default)
            answer = json.loads(response.read(65536))
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        log.warning("turnstile verification could not be completed: %s", type(exc).__name__)
        raise ApiError(
            503, "turnstile_unavailable", "The check that you are a person is not available right now. Please try again in a moment."
        ) from exc
    if answer.get("success") is not True:
        log.info("turnstile refused a token: %s", answer.get("error-codes"))
        raise ApiError(403, "turnstile_failed", "We could not confirm that you are a person. Please reload the page and try again.")
