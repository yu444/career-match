"""The only network module: an allow-listed fetch (UC-07, UC-08)."""

from __future__ import annotations

import os
import urllib.error
import urllib.parse
import urllib.request

from career import NetError, __version__

ALLOWED_HOSTS: frozenset[str] = frozenset(
    {"boards-api.greenhouse.io", "api.lever.co", "api.ashbyhq.com", "api.adzuna.com"}
)
TIMEOUT: float = 10
# Ashby answers 403 to urllib's default agent (P-083); a generic name, no personal details.
USER_AGENT = f"career-agent/{__version__}"


def _open(url: str, timeout: float) -> bytes:
    """Fetch ``url`` with urllib; the transport seam unit tests replace."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _allowed(url: str) -> bool:
    """Return True for an allow-listed host or a URL under a local ``127.0.0.1`` base."""
    parts = urllib.parse.urlsplit(url)
    base = os.environ.get("CAREER_FETCH_BASE", "")
    if base:
        base_parts = urllib.parse.urlsplit(base)
        if base_parts.hostname == "127.0.0.1" and url.startswith(base.rstrip("/") + "/"):
            return True
    return parts.scheme == "https" and parts.hostname in ALLOWED_HOSTS


def fetch(url: str, timeout: float = TIMEOUT) -> bytes:
    """Check the URL against the allow list, then return the body; every failure raises ``NetError``."""
    parts = urllib.parse.urlsplit(url)
    if not _allowed(url):
        raise NetError(f"host not allowed: {parts.hostname}")
    try:
        return _open(url, timeout)
    except urllib.error.HTTPError as exc:
        raise NetError(f"HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise NetError("timeout") from None
        raise NetError(str(exc.reason)) from None
    except TimeoutError:
        raise NetError("timeout") from None
    except OSError as exc:
        raise NetError(type(exc).__name__) from None
