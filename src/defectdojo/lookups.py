"""Shared helpers for get-by-name lookups against DefectDojo list endpoints."""

import json
from logging import Logger
from typing import Any

from http_client import HttpClient


def fetch_all_results(client: HttpClient, endpoint: str, params: dict) -> list[dict]:
    """GET a DefectDojo list endpoint and follow `next` links, returning every result.

    Raises any HTTP or JSON decoding error to the caller.
    """
    results: list[dict] = []
    seen: set[str] = set()
    response = client.request("GET", endpoint, params=params)
    while True:
        data = json.loads(response)
        results.extend(data.get("results") or [])
        next_url = data.get("next")
        if not next_url or next_url in seen:
            return results
        seen.add(next_url)
        # The `next` link already carries the query string (filters, limit, offset).
        response = client.request("GET", next_url)


def select_exact(
    results: list[dict], criteria: dict[str, Any], logger: Logger, label: str
) -> dict | None:
    """Return the result whose fields exactly equal `criteria`.

    The server-side filters may be fuzzy (e.g. `icontains`), so results are re-checked here
    with a case-sensitive comparison. If several exact matches remain, the one with the highest
    id wins (previous behaviour) and a warning is logged.
    """
    matches = [r for r in results if all(r.get(k) == v for k, v in criteria.items())]
    if not matches:
        return None
    if len(matches) > 1:
        logger.warning(
            "Multiple %s entries exactly match %s (ids: %s); using the highest id.",
            label,
            criteria,
            sorted(r["id"] for r in matches),
        )
    return max(matches, key=lambda r: r["id"])
