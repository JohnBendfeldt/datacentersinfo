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
from .http_cache import MAX_RESPONSE_BYTES, _cache_path, fetch_json, read_bounded_bytes

logger = logging.getLogger(__name__)

PEERINGDB_GLOBAL_URL = "https://www.peeringdb.com/api/fac"
CAIDA_PEERINGDB_ROOT = "https://publicdata.caida.org/datasets/peeringdb/"
CAIDA_INDEX_MAX_BYTES = 2 * 1024 * 1024  # 2 MB cap for directory listings
_CAIDA_DUMP_RE = re.compile(r'href="(peeringdb_2_dump_[A-Za-z0-9_.-]+\.json)"')


def _extract_caida_dump_filenames(html_text: str) -> list[str]:
    """Extract safe CAIDA PeeringDB dump filenames, rejecting traversal segments."""
    return sorted(
        fname
        for fname in _CAIDA_DUMP_RE.findall(html_text)
        if ".." not in fname
    )


def _fetch_caida_text(url: str, headers: dict[str, str], *, timeout: int = 15) -> str | None:
    with requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=False) as resp:
        if resp.status_code != 200:
            return None
        raw_bytes = read_bounded_bytes(resp, CAIDA_INDEX_MAX_BYTES)
        if raw_bytes is None:
            return None
        return raw_bytes.decode(resp.encoding or "utf-8", errors="replace")


def _fetch_from_caida_archive() -> dict[str, Any] | None:
    """Download the latest daily CAIDA PeeringDB JSON dump and extract only `fac` + `org_name`."""
    headers = {"User-Agent": USER_AGENT}
    try:
        root_html = _fetch_caida_text(CAIDA_PEERINGDB_ROOT, headers, timeout=15)
        if not root_html:
            return None
        years = sorted(re.findall(r'href="(\d{4})/"', root_html))
        if not years:
            return None

        dump_url: str | None = None
        for year in reversed(years[-2:]):
            year_html = _fetch_caida_text(f"{CAIDA_PEERINGDB_ROOT}{year}/", headers, timeout=15)
            if not year_html:
                continue
            months = sorted(re.findall(r'href="(\d{2})/"', year_html))
            for month in reversed(months[-2:]):
                month_html = _fetch_caida_text(
                    f"{CAIDA_PEERINGDB_ROOT}{year}/{month}/", headers, timeout=15
                )
                if not month_html:
                    continue
                files = _extract_caida_dump_filenames(month_html)
                if files:
                    dump_url = f"{CAIDA_PEERINGDB_ROOT}{year}/{month}/{files[-1]}"
                    break
            if dump_url:
                break

        if not dump_url:
            return None

        logger.info("Fetching global PeeringDB facilities from CAIDA archive: %s", dump_url)
        with requests.get(dump_url, headers=headers, timeout=90, stream=True, allow_redirects=False) as r_dump:
            if r_dump.status_code != 200:
                return None
            dump_bytes = read_bounded_bytes(r_dump, MAX_RESPONSE_BYTES)
            if dump_bytes is None:
                logger.warning("CAIDA PeeringDB dump exceeded %d byte limit: %s", MAX_RESPONSE_BYTES, dump_url)
                return None
            raw = json.loads(dump_bytes.decode("utf-8"))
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
