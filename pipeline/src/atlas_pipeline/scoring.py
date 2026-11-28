"""Global Community Reception Index (CRI) scoring engine.

Computes a transparent 0-100 reception score per data center facility worldwide:
  0   = Strongly Resistant (moratoriums, bans, lawsuits, strong poll/public opposition)
  50  = Mixed / Contested
  100 = Strongly Welcoming (generous incentives, local approvals, supportive sentiment)
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
from collections import Counter, defaultdict
from typing import Any

from .config import ACTION_MATCH_RADIUS_MILES, CRI_WEIGHTS
from .countries import EU_COUNTRIES
from .db import to_json, utc_now_iso
from .normalize import haversine_miles

logger = logging.getLogger(__name__)

REGION_DEFAULT_POLICY: dict[str, tuple[str, float]] = {
    "North America": ("active_with_guardrails", 64.0),
    "Europe": ("active_with_guardrails", 54.0),
    "Asia-Pacific": ("active_generous", 66.0),
    "Latin America": ("active_with_guardrails", 60.0),
    "Middle East & Africa": ("active_generous", 70.0),
    "Other": ("active_with_guardrails", 58.0),
}


def classify_cri_tier(score: float) -> str:
    if score < 30.0:
        return "strongly_resistant"
    if score < 44.0:
        return "leaning_resistant"
    if score <= 56.0:
        return "mixed"
    if score < 70.0:
        return "leaning_welcoming"
    return "strongly_welcoming"


def classify_confidence_tier(conf: float) -> str:
    if conf >= 0.72:
        return "high"
    if conf >= 0.45:
        return "medium"
    return "baseline"


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return round(max(lo, min(hi, val)), 1)


def compute_all_cri_scores(conn: sqlite3.Connection) -> int:
    """Compute and store CRI scores for every global facility in atlas.sqlite."""
    now = utc_now_iso()

    facilities = conn.execute("SELECT * FROM facilities").fetchall()
    actions = conn.execute("SELECT * FROM civic_actions").fetchall()
    state_policies = {
        row["state"]: dict(row)
        for row in conn.execute("SELECT * FROM state_policies").fetchall()
    }
    country_policies = {
        row["country"]: dict(row)
        for row in conn.execute("SELECT * FROM country_policies").fetchall()
    }
    polls = [dict(row) for row in conn.execute("SELECT * FROM polls ORDER BY field_date DESC").fetchall()]
    sentiment_rows = [
        dict(row) for row in conn.execute("SELECT * FROM sentiment_items").fetchall()
    ]

    # 1. Index polls hierarchically: US state -> country -> regional (EU) -> global
    state_polls: dict[str, list[dict[str, Any]]] = defaultdict(list)
    country_polls: dict[str, list[dict[str, Any]]] = defaultdict(list)
    eu_polls: list[dict[str, Any]] = []
    global_polls: list[dict[str, Any]] = []

    for p in polls:
        sc = p["scope"]
        if sc == "state" and p.get("state"):
            state_polls[p["state"]].append(p)
        elif sc == "country" and p.get("country"):
            country_polls[p["country"]].append(p)
        elif sc == "regional" and p.get("country") == "EU":
            eu_polls.append(p)
        elif sc == "global":
            global_polls.append(p)
        elif sc == "national":
            country_polls[p.get("country") or "US"].append(p)

    us_nat_polls = country_polls.get("US", [])
    us_nat_score = (
        sum(p["poll_score"] for p in us_nat_polls[:4]) / min(4, len(us_nat_polls))
        if us_nat_polls
        else 40.0
    )
    us_primary_poll_id = us_nat_polls[0]["id"] if us_nat_polls else None
    eu_poll_score = float(eu_polls[0]["poll_score"]) if eu_polls else 38.0
    eu_poll_id = eu_polls[0]["id"] if eu_polls else None
    global_poll_score = float(global_polls[0]["poll_score"]) if global_polls else 46.0
    global_poll_id = global_polls[0]["id"] if global_polls else None

    # 2. Index statewide bills (US) and all local geocoded actions globally
    state_leg_actions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    local_actions_grid: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    CELL_DEG = 0.40

    for row in actions:
        a = dict(row)
        a["action_types"] = json.loads(a["action_types_json"] or "[]")
        a["issue_categories"] = json.loads(a["issue_categories_json"] or "[]")
        a["opposition_groups"] = json.loads(a["opposition_groups_json"] or "[]")
        if a["country"] == "US" and a["scope"] == "statewide" and a["state"]:
            state_leg_actions[a["state"]].append(a)
        if a["lat"] is not None and a["lng"] is not None and a["scope"] == "local":
            cx = int(math.floor(a["lat"] / CELL_DEG))
            cy = int(math.floor(a["lng"] / CELL_DEG))
            local_actions_grid[(cx, cy)].append(a)

    # 3. Precompute U.S. state legislation pillar scores
    state_legislation_score: dict[str, float] = {}
    for state_code, pol in state_policies.items():
        base = float(pol["policy_score"])
        leg_items = state_leg_actions.get(state_code, [])
        if leg_items:
            avg_stance = sum(float(i["stance_score"]) for i in leg_items) / len(leg_items)
            vol_factor = min(1.0, len(leg_items) / 8.0)
            leg_score = _clamp(base + avg_stance * 18.0 * vol_factor)
        else:
            leg_score = _clamp(base)
        state_legislation_score[state_code] = leg_score

    # 4. Index sentiment items by US state and by ISO country
    sentiment_by_us_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sentiment_by_country: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in sentiment_rows:
        s["topics"] = json.loads(s["topics_json"] or "[]")
        s["_haystack"] = f"{s['title']} {s.get('snippet') or ''} {s.get('city_or_county') or ''}".lower()
        cc = s.get("country") or "US"
        sentiment_by_country[cc].append(s)
        if cc == "US" and s.get("state"):
            sentiment_by_us_state[s["state"]].append(s)

    # 5. Compute CRI for every global facility
    conn.execute("DELETE FROM cri_scores")
    cri_batch: list[tuple[Any, ...]] = []
    sentiment_facility_links: list[tuple[str, str]] = []

    for fac in facilities:
        fid = fac["id"]
        country = fac["country"] or "US"
        state = fac["state"]
        region = fac["region"] or "Other"
        lat = float(fac["lat"])
        lng = float(fac["lng"])
        status = fac["status"]
        operator = (fac["operator"] or "").lower()
        city = (fac["city"] or "").lower()
        county_short = (fac["county"] or "").lower().replace(" county", "").strip()

        # Resolve policy profile (US state -> country -> regional default)
        has_explicit_policy = False
        if country == "US" and state and state in state_policies:
            pol_status = state_policies[state]["incentive_status"]
            legislation_score = state_legislation_score.get(state, 50.0)
            has_explicit_policy = True
        elif country in country_policies:
            pol_status = country_policies[country]["incentive_status"]
            legislation_score = _clamp(float(country_policies[country]["policy_score"]))
            has_explicit_policy = True
        else:
            pol_status, default_score = REGION_DEFAULT_POLICY.get(region, ("active_with_guardrails", 58.0))
            legislation_score = default_score

        # --- Pillar 1: Local Civic Actions & Activism (0..100) ---
        cx = int(math.floor(lat / CELL_DEG))
        cy = int(math.floor(lng / CELL_DEG))
        nearby: list[tuple[float, dict[str, Any]]] = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for act in local_actions_grid.get((cx + dx, cy + dy), ()):
                    dist = haversine_miles(lat, lng, act["lat"], act["lng"])
                    if dist <= ACTION_MATCH_RADIUS_MILES:
                        nearby.append((dist, act))
        nearby.sort(key=lambda pair: pair[0])

        moratorium_cnt = 0
        lawsuit_cnt = 0
        issue_counter: Counter[str] = Counter()

        if status == "cancelled":
            activism_score = 14.0
        elif status == "operating":
            if pol_status == "active_generous":
                activism_score = 78.0
            elif pol_status == "active_with_guardrails":
                activism_score = 66.0
            elif pol_status == "under_review":
                activism_score = 54.0
            else:
                activism_score = 44.0
        elif status == "under_construction":
            activism_score = 72.0 if pol_status == "active_generous" else 58.0
        else:
            activism_score = 52.0

        if nearby:
            weighted_stance_num = 0.0
            weighted_stance_den = 0.0
            direct_resistance_hits = 0
            direct_approval_hits = 0

            for dist, act in nearby[:25]:
                types = set(act["action_types"])
                if "moratorium" in types:
                    moratorium_cnt += 1
                if "lawsuit" in types:
                    lawsuit_cnt += 1
                for iss in act["issue_categories"]:
                    issue_counter[iss] += 1

                prox_w = 1.0 / (1.0 + (dist / 7.0) ** 1.3)
                act_comp = (act.get("company") or "").lower()
                if operator and act_comp and (operator in act_comp or act_comp in operator):
                    prox_w *= 1.8
                if act.get("petition_signatures") and act["petition_signatures"] >= 500:
                    prox_w *= 1.25
                if act.get("opposition_groups"):
                    prox_w *= 1.15

                stance = float(act["stance_score"])
                weighted_stance_num += stance * prox_w
                weighted_stance_den += prox_w
                if stance <= -0.45 and dist <= 12.0:
                    direct_resistance_hits += 1
                elif stance >= 0.40 and dist <= 12.0:
                    direct_approval_hits += 1

            avg_local_stance = weighted_stance_num / max(weighted_stance_den, 1e-6)
            intensity = min(1.0, 0.48 + 0.14 * math.log1p(len(nearby)) + 0.08 * direct_resistance_hits)
            evidence_score = 50.0 + avg_local_stance * 46.0
            activism_score = activism_score * (1.0 - intensity) + evidence_score * intensity

            if any("moratorium" in a["action_types"] and d <= 10.0 and a.get("community_outcome") != "loss" for d, a in nearby):
                activism_score = min(activism_score, 28.0)
            if status == "cancelled":
                activism_score = min(activism_score, 16.0)
            elif direct_approval_hits >= 1 and direct_resistance_hits == 0:
                activism_score = max(activism_score, 76.0)

        activism_score = _clamp(activism_score)

        # --- Pillar 3: Public Opinion Polling (0..100) ---
        if country == "US" and state and state in state_polls:
            polling_score = _clamp(0.75 * float(state_polls[state][0]["poll_score"]) + 0.25 * us_nat_score)
            poll_scope = "state"
            poll_id = state_polls[state][0]["id"]
            strong_poll = True
        elif country != "US" and country in country_polls:
            polling_score = _clamp(float(country_polls[country][0]["poll_score"]))
            poll_scope = "country"
            poll_id = country_polls[country][0]["id"]
            strong_poll = True
        elif country == "US":
            polling_score = _clamp(0.60 * us_nat_score + 0.40 * legislation_score)
            poll_scope = "country"
            poll_id = us_primary_poll_id
            strong_poll = False
        elif country in EU_COUNTRIES and eu_poll_id:
            polling_score = _clamp(0.55 * eu_poll_score + 0.45 * legislation_score)
            poll_scope = "regional"
            poll_id = eu_poll_id
            strong_poll = False
        else:
            polling_score = _clamp(0.40 * global_poll_score + 0.60 * legislation_score)
            poll_scope = "global"
            poll_id = global_poll_id
            strong_poll = False

        # --- Pillar 4: Popular Sentiment — Reddit, Complaints & Local News (0..100) ---
        pool = (
            sentiment_by_us_state.get(state, [])
            if (country == "US" and state)
            else sentiment_by_country.get(country, [])
        )
        local_matches: list[tuple[float, dict[str, Any]]] = []
        for s in pool:
            hay = s["_haystack"]
            match_w = 0.0
            if city and len(city) >= 4 and city in hay:
                match_w += 2.5
            if county_short and len(county_short) >= 4 and county_short in hay:
                match_w += 2.0
            if operator and len(operator) >= 4 and operator.split("/")[0].strip() in hay:
                match_w += 1.8
            if match_w > 0:
                local_matches.append((match_w, s))
                if match_w >= 2.5 and len(sentiment_facility_links) < 12000:
                    sentiment_facility_links.append((fid, s["id"]))

        if local_matches:
            local_matches.sort(key=lambda pair: (pair[0], pair[1].get("engagement", 0)), reverse=True)
            chosen = local_matches[:12]
            num = sum(w * (1.0 + math.log1p(max(0, s.get("engagement", 0))) * 0.25) * float(s["sentiment_score"]) for w, s in chosen)
            den = sum(w * (1.0 + math.log1p(max(0, s.get("engagement", 0))) * 0.25) for w, s in chosen)
            avg_s = num / max(den, 1e-6)
            sentiment_pillar = _clamp(50.0 + avg_s * 45.0)
            matched_sent_ids = [s["id"] for _, s in chosen[:8]]
            for _, s in chosen[:8]:
                for t in s["topics"]:
                    if t != "general":
                        issue_counter[t] += 1
        elif pool:
            sorted_st = sorted(pool, key=lambda s: s.get("engagement", 0), reverse=True)[:15]
            num = sum((1.0 + math.log1p(max(0, s.get("engagement", 0))) * 0.2) * float(s["sentiment_score"]) for s in sorted_st)
            den = sum(1.0 + math.log1p(max(0, s.get("engagement", 0))) * 0.2 for s in sorted_st)
            avg_s = num / max(den, 1e-6)
            # Blend country/state sentiment modestly with policy so sparse feeds stay stable
            sentiment_pillar = _clamp(0.70 * (50.0 + avg_s * 38.0) + 0.30 * legislation_score)
            matched_sent_ids = [s["id"] for s in sorted_st[:6]]
            for s in sorted_st[:6]:
                for t in s["topics"]:
                    if t != "general":
                        issue_counter[t] += 1
        else:
            sentiment_pillar = _clamp(0.35 * 50.0 + 0.65 * legislation_score)
            matched_sent_ids = []

        # --- Composite CRI Score (0..100) ---
        w = CRI_WEIGHTS
        if strong_poll:
            w_act, w_leg, w_poll, w_sent = w["activism"], w["legislation"], w["polling"], w["sentiment"]
        else:
            w_act, w_leg, w_poll, w_sent = w["activism"] + 0.04, w["legislation"] + 0.04, w["polling"] - 0.08, w["sentiment"]

        cri = (
            w_act * activism_score
            + w_leg * legislation_score
            + w_poll * polling_score
            + w_sent * sentiment_pillar
        )
        if status == "cancelled":
            cri = min(cri, 26.0)
        cri = _clamp(cri)
        tier = classify_cri_tier(cri)

        # --- Data Confidence Score (0.0..1.0) ---
        conf = 0.22 if has_explicit_policy else 0.16
        if int(fac["source_count"] or 1) >= 2:
            conf += 0.12
        if nearby:
            conf += min(0.28, 0.14 + 0.04 * len(nearby))
        if strong_poll:
            conf += 0.16
        elif poll_scope in ("country", "regional"):
            conf += 0.06
        if local_matches:
            conf += 0.18
        elif pool:
            conf += 0.08
        conf = round(min(0.98, conf), 2)
        conf_tier = classify_confidence_tier(conf)

        top_issues = [k for k, _ in issue_counter.most_common(5)]
        nearby_ids = [a["id"] for _, a in nearby[:8]]

        cri_batch.append((
            fid, cri, tier, activism_score, legislation_score, polling_score,
            sentiment_pillar, conf, conf_tier, len(nearby), moratorium_cnt,
            lawsuit_cnt, len(local_matches) if local_matches else len(matched_sent_ids),
            poll_scope, poll_id, to_json(top_issues), to_json(nearby_ids),
            to_json(matched_sent_ids), now,
        ))

    conn.executemany(
        """
        INSERT INTO cri_scores (
            facility_id, cri_score, cri_tier, activism_score, legislation_score,
            polling_score, sentiment_score, confidence, confidence_tier,
            nearby_actions_count, nearby_moratoriums_count, nearby_lawsuits_count,
            matched_sentiment_count, poll_scope, poll_id, top_issues_json,
            nearby_action_ids_json, matched_sentiment_ids_json, computed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        cri_batch,
    )

    seen_sent: set[str] = set()
    unique_links = []
    for fid, sid in sentiment_facility_links:
        if sid not in seen_sent:
            seen_sent.add(sid)
            unique_links.append((fid, sid))
    conn.executemany(
        "UPDATE sentiment_items SET matched_facility_id = ? WHERE id = ?",
        unique_links,
    )
    conn.commit()
    logger.info("Computed global Community Reception Index (CRI) for %d facilities", len(cri_batch))
    return len(cri_batch)
