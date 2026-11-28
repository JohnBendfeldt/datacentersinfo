"""Polite HTTP fetching with disk caching in data/raw/."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import requests

from ..config import RAW_DIR, USER_AGENT

logger = logging.getLogger(__name__)


def _cache_path(cache_key: str, suffix: str = ".json") -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    safe = hashlib.sha1(cache_key.encode("utf-8")).hexdigest()[:12]
    stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in cache_key)[:40].strip("_")
    return RAW_DIR / f"{stem}_{safe}{suffix}"


def fetch_text(
    url: str,
    cache_key: str,
    *,
    refresh: bool = False,
    max_age_hours: float = 24.0,
    timeout: int = 30,
    headers: dict[str, str] | None = None,
    suffix: str = ".txt",
) -> str | None:
    path = _cache_path(cache_key, suffix=suffix)
    if not refresh and path.exists():
        age_hours = (time.time() - path.stat().st_mtime) / 3600.0
        if age_hours <= max_age_hours:
            return path.read_text(encoding="utf-8", errors="replace")

    req_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        req_headers.update(headers)

    for attempt in range(2):
        try:
            resp = requests.get(url, headers=req_headers, timeout=timeout)
            if resp.status_code == 200:
                text = resp.text
                path.write_text(text, encoding="utf-8")
                return text
            logger.warning("HTTP %s fetching %s", resp.status_code, url)
            if resp.status_code in (400, 401, 403, 404, 422, 429):
                break
        except requests.RequestException as exc:
            logger.warning("Request error (attempt %d) for %s: %s", attempt + 1, url, exc)
        time.sleep(1.0)

    if path.exists():
        logger.info("Falling back to cached copy for %s", cache_key)
        return path.read_text(encoding="utf-8", errors="replace")
    return None


def fetch_json(
    url: str,
    cache_key: str,
    *,
    refresh: bool = False,
    max_age_hours: float = 24.0,
    timeout: int = 30,
    headers: dict[str, str] | None = None,
) -> Any | None:
    text = fetch_text(
        url,
        cache_key,
        refresh=refresh,
        max_age_hours=max_age_hours,
        timeout=timeout,
        headers=headers,
        suffix=".json",
    )
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("Invalid JSON from %s: %s", url, exc)
        return None
