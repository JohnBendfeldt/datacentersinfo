"""End-to-end global CRI scoring tests verifying Resistance vs. Welcoming separation."""

from pathlib import Path

from atlas_pipeline.collectors.legislation import load_country_policies, load_state_policies
from atlas_pipeline.collectors.polling import load_polls
from atlas_pipeline.db import init_db, to_json, utc_now_iso
from atlas_pipeline.scoring import classify_cri_tier, compute_all_cri_scores


def test_cri_separates_resistant_vs_welcoming_global_and_us(tmp_path: Path):
    db_file = tmp_path / "test_global_atlas.sqlite"
    conn = init_db(db_file, reset=True)
    now = utc_now_iso()

    for p in load_state_policies():
        conn.execute(
            "INSERT INTO state_policies VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                p["state"], p["state_name"], p["incentive_status"], int(p["sales_tax_exemption"]),
                float(p["policy_score"]), p["summary"], to_json(p["key_policies"]),
                to_json(p["source_urls"]), now,
            ),
        )
    for p in load_country_policies():
        conn.execute(
            "INSERT INTO country_policies VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                p["country"], p["country_name"], p["region"], p["incentive_status"],
                float(p["policy_score"]), p["summary"], to_json(p["key_policies"]),
                to_json(p["source_urls"]), now,
            ),
        )
    for poll in load_polls():
        conn.execute(
            "INSERT INTO polls VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                poll["id"], poll["scope"], poll.get("country"), poll.get("state"), poll.get("county"),
                poll["pollster"], poll["title"], poll["field_date"], poll.get("sample_size"),
                poll.get("margin_of_error"), poll["support_pct"], poll["oppose_pct"],
                poll.get("neutral_pct"), poll["question_summary"], poll["url"], poll["poll_score"],
            ),
        )

    # 1) US Contested NJ site next to municipal ban
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'test-nj-contested', 'Contested NJ Campus', 'MegaCloud', 'proposed', 'hyperscale',
            '100 Main St', 'Millville', 'Cumberland County', 'NJ', 'US', 'United States',
            'North America', '08332', 39.402, -75.039, 500, NULL, NULL, 2000, NULL, NULL,
            NULL, 2, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    # 2) US Welcoming WY site
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'test-wy-welcoming', 'Cheyenne Cloud Campus', 'Microsoft', 'operating', 'hyperscale',
            '6701 Campstool Rd', 'Cheyenne', 'Laramie County', 'WY', 'US', 'United States',
            'North America', '82007', 41.121, -104.736, 540, NULL, NULL, 3200, NULL, NULL,
            NULL, 2, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    # 3) Global Resistant site: Dublin Ireland under EirGrid moratorium
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'test-ie-dublin', 'Dublin Grange Castle Campus', 'Microsoft', 'operating', 'hyperscale',
            'Grange Castle', 'Dublin', 'South Dublin', 'Dublin', 'IE', 'Ireland',
            'Europe', 'D22', 53.322, -6.438, 450, NULL, NULL, 3000, NULL, NULL,
            NULL, 2, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    # 4) Global Welcoming site: Abu Dhabi UAE AI Campus
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'test-ae-abudhabi', 'Stargate UAE Campus', 'G42 / OpenAI', 'under_construction', 'hyperscale',
            'Masdar AI Zone', 'Abu Dhabi', NULL, 'Abu Dhabi', 'AE', 'United Arab Emirates',
            'Middle East & Africa', NULL, 24.428, 54.616, 5000, NULL, NULL, 30000, NULL, NULL,
            NULL, 2, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )

    conn.execute(
        """
        INSERT INTO civic_actions VALUES (
            'act-nj-ban', 'Millville Board of Commissioners', 'US', 'NJ', 'Cumberland County',
            39.403, -75.040, 'local', '["moratorium","ordinance"]', '["zoning","grid_energy"]',
            '2026-05-01', 'passed', 'win', 'MegaCloud', 'Contested NJ Campus', 500, 2000,
            '["Citizens Against Sprawl"]', NULL, 1200, 'Total municipal data center ban passed.',
            '[]', -0.90, 'test', ?
        )
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT INTO civic_actions VALUES (
            'act-ie-dublin', 'Greater Dublin EirGrid Moratorium', 'IE', 'Dublin', 'South Dublin',
            53.340, -6.300, 'local', '["moratorium","public_comment"]', '["grid_energy","environmental"]',
            '2026-11-07', 'active', 'win', 'Microsoft', 'Dublin Cap', 1000, NULL,
            '["Friends of the Earth Ireland"]', NULL, 15000, 'Dublin grid moratorium active.',
            '[]', -0.92, 'test', ?
        )
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT INTO civic_actions VALUES (
            'act-ae-approve', 'Abu Dhabi Sovereign AI Zone', 'AE', 'Abu Dhabi', 'Abu Dhabi',
            24.450, 54.400, 'local', '["executive_order"]', '["tax_incentive"]',
            '2026-03-10', 'approved', 'loss', 'G42', 'Stargate UAE', 5000, 30000,
            '[]', NULL, NULL, 'Fast-tracked 5 GW sovereign AI compute zone.',
            '[]', 0.85, 'test', ?
        )
        """,
        (now,),
    )
    conn.commit()

    count = compute_all_cri_scores(conn)
    assert count == 4

    nj = conn.execute("SELECT * FROM cri_scores WHERE facility_id = 'test-nj-contested'").fetchone()
    wy = conn.execute("SELECT * FROM cri_scores WHERE facility_id = 'test-wy-welcoming'").fetchone()
    ie = conn.execute("SELECT * FROM cri_scores WHERE facility_id = 'test-ie-dublin'").fetchone()
    ae = conn.execute("SELECT * FROM cri_scores WHERE facility_id = 'test-ae-abudhabi'").fetchone()

    assert nj["cri_score"] < 30.0
    assert wy["cri_score"] > 62.0
    assert ie["cri_score"] < 32.0
    assert ae["cri_score"] > 72.0
    assert ae["cri_tier"] == "strongly_welcoming"
    assert classify_cri_tier(50.0) == "mixed"
    conn.close()
