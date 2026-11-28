"""Collector for ATLAS (Global Data Center Map) worldwide geocoded facilities."""

from __future__ import annotations

import logging

from ..countries import normalize_country
from ..normalize import RawFacility
from .http_cache import fetch_json

logger = logging.getLogger(__name__)

ATLAS_GEOJSON_URL = (
    "https://raw.githubusercontent.com/Ringmast4r/Global-Data-Center-Map/main/datacenters.geojson"
)
ATLAS_REPO_URL = "https://github.com/Ringmast4r/Global-Data-Center-Map"


def collect_atlas_github(*, refresh: bool = False) -> list[RawFacility]:
    data = fetch_json(ATLAS_GEOJSON_URL, "atlas_global_geojson", refresh=refresh, timeout=45)
    if not data or "features" not in data:
        logger.warning("ATLAS GitHub GeoJSON unavailable")
        return []

    results: list[RawFacility] = []
    for idx, feat in enumerate(data.get("features", [])):
        props = feat.get("properties") or {}
        country = normalize_country(props.get("country"))
        if not country:
            continue
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        if len(coords) < 2:
            continue
        lng, lat = coords[0], coords[1]

        results.append(
            RawFacility(
                source="atlas_map",
                source_id=f"atlas-{idx}",
                name=props.get("name"),
                operator=props.get("company"),
                country=country,
                state=props.get("state"),
                city=props.get("city"),
                address=props.get("address"),
                lat=lat,
                lng=lng,
                status="operating",
                source_url=ATLAS_REPO_URL,
                priority=62,
            )
        )

    logger.info("Collected %d global facilities from ATLAS GitHub GeoJSON", len(results))
    return results
