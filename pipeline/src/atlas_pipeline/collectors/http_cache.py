"""Polite HTTP fetching with disk caching in data/raw/."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from xml.parsers import expat

import requests

from ..config import RAW_DIR, USER_AGENT

logger = logging.getLogger(__name__)

MAX_RESPONSE_BYTES = 50 * 1024 * 1024  # 50 MB upper bound for upstream feeds
SENSITIVE_QUERY_KEYS = frozenset({
    "key",
    "api_key",
    "apikey",
    "token",
    "access_token",
    "secret",
    "password",
    "auth",
})
_SENSITIVE_PARAM_RE = re.compile(
    r"([?&](?:key|api_key|apikey|token|access_token|secret|password|auth)=)[^&\s'\"]+",
    re.IGNORECASE,
)


def redact_url(url: str) -> str:
    """Scrub sensitive API keys/tokens from URL query parameters before logging."""
    try:
        parsed = urlparse(url)
        if not parsed.query:
            return url
        pairs = parse_qsl(parsed.query, keep_blank_values=True)
        redacted = [
            (k, "REDACTED" if k.lower() in SENSITIVE_QUERY_KEYS else v)
            for k, v in pairs
        ]
        return urlunparse(parsed._replace(query=urlencode(redacted, doseq=True)))
    except Exception:
        return _SENSITIVE_PARAM_RE.sub(r"\1REDACTED", url)


def _redact_text(text: str) -> str:
    return _SENSITIVE_PARAM_RE.sub(r"\1REDACTED", text)


def safe_parse_xml(xml_text: str) -> ET.Element:
    """Parse untrusted XML/RSS while forbidding DOCTYPE, entity expansion, and external entities (XXE/Billion Laughs)."""
    builder = ET.TreeBuilder()
    parser = expat.ParserCreate()
    parser.buffer_text = True

    def _forbid(*_args: object) -> None:
        raise ET.ParseError("Forbidden XML DTD or entity declaration")

    parser.StartDoctypeDeclHandler = _forbid
    parser.EntityDeclHandler = _forbid
    parser.UnparsedEntityDeclHandler = _forbid
    parser.ExternalEntityRefHandler = _forbid
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.data
    try:
        parser.Parse(xml_text, True)
    except expat.ExpatError as exc:
        raise ET.ParseError(str(exc)) from exc
    return builder.close()


def _cache_path(cache_key: str, suffix: str = ".json") -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    safe = hashlib.sha1(cache_key.encode("utf-8")).hexdigest()[:12]
    stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in cache_key)[:40].strip("_")
    return RAW_DIR / f"{stem}_{safe}{suffix}"


def _parse_retry_after(resp: requests.Response, default_wait: float) -> float:
    raw = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
    if raw:
        try:
            return max(0.5, min(20.0, float(raw.strip())))
        except ValueError:
            pass
    return default_wait


def fetch_text(
    url: str,
    cache_key: str,
    *,
    refresh: bool = False,
    max_age_hours: float = 24.0,
    timeout: int = 30,
    headers: dict[str, str] | None = None,
    suffix: str = ".txt",
    retries: int = 3,
    retry_statuses: tuple[int, ...] = (429, 500, 502, 503, 504),
    backoff_base: float = 1.5,
) -> str | None:
    parsed = urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        logger.warning("Refusing to fetch non-HTTP(S) URL for %s", cache_key)
        return None

    path = _cache_path(cache_key, suffix=suffix)
    if not refresh and path.exists():
        age_hours = (time.time() - path.stat().st_mtime) / 3600.0
        if age_hours <= max_age_hours:
            return path.read_text(encoding="utf-8", errors="replace")

    req_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        req_headers.update(headers)

    safe_url = redact_url(url)
    max_attempts = max(1, retries)
    for attempt in range(max_attempts):
        wait_seconds = backoff_base * (2 ** attempt)
        try:
            with requests.get(url, headers=req_headers, timeout=timeout, stream=True) as resp:
                if resp.status_code == 200:
                    chunks: list[bytes] = []
                    total = 0
                    for chunk in resp.iter_content(chunk_size=65536):
                        if not chunk:
                            continue
                        total += len(chunk)
                        if total > MAX_RESPONSE_BYTES:
                            logger.warning("Response exceeded %d bytes for %s", MAX_RESPONSE_BYTES, safe_url)
                            chunks = []
                            break
                        chunks.append(chunk)
                    if chunks or total == 0:
                        encoding = resp.encoding or "utf-8"
                        text = b"".join(chunks).decode(encoding, errors="replace")
                        path.write_text(text, encoding="utf-8")
                        return text
                else:
                    logger.warning(
                        "HTTP %s fetching %s (attempt %d/%d)",
                        resp.status_code,
                        safe_url,
                        attempt + 1,
                        max_attempts,
                    )
                    if resp.status_code in retry_statuses and attempt + 1 < max_attempts:
                        wait_seconds = _parse_retry_after(resp, wait_seconds)
                    else:
                        break
        except requests.RequestException as exc:
            logger.warning(
                "Request error (attempt %d/%d) for %s: %s",
                attempt + 1,
                max_attempts,
                safe_url,
                _redact_text(str(exc)),
            )
            if attempt + 1 >= max_attempts:
                break
        if attempt + 1 < max_attempts:
            time.sleep(wait_seconds)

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
    retries: int = 3,
    retry_statuses: tuple[int, ...] = (429, 500, 502, 503, 504),
    backoff_base: float = 1.5,
) -> Any | None:
    text = fetch_text(
        url,
        cache_key,
        refresh=refresh,
        max_age_hours=max_age_hours,
        timeout=timeout,
        headers=headers,
        suffix=".json",
        retries=retries,
        retry_statuses=retry_statuses,
        backoff_base=backoff_base,
    )
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("Invalid JSON from %s: %s", redact_url(url), exc)
        return None
