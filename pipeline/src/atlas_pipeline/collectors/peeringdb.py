"""Collector for PeeringDB global interconnection & colocation facilities (148+ countries).

Supports the live PeeringDB API (with optional ``PEERINGDB_API_KEY`` env var)
and automatically falls back to CAIDA's official daily open PeeringDB archive
(https://publicdata.caida.org/datasets/peeringdb/) if the anonymous API is
rate-limited (HTTP 429).
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

import requests

from ..config import USER_AGENT
from ..countries import normalize_country
from ..normalize import RawFacility
from .http_cache import _cache_path, fetch_json

logger = logging.getLogger(__name__)

PEERINGDB_GLOBAL_URL = "https://www.peeringdb.com/api/fac"
CAIDA_PEERINGDB_ROOT = "https://publicdata.caida.org/datasets/peeringdb/"


def _fetch_from_caida_archive() -> dict[str, Any] | None:
    """Download the latest daily CAIDA PeeringDB JSON dump and extract only `fac` + `org_name`."""
    headers = {"User-Agent": USER_AGENT}
    try:
        r_root = requests.get(CAIDA_PEERINGDB_ROOT, headers=headers, timeout=15)
        if r_root.status_code != 200:
            return None
        years = sorted(re.findall(r'href="(\d{4})/"', r_root.text))
        if not years:
            return None

        dump_url: str | None = None
        for year in reversed(years[-2:]):
            r_y = requests.get(f"{CAIDA_PEERINGDB_ROOT}{year}/", headers=headers, timeout=15)
            if r_y.status_code != 200:
                continue
            months = sorted(re.findall(r'href="(\d{2})/"', r_y.text))
            for month in reversed(months[-2:]):
                r_m = requests.get(
                    f"{CAIDA_PEERINGDB_ROOT}{year}/{month}/", headers=headers, timeout=15
                )
                if r_m.status_code != 200:
                    continue
                files = sorted(re.findall(r'href="(peeringdb_2_dump_[^"]+\.json)"', r_m.text))
                if files:
                    dump_url = f"{CAIDA_PEERINGDB_ROOT}{year}/{month}/{files[-1]}"
                    break
            if dump_url:
                break

        if not dump_url:
            return None

        logger.info("Fetching global PeeringDB facilities from CAIDA archive: %s", dump_url)
        r_dump = requests.get(dump_url, headers=headers, timeout=90)
        if r_dump.status_code != 200:
            return None
        raw = r_dump.json()
        orgs = {
            row.get("id"): row.get("name")
            for row in (raw.get("org", {}).get("data") or [])
            if isinstance(row, dict) and row.get("id") is not None
        }
        fac_rows = []
        for row in raw.get("fac", {}).get("data") or []:
            if not isinstance(row, dict):
                continue
            if row.get("status") not in (None, "ok"):
                continue
            fac_rows.append(
                {
                    "id": row.get("id"),
                    "name": row.get("name"),
                    "org_name": row.get("org_name") or orgs.get(row.get("org_id")),
                    "country": row.get("country"),
                    "state": row.get("state"),
                    "city": row.get("city"),
                    "address1": row.get("address1"),
                    "address2": row.get("address2"),
                    "zipcode": row.get("zipcode"),
                    "latitude": row.get("latitude"),
                    "longitude": row.get("longitude"),
                    "website": row.get("website"),
                }
            )
        return {"data": fac_rows, "meta": {"source": dump_url}}
    except Exception as exc:
        logger.warning("CAIDA PeeringDB archive fallback failed: %s", exc)
        return None


def collect_peeringdb(*, refresh: bool = False) -> list[RawFacility]:
    cache_key = "peeringdb_global_facilities"
    cache_file = _cache_path(cache_key, suffix=".json")

    # Serve valid local cache immediately when not refreshing
    payload: dict[str, Any] | None = None
    if not refresh and cache_file.exists():
        age_hours = (time.time() - cache_file.stat().st_mtime) / 3600.0
        if age_hours <= 24.0:
            try:
                payload = json.loads(cache_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                payload = None

    if payload is None:
        api_key = os.getenv("PEERINGDB_API_KEY", "").strip()
        headers = {"Authorization": f"Api-Key {api_key}"} if api_key else None
        payload = fetch_json(
            PEERINGDB_GLOBAL_URL,
            cache_key,
            refresh=refresh,
            timeout=45,
            headers=headers,
        )

    if not payload or "data" not in payload:
        payload = _fetch_from_caida_archive()
        if payload and payload.get("data"):
            cache_file.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
        elif cache_file.exists():
            try:
                payload = json.loads(cache_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                payload = None

    if not payload or "data" not in payload:
        logger.warning("PeeringDB global data unavailable from both API and CAIDA archive")
        return []

    results: list[RawFacility] = []
    for row in payload.get("data", []):
        lat = row.get("latitude")
        lng = row.get("longitude")
        if lat is None or lng is None:
            continue
        country = normalize_country(row.get("country"))
        if not country:
            continue
        fac_id = row.get("id")
        addr_parts = [p for p in [row.get("address1"), row.get("address2")] if p]
        address = ", ".join(addr_parts) if addr_parts else None
        results.append(
            RawFacility(
                source="peeringdb",
                source_id=f"pdb-{fac_id}",
                name=row.get("name"),
                operator=row.get("org_name"),
                country=country,
                state=row.get("state"),
                city=row.get("city"),
                address=address,
                zip_code=row.get("zipcode"),
                lat=lat,
                lng=lng,
                status="operating",
                facility_type="colocation",
                website=row.get("website") or None,
                source_url=f"https://www.peeringdb.com/fac/{fac_id}",
                priority=82,
            )
        )

    logger.info("Collected %d global facilities from PeeringDB", len(results))
    return results
