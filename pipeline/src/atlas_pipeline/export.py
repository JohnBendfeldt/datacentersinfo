"""Export centralized SQLite database into web-optimized GeoJSON and JSON artifacts."""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .config import (
    CRI_WEIGHTS,
    PROCESSED_DIR,
    SITE_DOMAIN,
    STATE_CENTROIDS,
    US_STATES,
    WEB_PUBLIC_DATA_DIR,
)
from .db import utc_now_iso
from .scoring import classify_cri_tier

logger = logging.getLogger(__name__)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def export_artifacts(conn: sqlite3.Connection, copy_to_web: bool = True) -> dict[str, Any]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    now = utc_now_iso()

    # 1. Export facilities.geojson (compact properties for crisp WebGL rendering + instant inspector)
    fac_rows = conn.execute(
        """
        SELECT f.*, c.cri_score, c.cri_tier, c.activism_score, c.legislation_score,
               c.polling_score, c.sentiment_score, c.confidence, c.confidence_tier,
               c.nearby_actions_count, c.nearby_moratoriums_count, c.nearby_lawsuits_count,
               c.matched_sentiment_count, c.poll_scope, c.poll_id,
               c.top_issues_json, c.nearby_action_ids_json, c.matched_sentiment_ids_json
        FROM facilities f
        JOIN cri_scores c ON f.id = c.facility_id
        ORDER BY f.state, f.name
        """
    ).fetchall()

    fac_features: list[dict[str, Any]] = []
    state_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    tier_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()

    for r in fac_rows:
        cri = float(r["cri_score"])
        tier = r["cri_tier"]
        tier_counts[tier] += 1
        status_counts[r["status"]] += 1

        props = {
            "id": r["id"],
            "name": r["name"],
            "op": r["operator"] or "Independent / Unlisted",
            "st": r["status"],
            "tp": r["facility_type"],
            "addr": r["address"],
            "city": r["city"],
            "cnty": r["county"],
            "state": r["state"],
            "zip": r["zip_code"],
            "mw": r["power_mw"],
            "sqft": r["sqft"],
            "inv": r["investment_million_usd"],
            "web": r["website"],
            "srcN": r["source_count"],
            "srcs": json.loads(r["sources_json"] or "[]")[:4],
            # CRI fields
            "cri": cri,
            "tier": tier,
            "pAct": r["activism_score"],
            "pLeg": r["legislation_score"],
            "pPoll": r["polling_score"],
            "pSent": r["sentiment_score"],
            "conf": r["confidence"],
            "confT": r["confidence_tier"],
            "nAct": r["nearby_actions_count"],
            "nMor": r["nearby_moratoriums_count"],
            "nLaw": r["nearby_lawsuits_count"],
            "nSent": r["matched_sentiment_count"],
            "pScope": r["poll_scope"],
            "pollId": r["poll_id"],
            "iss": json.loads(r["top_issues_json"] or "[]"),
            "actIds": json.loads(r["nearby_action_ids_json"] or "[]"),
            "sentIds": json.loads(r["matched_sentiment_ids_json"] or "[]"),
            # Precomputed heatmap weights (0..1) for smooth MapLibre resistance vs welcoming layers
            "wRes": round(min(1.0, max(0.0, (52.0 - cri) / 34.0)), 3),
            "wWel": round(min(1.0, max(0.0, (cri - 48.0) / 32.0)), 3),
        }
        fac_features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [r["lng"], r["lat"]]},
            "properties": props,
        })
        state_buckets[r["state"]].append(props)

    facilities_geojson = {"type": "FeatureCollection", "features": fac_features}
    _write_json(PROCESSED_DIR / "facilities.geojson", facilities_geojson)

    # 2. Export civic actions (GeoJSON for map overlay + lookup dictionary for facility drawer)
    act_rows = conn.execute(
        "SELECT * FROM civic_actions ORDER BY COALESCE(action_date, '0000-00-00') DESC"
    ).fetchall()

    action_features: list[dict[str, Any]] = []
    actions_index: dict[str, dict[str, Any]] = {}
    state_action_counts: Counter[str] = Counter()
    state_moratorium_counts: Counter[str] = Counter()
    state_bills: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for r in act_rows:
        types = json.loads(r["action_types_json"] or "[]")
        issues = json.loads(r["issue_categories_json"] or "[]")
        groups = json.loads(r["opposition_groups_json"] or "[]")
        sources = json.loads(r["sources_json"] or "[]")

        obj = {
            "id": r["id"],
            "jurisdiction": r["jurisdiction"],
            "state": r["state"],
            "county": r["county"],
            "scope": r["scope"],
            "action_types": types,
            "issues": issues,
            "date": r["action_date"],
            "status": r["status"],
            "outcome": r["community_outcome"],
            "company": r["company"],
            "project_name": r["project_name"],
            "mw": r["megawatts"],
            "inv": r["investment_million_usd"],
            "opposition_groups": groups[:4],
            "petition_url": r["petition_url"],
            "petition_signatures": r["petition_signatures"],
            "summary": (r["summary"] or "")[:380],
            "sources": sources[:3],
            "stance": r["stance_score"],
            "data_source": r["data_source"],
        }
        actions_index[r["id"]] = obj
        state_action_counts[r["state"]] += 1
        if "moratorium" in types:
            state_moratorium_counts[r["state"]] += 1
        if r["scope"] == "statewide" or "legislation" in types:
            if len(state_bills[r["state"]]) < 10:
                state_bills[r["state"]].append(obj)

        if r["lat"] is not None and r["lng"] is not None:
            action_features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r["lng"], r["lat"]]},
                "properties": {
                    "id": r["id"],
                    "jurisdiction": r["jurisdiction"],
                    "state": r["state"],
                    "scope": r["scope"],
                    "types": types,
                    "primary_type": types[0] if types else "other",
                    "date": r["action_date"],
                    "outcome": r["community_outcome"] or "pending",
                    "company": r["company"],
                    "stance": r["stance_score"],
                    "sigs": r["petition_signatures"] or 0,
                },
            })

    _write_json(PROCESSED_DIR / "actions.geojson", {"type": "FeatureCollection", "features": action_features})
    _write_json(PROCESSED_DIR / "actions_index.json", actions_index)

    # 3. Export polls
    poll_rows = [dict(r) for r in conn.execute("SELECT * FROM polls ORDER BY field_date DESC").fetchall()]
    polls_index = {p["id"]: p for p in poll_rows}
    _write_json(PROCESSED_DIR / "polls.json", {"list": poll_rows, "by_id": polls_index})

    # 4. Export sentiment feed (Reddit posts, complaints & local news) + lookup map
    sent_rows = conn.execute(
        """
        SELECT * FROM sentiment_items
        ORDER BY COALESCE(published_at, '0000-00-00') DESC, engagement DESC
        """
    ).fetchall()

    sentiment_list: list[dict[str, Any]] = []
    sentiment_index: dict[str, dict[str, Any]] = {}
    state_sent_counts: Counter[str] = Counter()
    for r in sent_rows:
        item = {
            "id": r["id"],
            "source_type": r["source_type"],
            "source_name": r["source_name"],
            "title": r["title"],
            "snippet": (r["snippet"] or "")[:240] if r["snippet"] else None,
            "url": r["url"],
            "published_at": r["published_at"],
            "state": r["state"],
            "city_or_county": r["city_or_county"],
            "engagement": r["engagement"],
            "sentiment_score": r["sentiment_score"],
            "sentiment_label": r["sentiment_label"],
            "topics": json.loads(r["topics_json"] or "[]"),
            "matched_facility_id": r["matched_facility_id"],
        }
        sentiment_index[r["id"]] = item
        sentiment_list.append(item)
        if r["state"]:
            state_sent_counts[r["state"]] += 1

    _write_json(PROCESSED_DIR / "sentiment_feed.json", {"items": sentiment_list[:500], "by_id": sentiment_index})

    # 5. Export states_summary.json (all 50 states + DC)
    policy_rows = {
        r["state"]: dict(r)
        for r in conn.execute("SELECT * FROM state_policies").fetchall()
    }
    state_polls_map: dict[str, dict[str, Any]] = {}
    for p in poll_rows:
        if p["scope"] == "state" and p["state"] and p["state"] not in state_polls_map:
            state_polls_map[p["state"]] = p

    states_summary: list[dict[str, Any]] = []
    for code, name in sorted(US_STATES.items()):
        facs = state_buckets.get(code, [])
        pol = policy_rows.get(code, {})
        avg_cri = round(sum(f["cri"] for f in facs) / len(facs), 1) if facs else float(pol.get("policy_score", 50.0))
        res_cnt = sum(1 for f in facs if f["cri"] < 44.0)
        wel_cnt = sum(1 for f in facs if f["cri"] > 56.0)
        mix_cnt = len(facs) - res_cnt - wel_cnt
        issue_agg: Counter[str] = Counter()
        for f in facs:
            for iss in f["iss"]:
                issue_agg[iss] += 1
        lat, lng = STATE_CENTROIDS.get(code, (39.5, -98.35))
        sp = state_polls_map.get(code)
        states_summary.append({
            "state": code,
            "state_name": name,
            "lat": lat,
            "lng": lng,
            "facility_count": len(facs),
            "avg_cri": avg_cri,
            "cri_tier": classify_cri_tier(avg_cri),
            "resistant_count": res_cnt,
            "mixed_count": mix_cnt,
            "welcoming_count": wel_cnt,
            "actions_count": state_action_counts.get(code, 0),
            "moratoriums_count": state_moratorium_counts.get(code, 0),
            "sentiment_count": state_sent_counts.get(code, 0),
            "incentive_status": pol.get("incentive_status", "active_with_guardrails"),
            "sales_tax_exemption": bool(pol.get("sales_tax_exemption", 0)),
            "policy_score": pol.get("policy_score", 50.0),
            "policy_summary": pol.get("summary", ""),
            "key_policies": json.loads(pol.get("key_policies_json") or "[]"),
            "policy_sources": json.loads(pol.get("source_urls_json") or "[]"),
            "top_issues": [k for k, _ in issue_agg.most_common(5)],
            "state_poll": sp,
            "recent_legislation": state_bills.get(code, [])[:6],
        })

    states_summary.sort(key=lambda s: s["facility_count"], reverse=True)
    _write_json(PROCESSED_DIR / "states_summary.json", states_summary)

    # 6. Export metadata.json
    avg_nat_cri = round(sum(f["properties"]["cri"] for f in fac_features) / max(1, len(fac_features)), 1)
    metadata = {
        "site": SITE_DOMAIN,
        "generated_at": now,
        "version": "1.0.0",
        "weights": CRI_WEIGHTS,
        "counts": {
            "facilities": len(fac_features),
            "civic_actions": len(actions_index),
            "geocoded_actions": len(action_features),
            "polls": len(poll_rows),
            "sentiment_items": len(sentiment_list),
            "reddit_posts": sum(1 for s in sentiment_list if s["source_type"] == "reddit"),
            "news_articles": sum(1 for s in sentiment_list if s["source_type"] == "news"),
            "states_covered": sum(1 for s in states_summary if s["facility_count"] > 0),
        },
        "national_avg_cri": avg_nat_cri,
        "tier_distribution": dict(tier_counts),
        "status_distribution": dict(status_counts),
    }
    _write_json(PROCESSED_DIR / "metadata.json", metadata)

    if copy_to_web:
        WEB_PUBLIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
        for fname in (
            "facilities.geojson",
            "actions.geojson",
            "actions_index.json",
            "polls.json",
            "sentiment_feed.json",
            "states_summary.json",
            "metadata.json",
        ):
            shutil.copy2(PROCESSED_DIR / fname, WEB_PUBLIC_DATA_DIR / fname)
        logger.info("Synced exported data artifacts into %s", WEB_PUBLIC_DATA_DIR)

    logger.info(
        "Export complete: %d facilities, %d civic actions, %d sentiment items, %d polls",
        len(fac_features),
        len(actions_index),
        len(sentiment_list),
        len(poll_rows),
    )
    return metadata
