"""Command-line entry point for the Global Data Center Atlas centralized pipeline."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .collectors.atlas_github import collect_atlas_github
from .collectors.civic_actions import collect_civic_actions, load_global_civic_actions
from .collectors.http_cache import _redact_text
from .collectors.im3 import collect_im3
from .collectors.landmarks import collect_landmarks
from .collectors.legislation import (
    collect_optional_legiscan_bills,
    collect_optional_openstates_bills,
    load_country_policies,
    load_state_policies,
)
from .collectors.news import collect_local_news
from .collectors.peeringdb import collect_peeringdb
from .collectors.polling import load_polls
from .collectors.reddit import collect_reddit_discussions
from .config import DB_PATH
from .db import finish_pipeline_run, init_db, start_pipeline_run, to_json, utc_now_iso
from .export import export_artifacts
from .normalize import RawFacility, deduplicate_facilities
from .scoring import compute_all_cri_scores

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("atlas_pipeline")


def run_full_pipeline(*, refresh: bool = False, offline_seed_only: bool = False) -> dict:
    conn = init_db(DB_PATH, reset=True)
    run_id = start_pipeline_run(
        conn,
        notes=f"global=True, refresh={refresh}, offline_seed_only={offline_seed_only}",
    )
    now = utc_now_iso()

    try:
        # 1. Collect global facility locations & civic actions
        raw_facilities: list[RawFacility] = []
        raw_facilities.extend(collect_landmarks())

        civic_actions = list(load_global_civic_actions())
        if not offline_seed_only:
            raw_facilities.extend(collect_peeringdb(refresh=refresh))
            raw_facilities.extend(collect_im3(refresh=refresh))
            raw_facilities.extend(collect_atlas_github(refresh=refresh))

            dct_actions, dct_projects = collect_civic_actions(refresh=refresh)
            civic_actions.extend(dct_actions)
            raw_facilities.extend(dct_projects)

            for bill in collect_optional_legiscan_bills(refresh=refresh):
                bill.setdefault("country", "US")
                civic_actions.append(bill)
            for bill in collect_optional_openstates_bills(refresh=refresh):
                bill.setdefault("country", "US")
                civic_actions.append(bill)

        # 2. Deduplicate and store centralized global facilities
        merged = deduplicate_facilities(raw_facilities)
        logger.info(
            "Deduplicated %d raw facility records into %d canonical global facilities",
            len(raw_facilities),
            len(merged),
        )

        conn.executemany(
            """
            INSERT OR REPLACE INTO facilities (
                id, name, operator, status, facility_type, address, city, county, state,
                country, country_name, region, zip_code, lat, lng, power_mw, sqft, acreage,
                investment_million_usd, water_gpd, jobs_promised, website, source_count,
                primary_source, sources_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    f.id, f.name, f.operator, f.status, f.facility_type, f.address, f.city,
                    f.county, f.state, f.country, f.country_name, f.region, f.zip_code,
                    f.lat, f.lng, f.power_mw, f.sqft, f.acreage, f.investment_million_usd,
                    f.water_gpd, f.jobs_promised, f.website, len(f.sources),
                    f.primary_source, to_json(f.sources), now, now,
                )
                for f in merged
            ],
        )

        # 3. Store global & U.S. civic actions
        conn.executemany(
            """
            INSERT OR REPLACE INTO civic_actions (
                id, jurisdiction, country, state, county, lat, lng, scope, action_types_json,
                issue_categories_json, action_date, status, community_outcome, company,
                project_name, megawatts, investment_million_usd, opposition_groups_json,
                petition_url, petition_signatures, summary, sources_json, stance_score,
                data_source, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    a["id"], a["jurisdiction"], a.get("country", "US"), a.get("state"),
                    a.get("county"), a.get("lat"), a.get("lng"), a["scope"],
                    to_json(a.get("action_types", [])), to_json(a.get("issue_categories", [])),
                    a.get("action_date"), a.get("status"), a.get("community_outcome"),
                    a.get("company"), a.get("project_name"), a.get("megawatts"),
                    a.get("investment_million_usd"), to_json(a.get("opposition_groups", [])),
                    a.get("petition_url"), a.get("petition_signatures"), a.get("summary"),
                    to_json(a.get("sources", [])), a["stance_score"], a["data_source"], now,
                )
                for a in civic_actions
            ],
        )

        # 4. Store 50-state policies, 46-country global policies & verified polls
        state_policies = load_state_policies()
        conn.executemany(
            """
            INSERT OR REPLACE INTO state_policies (
                state, state_name, incentive_status, sales_tax_exemption, policy_score,
                summary, key_policies_json, source_urls_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    p["state"], p["state_name"], p["incentive_status"],
                    int(p["sales_tax_exemption"]), float(p["policy_score"]),
                    p["summary"], to_json(p.get("key_policies", [])),
                    to_json(p.get("source_urls", [])), now,
                )
                for p in state_policies
            ],
        )

        country_policies = load_country_policies()
        conn.executemany(
            """
            INSERT OR REPLACE INTO country_policies (
                country, country_name, region, incentive_status, policy_score,
                summary, key_policies_json, source_urls_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    p["country"], p["country_name"], p["region"], p["incentive_status"],
                    float(p["policy_score"]), p["summary"], to_json(p.get("key_policies", [])),
                    to_json(p.get("source_urls", [])), now,
                )
                for p in country_policies
            ],
        )

        polls = load_polls()
        conn.executemany(
            """
            INSERT OR REPLACE INTO polls (
                id, scope, country, state, county, pollster, title, field_date, sample_size,
                margin_of_error, support_pct, oppose_pct, neutral_pct,
                question_summary, url, poll_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    p["id"], p["scope"], p.get("country"), p.get("state"), p.get("county"),
                    p["pollster"], p["title"], p["field_date"], p.get("sample_size"),
                    p.get("margin_of_error"), float(p["support_pct"]), float(p["oppose_pct"]),
                    p.get("neutral_pct"), p["question_summary"], p["url"], float(p["poll_score"]),
                )
                for p in polls
            ],
        )

        # 5. Collect global Reddit discussions, complaints & news sentiment
        sentiment_items = []
        if not offline_seed_only:
            sentiment_items.extend(collect_reddit_discussions(refresh=refresh))
            sentiment_items.extend(collect_local_news(refresh=refresh))

        conn.executemany(
            """
            INSERT OR REPLACE INTO sentiment_items (
                id, source_type, source_name, title, snippet, url, published_at,
                country, state, city_or_county, lat, lng, engagement, sentiment_score,
                sentiment_label, topics_json, matched_facility_id, collected_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
            """,
            [
                (
                    s["id"], s["source_type"], s["source_name"], s["title"], s.get("snippet"),
                    s["url"], s.get("published_at"), s.get("country", "US"), s.get("state"),
                    s.get("city_or_county"), s.get("lat"), s.get("lng"),
                    int(s.get("engagement") or 0), float(s["sentiment_score"]),
                    s["sentiment_label"], to_json(s.get("topics", [])), now,
                )
                for s in sentiment_items
            ],
        )
        conn.commit()

        # 6. Compute Global Community Reception Index (CRI)
        compute_all_cri_scores(conn)

        # 7. Export web & centralized processed artifacts
        metadata = export_artifacts(conn, copy_to_web=True)
        finish_pipeline_run(conn, run_id, status="completed")
        return metadata
    except Exception as exc:
        redacted_msg = _redact_text(str(exc))[:500]
        finish_pipeline_run(
            conn,
            run_id,
            status="failed",
            notes=f"{type(exc).__name__}: {redacted_msg}",
        )
        raise
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="atlas-pipeline",
        description="Global Data Center Atlas & Community Reception Index (datacentersinfo.com) Pipeline",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run full global ingest -> score -> export pipeline")
    run_p.add_argument("--refresh", action="store_true", help="Bypass data/raw cache and fetch fresh upstream feeds")
    run_p.add_argument("--offline-seed-only", action="store_true", help="Only load local seed datasets (for offline tests)")

    sub.add_parser("stats", help="Print global summary statistics from atlas.sqlite")

    args = parser.parse_args(argv)

    if args.command == "run":
        meta = run_full_pipeline(refresh=args.refresh, offline_seed_only=args.offline_seed_only)
        print(json.dumps(meta, indent=2))
        return 0

    if args.command == "stats":
        if not DB_PATH.exists():
            print("Database not found. Run `python -m atlas_pipeline run` first.", file=sys.stderr)
            return 1
        conn = init_db(DB_PATH, reset=False)
        try:
            row = conn.execute("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 1").fetchone()
            top_countries = conn.execute(
                """
                SELECT f.country, f.country_name, COUNT(*) AS n, ROUND(AVG(c.cri_score), 1) AS avg_cri
                FROM facilities f JOIN cri_scores c ON f.id = c.facility_id
                GROUP BY f.country ORDER BY n DESC LIMIT 15
                """
            ).fetchall()
            print("Latest run:", dict(row) if row else None)
            print("Top 15 countries by facility count:")
            for c in top_countries:
                print(f"  {c['country']} ({c['country_name']}): {c['n']} facilities | avg CRI {c['avg_cri']}")
        finally:
            conn.close()
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
