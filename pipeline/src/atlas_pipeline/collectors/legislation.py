"""State policy registry loader + optional LegiScan / OpenStates live legislative collectors."""

from __future__ import annotations

import json
import logging
import os
from typing import Any
from urllib.parse import quote_plus

from ..config import SEED_DIR, STATE_CENTROIDS
from ..normalize import normalize_state, sanitize_http_url
from .http_cache import fetch_json

logger = logging.getLogger(__name__)


def load_state_policies() -> list[dict[str, Any]]:
    path = SEED_DIR / "state_policies.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    logger.info("Loaded %d U.S. state data center policy profiles", len(rows))
    return rows


def load_country_policies() -> list[dict[str, Any]]:
    path = SEED_DIR / "country_policies.json"
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    logger.info("Loaded %d national global data center policy profiles", len(rows))
    return rows


def collect_optional_legiscan_bills(*, refresh: bool = False) -> list[dict[str, Any]]:
    """Optionally ingest live 50-state data center bills via LegiScan if LEGISCAN_API_KEY is set."""
    api_key = os.environ.get("LEGISCAN_API_KEY", "").strip()
    if not api_key:
        return []

    url = f"https://api.legiscan.com/?key={quote_plus(api_key)}&op=getSearch&state=ALL&query={quote_plus('\"data center\"')}"
    payload = fetch_json(url, "legiscan_us_datacenter_bills", refresh=refresh, max_age_hours=24)
    if not payload or payload.get("status") != "OK":
        logger.warning("LegiScan API returned no data")
        return []

    search_result = payload.get("searchresult") or {}
    bills: list[dict[str, Any]] = []
    for k, item in search_result.items():
        if k == "summary" or not isinstance(item, dict):
            continue
        state = normalize_state(item.get("state"))
        if not state:
            continue
        title = str(item.get("title") or "")
        bill_num = str(item.get("bill_number") or "")
        lower = title.lower()
        # Classify legislative direction transparently
        if any(w in lower for w in ("moratorium", "ban", "prohibit", "repeal", "limit", "surcharge", "disclosure", "ratepayer")):
            stance = -0.55
            issues = ["legislation", "grid_energy"]
        elif any(w in lower for w in ("exemption", "incentive", "tax credit", "abatement", "economic development")):
            stance = 0.55
            issues = ["tax_incentive"]
        else:
            stance = -0.15
            issues = ["legislation"]

        lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35))
        bill_url = sanitize_http_url(item.get("url")) or "https://legiscan.com/"
        bills.append({
            "id": f"legiscan-{item.get('bill_id')}",
            "jurisdiction": f"{state} Legislature ({bill_num})",
            "state": state,
            "county": None,
            "lat": lat,
            "lng": lng,
            "scope": "statewide",
            "action_types": ["legislation"],
            "issue_categories": issues,
            "action_date": item.get("last_action_date"),
            "status": item.get("last_action") or "pending",
            "community_outcome": "pending",
            "company": None,
            "project_name": None,
            "megawatts": None,
            "investment_million_usd": None,
            "opposition_groups": [],
            "petition_url": None,
            "petition_signatures": None,
            "summary": f"{bill_num}: {title}",
            "sources": [{"title": f"LegiScan {bill_num}", "url": bill_url}],
            "stance_score": stance,
            "data_source": "LegiScan API",
        })

    logger.info("Collected %d live bills from LegiScan API", len(bills))
    return bills


def collect_optional_openstates_bills(*, refresh: bool = False) -> list[dict[str, Any]]:
    """Optionally ingest live state bills via OpenStates v3 if OPENSTATES_API_KEY is set."""
    api_key = os.environ.get("OPENSTATES_API_KEY", "").strip()
    if not api_key:
        return []

    url = "https://v3.openstates.org/bills?q=%22data+center%22&per_page=20&sort=updated_desc"
    payload = fetch_json(
        url,
        "openstates_datacenter_bills",
        refresh=refresh,
        max_age_hours=24,
        headers={"X-API-KEY": api_key},
    )
    if not payload or "results" not in payload:
        return []

    bills: list[dict[str, Any]] = []
    for item in payload.get("results", []):
        jur = (item.get("jurisdiction") or {}).get("name")
        state = normalize_state(jur)
        if not state:
            continue
        title = str(item.get("title") or "")
        ident = str(item.get("identifier") or "")
        lower = title.lower()
        stance = -0.50 if any(w in lower for w in ("moratorium", "ban", "repeal", "restrict", "ratepayer")) else (
            0.50 if any(w in lower for w in ("exemption", "incentive", "credit")) else -0.10
        )
        lat, lng = STATE_CENTROIDS.get(state, (39.5, -98.35))
        os_url = sanitize_http_url(item.get("openstates_url")) or "https://openstates.org/"
        bills.append({
            "id": f"openstates-{item.get('id', ident).replace('/', '-')}",
            "jurisdiction": f"{jur} ({ident})",
            "state": state,
            "county": None,
            "lat": lat,
            "lng": lng,
            "scope": "statewide",
            "action_types": ["legislation"],
            "issue_categories": ["legislation"],
            "action_date": (item.get("latest_action_date") or "")[:10] or None,
            "status": item.get("latest_action_description") or "pending",
            "community_outcome": "pending",
            "company": None,
            "project_name": None,
            "megawatts": None,
            "investment_million_usd": None,
            "opposition_groups": [],
            "petition_url": None,
            "petition_signatures": None,
            "summary": f"{ident}: {title}",
            "sources": [{"title": f"OpenStates {ident}", "url": os_url}],
            "stance_score": stance,
            "data_source": "OpenStates API",
        })
    logger.info("Collected %d live bills from OpenStates API", len(bills))
    return bills
