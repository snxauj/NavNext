"""URL normalization for duplicate detection.

Rules (per plan 4.3):
  - trim leading/trailing whitespace
  - lowercase the host (domain) only
  - drop default ports (80 for http, 443 for https)
  - keep query parameters intact
  - keep path case intact
  - treat missing path as "/"
"""
from __future__ import annotations

import json
from urllib.parse import urlsplit, urlunsplit

DEFAULT_PORTS = {"http": 80, "https": 443}


def normalize_url(url: str) -> str:
    """Return a canonical form used only for comparison, not for storage."""
    url = url.strip()
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()

    port = parts.port
    if port is not None and DEFAULT_PORTS.get(scheme) == port:
        port = None

    netloc = host
    if port is not None:
        netloc = f"{host}:{port}"
    if parts.username:
        # Keep userinfo if present (rare for bookmarks).
        userinfo = parts.username
        if parts.password:
            userinfo += f":{parts.password}"
        netloc = f"{userinfo}@{netloc}"

    path = parts.path or "/"
    return urlunsplit((scheme, netloc, path, parts.query, parts.fragment))


# --- Multiple URLs per bookmark -------------------------------------------
# The first URL is kept in ``bookmarks.url`` (used for dedup, icons and FTS);
# the remaining URLs are stored as a JSON array in the legacy ``backup_url``
# column. This avoids a schema migration while keeping old clients working:
# a plain ``backup_url`` string is still read as one additional URL.

def pack_urls(
    urls: list[str] | None,
    primary: str,
    legacy_backup: str | None = None,
) -> tuple[str, str | None]:
    """Return ``(primary_url, packed_extras)`` for persistence.

    New clients send the full ordered ``urls`` list; legacy clients send only
    ``url`` / ``backup_url``, which are preserved unchanged.
    """
    if urls:
        clean = [u.strip() for u in urls if isinstance(u, str) and u.strip()]
        if clean:
            extras = clean[1:]
            return clean[0], (json.dumps(extras, ensure_ascii=False) if extras else None)
    return primary, legacy_backup


def unpack_urls(primary: str, backup_url: str | None = None) -> list[str]:
    """Return the full ordered URL list from the stored fields."""
    result: list[str] = []
    if primary:
        result.append(primary)
    if not backup_url:
        return result
    raw = backup_url.strip()
    if raw.startswith("["):
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                result.extend(u.strip() for u in data if isinstance(u, str) and u.strip())
                return result
        except (ValueError, TypeError):
            pass
    if raw:
        result.append(raw)
    return result
