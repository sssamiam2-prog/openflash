"""Runtime public base URL for off-LAN Light Scout (tunnel / ngrok / Cloudflare)."""

from __future__ import annotations

import threading
from urllib.parse import urlparse

_lock = threading.RLock()
_public_base_url: str = ""


def get_public_base_url() -> str:
    with _lock:
        return _public_base_url


def set_public_base_url(url: str | None) -> str:
    """Normalize and store a public https://… base (no trailing slash)."""
    global _public_base_url
    text = (url or "").strip().rstrip("/")
    if not text:
        with _lock:
            _public_base_url = ""
        return ""
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Public URL must look like https://xxxx.trycloudflare.com")
    # Drop path — base only
    cleaned = f"{parsed.scheme}://{parsed.netloc}"
    with _lock:
        _public_base_url = cleaned
    return cleaned


def scout_url() -> str | None:
    base = get_public_base_url()
    return f"{base}/m#scout" if base else None


def phone_url() -> str | None:
    base = get_public_base_url()
    return f"{base}/m" if base else None
