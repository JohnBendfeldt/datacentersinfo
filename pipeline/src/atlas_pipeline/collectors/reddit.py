"""Multi-strategy Reddit collector for local community discussions, complaints & activism.

Supports:
1. Official Reddit OAuth API when REDDIT_CLIENT_ID + REDDIT_CLIENT_SECRET are set.
2. Public Arctic Shift Reddit archive API (with date bounding & polite circuit breaker).
3. Indexed Reddit RSS search across data center complaint & economic topics.
"""

from __future__ import annotations

import email.utils
import hashlib
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus

import requests

from ..config import STATE_CENTROIDS, STATE_SUBREDDITS, US_STATES, USER_AGENT
from ..sentiment import classify_text
from .http_cache import _cache_path, fetch_json, fetch_text

logger = logging.getLogger(__name__)

ARCTIC_SHIFT_SEARCH_URL = "https://arctic-shift.photon-reddit.com/api/posts/search"
DC_RELEVANCE_RE = re.compile(
    r"\b(data\s*centers?|hyperscale|server\s*farm|stargate|colossus|digital\s*gateway)\b",
    re.I,
)

# City/region keywords to infer US state from general Reddit thread titles
CITY_TO_STATE: dict[str, str] = {
    "loudoun": "VA", "ashburn": "VA", "prince william": "VA", "northern virginia": "VA", "nova": "VA", "henrico": "VA",
    "dallas": "TX", "abilene": "TX", "ercot": "TX", "austin": "TX", "san antonio": "TX", "brownsville": "TX",
    "atlanta": "GA", "fayetteville": "GA", "coweta": "GA", "dekalb": "GA",
    "columbus": "OH", "new albany": "OH", "aep ohio": "OH", "cleveland": "OH",
    "new carlisle": "IN", "indianapolis": "IN", "fort wayne": "IN",
    "pittsburgh": "PA", "dlc": "PA", "duquesne": "PA", "philadelphia": "PA", "allentown": "PA", "montour": "PA",
    "phoenix": "AZ", "tucson": "AZ", "goodyear": "AZ", "mesa": "AZ", "maricopa": "AZ",
    "mount pleasant": "WI", "milwaukee": "WI", "dane county": "WI", "madison": "WI",
    "memphis": "TN", "knoxville": "TN", "nashville": "TN", "tva": "TN",
    "council bluffs": "IA", "des moines": "IA", "cedar rapids": "IA",
    "hillsboro": "OR", "boardman": "OR", "portland": "OR",
    "salt lake": "UT", "eagle mountain": "UT", "tooele": "UT",
    "cheyenne": "WY", "reno": "NV", "las vegas": "NV", "omaha": "NE",
    "charlotte": "NC", "raleigh": "NC", "duke energy": "NC",
    "seattle": "WA", "spokane": "WA", "quincy": "WA",
    "pjm": "VA", "dominion": "VA", "comed": "IL", "chicago": "IL",
    "silicon valley": "CA", "santa clara": "CA", "imperial county": "CA",
    "richland parish": "LA", "baton rouge": "LA", "minneapolis": "MN", "detroit": "MI",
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


def _infer_state_and_city(text: str, default_state: str = "US") -> tuple[str, str | None]:
    lower = text.lower()
    for city_kw, st in CITY_TO_STATE.items():
        if re.search(rf"\b{re.escape(city_kw)}\b", lower):
            return st, city_kw.title() if len(city_kw) > 3 else None
    for code, name in US_STATES.items():
        if re.search(rf"\b{re.escape(name.lower())}\b", lower):
            return code, None
    return default_state, None


def _collect_reddit_oauth(limit_per_sub: int = 8) -> list[dict[str, Any]]:
    client_id = os.environ.get("REDDIT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return []

    ua = os.environ.get("REDDIT_USER_AGENT", USER_AGENT)
    try:
        auth_resp = requests.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(client_id, client_secret),
            data={"grant_type": "client_credentials"},
            headers={"User-Agent": ua},
            timeout=15,
        )
        token = auth_resp.json().get("access_token")
        if not token:
            return []
    except Exception as exc:
        logger.warning("Reddit OAuth auth failed: %s", exc)
        return []

    items: list[dict[str, Any]] = []
    headers = {"Authorization": f"bearer {token}", "User-Agent": ua}
    for sub, state, city in STATE_SUBREDDITS:
        try:
            resp = requests.get(
                f"https://oauth.reddit.com/r/{sub}/search",
                params={"q": '"data center"', "restrict_sr": "1", "sort": "new", "limit": limit_per_sub},
                headers=headers,
                timeout=15,
            )
            if resp.status_code != 200:
                continue
            for child in resp.json().get("data", {}).get("children", []):
                post = child.get("data") or {}
                title = (post.get("title") or "").strip()
                body = (post.get("selftext") or "")[:400].strip()
                if not title or not DC_RELEVANCE_RE.search(f"{title} {body}"):
                    continue
                score, label, topics = classify_text(title, body)
                lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35))
                items.append({
                    "id": _make_id("reddit", str(post.get("id") or title)),
                    "source_type": "reddit",
                    "source_name": f"r/{sub}",
                    "title": title[:220],
                    "snippet": body[:320] if body else None,
                    "url": f"https://www.reddit.com{post.get('permalink', '')}",
                    "published_at": _iso_from_epoch(post.get("created_utc")),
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
            logger.debug("Reddit OAuth error for r/%s: %s", sub, exc)
    logger.info("Collected %d Reddit posts via official OAuth API", len(items))
    return items


def _collect_arctic_shift(*, refresh: bool = False, limit_per_sub: int = 8) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    consecutive_failures = 0

    for sub, state, city in STATE_SUBREDDITS:
        cache_key = f"arctic_reddit_{sub}"
        is_cached = (not refresh) and _cache_path(cache_key, suffix=".json").exists()
        if not is_cached and consecutive_failures >= 3:
            # Respect upstream rate limit / circuit break for remaining uncached subreddits
            continue

        url = (
            f"{ARCTIC_SHIFT_SEARCH_URL}?subreddit={quote_plus(sub)}"
            f"&query={quote_plus('data center')}&after=2025-01-01&limit={limit_per_sub}"
        )
        payload = fetch_json(url, cache_key, refresh=refresh, max_age_hours=72, timeout=12)
        if not payload or not isinstance(payload.get("data"), list):
            if not is_cached:
                consecutive_failures += 1
            continue

        consecutive_failures = 0
        for post in payload["data"]:
            title = str(post.get("title") or "").strip()
            body = str(post.get("selftext") or "").strip()
            if body in ("[removed]", "[deleted]"):
                body = ""
            if not title or not DC_RELEVANCE_RE.search(f"{title} {body}"):
                continue
            permalink = post.get("permalink") or ""
            post_url = (
                f"https://www.reddit.com{permalink}"
                if permalink.startswith("/")
                else (post.get("url") or f"https://www.reddit.com/r/{sub}")
            )
            if post_url in seen_urls:
                continue
            seen_urls.add(post_url)

            score, label, topics = classify_text(title, body[:500])
            lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35))
            engagement = max(0, int(post.get("score") or 0)) + max(0, int(post.get("num_comments") or 0))

            items.append({
                "id": _make_id("reddit", str(post.get("id") or post_url)),
                "source_type": "reddit",
                "source_name": f"r/{post.get('subreddit') or sub}",
                "title": title[:220],
                "snippet": body[:320] if body else None,
                "url": post_url,
                "published_at": _iso_from_epoch(post.get("created_utc")),
                "state": state,
                "city_or_county": city,
                "lat": lat,
                "lng": lng,
                "engagement": engagement,
                "sentiment_score": score,
                "sentiment_label": label,
                "topics": topics,
            })
        if not is_cached:
            time.sleep(0.6)

    logger.info("Collected %d Reddit discussions via Arctic Shift archive", len(items))
    return items


def _collect_indexed_reddit_rss(*, refresh: bool = False) -> list[dict[str, Any]]:
    queries = [
        'site:reddit.com "data center" electricity',
        'site:reddit.com "data center" moratorium',
        'site:reddit.com "data center" water',
        'site:reddit.com "data center" noise',
        'site:reddit.com "data center" Virginia',
        'site:reddit.com "data center" Ohio',
        'site:reddit.com "data center" Texas',
    ]
    items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for idx, q in enumerate(queries):
        url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=en-US&gl=US&ceid=US:en"
        xml_text = fetch_text(url, f"gnews_reddit_v3_{idx}", refresh=refresh, max_age_hours=24, timeout=15, suffix=".xml")
        if not xml_text:
            continue
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            continue

        for elem in root.findall(".//item")[:35]:
            raw_title = (elem.findtext("title") or "").strip()
            link = (elem.findtext("link") or "").strip()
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

            state, city = _infer_state_and_city(title, default_state="US")
            score, label, topics = classify_text(title)
            lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35))

            items.append({
                "id": _make_id("reddit-rss", key),
                "source_type": "reddit",
                "source_name": f"Reddit ({state})" if state != "US" else "Reddit (US)",
                "title": title[:220],
                "snippet": None,
                "url": link,
                "published_at": pub_date,
                "state": state,
                "city_or_county": city,
                "lat": lat,
                "lng": lng,
                "engagement": 18,
                "sentiment_score": score,
                "sentiment_label": label,
                "topics": topics,
            })

    logger.info("Collected %d indexed Reddit discussions via RSS", len(items))
    return items


def collect_reddit_discussions(*, refresh: bool = False) -> list[dict[str, Any]]:
    oauth_items = _collect_reddit_oauth()
    if oauth_items:
        return oauth_items

    arctic_items = _collect_arctic_shift(refresh=refresh)
    rss_items = _collect_indexed_reddit_rss(refresh=refresh)

    # Deduplicate by normalized title across Arctic Shift + RSS
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in arctic_items + rss_items:
        key = re.sub(r"\W+", "", item["title"].lower())[:55]
        if key not in seen:
            seen.add(key)
            merged.append(item)
    return merged
