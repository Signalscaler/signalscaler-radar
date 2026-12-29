"""Shared HTTP helpers: optional API keys and readable errors.

Keys can come from env vars / .env (laptop or VM), or from a proxy that adds the auth header after
the request leaves the machine (Claude cloud "network secrets"). When the env var is unset we send
no auth header, so the proxy can add it. Without such a proxy the API answers 401.
"""
from __future__ import annotations

import os
import time

import httpx


def key_header(env: str, name: str = "Authorization", prefix: str = "Bearer ") -> dict[str, str]:
    key = os.getenv(env)
    return {name: f"{prefix}{key}"} if key else {}


def json_or_raise(r: httpx.Response) -> dict:
    """Like raise_for_status(), but keeps the API's own explanation in the error."""
    if r.is_error:
        raise RuntimeError(f"HTTP {r.status_code} from {r.url.host}: {' '.join(r.text.split())[:240]}")
    return r.json()


def request_json(http: httpx.Client, method: str, url: str, *, tries: int = 4, wait: float = 3.0, **kw) -> dict:
    """Send a request, waiting and retrying when rate limited or the API is briefly down.
    An account with no credit also answers 429, but waiting doesn't help, so that isn't retried."""
    for attempt in range(1, tries + 1):
        r = http.request(method, url, **kw)
        retryable = r.status_code in (502, 503) or (r.status_code == 429 and "insufficient_quota" not in r.text)
        if not retryable or attempt == tries:
            return json_or_raise(r)
        time.sleep(wait * 2 ** (attempt - 1))
    raise AssertionError("unreachable")
