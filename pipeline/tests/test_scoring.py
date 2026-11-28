"""End-to-end scoring tests verifying Resistance vs. Welcoming CRI separation."""

from pathlib import Path

from atlas_pipeline.collectors.legislation import load_state_policies
from atlas_pipeline.collectors.polling import load_polls
from atlas_pipeline.db import init_db, to_json, utc_now_iso
from atlas_pipeline.scoring import classify_cri_tier, compute_all_cri_scores


def test_cri_separates_resistant_vs_welcoming_sites(tmp_path: Path):
    db_file = tmp_path / "test_atlas.sqlite"
    conn = init_db(db_file, reset=True)
    now = utc_now_iso()

    # Load real state policies & polls
    for p in load_state_policies():
        conn.execute(
            """
            INSERT INTO state_policies VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["state"], p["state_name"], p["incentive_status"], int(p["sales_tax_exemption"]),
                float(p["policy_score"]), p["summary"], to_json(p["key_policies"]),
                to_json(p["source_urls"]), now,
            ),
        )
    for poll in load_polls():
        conn.execute(
            """
            INSERT INTO polls VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                poll["id"], poll["scope"], poll["state"], poll["county"], poll["pollster"],
                poll["title"], poll["field_date"], poll["sample_size"], poll["margin_of_error"],
                poll["support_pct"], poll["oppose_pct"], poll["neutral_pct"],
                poll["question_summary"], poll["url"], poll["poll_score"],
            ),
        )

    # Insert 2 contrasting facilities:
    # 1) Contested NJ facility right next to a passed moratorium & lawsuit
    # 2) Operating WY facility in welcoming policy state with zero opposition
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'test-nj-contested', 'Contested NJ Campus', 'MegaCloud', 'proposed', 'hyperscale',
            '100 Main St', 'Millville', 'Cumberland County', 'NJ', '08332',
            39.402, -75.039, 500, NULL, NULL, 2000, NULL, NULL, NULL, 2, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'test-wy-welcoming', 'Cheyenne Cloud Campus', 'Microsoft', 'operating', 'hyperscale',
            '6701 Campstool Rd', 'Cheyenne', 'Laramie County', 'WY', '82007',
            41.121, -104.736, 540, NULL, NULL, 3200, NULL, NULL, NULL, 2, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    conn.execute(
        """
        INSERT INTO civic_actions VALUES (
            'act-nj-ban', 'Millville Board of Commissioners', 'NJ', 'Cumberland County',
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
        INSERT INTO sentiment_items VALUES (
            'sent-nj-1', 'reddit', 'r/newjersey', 'Millville residents celebrate ban on noisy data center',
            'Residents opposed utility bill hikes.', 'https://reddit.com/r/newjersey/1', '2026-05-02',
            'NJ', 'Millville', 39.402, -75.039, 120, -0.75, 'resistant', '["power_bills","moratorium_ban"]',
            NULL, ?
        )
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT INTO sentiment_items VALUES (
            'sent-wy-1', 'news', 'Wyoming Tribune', 'Cheyenne celebrates data center tax revenue and jobs boom',
            'School districts receive new funding.', 'https://example.com/wy', '2026-05-02',
            'WY', 'Cheyenne', 41.121, -104.736, 60, 0.72, 'welcoming', '["jobs_tax_revenue"]',
            NULL, ?
        )
        """,
        (now,),
    )
    conn.commit()

    count = compute_all_cri_scores(conn)
    assert count == 2

    nj = conn.execute("SELECT * FROM cri_scores WHERE facility_id = 'test-nj-contested'").fetchone()
    wy = conn.execute("SELECT * FROM cri_scores WHERE facility_id = 'test-wy-welcoming'").fetchone()

    assert nj["cri_score"] < 30.0
    assert nj["cri_tier"] == "strongly_resistant"
    assert nj["nearby_moratoriums_count"] == 1
    assert wy["cri_score"] > 62.0
    assert wy["cri_tier"] in ("leaning_welcoming", "strongly_welcoming")
    assert wy["cri_score"] - nj["cri_score"] > 35.0
    assert classify_cri_tier(50.0) == "mixed"
    conn.close()
