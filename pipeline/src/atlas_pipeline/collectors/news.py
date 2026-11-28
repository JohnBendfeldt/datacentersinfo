"""Google News RSS collector for balanced local & state data center sentiment coverage."""

from __future__ import annotations

import email.utils
import hashlib
import logging
import re
import time
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote_plus

from ..config import STATE_CENTROIDS, US_STATES
from ..sentiment import classify_text
from .http_cache import fetch_text

logger = logging.getLogger(__name__)

# Targeted balanced queries across major U.S. data center states (both resistance & welcoming news)
NEWS_QUERIES: list[tuple[str, str]] = [
    ('"data center" Virginia (moratorium OR approved OR tax OR electricity OR Loudoun)', "VA"),
    ('"data center" Texas (moratorium OR approved OR ERCOT OR water OR Stargate)', "TX"),
    ('"data center" Georgia (moratorium OR approved OR power OR county)', "GA"),
    ('"data center" Ohio (moratorium OR approved OR tax OR ballot OR Columbus)', "OH"),
    ('"data center" Indiana (approved OR opposition OR water OR New Carlisle)', "IN"),
    ('"data center" Pennsylvania (rezoning OR approved OR nuclear OR township)', "PA"),
    ('"data center" Arizona (water OR approved OR moratorium OR Phoenix OR Tucson)', "AZ"),
    ('"data center" Wisconsin (Mount Pleasant OR moratorium OR noise OR Microsoft)', "WI"),
    ('"data center" New Jersey (ban OR moratorium OR Fair Share OR approved)', "NJ"),
    ('"data center" New York (moratorium OR approved OR energy OR Hochul)', "NY"),
    ('"data center" Maryland (moratorium OR ratepayer OR PJM OR county)', "MD"),
    ('"data center" Tennessee (Memphis OR xAI OR moratorium OR Knoxville)', "TN"),
    ('"data center" Louisiana (Meta OR Hyperion OR jobs OR tax OR Richland)', "LA"),
    ('"data center" Iowa (approved OR Google OR Meta OR wind OR tax)', "IA"),
    ('"data center" Wyoming (Cheyenne OR approved OR framework OR power)', "WY"),
    ('"data center" West Virginia (approved OR microgrid OR jobs OR Nscale)', "WV"),
    ('"data center" North Carolina (moratorium OR water OR Duke Energy OR approved)', "NC"),
    ('"data center" Oregon (tax break OR approved OR Hillsboro OR Boardman)', "OR"),
    ('"data center" Utah (moratorium OR water OR Eagle Mountain OR approved)', "UT"),
    ('"data center" Michigan (tax exemption OR opposition OR jobs OR approved)', "MI"),
    ('"data center" Minnesota (moratorium OR approved OR water OR county)', "MN"),
    ('"data center" North Dakota (approved OR Applied Digital OR jobs OR tax)', "ND"),
    ('"data center" Nebraska (approved OR Google OR Omaha OR county)', "NE"),
    ('"data center" California (moratorium OR power OR water OR Silicon Valley)', "CA"),
]


def _parse_rfc2822_date(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return None


def _clean_headline(raw_title: str) -> tuple[str, str]:
    """Google News RSS titles typically end with ' - Publisher Name'."""
    parts = raw_title.rsplit(" - ", 1)
    if len(parts) == 2 and len(parts[1]) < 65:
        return parts[0].strip(), parts[1].strip()
    return raw_title.strip(), "Local News"


def _infer_state_from_text(text: str, fallback: str) -> str:
    lower = text.lower()
    for code, name in US_STATES.items():
        if re.search(rf"\b{re.escape(name.lower())}\b", lower):
            return code
    return fallback


def collect_local_news(*, refresh: bool = False, max_per_query: int = 8) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for idx, (query, default_state) in enumerate(NEWS_QUERIES):
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
        xml_text = fetch_text(
            url,
            f"gnews_{default_state.lower()}_{idx}",
            refresh=refresh,
            max_age_hours=24,
            timeout=18,
            suffix=".xml",
        )
        if not xml_text:
            continue
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            continue

        count = 0
        for elem in root.findall(".//item"):
            if count >= max_per_query:
                break
            raw_title = (elem.findtext("title") or "").strip()
            link = (elem.findtext("link") or "").strip()
            pub_date = _parse_rfc2822_date(elem.findtext("pubDate"))
            if not raw_title or not link:
                continue
            title, publisher = _clean_headline(raw_title)
            norm_key = re.sub(r"\W+", "", title.lower())[:60]
            if norm_key in seen_titles:
                continue
            seen_titles.add(norm_key)

            state = _infer_state_from_text(title, default_state)
            score, label, topics = classify_text(title)
            lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35))

            items.append({
                "id": f"news-{hashlib.sha1(link.encode('utf-8')).hexdigest()[:12]}",
                "source_type": "news",
                "source_name": publisher[:80],
                "title": title[:220],
                "snippet": None,
                "url": link,
                "published_at": pub_date,
                "state": state,
                "city_or_county": None,
                "lat": lat,
                "lng": lng,
                "engagement": 25,
                "sentiment_score": score,
                "sentiment_label": label,
                "topics": topics,
            })
            count += 1
        if refresh:
            time.sleep(0.1)

    logger.info("Collected %d local/state news items across %d U.S. markets", len(items), len(NEWS_QUERIES))
    return items
