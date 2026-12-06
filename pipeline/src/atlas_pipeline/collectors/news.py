"""Google News RSS collector for balanced U.S. and global data center sentiment coverage."""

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
from ..normalize import sanitize_http_url
from ..sentiment import classify_text
from .http_cache import fetch_text, safe_parse_xml

logger = logging.getLogger(__name__)

# (query, iso2_country, us_state_or_None)
NEWS_QUERIES: list[tuple[str, str, str | None]] = [
    # Major U.S. markets
    ('"data center" Virginia (moratorium OR approved OR tax OR electricity OR Loudoun)', "US", "VA"),
    ('"data center" Texas (moratorium OR approved OR ERCOT OR water OR Stargate)', "US", "TX"),
    ('"data center" Georgia (moratorium OR approved OR power OR county)', "US", "GA"),
    ('"data center" Ohio (moratorium OR approved OR tax OR ballot OR Columbus)', "US", "OH"),
    ('"data center" Indiana (approved OR opposition OR water OR New Carlisle)', "US", "IN"),
    ('"data center" Pennsylvania (rezoning OR approved OR nuclear OR township)', "US", "PA"),
    ('"data center" Arizona (water OR approved OR moratorium OR Phoenix OR Tucson)', "US", "AZ"),
    ('"data center" Wisconsin (Mount Pleasant OR moratorium OR noise OR Microsoft)', "US", "WI"),
    ('"data center" New Jersey (ban OR moratorium OR Fair Share OR approved)', "US", "NJ"),
    ('"data center" New York (moratorium OR approved OR energy OR Hochul)', "US", "NY"),
    ('"data center" Maryland (moratorium OR ratepayer OR PJM OR county)', "US", "MD"),
    ('"data center" Tennessee (Memphis OR xAI OR moratorium OR Knoxville)', "US", "TN"),
    ('"data center" Louisiana (Meta OR Hyperion OR jobs OR tax OR Richland)', "US", "LA"),
    ('"data center" Iowa (approved OR Google OR Meta OR wind OR tax)', "US", "IA"),
    ('"data center" Wyoming (Cheyenne OR approved OR framework OR power)', "US", "WY"),
    ('"data center" West Virginia (approved OR microgrid OR jobs OR Nscale)', "US", "WV"),
    ('"data center" North Carolina (moratorium OR water OR Duke Energy OR approved)', "US", "NC"),
    ('"data center" Oregon (tax break OR approved OR Hillsboro OR Boardman)', "US", "OR"),
    ('"data center" Utah (moratorium OR water OR Eagle Mountain OR approved)', "US", "UT"),
    ('"data center" Michigan (tax exemption OR opposition OR jobs OR approved)', "US", "MI"),
    ('"data center" Minnesota (moratorium OR approved OR water OR county)', "US", "MN"),
    ('"data center" California (moratorium OR power OR water OR Silicon Valley)', "US", "CA"),
    # Major Global markets
    ('"data centre" OR "data center" Ireland Dublin (moratorium OR EirGrid OR protest OR approved)', "IE", None),
    ('"data centre" OR "data center" UK Britain (approved OR Green Belt OR AI Growth Zone OR protest)', "GB", None),
    ('"data center" Netherlands (moratorium OR ban OR grid OR Amsterdam OR Zeewolde)', "NL", None),
    ('"data center" Germany Frankfurt (EnEfG OR energy OR approved OR protest)', "DE", None),
    ('"data center" France (Paris OR Marseille OR nuclear OR AI OR protest)', "FR", None),
    ('"data center" Spain (Aragon OR Madrid OR water OR AWS OR protest)', "ES", None),
    ('"data center" Canada (Quebec OR Alberta OR AI OR hydro OR approved)', "CA", None),
    ('"data center" Australia (Sydney OR Melbourne OR water OR grid OR approved)', "AU", None),
    ('"data center" Singapore (Green OR roadmap OR capacity OR approved)', "SG", None),
    ('"data center" Malaysia Johor (water OR power OR AI OR approved)', "MY", None),
    ('"data center" Japan (Tokyo OR Hokkaido OR AI OR subsidy OR approved)', "JP", None),
    ('"data center" India (Mumbai OR Chennai OR AI OR investment OR approved)', "IN", None),
    ('"data center" Brazil (Sao Paulo OR renewable OR investment OR ReData)', "BR", None),
    ('"data center" Chile OR Uruguay (water OR Google OR Cerrillos OR protest)', "CL", None),
    ('"data center" Mexico Queretaro (water OR power OR Microsoft OR protest)', "MX", None),
    ('"data center" UAE OR "Saudi Arabia" (Stargate OR Abu Dhabi OR AI OR campus)', "AE", None),
    ('"data center" Sweden OR Norway OR Finland (energy OR tax OR green OR approved)', "SE", None),
    ('"data center" "South Korea" (Seoul OR power OR protest OR AI)', "KR", None),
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
    parts = raw_title.rsplit(" - ", 1)
    if len(parts) == 2 and len(parts[1]) < 65:
        return parts[0].strip(), parts[1].strip()
    return raw_title.strip(), "News"


def _infer_us_state(text: str, fallback: str | None) -> str | None:
    lower = text.lower()
    for code, name in US_STATES.items():
        if re.search(rf"\b{re.escape(name.lower())}\b", lower):
            return code
    return fallback


def collect_local_news(*, refresh: bool = False, max_per_query: int = 7) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for idx, (query, country, default_state) in enumerate(NEWS_QUERIES):
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
        cache_tag = f"gnews_global_{country.lower()}_{(default_state or 'nat').lower()}_{idx}"
        xml_text = fetch_text(
            url,
            cache_tag,
            refresh=refresh,
            max_age_hours=24,
            timeout=16,
            suffix=".xml",
        )
        if not xml_text:
            continue
        try:
            root = safe_parse_xml(xml_text)
        except ET.ParseError:
            continue

        count = 0
        for elem in root.findall(".//item"):
            if count >= max_per_query:
                break
            raw_title = (elem.findtext("title") or "").strip()
            link = sanitize_http_url(elem.findtext("link"))
            pub_date = _parse_rfc2822_date(elem.findtext("pubDate"))
            if not raw_title or not link:
                continue
            title, publisher = _clean_headline(raw_title)
            norm_key = re.sub(r"\W+", "", title.lower())[:60]
            if norm_key in seen_titles:
                continue
            seen_titles.add(norm_key)

            state = _infer_us_state(title, default_state) if country == "US" else None
            score, label, topics = classify_text(title)
            lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35)) if (country == "US" and state) else (None, None)

            items.append({
                "id": f"news-{hashlib.sha1(link.encode('utf-8')).hexdigest()[:12]}",
                "source_type": "news",
                "source_name": publisher[:80],
                "title": title[:220],
                "snippet": None,
                "url": link,
                "published_at": pub_date,
                "country": country,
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

    logger.info("Collected %d U.S. & global news items across %d markets", len(items), len(NEWS_QUERIES))
    return items
