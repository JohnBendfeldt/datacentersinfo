"""Loader for curated flagship U.S. and global hyperscale/AI landmark facilities."""

from __future__ import annotations

import json
import logging

from ..config import SEED_DIR
from ..normalize import RawFacility

logger = logging.getLogger(__name__)


def collect_landmarks() -> list[RawFacility]:
    results: list[RawFacility] = []
    for fname in ("landmark_facilities.json", "global_landmark_facilities.json"):
        seed_file = SEED_DIR / fname
        if not seed_file.exists():
            continue
        rows = json.loads(seed_file.read_text(encoding="utf-8"))
        for row in rows:
            results.append(
                RawFacility(
                    source="landmark",
                    source_id=row["id"],
                    name=row.get("name"),
                    operator=row.get("operator"),
                    country=row.get("country", "US"),
                    state=row.get("state"),
                    city=row.get("city"),
                    county=row.get("county"),
                    address=row.get("address"),
                    zip_code=row.get("zip_code"),
                    lat=row.get("lat"),
                    lng=row.get("lng"),
                    status=row.get("status", "operating"),
                    facility_type=row.get("facility_type", "hyperscale"),
                    power_mw=row.get("power_mw"),
                    acreage=row.get("acreage"),
                    investment_million_usd=row.get("investment_million_usd"),
                    website=row.get("website") or None,
                    source_url=row.get("source_url") or "",
                    priority=100,
                )
            )
    logger.info("Loaded %d flagship U.S. & global landmark facilities", len(results))
    return results
