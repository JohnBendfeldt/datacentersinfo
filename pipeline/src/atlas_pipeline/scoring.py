"""Community Reception Index (CRI) scoring engine.

Computes a transparent 0-100 reception score per U.S. data center facility:
  0  = Strongly Resistant (moratoriums, bans, lawsuits, strong poll/public opposition)
  50 = Mixed / Contested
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
from .db import to_json, utc_now_iso
from .normalize import haversine_miles

logger = logging.getLogger(__name__)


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
    """Compute and store CRI scores for every facility in atlas.sqlite."""
    now = utc_now_iso()

    facilities = conn.execute("SELECT * FROM facilities").fetchall()
    actions = conn.execute("SELECT * FROM civic_actions").fetchall()
    policies = {
        row["state"]: dict(row)
        for row in conn.execute("SELECT * FROM state_policies").fetchall()
    }
    polls = [dict(row) for row in conn.execute("SELECT * FROM polls ORDER BY field_date DESC").fetchall()]
    sentiment_rows = [
        dict(row) for row in conn.execute("SELECT * FROM sentiment_items").fetchall()
    ]

    # 1. Index polls by state and build national baseline (weighted recent 2026 polls)
    state_polls: dict[str, list[dict[str, Any]]] = defaultdict(list)
    national_polls: list[dict[str, Any]] = []
    for p in polls:
        if p["scope"] == "state" and p["state"]:
            state_polls[p["state"]].append(p)
        elif p["scope"] == "national":
            national_polls.append(p)

    # Blend latest national polls for a balanced national baseline
    if national_polls:
        nat_score = sum(p["poll_score"] for p in national_polls[:4]) / min(4, len(national_polls))
        primary_nat_poll_id = national_polls[0]["id"]
    else:
        nat_score = 40.0
        primary_nat_poll_id = None

    # 2. Index statewide & federal bills per state for Legislation pillar
    state_leg_actions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    local_actions_grid: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    CELL_DEG = 0.40  # ~22–28 miles per grid cell

    for row in actions:
        a = dict(row)
        a["action_types"] = json.loads(a["action_types_json"] or "[]")
        a["issue_categories"] = json.loads(a["issue_categories_json"] or "[]")
        a["opposition_groups"] = json.loads(a["opposition_groups_json"] or "[]")
        if a["scope"] == "statewide":
            state_leg_actions[a["state"]].append(a)
        if a["lat"] is not None and a["lng"] is not None and a["scope"] == "local":
            cx = int(math.floor(a["lat"] / CELL_DEG))
            cy = int(math.floor(a["lng"] / CELL_DEG))
            local_actions_grid[(cx, cy)].append(a)

    # 3. Precompute state-level legislation pillar scores
    state_legislation_score: dict[str, float] = {}
    for state_code, pol in policies.items():
        base = float(pol["policy_score"])
        leg_items = state_leg_actions.get(state_code, [])
        if leg_items:
            # Adjust base policy climate modestly using recent state legislative actions
            avg_stance = sum(float(i["stance_score"]) for i in leg_items) / len(leg_items)
            # Volume factor caps influence at ±18 points
            vol_factor = min(1.0, len(leg_items) / 8.0)
            leg_score = _clamp(base + avg_stance * 18.0 * vol_factor)
        else:
            leg_score = _clamp(base)
        state_legislation_score[state_code] = leg_score

    # 4. Index sentiment items by state and extract lowercase text for local city/operator matching
    sentiment_by_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in sentiment_rows:
        s["topics"] = json.loads(s["topics_json"] or "[]")
        s["_haystack"] = f"{s['title']} {s.get('snippet') or ''} {s.get('city_or_county') or ''}".lower()
        sentiment_by_state[s["state"] or "US"].append(s)

    # 5. Compute CRI for every facility
    conn.execute("DELETE FROM cri_scores")
    cri_batch: list[tuple[Any, ...]] = []
    sentiment_facility_links: list[tuple[str, str]] = []

    for fac in facilities:
        fid = fac["id"]
        state = fac["state"]
        lat = float(fac["lat"])
        lng = float(fac["lng"])
        status = fac["status"]
        operator = (fac["operator"] or "").lower()
        city = (fac["city"] or "").lower()
        county_short = (fac["county"] or "").lower().replace(" county", "").strip()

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

        # Baseline local reception prior to local civic action evidence:
        # Established operating facilities with zero local friction sit welcoming (higher in active_generous states);
        # cancelled sites start strongly resistant (14); proposed/under-construction reflect local permit status.
        pol_status = (policies.get(state) or {}).get("incentive_status", "active_with_guardrails")
        if status == "cancelled":
            activism_score = 14.0
        elif status == "operating":
            activism_score = 78.0 if pol_status == "active_generous" else (68.0 if pol_status == "active_with_guardrails" else 56.0)
        elif status == "under_construction":
            activism_score = 72.0 if pol_status == "active_generous" else 60.0
        else:
            activism_score = 54.0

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

                # Distance decay: immediate site (<3 mi) gets ~1.0, 25 mi gets ~0.2
                prox_w = 1.0 / (1.0 + (dist / 7.0) ** 1.3)
                # Boost weight if same operator or exact project name match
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
            # Volume intensity scales smoothly with count of nearby actions
            intensity = min(1.0, 0.48 + 0.14 * math.log1p(len(nearby)) + 0.08 * direct_resistance_hits)
            # Blend from status prior toward local evidence
            evidence_score = 50.0 + avg_local_stance * 46.0
            activism_score = activism_score * (1.0 - intensity) + evidence_score * intensity

            # Extra explicit penalty for active local moratoriums or lawsuits within 10 miles
            if any("moratorium" in a["action_types"] and d <= 10.0 and a.get("community_outcome") != "loss" for d, a in nearby):
                activism_score = min(activism_score, 28.0)
            if status == "cancelled":
                activism_score = min(activism_score, 16.0)
            elif direct_approval_hits >= 1 and direct_resistance_hits == 0:
                activism_score = max(activism_score, 74.0)

        activism_score = _clamp(activism_score)

        # --- Pillar 2: State Legislation & Tax Policy (0..100) ---
        legislation_score = state_legislation_score.get(state, 50.0)

        # --- Pillar 3: Public Opinion Polling (0..100) ---
        spolls = state_polls.get(state, [])
        if spolls:
            polling_score = _clamp(0.75 * float(spolls[0]["poll_score"]) + 0.25 * nat_score)
            poll_scope = "state"
            poll_id = spolls[0]["id"]
        else:
            # No state-specific poll yet: anchor lightly to national mood + state policy direction
            polling_score = _clamp(0.60 * nat_score + 0.40 * legislation_score)
            poll_scope = "national"
            poll_id = primary_nat_poll_id

        # --- Pillar 4: Popular Sentiment — Reddit, Complaints & Local News (0..100) ---
        state_sent = sentiment_by_state.get(state, [])
        local_matches: list[tuple[float, dict[str, Any]]] = []
        for s in state_sent:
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
                if match_w >= 2.5 and len(sentiment_facility_links) < 8000:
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
        elif state_sent:
            # State-level Reddit & news sentiment fallback
            sorted_st = sorted(state_sent, key=lambda s: s.get("engagement", 0), reverse=True)[:15]
            num = sum((1.0 + math.log1p(max(0, s.get("engagement", 0))) * 0.2) * float(s["sentiment_score"]) for s in sorted_st)
            den = sum(1.0 + math.log1p(max(0, s.get("engagement", 0))) * 0.2 for s in sorted_st)
            avg_s = num / max(den, 1e-6)
            sentiment_pillar = _clamp(50.0 + avg_s * 38.0)
            matched_sent_ids = [s["id"] for s in sorted_st[:6]]
            for s in sorted_st[:6]:
                for t in s["topics"]:
                    if t != "general":
                        issue_counter[t] += 1
        else:
            # No local/state posts yet: gently mirror policy climate around neutral
            sentiment_pillar = _clamp(0.45 * 50.0 + 0.55 * legislation_score)
            matched_sent_ids = []

        # --- Composite CRI Score (0..100) ---
        # When only a coarse national poll is available (no state poll), gently reduce polling weight
        # from 20% to 12% and allocate the remaining 8% to observed local activism & state policy.
        w = CRI_WEIGHTS
        if poll_scope == "state":
            w_act, w_leg, w_poll, w_sent = w["activism"], w["legislation"], w["polling"], w["sentiment"]
        else:
            w_act, w_leg, w_poll, w_sent = w["activism"] + 0.04, w["legislation"] + 0.04, w["polling"] - 0.08, w["sentiment"]

        cri = (
            w_act * activism_score
            + w_leg * legislation_score
            + w_poll * polling_score
            + w_sent * sentiment_pillar
        )
        # Ensure extreme cancelled/moratorium-blocked sites stay clearly on the Resistance side
        if status == "cancelled":
            cri = min(cri, 26.0)
        cri = _clamp(cri)
        tier = classify_cri_tier(cri)

        # --- Data Confidence Score (0.0..1.0) ---
        conf = 0.25  # Base from geocoded facility + 50-state policy profile + national poll
        if int(fac["source_count"] or 1) >= 2:
            conf += 0.12
        if nearby:
            conf += min(0.28, 0.14 + 0.04 * len(nearby))
        if poll_scope == "state":
            conf += 0.15
        if local_matches:
            conf += 0.18
        elif state_sent:
            conf += 0.08
        conf = round(min(0.98, conf), 2)
        conf_tier = classify_confidence_tier(conf)

        top_issues = [k for k, _ in issue_counter.most_common(5)]
        nearby_ids = [a["id"] for _, a in nearby[:8]]

        cri_batch.append((
            fid,
            cri,
            tier,
            activism_score,
            legislation_score,
            polling_score,
            sentiment_pillar,
            conf,
            conf_tier,
            len(nearby),
            moratorium_cnt,
            lawsuit_cnt,
            len(local_matches) if local_matches else len(matched_sent_ids),
            poll_scope,
            poll_id,
            to_json(top_issues),
            to_json(nearby_ids),
            to_json(matched_sent_ids),
            now,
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

    # Record best matched facility back onto sentiment_items (first high-confidence match wins)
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
    logger.info("Computed Community Reception Index (CRI) for %d facilities", len(cri_batch))
    return len(cri_batch)
