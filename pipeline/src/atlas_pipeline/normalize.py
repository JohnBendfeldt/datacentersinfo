"""Global normalization, validation, Haversine math, and spatial deduplication."""

from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from .config import (
    DEDUP_EXACT_SITE_RADIUS_MILES,
    DEDUP_SAME_NAME_RADIUS_MILES,
    STATE_CENTROIDS,
    STATE_NAME_TO_CODE,
    US_STATES,
)
from .countries import get_country_info, is_coord_in_country, normalize_country

EARTH_RADIUS_MILES = 3958.7613
DEDUP_LANDMARK_RADIUS_MILES = 3.0

# Max plausible distance (miles) from a US state's geographic centroid to catch bad upstream geocodes
LARGE_STATE_MAX_MILES: dict[str, float] = {
    "AK": 1100.0, "TX": 560.0, "CA": 520.0, "MT": 450.0, "NM": 380.0,
    "AZ": 360.0, "NV": 380.0, "CO": 360.0, "OR": 340.0, "WY": 340.0,
    "MI": 420.0, "MN": 380.0, "FL": 460.0, "HI": 360.0, "ID": 400.0,
    "NY": 340.0, "WA": 320.0, "VA": 320.0, "NC": 340.0, "PA": 290.0,
    "DC": 10.0, "RI": 65.0, "DE": 85.0, "CT": 110.0, "NJ": 140.0,
    "MA": 160.0, "MD": 160.0, "NH": 150.0, "VT": 140.0,
}

HUB_CITY_TO_US_STATE: dict[str, str] = {
    "ashburn": "VA", "sterling": "VA", "manassas": "VA", "chantilly": "VA",
    "herndon": "VA", "reston": "VA", "leesburg": "VA", "gainesville": "VA",
    "boardman": "OR", "hillsboro": "OR", "prineville": "OR",
    "council bluffs": "IA", "cheyenne": "WY", "new albany": "OH", "new carlisle": "IN",
}

OPERATOR_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(amazon web services|aws|amazon data services|vadata)\b", re.I), "Amazon / AWS"),
    (re.compile(r"\b(microsoft|azure)\b", re.I), "Microsoft"),
    (re.compile(r"\b(google|alphabet)\b", re.I), "Google"),
    (re.compile(r"\b(meta|facebook)\b", re.I), "Meta"),
    (re.compile(r"\b(equinix)\b", re.I), "Equinix"),
    (re.compile(r"\b(digital realty|interxion|telx|teraco)\b", re.I), "Digital Realty"),
    (re.compile(r"\b(qts|quality technology services)\b", re.I), "QTS Data Centers"),
    (re.compile(r"\b(coresite)\b", re.I), "CoreSite"),
    (re.compile(r"\b(cyrusone)\b", re.I), "CyrusOne"),
    (re.compile(r"\b(vantage data centers?)\b", re.I), "Vantage Data Centers"),
    (re.compile(r"\b(switch)\b", re.I), "Switch"),
    (re.compile(r"\b(flexential)\b", re.I), "Flexential"),
    (re.compile(r"\b(tierpoint)\b", re.I), "TierPoint"),
    (re.compile(r"\b(databank)\b", re.I), "DataBank"),
    (re.compile(r"\b(oracle)\b", re.I), "Oracle"),
    (re.compile(r"\b(xai|spacex)\b", re.I), "xAI / SpaceX"),
    (re.compile(r"\b(compass datacenters?)\b", re.I), "Compass Datacenters"),
    (re.compile(r"\b(edgeconnex)\b", re.I), "EdgeConneX"),
    (re.compile(r"\b(aligned data centers?)\b", re.I), "Aligned Data Centers"),
    (re.compile(r"\b(cloudhq)\b", re.I), "CloudHQ"),
    (re.compile(r"\b(stack infrastructure)\b", re.I), "Stack Infrastructure"),
    (re.compile(r"\b(iron mountain)\b", re.I), "Iron Mountain"),
    (re.compile(r"\b(ntt|ragingwire|e-shelter|gyron)\b", re.I), "NTT Global Data Centers"),
    (re.compile(r"\b(applied digital)\b", re.I), "Applied Digital"),
    (re.compile(r"\b(coreweave)\b", re.I), "CoreWeave"),
    (re.compile(r"\b(crusoe)\b", re.I), "Crusoe"),
    (re.compile(r"\b(airtrunk)\b", re.I), "AirTrunk"),
    (re.compile(r"\b(scala data centers?)\b", re.I), "Scala Data Centers"),
    (re.compile(r"\b(telehouse|kddi)\b", re.I), "Telehouse / KDDI"),
    (re.compile(r"\b(global switch)\b", re.I), "Global Switch"),
    (re.compile(r"\b(nextdc)\b", re.I), "NEXTDC"),
    (re.compile(r"\b(st telemedia|stt gdc)\b", re.I), "ST Telemedia GDC"),
    (re.compile(r"\b(alibaba|aliyun)\b", re.I), "Alibaba Cloud"),
    (re.compile(r"\b(tencent)\b", re.I), "Tencent Cloud"),
    (re.compile(r"\b(ovhcloud|ovh)\b", re.I), "OVHcloud"),
    (re.compile(r"\b(hetzner)\b", re.I), "Hetzner"),
    (re.compile(r"\b(yotta)\b", re.I), "Yotta Data Services"),
]

HYPERSCALER_KEYWORDS = {
    "amazon / aws", "microsoft", "google", "meta", "oracle", "apple",
    "xai / spacex", "openai", "crusoe", "coreweave", "nscale",
    "qts data centers", "vantage data centers", "cloudhq", "compass datacenters",
    "aligned data centers", "stack infrastructure", "switch",
    "airtrunk", "scala data centers", "alibaba cloud", "tencent cloud",
    "st telemedia gdc", "yotta data services",
}


def normalize_state(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"\s+", " ", str(raw).strip())
    upper = cleaned.upper()
    if upper in US_STATES:
        return upper
    lower = cleaned.lower()
    if lower in STATE_NAME_TO_CODE:
        return STATE_NAME_TO_CODE[lower]
    m = re.search(r"\b([A-Z]{2})\b", cleaned)
    if m and m.group(1) in US_STATES:
        return m.group(1)
    for name, code in STATE_NAME_TO_CODE.items():
        if name in lower:
            return code
    return None


def infer_state_from_zip(text: str | None, *, is_zip_field: bool = False) -> str | None:
    """Resolve authoritative US state from 5-digit USPS ZIP code for metro-border disambiguation."""
    if not text:
        return None
    cleaned = str(text).strip()
    if is_zip_field:
        m = re.match(r"^(\d{5})(?:-\d{4})?$", cleaned)
        zip_str = m.group(1) if m else None
    else:
        matches = [m for m in re.finditer(r"(?<=\s)(\d{5})(?:-\d{4})?(?=\s|,|$)", cleaned)]
        zip_str = matches[-1].group(1) if matches else None
    if not zip_str:
        return None
    z = int(zip_str)
    if 20000 <= z <= 20099 or 20200 <= z <= 20599:
        return "DC"
    if 20100 <= z <= 20199 or 22000 <= z <= 24699:
        return "VA"
    if 20600 <= z <= 21999:
        return "MD"
    if 7000 <= z <= 8999:
        return "NJ"
    if 10000 <= z <= 14999:
        return "NY"
    if 15000 <= z <= 19699:
        return "PA"
    return None


def infer_state_from_hub_city(city: str | None, address: str | None) -> str | None:
    hay = f" {city or ''} {address or ''} ".lower()
    for kw, st in HUB_CITY_TO_US_STATE.items():
        if re.search(rf"\b{re.escape(kw)}\b", hay):
            return st
    return None


def is_valid_coord(lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None:
        return False
    try:
        lat_f, lng_f = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    if math.isnan(lat_f) or math.isnan(lng_f):
        return False
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0):
        return False
    # Reject Null Island (0, 0) placeholder coordinates
    if abs(lat_f) < 0.01 and abs(lng_f) < 0.01:
        return False
    return True


def is_valid_us_coord(lat: float | None, lng: float | None) -> bool:
    if not is_valid_coord(lat, lng):
        return False
    lat_f, lng_f = float(lat), float(lng)  # type: ignore[arg-type]
    if 24.0 <= lat_f <= 49.5 and -125.5 <= lng_f <= -66.5:
        return True
    if 51.0 <= lat_f <= 71.8 and -179.5 <= lng_f <= -129.5:
        return True
    if 18.5 <= lat_f <= 22.8 and -161.0 <= lng_f <= -154.0:
        return True
    return False


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def is_coord_consistent_with_state(lat: float, lng: float, state: str) -> bool:
    centroid = STATE_CENTROIDS.get(state)
    if not centroid:
        return True
    max_miles = LARGE_STATE_MAX_MILES.get(state, 300.0)
    return haversine_miles(lat, lng, centroid[0], centroid[1]) <= max_miles


def normalize_operator(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"\s+", " ", str(raw).strip())
    if not cleaned or cleaned.lower() in {"unknown", "none", "null", "n/a", "unnamed"}:
        return None
    for pat, canonical in OPERATOR_ALIASES:
        if pat.search(cleaned):
            return canonical
    return cleaned[:100]


def clean_facility_name(
    name: str | None,
    operator: str | None,
    city: str | None,
    region_code: str,
) -> str:
    if name:
        cleaned = re.sub(r"\s+", " ", str(name).strip())
        if cleaned and cleaned.lower() not in {"data center", "datacenter", "unknown", "none", "unnamed"}:
            return cleaned[:140]
    parts = [p for p in [operator or "Data Center", city, region_code] if p]
    return " — ".join(parts)[:140]


def infer_facility_type(name: str, operator: str | None, power_mw: float | None, sqft: float | None) -> str:
    text = f"{name} {operator or ''}".lower()
    if any(k in text for k in ("bitcoin", "crypto", "mining", "riot", "marathon", "terawulf", "hut 8")):
        return "crypto"
    if (power_mw and power_mw >= 100) or (sqft and sqft >= 250000):
        return "hyperscale"
    if operator and operator.lower() in HYPERSCALER_KEYWORDS:
        return "hyperscale"
    if any(k in text for k in ("hyperscale", "campus", "stargate", "supercomputer", "ai data center", "supercluster")):
        return "hyperscale"
    if any(k in text for k in ("equinix", "digital realty", "coresite", "flexential", "tierpoint", "databank", "colocation", "colo", "carrier hotel", "telehouse", "interxion")):
        return "colocation"
    return "colocation"


def name_tokens(text: str) -> set[str]:
    stop = {"data", "center", "centre", "centers", "centres", "datacenter", "facility", "campus", "inc", "llc", "ltd", "gmbh", "corp", "the", "of", "and", "us", "usa"}
    toks = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
    return toks - stop


def make_stable_id(name: str, country: str, state: str | None, lat: float, lng: float) -> str:
    prefix = f"{country.lower()}-{state.lower()}" if (country == "US" and state) else country.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:34] or "facility"
    digest = hashlib.sha1(f"{country}:{state or ''}:{lat:.4f}:{lng:.4f}:{name.lower()}".encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug}-{digest}"


@dataclass
class RawFacility:
    source: str
    source_id: str
    name: str | None
    operator: str | None
    state: str | None
    lat: float | None
    lng: float | None
    country: str | None = "US"
    status: str = "operating"
    facility_type: str | None = None
    address: str | None = None
    city: str | None = None
    county: str | None = None
    zip_code: str | None = None
    power_mw: float | None = None
    sqft: float | None = None
    acreage: float | None = None
    investment_million_usd: float | None = None
    water_gpd: float | None = None
    jobs_promised: int | None = None
    website: str | None = None
    source_url: str | None = None
    priority: int = 50


@dataclass
class MergedFacility:
    id: str
    name: str
    operator: str | None
    status: str
    facility_type: str
    address: str | None
    city: str | None
    county: str | None
    state: str | None
    country: str
    country_name: str
    region: str
    zip_code: str | None
    lat: float
    lng: float
    power_mw: float | None = None
    sqft: float | None = None
    acreage: float | None = None
    investment_million_usd: float | None = None
    water_gpd: float | None = None
    jobs_promised: int | None = None
    website: str | None = None
    primary_source: str = ""
    sources: list[dict[str, Any]] = field(default_factory=list)
    _priority: int = 0
    _tokens: set[str] = field(default_factory=set)


STATUS_RANK = {
    "cancelled": 5,
    "under_construction": 4,
    "proposed": 3,
    "operating": 2,
    "unknown": 1,
}


def sanitize_http_url(raw: str | None) -> str | None:
    """Allow only valid http:// or https:// URLs with a hostname; reject javascript:/data: schemes, credentials, whitespace, and control chars."""
    if not raw or not isinstance(raw, str):
        return None
    if any(ord(ch) <= 0x1F or ord(ch) == 0x7F for ch in raw):
        return None
    cleaned = raw.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        return None
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return None
    return cleaned[:500]


def deduplicate_facilities(raw_items: list[RawFacility]) -> list[MergedFacility]:
    """Merge multi-source global facilities using a spatial grid index."""
    ordered = sorted(raw_items, key=lambda r: r.priority, reverse=True)
    merged: list[MergedFacility] = []
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)

    for raw in ordered:
        country = normalize_country(raw.country) or "US"
        if not is_valid_coord(raw.lat, raw.lng):
            continue
        lat = float(raw.lat)  # type: ignore[arg-type]
        lng = float(raw.lng)  # type: ignore[arg-type]

        state: str | None = None
        if country == "US":
            if not is_valid_us_coord(lat, lng):
                continue
            zip_state = (
                infer_state_from_zip(raw.zip_code, is_zip_field=True)
                or infer_state_from_zip(raw.address)
                or infer_state_from_hub_city(raw.city, raw.address)
            )
            state = zip_state or normalize_state(raw.state)
            if not state or not is_coord_consistent_with_state(lat, lng, state):
                continue
        else:
            if not is_coord_in_country(lat, lng, country):
                continue
            raw_st = (raw.state or "").strip()
            if re.search(r"(?:https?://|www\.|\.(?:com|net|org|io|ie|uk|de|fr)\b)", raw_st, re.I):
                raw_st = ""
            state = raw_st[:60] if raw_st else None

        clean_city = (raw.city or "").strip() or None
        if clean_city and re.search(
            r"(?:https?://|www\.|\.(?:com|net|org|io|ie|uk|de|fr)\b)", clean_city, re.I
        ):
            clean_city = None

        country_name, region = get_country_info(country)
        operator = normalize_operator(raw.operator)
        name = clean_facility_name(raw.name, operator, clean_city, state or country)
        toks = name_tokens(f"{name} {operator or ''}")

        cell_x = int(math.floor(lat / 0.02))
        cell_y = int(math.floor(lng / 0.02))

        match_idx: int | None = None
        best_dist = 999.0

        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                for idx in grid.get((cell_x + dx, cell_y + dy), ()):
                    cand = merged[idx]
                    if cand.country != country:
                        continue
                    if country == "US" and cand.state != state:
                        continue
                    is_landmark_cand = cand.primary_source == "landmark"
                    max_radius = DEDUP_LANDMARK_RADIUS_MILES if is_landmark_cand else DEDUP_SAME_NAME_RADIUS_MILES
                    dist = haversine_miles(lat, lng, cand.lat, cand.lng)
                    if dist > max_radius:
                        continue
                    overlap = len(toks & cand._tokens)
                    same_op = bool(operator and cand.operator and operator.lower() == cand.operator.lower())
                    is_match = (
                        dist <= DEDUP_EXACT_SITE_RADIUS_MILES
                        or (dist <= DEDUP_SAME_NAME_RADIUS_MILES and (overlap >= 2 or (same_op and overlap >= 1)))
                        or (is_landmark_cand and dist <= DEDUP_LANDMARK_RADIUS_MILES and (overlap >= 2 or (same_op and overlap >= 1)))
                    )
                    if is_match and dist < best_dist:
                        best_dist = dist
                        match_idx = idx

        src_entry = {
            "source": raw.source,
            "source_id": raw.source_id,
            "url": sanitize_http_url(raw.source_url) or "",
        }
        clean_website = sanitize_http_url(raw.website)

        clean_addr = (
            re.sub(r"\s*(?:https?://\S+|www\.\S+)", "", raw.address, flags=re.I).strip(" ,;-")
            if raw.address
            else None
        ) or None

        if match_idx is not None:
            target = merged[match_idx]
            if not any(s["source"] == raw.source for s in target.sources):
                target.sources.append(src_entry)
            if not target.operator and operator:
                target.operator = operator
            if not target.address and clean_addr:
                target.address = clean_addr
            if not target.city and clean_city:
                target.city = clean_city
            if not target.county and raw.county:
                target.county = raw.county.strip()
            if not target.state and state:
                target.state = state
            if not target.zip_code and raw.zip_code:
                target.zip_code = str(raw.zip_code).strip()[:12]
            if not target.website and clean_website:
                target.website = clean_website
            # Preserve curated landmark metrics rather than overwriting them with stale lower-priority estimates
            can_upgrade_specs = target.primary_source != "landmark" or raw.priority >= target._priority
            if raw.power_mw and (not target.power_mw or (can_upgrade_specs and raw.power_mw > target.power_mw)):
                target.power_mw = raw.power_mw
            if raw.sqft and (not target.sqft or raw.sqft > target.sqft):
                target.sqft = raw.sqft
            if raw.acreage and (not target.acreage or raw.acreage > target.acreage):
                target.acreage = raw.acreage
            if raw.investment_million_usd and (
                not target.investment_million_usd or (can_upgrade_specs and raw.investment_million_usd > target.investment_million_usd)
            ):
                target.investment_million_usd = raw.investment_million_usd
            if raw.water_gpd and (not target.water_gpd or raw.water_gpd > target.water_gpd):
                target.water_gpd = raw.water_gpd
            if raw.jobs_promised and (not target.jobs_promised or raw.jobs_promised > target.jobs_promised):
                target.jobs_promised = raw.jobs_promised
            if raw.priority >= target._priority and STATUS_RANK.get(raw.status, 0) > STATUS_RANK.get(target.status, 0):
                target.status = raw.status
            target.facility_type = infer_facility_type(target.name, target.operator, target.power_mw, target.sqft)
            target._tokens |= toks
        else:
            ftype = raw.facility_type or infer_facility_type(name, operator, raw.power_mw, raw.sqft)
            fid = raw.source_id if raw.source == "landmark" else make_stable_id(name, country, state, lat, lng)
            mf = MergedFacility(
                id=fid,
                name=name,
                operator=operator,
                status=raw.status or "operating",
                facility_type=ftype,
                address=clean_addr,
                city=clean_city,
                county=raw.county.strip() if raw.county else None,
                state=state,
                country=country,
                country_name=country_name,
                region=region,
                zip_code=str(raw.zip_code).strip()[:12] if raw.zip_code else None,
                lat=round(lat, 6),
                lng=round(lng, 6),
                power_mw=raw.power_mw,
                sqft=raw.sqft,
                acreage=raw.acreage,
                investment_million_usd=raw.investment_million_usd,
                water_gpd=raw.water_gpd,
                jobs_promised=raw.jobs_promised,
                website=clean_website,
                primary_source=raw.source,
                sources=[src_entry],
                _priority=raw.priority,
                _tokens=toks,
            )
            idx = len(merged)
            merged.append(mf)
            grid[(cell_x, cell_y)].append(idx)

    return merged
