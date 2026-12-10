"""Collector for DataCenterTracker.org (CC BY 4.0) civic actions, activism & proposals."""

from __future__ import annotations

import logging
import re
from typing import Any

from ..normalize import RawFacility, is_valid_us_coord, normalize_operator, normalize_state, sanitize_http_url
from .http_cache import fetch_json

logger = logging.getLogger(__name__)

DCT_FIGHTS_URL = "https://datacentertracker.org/data/fights.json"
DCT_ATTRIBUTION = "https://datacentertracker.org/"

RESISTANCE_ACTION_TYPES = {
    "moratorium", "zoning_restriction", "lawsuit", "permit_denial",
    "project_withdrawal", "public_comment", "other_opposition",
    "infrastructure_opposition", "ordinance",
}


def compute_action_stance(record: dict[str, Any]) -> float:
    """Return stance score in [-1.0, +1.0]: negative = resistance, positive = welcoming/approved."""
    action_types = set(record.get("action_type") or [])
    outcome = (record.get("community_outcome") or "").lower()
    status = (record.get("status") or "").lower()

    # Strongest concrete outcomes first
    if "project_withdrawal" in action_types or "permit_denial" in action_types:
        return -0.95
    if outcome == "win":
        # Community resistance prevailed (moratorium passed, rezoning denied, ban enacted)
        if "moratorium" in action_types or "ordinance" in action_types:
            return -0.90
        if "lawsuit" in action_types:
            return -0.85
        return -0.78
    if outcome == "loss":
        # Project approved or moratorium/restriction defeated -> local government welcomed/approved it
        if status in ("approved", "passed"):
            return 0.65
        return 0.45
    if outcome == "mixed":
        return -0.25
    # Pending actions signal active local contestation, severity depends on mechanism
    if "moratorium" in action_types:
        return -0.68
    if "lawsuit" in action_types:
        return -0.65
    if "zoning_restriction" in action_types or "ordinance" in action_types:
        return -0.55
    if "legislation" in action_types or "utility_regulation" in action_types:
        return -0.40
    if "public_comment" in action_types or "other_opposition" in action_types:
        return -0.45
    return -0.25


def _infer_project_status(record: dict[str, Any]) -> str:
    action_types = set(record.get("action_type") or [])
    status = (record.get("status") or "").lower()
    outcome = (record.get("community_outcome") or "").lower()
    if (
        "project_withdrawal" in action_types
        or "permit_denial" in action_types
        or status in ("cancelled", "withdrawn", "denied")
    ):
        return "cancelled"
    if outcome == "loss" and status in ("approved", "active"):
        return "under_construction"
    return "proposed"


def collect_civic_actions(*, refresh: bool = False) -> tuple[list[dict[str, Any]], list[RawFacility]]:
    """Fetch CC BY 4.0 civic actions and synthesize site-specific proposed/cancelled facilities."""
    raw = fetch_json(DCT_FIGHTS_URL, "datacentertracker_fights", refresh=refresh, timeout=45)
    if not isinstance(raw, list):
        logger.warning("DataCenterTracker fights.json unavailable")
        return [], []

    actions: list[dict[str, Any]] = []
    project_facilities: list[RawFacility] = []

    for row in raw:
        raw_state = row.get("state")
        state = "US" if str(raw_state or "").upper() == "US" else normalize_state(raw_state)
        if not state:
            continue

        lat = row.get("lat")
        lng = row.get("lng")
        if not is_valid_us_coord(lat, lng):
            lat, lng = None, None
        else:
            lat, lng = round(float(lat), 6), round(float(lng), 6)

        action_id = str(row.get("id") or "").strip()
        if not action_id:
            continue

        action_types = row.get("action_type") or []
        if isinstance(action_types, str):
            action_types = [action_types]

        issues = row.get("issue_category") or []
        if isinstance(issues, str):
            issues = [issues]

        opp_groups = row.get("opposition_groups") or []
        if isinstance(opp_groups, str):
            opp_groups = [opp_groups]

        sources = row.get("sources") or []
        norm_sources: list[dict[str, str]] = []
        for s in sources:
            if isinstance(s, str):
                clean_s_url = sanitize_http_url(s)
                if clean_s_url:
                    norm_sources.append({"title": "Primary source", "url": clean_s_url})
            elif isinstance(s, dict) and s.get("url"):
                clean_s_url = sanitize_http_url(str(s["url"]))
                if clean_s_url:
                    norm_sources.append({
                        "title": str(s.get("title") or s.get("outlet") or s.get("publisher") or "Source")[:120],
                        "url": clean_s_url,
                    })

        company = row.get("hyperscaler") or row.get("company")
        if isinstance(company, list):
            company = ", ".join(str(c) for c in company if c)
        operator = normalize_operator(company) if company else None

        stance = compute_action_stance(row)
        scope = str(row.get("scope") or ("federal" if state == "US" else "local")).lower()

        def _float_or_none(v: Any) -> float | None:
            try:
                f = float(v)
                return f if f > 0 else None
            except (TypeError, ValueError):
                return None

        def _int_or_none(v: Any) -> int | None:
            try:
                n = int(float(v))
                return n if n > 0 else None
            except (TypeError, ValueError):
                return None

        mw = _float_or_none(row.get("megawatts"))
        inv = _float_or_none(row.get("investment_million_usd"))
        sigs = _int_or_none(row.get("petition_signatures"))

        actions.append({
            "id": f"dct-{action_id}",
            "jurisdiction": str(row.get("jurisdiction") or state)[:160],
            "country": "US",
            "state": state,
            "county": row.get("county"),
            "lat": lat,
            "lng": lng,
            "scope": scope,
            "action_types": action_types,
            "issue_categories": issues,
            "action_date": row.get("date"),
            "status": row.get("status"),
            "community_outcome": row.get("community_outcome"),
            "company": operator or (str(company)[:100] if company else None),
            "project_name": row.get("project_name"),
            "megawatts": mw,
            "investment_million_usd": inv,
            "opposition_groups": opp_groups,
            "petition_url": sanitize_http_url(row.get("petition_url")),
            "petition_signatures": sigs,
            "summary": row.get("summary"),
            "sources": norm_sources[:6],
            "stance_score": round(stance, 3),
            "data_source": "datacentertracker.org (CC BY 4.0)",
        })

        # Synthesize a proposed/cancelled facility if this local record describes a concrete site
        proj_name = (row.get("project_name") or "").strip()
        raw_jur = str(row.get("jurisdiction") or "").strip()
        clean_jur = re.sub(r"\s*\([^)]*\)", "", raw_jur).strip(" ,;-")
        if (
            scope == "local"
            and state != "US"
            and lat is not None
            and lng is not None
            and (proj_name or (operator and (mw or inv)))
            and " vs. " not in raw_jur.lower()
        ):
            display_name = proj_name or f"{operator} {clean_jur} Campus".strip()
            non_facility_re = re.compile(
                r"\b(moratorium|ordinance|text\s+amendment|curative\s+amendment|zoning|rate\s+case|resolution|"
                r"pipeline|substation|transmission|power\s+plant|gas\s+plant|gas\s+turbine|water\s+line|"
                r"wastewater|lawsuit|litigation|town\s+hall|site\s+marketer|opposition|withdrawal|"
                r"referendum|ballot|dispute|hearing|protest)\b",
                re.I,
            )
            if not non_facility_re.search(display_name) and not non_facility_re.search(raw_jur):
                city_val = clean_jur if clean_jur and "county" not in clean_jur.lower() else None
                project_facilities.append(
                    RawFacility(
                        source="datacentertracker",
                        source_id=f"dct-proj-{action_id}",
                        name=display_name,
                        operator=operator,
                        country="US",
                        state=state,
                        county=row.get("county"),
                        city=city_val,
                        lat=lat,
                        lng=lng,
                        status=_infer_project_status(row),
                        facility_type="hyperscale" if (mw and mw >= 50) or (inv and inv >= 500) else None,
                        power_mw=mw,
                        acreage=_float_or_none(row.get("acreage")),
                        sqft=_float_or_none(row.get("building_sq_ft")),
                        investment_million_usd=inv,
                        water_gpd=_float_or_none(row.get("water_usage_gallons_per_day")),
                        jobs_promised=_int_or_none(row.get("jobs_promised")),
                        source_url=norm_sources[0]["url"] if norm_sources else DCT_ATTRIBUTION,
                        priority=55,
                    )
                )

    logger.info(
        "Collected %d U.S. civic actions and %d proposed/contested project records from DataCenterTracker.org",
        len(actions),
        len(project_facilities),
    )
    return actions, project_facilities


def load_global_civic_actions() -> list[dict[str, Any]]:
    import json
    from ..config import SEED_DIR

    path = SEED_DIR / "global_civic_actions.json"
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    logger.info("Loaded %d curated international civic actions & moratoriums", len(rows))
    return rows

