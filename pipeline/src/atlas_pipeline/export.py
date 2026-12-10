"""Export centralized global SQLite database into web-optimized GeoJSON and JSON artifacts."""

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
    SEED_DIR,
    SITE_DOMAIN,
    STATE_CENTROIDS,
    US_STATES,
    WEB_PUBLIC_DATA_DIR,
)
from .countries import get_country_info
from .db import utc_now_iso
from .scoring import classify_cri_tier
from .seo_pages import generate_seo_pages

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

    # 1. Export global facilities.geojson
    fac_rows = conn.execute(
        """
        SELECT f.*, c.cri_score, c.cri_tier, c.activism_score, c.legislation_score,
               c.polling_score, c.sentiment_score, c.confidence, c.confidence_tier,
               c.nearby_actions_count, c.nearby_moratoriums_count, c.nearby_lawsuits_count,
               c.matched_sentiment_count, c.poll_scope, c.poll_id,
               c.top_issues_json, c.nearby_action_ids_json, c.matched_sentiment_ids_json
        FROM facilities f
        JOIN cri_scores c ON f.id = c.facility_id
        ORDER BY f.country, f.name
        """
    ).fetchall()

    fac_features: list[dict[str, Any]] = []
    us_state_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    country_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    country_coords: dict[str, list[tuple[float, float]]] = defaultdict(list)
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
            "state": r["state"] or "",
            "cc": r["country"],
            "cname": r["country_name"],
            "reg": r["region"],
            "zip": r["zip_code"],
            "mw": r["power_mw"],
            "sqft": r["sqft"],
            "inv": r["investment_million_usd"],
            "web": r["website"],
            "srcN": r["source_count"],
            "srcs": json.loads(r["sources_json"] or "[]")[:3],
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
            "wRes": round(min(1.0, max(0.0, (52.0 - cri) / 34.0)), 3),
            "wWel": round(min(1.0, max(0.0, (cri - 48.0) / 32.0)), 3),
        }
        fac_features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [r["lng"], r["lat"]]},
            "properties": props,
        })
        country_buckets[r["country"]].append(props)
        country_coords[r["country"]].append((float(r["lat"]), float(r["lng"])))
        if r["country"] == "US" and r["state"]:
            us_state_buckets[r["state"]].append(props)

    _write_json(PROCESSED_DIR / "facilities.geojson", {"type": "FeatureCollection", "features": fac_features})

    # 2. Export civic actions
    act_rows = conn.execute(
        "SELECT * FROM civic_actions ORDER BY COALESCE(action_date, '0000-00-00') DESC"
    ).fetchall()

    action_features: list[dict[str, Any]] = []
    actions_index: dict[str, dict[str, Any]] = {}
    state_action_counts: Counter[str] = Counter()
    state_moratorium_counts: Counter[str] = Counter()
    country_action_counts: Counter[str] = Counter()
    country_moratorium_counts: Counter[str] = Counter()
    state_bills: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for r in act_rows:
        types = json.loads(r["action_types_json"] or "[]")
        issues = json.loads(r["issue_categories_json"] or "[]")
        groups = json.loads(r["opposition_groups_json"] or "[]")
        sources = json.loads(r["sources_json"] or "[]")
        cc = r["country"] or "US"

        obj = {
            "id": r["id"],
            "jurisdiction": r["jurisdiction"],
            "country": cc,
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
        country_action_counts[cc] += 1
        if "moratorium" in types:
            country_moratorium_counts[cc] += 1
        if cc == "US" and r["state"]:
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
                    "country": cc,
                    "state": r["state"] or cc,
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

    # 4. Export sentiment feed
    sent_rows = conn.execute(
        """
        SELECT * FROM sentiment_items
        ORDER BY COALESCE(published_at, '0000-00-00') DESC, engagement DESC
        """
    ).fetchall()

    sentiment_list: list[dict[str, Any]] = []
    sentiment_index: dict[str, dict[str, Any]] = {}
    state_sent_counts: Counter[str] = Counter()
    country_sent_counts: Counter[str] = Counter()
    for r in sent_rows:
        cc = r["country"] or "US"
        item = {
            "id": r["id"],
            "source_type": r["source_type"],
            "source_name": r["source_name"],
            "title": r["title"],
            "snippet": (r["snippet"] or "")[:240] if r["snippet"] else None,
            "url": r["url"],
            "published_at": r["published_at"],
            "country": cc,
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
        country_sent_counts[cc] += 1
        if cc == "US" and r["state"]:
            state_sent_counts[r["state"]] += 1

    _write_json(PROCESSED_DIR / "sentiment_feed.json", {"items": sentiment_list[:600], "by_id": sentiment_index})

    # 5. Export states_summary.json (50 US states + DC)
    state_policy_rows = {
        r["state"]: dict(r)
        for r in conn.execute("SELECT * FROM state_policies").fetchall()
    }
    state_polls_map: dict[str, dict[str, Any]] = {}
    for p in poll_rows:
        if p["scope"] == "state" and p["state"] and p["state"] not in state_polls_map:
            state_polls_map[p["state"]] = p

    states_summary: list[dict[str, Any]] = []
    for code, name in sorted(US_STATES.items()):
        facs = us_state_buckets.get(code, [])
        pol = state_policy_rows.get(code, {})
        avg_cri = round(sum(f["cri"] for f in facs) / len(facs), 1) if facs else float(pol.get("policy_score", 50.0))
        res_cnt = sum(1 for f in facs if f["cri"] < 44.0)
        wel_cnt = sum(1 for f in facs if f["cri"] > 56.0)
        mix_cnt = len(facs) - res_cnt - wel_cnt
        issue_agg: Counter[str] = Counter()
        for f in facs:
            for iss in f["iss"]:
                issue_agg[iss] += 1
        lat, lng = STATE_CENTROIDS.get(code, (39.5, -98.35))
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
            "state_poll": state_polls_map.get(code),
            "recent_legislation": state_bills.get(code, [])[:6],
        })

    states_summary.sort(key=lambda s: s["facility_count"], reverse=True)
    _write_json(PROCESSED_DIR / "states_summary.json", states_summary)

    # 6. Export countries_summary.json (all global countries with facilities)
    country_policy_rows = {
        r["country"]: dict(r)
        for r in conn.execute("SELECT * FROM country_policies").fetchall()
    }
    countries_summary: list[dict[str, Any]] = []
    for cc, facs in country_buckets.items():
        cname, region = get_country_info(cc)
        pol = country_policy_rows.get(cc, {})
        avg_cri = round(sum(f["cri"] for f in facs) / len(facs), 1)
        res_cnt = sum(1 for f in facs if f["cri"] < 44.0)
        wel_cnt = sum(1 for f in facs if f["cri"] > 56.0)
        mix_cnt = len(facs) - res_cnt - wel_cnt
        coords = country_coords[cc]
        # Median coordinate avoids outlier skew across island/territory countries (e.g. US/FR)
        lats = sorted(c[0] for c in coords)
        lngs = sorted(c[1] for c in coords)
        med_lat = round(lats[len(lats) // 2], 4)
        med_lng = round(lngs[len(lngs) // 2], 4)
        if cc == "US":
            med_lat, med_lng = 39.2, -98.5

        issue_agg: Counter[str] = Counter()
        for f in facs:
            for iss in f["iss"]:
                issue_agg[iss] += 1

        countries_summary.append({
            "country": cc,
            "country_name": pol.get("country_name") or cname,
            "region": pol.get("region") or region,
            "lat": med_lat,
            "lng": med_lng,
            "facility_count": len(facs),
            "avg_cri": avg_cri,
            "cri_tier": classify_cri_tier(avg_cri),
            "resistant_count": res_cnt,
            "mixed_count": mix_cnt,
            "welcoming_count": wel_cnt,
            "actions_count": country_action_counts.get(cc, 0),
            "moratoriums_count": country_moratorium_counts.get(cc, 0),
            "sentiment_count": country_sent_counts.get(cc, 0),
            "incentive_status": pol.get("incentive_status", "active_with_guardrails"),
            "policy_score": float(pol.get("policy_score", avg_cri)),
            "policy_summary": pol.get("summary", f"Data center regulatory and grid-siting climate in {cname}."),
            "key_policies": json.loads(pol.get("key_policies_json") or "[]"),
            "policy_sources": json.loads(pol.get("source_urls_json") or "[]"),
            "top_issues": [k for k, _ in issue_agg.most_common(5)],
        })

    countries_summary.sort(key=lambda c: c["facility_count"], reverse=True)
    _write_json(PROCESSED_DIR / "countries_summary.json", countries_summary)

    # 7. Export metadata.json
    avg_global_cri = round(sum(f["properties"]["cri"] for f in fac_features) / max(1, len(fac_features)), 1)
    us_features = [f for f in fac_features if f["properties"]["cc"] == "US"]
    avg_us_cri = (
        round(sum(f["properties"]["cri"] for f in us_features) / len(us_features), 1)
        if us_features
        else avg_global_cri
    )
    metadata = {
        "site": SITE_DOMAIN,
        "scope": "global",
        "generated_at": now,
        "version": "2.0.0",
        "weights": CRI_WEIGHTS,
        "counts": {
            "facilities": len(fac_features),
            "countries_covered": len(countries_summary),
            "states_covered": sum(1 for s in states_summary if s["facility_count"] > 0),
            "civic_actions": len(actions_index),
            "geocoded_actions": len(action_features),
            "polls": len(poll_rows),
            "sentiment_items": len(sentiment_list),
            "reddit_posts": sum(1 for s in sentiment_list if s["source_type"] == "reddit"),
            "news_articles": sum(1 for s in sentiment_list if s["source_type"] == "news"),
        },
        "global_avg_cri": avg_global_cri,
        "national_avg_cri": avg_us_cri,
        "tier_distribution": dict(tier_counts),
        "status_distribution": dict(status_counts),
    }
    _write_json(PROCESSED_DIR / "metadata.json", metadata)

    # 8. Export physical impact overlays (water stress basins & grid bottlenecks)
    impact_seed = SEED_DIR / "physical_impact_layers.json"
    if impact_seed.exists():
        shutil.copy2(impact_seed, PROCESSED_DIR / "impact_layers.geojson")

    if copy_to_web:
        WEB_PUBLIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
        for fname in (
            "facilities.geojson",
            "actions.geojson",
            "actions_index.json",
            "polls.json",
            "sentiment_feed.json",
            "states_summary.json",
            "countries_summary.json",
            "metadata.json",
            "impact_layers.geojson",
        ):
            src_f = PROCESSED_DIR / fname
            if src_f.exists():
                shutil.copy2(src_f, WEB_PUBLIC_DATA_DIR / fname)
        logger.info("Synced exported global artifacts into %s", WEB_PUBLIC_DATA_DIR)

        generate_seo_pages(
            web_public_dir=WEB_PUBLIC_DATA_DIR.parent,
            countries_summary=countries_summary,
            states_summary=states_summary,
            fac_features=fac_features,
            metadata=metadata,
        )

    logger.info(
        "Global export complete: %d facilities across %d countries, %d civic actions, %d sentiment items, %d polls",
        len(fac_features),
        len(countries_summary),
        len(actions_index),
        len(sentiment_list),
        len(poll_rows),
    )
    return metadata
