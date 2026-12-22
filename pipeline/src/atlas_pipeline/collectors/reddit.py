"""Multi-strategy global Reddit collector for community discussions, complaints & activism."""

from __future__ import annotations

import email.utils
import hashlib
import json
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus

import requests

from ..config import GLOBAL_SUBREDDITS, STATE_CENTROIDS, STATE_SUBREDDITS, US_STATES, USER_AGENT
from ..normalize import sanitize_http_url
from ..sentiment import classify_text
from .http_cache import (
    MAX_RESPONSE_BYTES,
    _cache_path,
    _redact_text,
    fetch_json,
    fetch_text,
    read_bounded_bytes,
    safe_parse_xml,
)

logger = logging.getLogger(__name__)
MAX_OAUTH_TOKEN_BYTES = 1 * 1024 * 1024  # 1 MB ceiling for OAuth token payload

ARCTIC_SHIFT_SEARCH_URL = "https://arctic-shift.photon-reddit.com/api/posts/search"
DC_RELEVANCE_RE = re.compile(
    r"\b(data\s*cent(?:er|re)s?|hyperscale|server\s*farm|stargate|colossus|digital\s*gateway)\b",
    re.I,
)

_US_STATES_BY_LENGTH: list[tuple[str, str]] = sorted(
    US_STATES.items(), key=lambda kv: len(kv[1]), reverse=True
)
_NON_WA_STATE_RE = re.compile(
    r"\bwashington(?:\s+(?:county|township|borough|parish|post|examiner|times|d\.?c\.?|metro)|,\s*d\.?c\.?)\b|\bgeorge\s+washington\b",
    re.I,
)

CITY_TO_STATE: dict[str, str] = {
    "loudoun": "VA", "ashburn": "VA", "prince william": "VA", "northern virginia": "VA", "nova": "VA",
    "dallas": "TX", "abilene": "TX", "ercot": "TX", "austin": "TX", "brownsville": "TX",
    "atlanta": "GA", "fayetteville": "GA", "columbus": "OH", "new albany": "OH", "aep ohio": "OH",
    "new carlisle": "IN", "indianapolis": "IN", "pittsburgh": "PA", "dlc": "PA", "duquesne": "PA",
    "phoenix": "AZ", "tucson": "AZ", "goodyear": "AZ", "mount pleasant": "WI", "dane county": "WI",
    "memphis": "TN", "knoxville": "TN", "council bluffs": "IA", "hillsboro": "OR", "salt lake": "UT",
    "cheyenne": "WY", "reno": "NV", "charlotte": "NC", "seattle": "WA", "dominion": "VA",
}

GLOBAL_KEYWORDS_TO_COUNTRY: dict[str, tuple[str, str | None]] = {
    "ireland": ("IE", "Dublin"), "dublin": ("IE", "Dublin"), "eirgrid": ("IE", "Dublin"),
    "uk": ("GB", None), "britain": ("GB", None), "london": ("GB", "London"), "england": ("GB", None),
    "netherlands": ("NL", None), "amsterdam": ("NL", "Amsterdam"), "zeewolde": ("NL", "Zeewolde"),
    "germany": ("DE", None), "frankfurt": ("DE", "Frankfurt"),
    "france": ("FR", None), "paris": ("FR", "Paris"), "marseille": ("FR", "Marseille"),
    "spain": ("ES", None), "madrid": ("ES", "Madrid"), "aragon": ("ES", "Aragón"),
    "sweden": ("SE", None), "norway": ("NO", None), "finland": ("FI", None), "denmark": ("DK", None),
    "canada": ("CA", None), "quebec": ("CA", "Quebec"), "alberta": ("CA", "Alberta"), "toronto": ("CA", "Toronto"),
    "australia": ("AU", None), "sydney": ("AU", "Sydney"), "melbourne": ("AU", "Melbourne"),
    "singapore": ("SG", "Singapore"), "malaysia": ("MY", None), "johor": ("MY", "Johor"),
    "japan": ("JP", None), "tokyo": ("JP", "Tokyo"), "india": ("IN", None), "mumbai": ("IN", "Mumbai"),
    "brazil": ("BR", None), "chile": ("CL", "Santiago"), "uruguay": ("UY", None), "mexico": ("MX", None),
    "querétaro": ("MX", "Querétaro"), "queretaro": ("MX", "Querétaro"),
    "europe": ("EU", None),
}


def _make_id(prefix: str, key: str) -> str:
    return f"{prefix}-{hashlib.sha1(key.encode('utf-8')).hexdigest()[:12]}"


def _iso_from_epoch(ts: Any) -> str | None:
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        return None


def _parse_rfc2822_date(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return email.utils.parsedate_to_datetime(raw).strftime("%Y-%m-%d")
    except Exception:
        return None


def _infer_location(text: str, default_country: str = "US", default_state: str | None = None) -> tuple[str, str | None, str | None]:
    lower = text.lower()
    for kw, (cc, city) in GLOBAL_KEYWORDS_TO_COUNTRY.items():
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            return cc, None, city
    for city_kw, st in CITY_TO_STATE.items():
        if re.search(rf"\b{re.escape(city_kw)}\b", lower):
            return "US", st, city_kw.title() if len(city_kw) > 3 else None
    masked = _NON_WA_STATE_RE.sub(" ", lower)
    for code, name in _US_STATES_BY_LENGTH:
        target = masked if code == "WA" else lower
        if re.search(rf"\b{re.escape(name.lower())}\b", target):
            return "US", code, None
    return default_country, default_state, None


def _all_subreddit_targets() -> list[tuple[str, str, str | None, str | None]]:
    """Return (subreddit, country, us_state, city_hint)."""
    targets: list[tuple[str, str, str | None, str | None]] = []
    for sub, state, city in STATE_SUBREDDITS:
        targets.append((sub, "US", None if state == "US" else state, city))
    for sub, country, city in GLOBAL_SUBREDDITS:
        targets.append((sub, country, None, city))
    return targets


def _collect_reddit_oauth(limit_per_sub: int = 8) -> list[dict[str, Any]]:
    client_id = os.environ.get("REDDIT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return []

    ua = os.environ.get("REDDIT_USER_AGENT", USER_AGENT)
    try:
        with requests.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(client_id, client_secret),
            data={"grant_type": "client_credentials"},
            headers={"User-Agent": ua},
            timeout=15,
            stream=True,
            allow_redirects=False,
        ) as auth_resp:
            if auth_resp.status_code != 200:
                logger.warning("Reddit OAuth auth returned HTTP %s", auth_resp.status_code)
                return []
            auth_bytes = read_bounded_bytes(auth_resp, MAX_OAUTH_TOKEN_BYTES)
            if auth_bytes is None:
                logger.warning("Reddit OAuth auth response exceeded %d bytes", MAX_OAUTH_TOKEN_BYTES)
                return []
            auth_payload = json.loads(auth_bytes.decode("utf-8"))
        token = auth_payload.get("access_token") if isinstance(auth_payload, dict) else None
        if not token:
            return []
    except Exception as exc:
        logger.warning("Reddit OAuth auth failed: %s", _redact_text(str(exc)))
        return []

    items: list[dict[str, Any]] = []
    headers = {"Authorization": f"bearer {token}", "User-Agent": ua}
    for sub, country, state, city in _all_subreddit_targets():
        try:
            with requests.get(
                f"https://oauth.reddit.com/r/{sub}/search",
                params={"q": '"data center" OR "data centre"', "restrict_sr": "1", "sort": "new", "limit": limit_per_sub},
                headers=headers,
                timeout=15,
                stream=True,
                allow_redirects=False,
            ) as resp:
                if resp.status_code != 200:
                    continue
                body_bytes = read_bounded_bytes(resp, MAX_RESPONSE_BYTES)
                if body_bytes is None:
                    logger.warning("Reddit OAuth response exceeded %d bytes for r/%s", MAX_RESPONSE_BYTES, sub)
                    continue
                payload = json.loads(body_bytes.decode("utf-8"))
            for child in (payload.get("data") or {}).get("children", []):
                post = child.get("data") or {}
                title = (post.get("title") or "").strip()
                body = (post.get("selftext") or "")[:400].strip()
                if not title or not DC_RELEVANCE_RE.search(f"{title} {body}"):
                    continue
                score, label, topics = classify_text(title, body)
                lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35)) if (country == "US" and state) else (None, None)
                permalink = str(post.get("permalink") or "")
                oauth_url = (
                    sanitize_http_url(f"https://www.reddit.com{permalink}")
                    if permalink.startswith("/")
                    else None
                ) or f"https://www.reddit.com/r/{sub}"
                items.append({
                    "id": _make_id("reddit", str(post.get("id") or title)),
                    "source_type": "reddit",
                    "source_name": f"r/{sub}",
                    "title": title[:220],
                    "snippet": body[:320] if body else None,
                    "url": oauth_url,
                    "published_at": _iso_from_epoch(post.get("created_utc")),
                    "country": country,
                    "state": state,
                    "city_or_county": city,
                    "lat": lat,
                    "lng": lng,
                    "engagement": int(post.get("score") or 0) + int(post.get("num_comments") or 0),
                    "sentiment_score": score,
                    "sentiment_label": label,
                    "topics": topics,
                })
        except Exception as exc:
            logger.debug("Reddit OAuth error for r/%s: %s", sub, _redact_text(str(exc)))
    logger.info("Collected %d global Reddit posts via OAuth API", len(items))
    return items


def _collect_arctic_shift(*, refresh: bool = False, limit_per_sub: int = 8) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    consecutive_failures = 0
    # Rolling 90-day title-search window avoids Arctic Shift full-text Postgres timeouts
    after_date = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")

    for sub, country, state, city in _all_subreddit_targets():
        cache_key = f"arctic_reddit_{sub}"
        is_cached = (not refresh) and _cache_path(cache_key, suffix=".json").exists()
        if not is_cached and consecutive_failures >= 10:
            continue

        if sub.lower() == "datacenter":
            # Dedicated data-center subreddit: fetch recent posts directly (fast indexed scan)
            url = f"{ARCTIC_SHIFT_SEARCH_URL}?subreddit={quote_plus(sub)}&limit=30&sort=desc"
        else:
            query_term = "data centre" if country in ("IE", "GB", "AU", "SG") else "data center"
            url = (
                f"{ARCTIC_SHIFT_SEARCH_URL}?subreddit={quote_plus(sub)}"
                f"&title={quote_plus(query_term)}&after={after_date}&limit={limit_per_sub}&sort=desc"
            )
        payload = fetch_json(
            url,
            cache_key,
            refresh=refresh,
            max_age_hours=72,
            timeout=15,
            retries=3,
            retry_statuses=(422, 429, 500, 502, 503, 504),
            backoff_base=2.0,
        )
        if not payload or not isinstance(payload.get("data"), list):
            if not is_cached:
                consecutive_failures += 1
                time.sleep(1.2)
            continue

        consecutive_failures = 0
        for post in payload["data"]:
            title = str(post.get("title") or "").strip()
            body = str(post.get("selftext") or "").strip()
            if body in ("[removed]", "[deleted]"):
                body = ""
            if not title or not DC_RELEVANCE_RE.search(f"{title} {body}"):
                continue
            permalink = str(post.get("permalink") or "")
            raw_post_url = (
                f"https://www.reddit.com{permalink}"
                if permalink.startswith("/")
                else str(post.get("url") or f"https://www.reddit.com/r/{sub}")
            )
            post_url = sanitize_http_url(raw_post_url) or f"https://www.reddit.com/r/{sub}"
            if post_url in seen_urls:
                continue
            seen_urls.add(post_url)

            item_country, item_state, item_city = (
                _infer_location(f"{title} {body[:250]}", default_country=country, default_state=state)
                if sub.lower() == "datacenter"
                else (country, state, city)
            )
            score, label, topics = classify_text(title, body[:500])
            lat, lng = (
                STATE_CENTROIDS.get(item_state, (39.5, -98.35))
                if (item_country == "US" and item_state)
                else (None, None)
            )
            engagement = max(0, int(post.get("score") or 0)) + max(0, int(post.get("num_comments") or 0))

            items.append({
                "id": _make_id("reddit", str(post.get("id") or post_url)),
                "source_type": "reddit",
                "source_name": f"r/{post.get('subreddit') or sub}",
                "title": title[:220],
                "snippet": body[:320] if body else None,
                "url": post_url,
                "published_at": _iso_from_epoch(post.get("created_utc")),
                "country": item_country,
                "state": item_state,
                "city_or_county": item_city,
                "lat": lat,
                "lng": lng,
                "engagement": engagement,
                "sentiment_score": score,
                "sentiment_label": label,
                "topics": topics,
            })
        if not is_cached:
            time.sleep(0.9)

    logger.info("Collected %d global Reddit discussions via Arctic Shift archive", len(items))
    return items


def _collect_indexed_reddit_rss(*, refresh: bool = False) -> list[dict[str, Any]]:
    queries: list[tuple[str, str]] = [
        ('site:reddit.com "data center" electricity', "US"),
        ('site:reddit.com "data center" moratorium', "US"),
        ('site:reddit.com "data center" water', "US"),
        ('site:reddit.com "data center" noise', "US"),
        ('site:reddit.com "data centre" Ireland', "IE"),
        ('site:reddit.com "data centre" UK', "GB"),
        ('site:reddit.com "data center" Europe', "EU"),
        ('site:reddit.com "data center" Canada', "CA"),
        ('site:reddit.com "data center" Australia', "AU"),
        ('site:reddit.com "data center" Malaysia', "MY"),
    ]
    items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for idx, (q, default_country) in enumerate(queries):
        url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=en-US&gl=US&ceid=US:en"
        xml_text = fetch_text(url, f"gnews_reddit_g_{idx}", refresh=refresh, max_age_hours=24, timeout=15, suffix=".xml")
        if not xml_text:
            continue
        try:
            root = safe_parse_xml(xml_text)
        except ET.ParseError:
            continue

        for elem in root.findall(".//item")[:25]:
            raw_title = (elem.findtext("title") or "").strip()
            link = sanitize_http_url(elem.findtext("link"))
            pub_date = _parse_rfc2822_date(elem.findtext("pubDate"))
            if not raw_title or not link:
                continue
            title = re.sub(r"\s*[-–—]\s*Reddit\s*$", "", raw_title, flags=re.I).strip()
            if not DC_RELEVANCE_RE.search(title):
                continue
            key = re.sub(r"\W+", "", title.lower())[:55]
            if key in seen_titles:
                continue
            seen_titles.add(key)

            country, state, city = _infer_location(title, default_country=default_country)
            score, label, topics = classify_text(title)
            lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35)) if (country == "US" and state) else (None, None)

            items.append({
                "id": _make_id("reddit-rss", key),
                "source_type": "reddit",
                "source_name": f"Reddit ({state or country})",
                "title": title[:220],
                "snippet": None,
                "url": link,
                "published_at": pub_date,
                "country": country,
                "state": state,
                "city_or_county": city,
                "lat": lat,
                "lng": lng,
                "engagement": 18,
                "sentiment_score": score,
                "sentiment_label": label,
                "topics": topics,
            })

    logger.info("Collected %d indexed global Reddit discussions via RSS", len(items))
    return items


def collect_reddit_discussions(*, refresh: bool = False) -> list[dict[str, Any]]:
    oauth_items = _collect_reddit_oauth()
    if oauth_items:
        return oauth_items

    arctic_items = _collect_arctic_shift(refresh=refresh)
    rss_items = _collect_indexed_reddit_rss(refresh=refresh)

    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in arctic_items + rss_items:
        key = re.sub(r"\W+", "", item["title"].lower())[:55]
        if key not in seen:
            seen.add(key)
            merged.append(item)
    return merged
