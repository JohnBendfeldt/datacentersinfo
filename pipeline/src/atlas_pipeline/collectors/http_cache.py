"""Polite HTTP fetching with disk caching in data/raw/."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import re
import socket
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from xml.parsers import expat

import requests

from ..config import RAW_DIR, USER_AGENT

logger = logging.getLogger(__name__)

MAX_RESPONSE_BYTES = 50 * 1024 * 1024  # 50 MB upper bound for upstream feeds
MAX_REDIRECTS = 5
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
SENSITIVE_HEADER_KEYS = frozenset({"authorization", "x-api-key", "proxy-authorization", "cookie"})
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
_SENSITIVE_HEADER_RE = re.compile(
    r"\b((?:authorization|x-api-key)\s*[:=]\s*(?:bearer|api-key|basic)?\s*)[^\s,;'\"]+",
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
    scrubbed = _SENSITIVE_PARAM_RE.sub(r"\1REDACTED", text)
    return _SENSITIVE_HEADER_RE.sub(r"\1REDACTED", scrubbed)


def _is_disallowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _origin_key(url: str) -> tuple[str, str, int]:
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    return (scheme, host, port)


def _strip_sensitive_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in headers.items() if k.lower() not in SENSITIVE_HEADER_KEYS}


def validate_outbound_url(url: str, *, require_https: bool = False) -> tuple[bool, str]:
    """Validate an outbound fetch or redirect target against scheme, credential, and SSRF IP rules."""
    if not isinstance(url, str) or not url:
        return False, "empty URL"
    if any(ord(ch) <= 0x1F or ord(ch) == 0x7F or ch.isspace() for ch in url):
        return False, "URL contains control characters or whitespace"
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    allowed_schemes = {"https"} if require_https else {"http", "https"}
    if scheme not in allowed_schemes or not parsed.netloc or not parsed.hostname:
        return False, f"disallowed URL scheme or missing host ({scheme or 'none'})"
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return False, "credentials in URL are not allowed"

    host = parsed.hostname.lower().rstrip(".")
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False, f"disallowed local hostname: {host}"

    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_disallowed_ip(literal_ip):
            return False, f"disallowed target IP: {literal_ip}"
        return True, ""

    port = parsed.port or (443 if scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False, f"DNS resolution failed for {host}"
    if not infos:
        return False, f"no DNS records for {host}"

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = str(sockaddr[0]).split("%", 1)[0]
        try:
            resolved_ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return False, f"unparseable resolved address for {host}"
        if _is_disallowed_ip(resolved_ip):
            return False, f"resolved IP {resolved_ip} is not publicly routable"
    return True, ""


def read_bounded_bytes(resp: requests.Response, max_bytes: int = MAX_RESPONSE_BYTES) -> bytes | None:
    """Read a streaming HTTP response body up to max_bytes, returning None if exceeded."""
    chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_content(chunk_size=65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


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
    ok_target, reason = validate_outbound_url(url, require_https=False)
    if not ok_target:
        logger.warning("Refusing to fetch disallowed URL for %s: %s", cache_key, reason)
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
        should_retry = False
        try:
            current_url = url
            current_headers = dict(req_headers)
            for hop in range(MAX_REDIRECTS + 1):
                with requests.get(
                    current_url,
                    headers=current_headers,
                    timeout=timeout,
                    stream=True,
                    allow_redirects=False,
                ) as resp:
                    if resp.status_code in REDIRECT_STATUSES:
                        location = (resp.headers.get("Location") or resp.headers.get("location") or "").strip()
                        if not location:
                            logger.warning("Redirect without Location header for %s", redact_url(current_url))
                            break
                        if hop >= MAX_REDIRECTS:
                            logger.warning("Exceeded max redirects (%d) for %s", MAX_REDIRECTS, safe_url)
                            break
                        next_url = urljoin(current_url, location)
                        ok_hop, hop_reason = validate_outbound_url(next_url, require_https=True)
                        if not ok_hop:
                            logger.warning(
                                "Blocked unsafe redirect from %s to %s: %s",
                                redact_url(current_url),
                                redact_url(next_url),
                                hop_reason,
                            )
                            break
                        if _origin_key(next_url) != _origin_key(current_url):
                            current_headers = _strip_sensitive_headers(current_headers)
                        current_url = next_url
                        continue

                    if resp.status_code == 200:
                        raw_bytes = read_bounded_bytes(resp, MAX_RESPONSE_BYTES)
                        if raw_bytes is None:
                            logger.warning("Response exceeded %d bytes for %s", MAX_RESPONSE_BYTES, safe_url)
                            break
                        encoding = resp.encoding or "utf-8"
                        text = raw_bytes.decode(encoding, errors="replace")
                        path.write_text(text, encoding="utf-8")
                        return text

                    logger.warning(
                        "HTTP %s fetching %s (attempt %d/%d)",
                        resp.status_code,
                        safe_url,
                        attempt + 1,
                        max_attempts,
                    )
                    if resp.status_code in retry_statuses and attempt + 1 < max_attempts:
                        wait_seconds = _parse_retry_after(resp, wait_seconds)
                        should_retry = True
                    break
        except requests.RequestException as exc:
            logger.warning(
                "Request error (attempt %d/%d) for %s: %s",
                attempt + 1,
                max_attempts,
                safe_url,
                _redact_text(str(exc)),
            )
            if attempt + 1 < max_attempts:
                should_retry = True
        if not should_retry:
            break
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
