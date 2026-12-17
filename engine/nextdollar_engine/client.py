"""Calls the Sprouts decision service with aggregates only."""
from __future__ import annotations

import httpx

from . import __version__
from .config import api_base, api_key
from .errors import NextDollarError

TIMEOUT = httpx.Timeout(60.0, connect=10.0)


def plan(payload: dict) -> dict:
    url = api_base() + "/v1/next-dollar/plan"
    headers = {"Authorization": f"Bearer {api_key()}", "Content-Type": "application/json",
               "User-Agent": f"nextdollar-engine/{__version__}"}
    last = None
    for attempt in range(2):
        try:
            r = httpx.post(url, json=payload, headers=headers, timeout=TIMEOUT, follow_redirects=False)
        except httpx.HTTPError:
            last = NextDollarError("offline", "Couldn't reach sprouts.fyi. Check the internet connection and try again.")
            continue
        if r.status_code == 200:
            return r.json()
        if r.status_code == 503 and attempt == 0:
            continue
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code == 401:
            raise NextDollarError("unauthorized", "The Sprouts API key was rejected. Get a new one at https://sprouts.fyi/auth/github.")
        if r.status_code == 429:
            raise NextDollarError("rate_limited", body.get("message") or "Too many requests. Wait a minute and try again.")
        if r.status_code == 422:
            det = "; ".join(f"{d.get('field')}: {d.get('problem')}" for d in body.get("details", [])[:5])
            raise NextDollarError("invalid", "The data couldn't be analyzed: " + (det or "invalid request"))
        raise NextDollarError("service", body.get("message") or f"The service returned an error ({r.status_code}).")
    raise last or NextDollarError("service", "The service is unavailable right now.")
