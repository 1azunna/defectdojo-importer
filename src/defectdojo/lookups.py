"""Shared helpers for get-by-name lookups against DefectDojo list endpoints."""

import json
from logging import Logger
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

from http_client import HttpClient
from models.exceptions import DefectDojoApiError


MAX_PAGES = 1000
_DEFAULT_PORTS = {"http": 80, "https": 443}


def _resolve_next(current_url: str, next_url: str, endpoint: str) -> str:
    """Resolve a `next` link against the current page URL and keep it on the same origin.

    HttpClient always sends the API token, so following a link to another host would leak it.
    A same-host https -> http downgrade is normalised back to https.
    """
    resolved = urlsplit(urljoin(current_url, next_url))
    origin = urlsplit(endpoint)
    default_port = _DEFAULT_PORTS.get(origin.scheme)
    if resolved.hostname != origin.hostname or (resolved.port or default_port) != (
        origin.port or default_port
    ):
        raise DefectDojoApiError(
            f"Refusing to follow pagination link to a different host: {next_url!r} "
            f"(expected host {origin.netloc!r})."
        )
    if resolved.scheme != origin.scheme:
        if origin.scheme == "https":
            resolved = resolved._replace(scheme="https")
        else:
            raise DefectDojoApiError(
                f"Refusing to follow pagination link with unexpected scheme: {next_url!r}."
            )
    return urlunsplit(resolved)


def _parse_page(response: str, url: str) -> dict:
    data = json.loads(response)
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise DefectDojoApiError(
            f"Unexpected list response from {url}: expected an object with a 'results' list."
        )
    return data


def fetch_all_results(client: HttpClient, endpoint: str, params: dict) -> list[dict]:
    """GET a DefectDojo list endpoint and follow `next` links, returning every result.

    Raises DefectDojoApiError for malformed pages or unsafe `next` links, and lets HTTP and
    JSON decoding errors propagate to the caller.
    """
    data = _parse_page(client.request("GET", endpoint, params=params), endpoint)
    results: list[dict] = list(data["results"])
    seen: set[str] = set()
    current_url = endpoint
    pages = 1
    while data.get("next"):
        next_url = _resolve_next(current_url, data["next"], endpoint)
        if next_url in seen:
            client.logger.warning(
                "Pagination cycle detected at %s; stopping with %d results.",
                next_url,
                len(results),
            )
            break
        if pages >= MAX_PAGES:
            client.logger.warning(
                "Stopped pagination of %s after %d pages; results may be incomplete.",
                endpoint,
                MAX_PAGES,
            )
            break
        seen.add(next_url)
        # The `next` link already carries the query string (filters, limit, offset).
        data = _parse_page(client.request("GET", next_url), next_url)
        current_url = next_url
        results.extend(data["results"])
        pages += 1
    return results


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
