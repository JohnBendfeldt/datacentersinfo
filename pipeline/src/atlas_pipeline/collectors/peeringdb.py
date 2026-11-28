"""Collector for PeeringDB U.S. interconnection & colocation facilities."""

from __future__ import annotations

import logging

from ..normalize import RawFacility
from .http_cache import fetch_json

logger = logging.getLogger(__name__)

PEERINGDB_US_URL = "https://www.peeringdb.com/api/fac?country=US"


def collect_peeringdb(*, refresh: bool = False) -> list[RawFacility]:
    payload = fetch_json(PEERINGDB_US_URL, "peeringdb_us_facilities", refresh=refresh, timeout=40)
    if not payload or "data" not in payload:
        logger.warning("PeeringDB API unavailable")
        return []

    results: list[RawFacility] = []
    for row in payload.get("data", []):
        lat = row.get("latitude")
        lng = row.get("longitude")
        if lat is None or lng is None:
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

    logger.info("Collected %d U.S. facilities from PeeringDB", len(results))
    return results
