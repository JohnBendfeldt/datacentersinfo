"""Collector for DOE/PNNL IM3 Open Source Data Center Atlas (BSD 2-Clause / ODbL)."""

from __future__ import annotations

import logging

from ..normalize import RawFacility
from .http_cache import fetch_json

logger = logging.getLogger(__name__)

IM3_CENTROIDS_URL = (
    "https://raw.githubusercontent.com/IMMM-SFA/datacenter-atlas/main/static/im3_datacenter_centroids.geojson"
)
IM3_ATTRIBUTION_URL = "https://immm-sfa.github.io/datacenter-atlas/"


def collect_im3(*, refresh: bool = False) -> list[RawFacility]:
    data = fetch_json(IM3_CENTROIDS_URL, "im3_datacenter_centroids", refresh=refresh, timeout=40)
    if not data or "features" not in data:
        logger.warning("IM3 Atlas unavailable")
        return []

    results: list[RawFacility] = []
    for idx, feat in enumerate(data.get("features", [])):
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        if len(coords) < 2:
            continue
        lng, lat = coords[0], coords[1]
        props = feat.get("properties") or {}
        sqft = props.get("sqft")
        try:
            sqft_f = float(sqft) if sqft is not None and float(sqft) > 0 else None
        except (TypeError, ValueError):
            sqft_f = None

        results.append(
            RawFacility(
                source="im3_atlas",
                source_id=f"im3-{idx}",
                name=props.get("name"),
                operator=props.get("operator"),
                state=props.get("state_abb"),
                county=props.get("county"),
                lat=lat,
                lng=lng,
                status="operating",
                sqft=sqft_f,
                source_url=IM3_ATTRIBUTION_URL,
                priority=72,
            )
        )

    logger.info("Collected %d facilities from IM3 Open Source Data Center Atlas", len(results))
    return results
