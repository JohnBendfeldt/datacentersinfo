"""Smoke tests for the centralized global SQLite REST API (api/server.py)."""

import json
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[2] / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

import server as api_server  # noqa: E402
from atlas_pipeline.db import init_db, utc_now_iso  # noqa: E402


def test_api_nearby_countries_and_health(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "api_test.sqlite"
    conn = init_db(db_path, reset=True)
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'va-test-1', 'Test Ashburn Campus', 'Equinix', 'operating', 'colocation',
            '21715 Filigree Ct', 'Ashburn', 'Loudoun County', 'VA', 'US', 'United States',
            'North America', '20147', 39.0164, -77.4590, 120, NULL, NULL, 500, NULL, NULL,
            NULL, 2, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    conn.execute(
        """
        INSERT INTO cri_scores VALUES (
            'va-test-1', 38.5, 'leaning_resistant', 32.0, 44.0, 35.0, 46.0, 0.85, 'high',
            3, 1, 0, 2, 'state', NULL, '["grid_energy"]', '[]', '[]', ?
        )
        """,
        (now,),
    )
    conn.execute(
        "INSERT INTO state_policies VALUES ('VA', 'Virginia', 'active_with_guardrails', 1, 46.0, 'Summary', '[]', '[]', ?)",
        (now,),
    )
    conn.execute(
        "INSERT INTO country_policies VALUES ('US', 'United States', 'North America', 'active_with_guardrails', 52.0, 'Summary', '[]', '[]', ?)",
        (now,),
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(api_server, "DB_PATH", db_path)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), api_server.AtlasAPIHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    try:
        health = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5).read())
        assert health["status"] == "ok"
        assert health["site"] == "datacentersinfo.com"

        nearby = json.loads(
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/nearby?lat=39.0438&lng=-77.4874&radius=10&limit=5",
                timeout=5,
            ).read()
        )
        assert nearby["count"] == 1
        assert nearby["results"][0]["id"] == "va-test-1"
        assert nearby["results"][0]["distance_miles"] < 3.0

        countries = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/countries", timeout=5).read())
        assert len(countries["countries"]) == 1
        assert countries["countries"][0]["country"] == "US"

        detail = json.loads(
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/facilities/va-test-1", timeout=5).read()
        )
        assert detail["cri_score"] == 38.5

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=json.dumps({
                "signal_type": "civic_action",
                "location": "Ashburn, VA, US",
                "facility_id": "va-test-1",
                "details": "County planning commission scheduled a public zoning review hearing.",
                "source_url": "https://example.org/hearing",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        sub_res = json.loads(urllib.request.urlopen(req, timeout=5).read())
        assert sub_res["status"] == "received"
        assert sub_res["id"] >= 1
    finally:
        httpd.shutdown()
        httpd.server_close()
