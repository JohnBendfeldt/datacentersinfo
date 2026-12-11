"""Regression tests for collectors, HTTP retry/backoff, SEO slugs, export stats, and seed integrity."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from atlas_pipeline.collectors import civic_actions, http_cache
from atlas_pipeline.collectors.news import _infer_global_country, _infer_us_state
from atlas_pipeline.collectors.reddit import _infer_location
from atlas_pipeline.config import SEED_DIR
from atlas_pipeline.countries import is_coord_in_country, normalize_country
from atlas_pipeline.db import init_db, utc_now_iso
from atlas_pipeline.export import export_artifacts
from atlas_pipeline.normalize import is_coord_consistent_with_state, is_valid_us_coord, sanitize_http_url
from atlas_pipeline.seo_pages import slugify


def test_news_infer_us_state_west_virginia_and_washington_guards():
    assert _infer_us_state("Nscale pauses Monarch Compute Campus in West Virginia", "WV") == "WV"
    assert _infer_us_state("Nscale pauses Monarch Compute Campus in West Virginia", "VA") == "WV"
    assert _infer_us_state("Washington County approves data center zoning change", "PA") == "PA"
    assert _infer_us_state("Washington, D.C. officials review grid cost rules", "VA") == "VA"
    assert _infer_us_state("Seattle, Washington council extends data center moratorium", "OR") == "WA"


def test_reddit_infer_location_west_virginia_and_washington_guards():
    assert _infer_location("West Virginia data center microgrid bill passes") == ("US", "WV", None)
    assert _infer_location("Washington County residents protest new substation", "US", "PA") == ("US", "PA", None)


def test_news_infer_global_country_nordics_gulf_and_latam():
    assert _infer_global_country("Statnett pauses Norway 420 kV data center reservations", "SE") == "NO"
    assert _infer_global_country("Svenska kraftnät suspends Sweden grid decisions", "NO") == "SE"
    assert _infer_global_country("Google redesigns Uruguay Canelones campus over water", "CL") == "UY"
    assert _infer_global_country("Saudi Arabia Humain announces 1 GW AI data center", "AE") == "SA"
    assert _infer_global_country("Denmark emergency law ranks data centers last in grid queue", "FI") == "DK"


def test_dct_synthesized_facility_filter_excludes_pipelines_substations_and_lawsuits(monkeypatch):
    sample = [
        {
            "id": "pipe-1",
            "state": "NM",
            "jurisdiction": "Doña Ana County",
            "lat": 31.855,
            "lng": -106.662,
            "scope": "local",
            "project_name": "Green Chile Project (gas pipeline for Project Jupiter)",
            "company": "Stack Infrastructure",
            "megawatts": 500,
            "action_type": ["project_withdrawal"],
        },
        {
            "id": "sub-1",
            "state": "VA",
            "jurisdiction": "Prince William County (Diamond Hill substation)",
            "lat": 38.828,
            "lng": -77.590,
            "scope": "local",
            "company": "NOVEC",
            "megawatts": 200,
            "action_type": ["infrastructure_opposition"],
        },
        {
            "id": "suit-1",
            "state": "WI",
            "jurisdiction": "City of Racine vs. Village of Mount Pleasant (water dispute)",
            "lat": 42.681,
            "lng": -87.926,
            "scope": "local",
            "project_name": "Fairwater Wisconsin",
            "company": "Microsoft",
            "megawatts": 1000,
            "action_type": ["lawsuit"],
        },
        {
            "id": "real-1",
            "state": "GA",
            "jurisdiction": "City of LaGrange (rezoning review)",
            "lat": 33.039,
            "lng": -85.031,
            "scope": "local",
            "project_name": "Project Pegasus",
            "company": "Vantage Data Centers",
            "megawatts": 250,
            "action_type": ["public_comment"],
        },
    ]
    monkeypatch.setattr(civic_actions, "fetch_json", lambda *args, **kwargs: sample)
    actions, facilities = civic_actions.collect_civic_actions(refresh=False)
    assert len(actions) == 4
    assert len(facilities) == 1
    assert facilities[0].name == "Project Pegasus"
    assert facilities[0].city == "City of LaGrange"


def test_http_cache_retries_429_and_opt_in_422_but_not_404(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(http_cache, "RAW_DIR", tmp_path)
    monkeypatch.setattr(http_cache.time, "sleep", lambda _s: None)

    def _make_resp(status: int, body: bytes = b"ok", headers: dict[str, str] | None = None):
        resp = MagicMock()
        resp.status_code = status
        resp.headers = headers or {}
        resp.encoding = "utf-8"
        resp.iter_content.return_value = [body]
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        return resp

    calls = [_make_resp(429, b"rate limited", {"Retry-After": "1"}), _make_resp(200, b'{"ok":true}')]
    monkeypatch.setattr(http_cache.requests, "get", lambda *a, **k: calls.pop(0))
    res = http_cache.fetch_text("https://example.org/rss", "retry_429_test", refresh=True, retries=3)
    assert res == '{"ok":true}'
    assert calls == []

    calls_422 = [_make_resp(422, b"timeout"), _make_resp(200, b'{"data":[]}')]
    monkeypatch.setattr(http_cache.requests, "get", lambda *a, **k: calls_422.pop(0))
    res_422 = http_cache.fetch_json(
        "https://example.org/search",
        "retry_422_test",
        refresh=True,
        retries=3,
        retry_statuses=(422, 429, 500),
    )
    assert res_422 == {"data": []}

    calls_404 = [_make_resp(404, b"not found"), _make_resp(200, b"should not be reached")]
    monkeypatch.setattr(http_cache.requests, "get", lambda *a, **k: calls_404.pop(0))
    res_404 = http_cache.fetch_text("https://example.org/missing", "no_retry_404", refresh=True, retries=3)
    assert res_404 is None
    assert len(calls_404) == 1


def test_seo_slugify_transliterates_accents():
    assert slugify("Côte d'Ivoire") == "cote-d-ivoire"
    assert slugify("Curaçao") == "curacao"
    assert slugify("São Paulo") == "sao-paulo"
    assert slugify("United States") == "united-states"


def test_seo_pages_generates_about_llms_txt_and_structured_data(tmp_path: Path):
    from atlas_pipeline.seo_pages import generate_seo_pages

    countries = [
        {
            "country": "US",
            "country_name": "United States",
            "region": "North America",
            "facility_count": 10,
            "avg_cri": 42.4,
            "cri_tier": "leaning_resistant",
            "resistant_count": 6,
            "mixed_count": 2,
            "welcoming_count": 2,
            "policy_summary": "State-by-state tax and grid policies.",
            "key_policies": ["50-state policy tracking"],
        },
        {
            "country": "IE",
            "country_name": "Ireland",
            "region": "Europe",
            "facility_count": 5,
            "avg_cri": 38.0,
            "cri_tier": "leaning_resistant",
            "resistant_count": 4,
            "mixed_count": 1,
            "welcoming_count": 0,
            "policy_summary": "EirGrid Dublin connection restrictions.",
            "key_policies": ["EirGrid large-load connection policy"],
        },
    ]
    states = [
        {
            "state": "VA",
            "state_name": "Virginia",
            "facility_count": 8,
            "avg_cri": 32.0,
            "cri_tier": "leaning_resistant",
            "actions_count": 20,
            "moratoriums_count": 3,
            "sales_tax_exemption": True,
            "incentive_status": "active_with_guardrails",
            "policy_summary": "Loudoun County pause and electricity tax.",
            "key_policies": ["Virginia Data Center Sales Tax Exemption"],
        },
    ]
    features = [
        {
            "properties": {
                "id": "landmark-test-va",
                "name": "Test Campus",
                "op": "QTS Data Centers",
                "cc": "US",
                "state": "VA",
                "city": "Ashburn",
                "cnty": "Loudoun County",
                "cri": 32.0,
                "mw": 500,
                "srcN": 2,
                "nAct": 5,
            }
        }
    ]
    meta = {
        "generated_at": "2026-12-11T00:00:00+00:00",
        "global_avg_cri": 52.4,
        "national_avg_cri": 42.4,
        "counts": {
            "facilities": 15,
            "countries_covered": 2,
            "states_covered": 1,
            "civic_actions": 20,
            "polls": 18,
            "sentiment_items": 50,
            "reddit_posts": 12,
            "news_articles": 38,
        },
    }

    written = generate_seo_pages(tmp_path, countries, states, features, meta)
    assert written == 5  # 2 countries + 1 state + /regions/ + /about/

    llms = (tmp_path / "llms.txt").read_text(encoding="utf-8")
    assert "# DataCentersInfo" in llms
    assert "https://datacentersinfo.com/about/" in llms
    assert "https://datacentersinfo.com/regions/us/virginia/" in llms

    about_html = (tmp_path / "about" / "index.html").read_text(encoding="utf-8")
    assert '"@type": "AboutPage"' in about_html
    assert '"@type": "FAQPage"' in about_html
    assert '"@type": "BreadcrumbList"' in about_html

    us_html = (tmp_path / "regions" / "united-states" / "index.html").read_text(encoding="utf-8")
    assert "/regions/us/virginia/" in us_html
    assert '"@type": "FAQPage"' in us_html

    sitemap = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert "<loc>https://datacentersinfo.com/about/</loc>" in sitemap
    robots = (tmp_path / "robots.txt").read_text(encoding="utf-8")
    assert "OAI-SearchBot" in robots
    assert "Sitemap: https://datacentersinfo.com/sitemap.xml" in robots


def test_export_computes_us_national_avg_cri_separately_from_global(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "export_test.sqlite"
    conn = init_db(db_file, reset=True)
    now = utc_now_iso()

    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'us-1', 'US Site', 'Equinix', 'operating', 'colocation',
            NULL, 'Ashburn', 'Loudoun County', 'VA', 'US', 'United States',
            'North America', '20147', 39.016, -77.459, 100, NULL, NULL, NULL, NULL, NULL,
            NULL, 1, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    conn.execute(
        """
        INSERT INTO cri_scores VALUES (
            'us-1', 40.0, 'leaning_resistant', 40.0, 40.0, 40.0, 40.0, 0.8, 'high',
            0, 0, 0, 0, 'state', NULL, '[]', '[]', '[]', ?
        )
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'ae-1', 'UAE Site', 'G42', 'operating', 'hyperscale',
            NULL, 'Abu Dhabi', NULL, 'Abu Dhabi', 'AE', 'United Arab Emirates',
            'Middle East & Africa', NULL, 24.428, 54.616, 500, NULL, NULL, NULL, NULL, NULL,
            NULL, 1, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    conn.execute(
        """
        INSERT INTO cri_scores VALUES (
            'ae-1', 80.0, 'strongly_welcoming', 80.0, 80.0, 80.0, 80.0, 0.8, 'high',
            0, 0, 0, 0, 'global', NULL, '[]', '[]', '[]', ?
        )
        """,
        (now,),
    )
    conn.execute(
        "INSERT INTO state_policies VALUES ('VA', 'Virginia', 'active_with_guardrails', 1, 42.0, 'Summary', '[]', '[]', ?)",
        (now,),
    )
    conn.commit()

    monkeypatch.setattr("atlas_pipeline.export.PROCESSED_DIR", tmp_path)
    meta = export_artifacts(conn, copy_to_web=False)
    conn.close()

    assert meta["global_avg_cri"] == 60.0
    assert meta["national_avg_cri"] == 40.0


def test_seed_json_files_are_valid_and_consistent():
    polls = json.loads((SEED_DIR / "polls.json").read_text(encoding="utf-8"))
    poll_ids = set()
    for p in polls:
        assert p["id"] not in poll_ids
        poll_ids.add(p["id"])
        assert sanitize_http_url(p["url"]) is not None, f"Invalid poll URL: {p['id']}"
        assert 0.0 <= float(p["support_pct"]) <= 100.0
        assert 0.0 <= float(p["oppose_pct"]) <= 100.0
        assert float(p["support_pct"]) + float(p["oppose_pct"]) <= 100.0

    for fname in ("landmark_facilities.json", "global_landmark_facilities.json"):
        rows = json.loads((SEED_DIR / fname).read_text(encoding="utf-8"))
        seen_ids = set()
        for row in rows:
            assert row["id"] not in seen_ids
            seen_ids.add(row["id"])
            cc = normalize_country(row.get("country", "US"))
            assert cc is not None
            lat, lng = float(row["lat"]), float(row["lng"])
            if cc == "US":
                assert is_valid_us_coord(lat, lng), f"Bad US landmark coords: {row['id']}"
                assert is_coord_consistent_with_state(lat, lng, row["state"]), f"State mismatch: {row['id']}"
            else:
                assert is_coord_in_country(lat, lng, cc), f"Bad country landmark coords: {row['id']}"
            assert row["status"] in {"operating", "under_construction", "proposed", "cancelled", "unknown"}

    state_pols = json.loads((SEED_DIR / "state_policies.json").read_text(encoding="utf-8"))
    assert len(state_pols) == 51
    country_pols = json.loads((SEED_DIR / "country_policies.json").read_text(encoding="utf-8"))
    assert len(country_pols) >= 46
    global_acts = json.loads((SEED_DIR / "global_civic_actions.json").read_text(encoding="utf-8"))
    assert len({a["id"] for a in global_acts}) == len(global_acts)
