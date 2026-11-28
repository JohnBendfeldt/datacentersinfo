"""Normalization, validation, Haversine math, and spatial deduplication."""

from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from .config import (
    DEDUP_EXACT_SITE_RADIUS_MILES,
    DEDUP_SAME_NAME_RADIUS_MILES,
    STATE_CENTROIDS,
    STATE_NAME_TO_CODE,
    US_STATES,
)

# Max plausible distance (miles) from a state's geographic centroid to catch bad upstream geocodes
LARGE_STATE_MAX_MILES: dict[str, float] = {
    "AK": 1100.0, "TX": 560.0, "CA": 520.0, "MT": 450.0, "NM": 380.0,
    "AZ": 360.0, "NV": 380.0, "CO": 360.0, "OR": 340.0, "WY": 340.0,
    "MI": 420.0, "MN": 380.0, "FL": 460.0, "HI": 360.0, "ID": 400.0,
    "NY": 340.0, "WA": 320.0, "VA": 320.0, "NC": 340.0, "PA": 290.0,
    "DC": 10.0, "RI": 65.0, "DE": 85.0, "CT": 110.0, "NJ": 140.0,
    "MA": 160.0, "MD": 160.0, "NH": 150.0, "VT": 140.0,
}


def infer_state_from_zip(text: str | None, *, is_zip_field: bool = False) -> str | None:
    """Resolve authoritative state from 5-digit USPS ZIP code for metro-border disambiguation."""
    if not text:
        return None
    cleaned = str(text).strip()
    if is_zip_field:
        m = re.match(r"^(\d{5})(?:-\d{4})?$", cleaned)
        zip_str = m.group(1) if m else None
    else:
        # Ignore leading street numbers (e.g. "21551 Beaumeade Cir"); take the last non-leading 5-digit token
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


HUB_CITY_TO_STATE: dict[str, str] = {
    "ashburn": "VA",
    "sterling": "VA",
    "manassas": "VA",
    "chantilly": "VA",
    "herndon": "VA",
    "reston": "VA",
    "leesburg": "VA",
    "gainesville": "VA",
    "boardman": "OR",
    "hillsboro": "OR",
    "prineville": "OR",
    "council bluffs": "IA",
    "cheyenne": "WY",
    "new albany": "OH",
    "new carlisle": "IN",
}


def infer_state_from_hub_city(city: str | None, address: str | None) -> str | None:
    hay = f" {city or ''} {address or ''} ".lower()
    for kw, st in HUB_CITY_TO_STATE.items():
        if re.search(rf"\b{re.escape(kw)}\b", hay):
            return st
    return None


def is_coord_consistent_with_state(lat: float, lng: float, state: str) -> bool:
    centroid = STATE_CENTROIDS.get(state)
    if not centroid:
        return True
    max_miles = LARGE_STATE_MAX_MILES.get(state, 300.0)
    return haversine_miles(lat, lng, centroid[0], centroid[1]) <= max_miles

EARTH_RADIUS_MILES = 3958.7613

# Canonical operator aliases for cleaner grouping and display
OPERATOR_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(amazon web services|aws|amazon data services|vadata)\b", re.I), "Amazon / AWS"),
    (re.compile(r"\b(microsoft|azure)\b", re.I), "Microsoft"),
    (re.compile(r"\b(google|alphabet)\b", re.I), "Google"),
    (re.compile(r"\b(meta|facebook)\b", re.I), "Meta"),
    (re.compile(r"\b(equinix)\b", re.I), "Equinix"),
    (re.compile(r"\b(digital realty|telx)\b", re.I), "Digital Realty"),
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
    (re.compile(r"\b(ntt|ragingwire)\b", re.I), "NTT Global Data Centers"),
    (re.compile(r"\b(applied digital)\b", re.I), "Applied Digital"),
    (re.compile(r"\b(coreweave)\b", re.I), "CoreWeave"),
    (re.compile(r"\b(crusoe)\b", re.I), "Crusoe"),
]

HYPERSCALER_KEYWORDS = {
    "amazon / aws", "microsoft", "google", "meta", "oracle", "apple",
    "xai / spacex", "openai", "crusoe", "coreweave", "nscale",
    "qts data centers", "vantage data centers", "cloudhq", "compass datacenters",
    "aligned data centers", "stack infrastructure", "switch",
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
    # Handle strings like "Virginia, USA" or "Ashburn, VA"
    m = re.search(r"\b([A-Z]{2})\b", cleaned)
    if m and m.group(1) in US_STATES:
        return m.group(1)
    for name, code in STATE_NAME_TO_CODE.items():
        if name in lower:
            return code
    return None


def is_valid_us_coord(lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None:
        return False
    try:
        lat_f, lng_f = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    if math.isnan(lat_f) or math.isnan(lng_f):
        return False
    # CONUS
    if 24.0 <= lat_f <= 49.5 and -125.5 <= lng_f <= -66.5:
        return True
    # Alaska
    if 51.0 <= lat_f <= 71.8 and -179.5 <= lng_f <= -129.5:
        return True
    # Hawaii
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


def clean_facility_name(name: str | None, operator: str | None, city: str | None, state: str) -> str:
    if name:
        cleaned = re.sub(r"\s+", " ", str(name).strip())
        if cleaned and cleaned.lower() not in {"data center", "datacenter", "unknown", "none", "unnamed"}:
            return cleaned[:140]
    parts = [p for p in [operator or "Data Center", city, state] if p]
    return " — ".join(parts)[:140]


def infer_facility_type(name: str, operator: str | None, power_mw: float | None, sqft: float | None) -> str:
    text = f"{name} {operator or ''}".lower()
    if any(k in text for k in ("bitcoin", "crypto", "mining", "riot", "marathon", "terawulf", "hut 8")):
        return "crypto"
    if (power_mw and power_mw >= 100) or (sqft and sqft >= 250000):
        return "hyperscale"
    if operator and operator.lower() in HYPERSCALER_KEYWORDS:
        return "hyperscale"
    if any(k in text for k in ("hyperscale", "campus", "stargate", "supercomputer", "ai data center")):
        return "hyperscale"
    if any(k in text for k in ("equinix", "digital realty", "coresite", "flexential", "tierpoint", "databank", "colocation", "colo", "carrier hotel", "ix")):
        return "colocation"
    return "colocation"


def name_tokens(text: str) -> set[str]:
    stop = {"data", "center", "centers", "datacenter", "facility", "campus", "inc", "llc", "corp", "the", "of", "and", "us", "usa"}
    toks = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
    return toks - stop


def make_stable_id(name: str, state: str, lat: float, lng: float) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:36] or "facility"
    digest = hashlib.sha1(f"{state}:{lat:.4f}:{lng:.4f}:{name.lower()}".encode("utf-8")).hexdigest()[:8]
    return f"{state.lower()}-{slug}-{digest}"


@dataclass
class RawFacility:
    source: str
    source_id: str
    name: str | None
    operator: str | None
    state: str | None
    lat: float | None
    lng: float | None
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
    priority: int = 50  # Higher priority wins for canonical fields (landmark=100, peeringdb=80, im3=70, atlas=60, action=50)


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
    state: str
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


def deduplicate_facilities(raw_items: list[RawFacility]) -> list[MergedFacility]:
    """Merge multi-source US facilities using a spatial grid index."""
    # Sort highest priority first so canonical names/addresses win naturally
    ordered = sorted(raw_items, key=lambda r: r.priority, reverse=True)
    merged: list[MergedFacility] = []
    # Grid cell size ~0.02 deg (~1.1–1.4 miles)
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)

    for raw in ordered:
        zip_state = (
            infer_state_from_zip(raw.zip_code, is_zip_field=True)
            or infer_state_from_zip(raw.address)
            or infer_state_from_hub_city(raw.city, raw.address)
        )
        state = zip_state or normalize_state(raw.state)
        if not state or not is_valid_us_coord(raw.lat, raw.lng):
            continue
        lat = float(raw.lat)  # type: ignore[arg-type]
        lng = float(raw.lng)  # type: ignore[arg-type]
        if not is_coord_consistent_with_state(lat, lng, state):
            continue
        operator = normalize_operator(raw.operator)
        name = clean_facility_name(raw.name, operator, raw.city, state)
        toks = name_tokens(f"{name} {operator or ''}")

        cell_x = int(math.floor(lat / 0.02))
        cell_y = int(math.floor(lng / 0.02))

        match_idx: int | None = None
        best_dist = 999.0

        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for idx in grid.get((cell_x + dx, cell_y + dy), ()):
                    cand = merged[idx]
                    if cand.state != state:
                        continue
                    dist = haversine_miles(lat, lng, cand.lat, cand.lng)
                    if dist > DEDUP_SAME_NAME_RADIUS_MILES:
                        continue
                    overlap = len(toks & cand._tokens)
                    same_op = bool(operator and cand.operator and operator.lower() == cand.operator.lower())
                    is_match = (
                        dist <= DEDUP_EXACT_SITE_RADIUS_MILES
                        or (dist <= DEDUP_SAME_NAME_RADIUS_MILES and (overlap >= 2 or (same_op and overlap >= 1)))
                    )
                    if is_match and dist < best_dist:
                        best_dist = dist
                        match_idx = idx

        src_entry = {
            "source": raw.source,
            "source_id": raw.source_id,
            "url": raw.source_url or "",
        }

        if match_idx is not None:
            target = merged[match_idx]
            # Track unique independent upstream sources (avoid inflating source_count from repeated rows in one dataset)
            if not any(s["source"] == raw.source for s in target.sources):
                target.sources.append(src_entry)
            # Fill missing metadata conservatively
            if not target.operator and operator:
                target.operator = operator
            if not target.address and raw.address:
                target.address = raw.address.strip()
            if not target.city and raw.city:
                target.city = raw.city.strip()
            if not target.county and raw.county:
                target.county = raw.county.strip()
            if not target.zip_code and raw.zip_code:
                target.zip_code = str(raw.zip_code).strip()[:10]
            if not target.website and raw.website:
                target.website = raw.website.strip()
            if raw.power_mw and (not target.power_mw or raw.power_mw > target.power_mw):
                target.power_mw = raw.power_mw
            if raw.sqft and (not target.sqft or raw.sqft > target.sqft):
                target.sqft = raw.sqft
            if raw.acreage and (not target.acreage or raw.acreage > target.acreage):
                target.acreage = raw.acreage
            if raw.investment_million_usd and (
                not target.investment_million_usd or raw.investment_million_usd > target.investment_million_usd
            ):
                target.investment_million_usd = raw.investment_million_usd
            if raw.water_gpd and (not target.water_gpd or raw.water_gpd > target.water_gpd):
                target.water_gpd = raw.water_gpd
            if raw.jobs_promised and (not target.jobs_promised or raw.jobs_promised > target.jobs_promised):
                target.jobs_promised = raw.jobs_promised
            # Upgrade status if landmark or stronger lifecycle signal
            if raw.priority >= target._priority and STATUS_RANK.get(raw.status, 0) > STATUS_RANK.get(target.status, 0):
                target.status = raw.status
            target.facility_type = infer_facility_type(target.name, target.operator, target.power_mw, target.sqft)
            target._tokens |= toks
        else:
            ftype = raw.facility_type or infer_facility_type(name, operator, raw.power_mw, raw.sqft)
            fid = raw.source_id if raw.source == "landmark" else make_stable_id(name, state, lat, lng)
            mf = MergedFacility(
                id=fid,
                name=name,
                operator=operator,
                status=raw.status or "operating",
                facility_type=ftype,
                address=raw.address.strip() if raw.address else None,
                city=raw.city.strip() if raw.city else None,
                county=raw.county.strip() if raw.county else None,
                state=state,
                zip_code=str(raw.zip_code).strip()[:10] if raw.zip_code else None,
                lat=round(lat, 6),
                lng=round(lng, 6),
                power_mw=raw.power_mw,
                sqft=raw.sqft,
                acreage=raw.acreage,
                investment_million_usd=raw.investment_million_usd,
                water_gpd=raw.water_gpd,
                jobs_promised=raw.jobs_promised,
                website=raw.website.strip() if raw.website else None,
                primary_source=raw.source,
                sources=[src_entry],
                _priority=raw.priority,
                _tokens=toks,
            )
            idx = len(merged)
            merged.append(mf)
            grid[(cell_x, cell_y)].append(idx)

    return merged
