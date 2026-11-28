"""Lightweight zero-dependency HTTP API over the centralized atlas.sqlite database.

Run locally with:
    python3 api/server.py

Provides spatial nearest-facility search, full facility CRI details, state summaries,
and live community sentiment filtering for datacentersinfo.com or third-party consumers.
"""

from __future__ import annotations

import json
import math
import os
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = REPO_ROOT / "data" / "processed" / "atlas.sqlite"
EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


class AtlasAPIHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("X-Powered-By", "datacentersinfo.com")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/submissions":
            self._send_json(404, {"error": "Unknown POST endpoint", "endpoints": ["/api/submissions"]})
            return
        if not DB_PATH.exists():
            self._send_json(503, {"error": "Centralized database not built yet."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 32768:
            self._send_json(400, {"error": "Invalid request payload size"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Malformed JSON payload"})
            return

        signal_type = str(payload.get("signal_type", "")).strip()
        location = str(payload.get("location", "")).strip()
        details = str(payload.get("details", "")).strip()
        if signal_type not in {"missing_site", "civic_action", "complaint", "correction"}:
            self._send_json(400, {"error": "Invalid signal_type"})
            return
        if not location or len(details) < 10:
            self._send_json(400, {"error": "Location and at least 10 characters of details are required"})
            return

        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        conn = get_db()
        try:
            cur = conn.execute(
                """
                INSERT INTO community_submissions (
                    signal_type, facility_id, facility_name, location, country, state,
                    lat, lng, details, source_url, reporter_role, status, submitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    signal_type,
                    (payload.get("facility_id") or None),
                    (str(payload.get("facility_name", "")).strip()[:200] or None),
                    location[:250],
                    (str(payload.get("country", "")).strip()[:4].upper() or None),
                    (str(payload.get("state", "")).strip()[:60] or None),
                    payload.get("lat"),
                    payload.get("lng"),
                    details[:4000],
                    (str(payload.get("source_url", "")).strip()[:500] or None),
                    (str(payload.get("reporter_role", "")).strip()[:80] or None),
                    now,
                ),
            )
            conn.commit()
            self._send_json(201, {"status": "received", "id": cur.lastrowid, "submitted_at": now})
        finally:
            conn.close()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if not DB_PATH.exists():
            self._send_json(503, {"error": "Centralized database not built yet. Run atlas_pipeline first."})
            return

        if parsed.path == "/api/health":
            conn = get_db()
            try:
                run = conn.execute("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 1").fetchone()
                self._send_json(200, {"status": "ok", "site": "datacentersinfo.com", "latest_run": dict(run) if run else None})
            finally:
                conn.close()
            return

        if parsed.path == "/api/nearby":
            try:
                lat = float(params["lat"][0])
                lng = float(params["lng"][0])
            except (KeyError, ValueError):
                self._send_json(400, {"error": "Required numeric query parameters: lat, lng"})
                return
            radius = min(500.0, max(1.0, float(params.get("radius", ["50"])[0])))
            limit = min(100, max(1, int(params.get("limit", ["25"])[0])))

            # Bounding box prefilter in degrees (~69 mi/deg lat)
            dlat = radius / 68.5
            dlng = radius / max(10.0, 68.5 * math.cos(math.radians(lat)))

            conn = get_db()
            try:
                rows = conn.execute(
                    """
                    SELECT f.*, c.cri_score, c.cri_tier, c.activism_score, c.legislation_score,
                           c.polling_score, c.sentiment_score, c.confidence, c.confidence_tier,
                           c.nearby_actions_count, c.nearby_moratoriums_count, c.top_issues_json
                    FROM facilities f
                    JOIN cri_scores c ON f.id = c.facility_id
                    WHERE f.lat BETWEEN ? AND ? AND f.lng BETWEEN ? AND ?
                    """,
                    (lat - dlat, lat + dlat, lng - dlng, lng + dlng),
                ).fetchall()
                results = []
                for r in rows:
                    dist = haversine_miles(lat, lng, r["lat"], r["lng"])
                    if dist <= radius:
                        item = dict(r)
                        item["distance_miles"] = round(dist, 2)
                        item["distance_km"] = round(dist * 1.60934, 2)
                        item["top_issues"] = json.loads(item.pop("top_issues_json") or "[]")
                        item["sources"] = json.loads(item.pop("sources_json") or "[]")
                        results.append(item)
                results.sort(key=lambda x: x["distance_miles"])
                self._send_json(200, {"query": {"lat": lat, "lng": lng, "radius_miles": radius}, "count": len(results[:limit]), "results": results[:limit]})
            finally:
                conn.close()
            return

        if parsed.path.startswith("/api/facilities/"):
            fid = parsed.path.removeprefix("/api/facilities/").strip()
            conn = get_db()
            try:
                row = conn.execute(
                    """
                    SELECT f.*, c.cri_score, c.cri_tier, c.activism_score, c.legislation_score,
                           c.polling_score, c.sentiment_score, c.confidence, c.confidence_tier,
                           c.nearby_actions_count, c.nearby_moratoriums_count, c.nearby_lawsuits_count,
                           c.poll_scope, c.poll_id, c.top_issues_json, c.nearby_action_ids_json,
                           c.matched_sentiment_ids_json
                    FROM facilities f JOIN cri_scores c ON f.id = c.facility_id
                    WHERE f.id = ?
                    """,
                    (fid,),
                ).fetchone()
                if not row:
                    self._send_json(404, {"error": "Facility not found"})
                    return
                item = dict(row)
                act_ids = json.loads(item.pop("nearby_action_ids_json") or "[]")
                sent_ids = json.loads(item.pop("matched_sentiment_ids_json") or "[]")
                item["top_issues"] = json.loads(item.pop("top_issues_json") or "[]")
                item["sources"] = json.loads(item.pop("sources_json") or "[]")
                if act_ids:
                    placeholders = ",".join("?" for _ in act_ids)
                    item["nearby_actions"] = [
                        dict(r) for r in conn.execute(f"SELECT * FROM civic_actions WHERE id IN ({placeholders})", act_ids).fetchall()
                    ]
                else:
                    item["nearby_actions"] = []
                if sent_ids:
                    placeholders = ",".join("?" for _ in sent_ids)
                    item["sentiment_items"] = [
                        dict(r) for r in conn.execute(f"SELECT * FROM sentiment_items WHERE id IN ({placeholders})", sent_ids).fetchall()
                    ]
                else:
                    item["sentiment_items"] = []
                if item.get("poll_id"):
                    poll = conn.execute("SELECT * FROM polls WHERE id = ?", (item["poll_id"],)).fetchone()
                    item["poll"] = dict(poll) if poll else None
                self._send_json(200, item)
            finally:
                conn.close()
            return

        if parsed.path == "/api/states":
            conn = get_db()
            try:
                rows = conn.execute(
                    """
                    SELECT p.*, COUNT(f.id) AS facility_count, ROUND(AVG(c.cri_score), 1) AS avg_cri
                    FROM state_policies p
                    LEFT JOIN facilities f ON p.state = f.state
                    LEFT JOIN cri_scores c ON f.id = c.facility_id
                    GROUP BY p.state
                    ORDER BY facility_count DESC
                    """
                ).fetchall()
                self._send_json(200, {"states": [dict(r) for r in rows]})
            finally:
                conn.close()
            return

        if parsed.path == "/api/countries":
            conn = get_db()
            try:
                rows = conn.execute(
                    """
                    SELECT f.country, f.country_name, f.region, COUNT(f.id) AS facility_count,
                           ROUND(AVG(c.cri_score), 1) AS avg_cri, cp.incentive_status, cp.policy_score
                    FROM facilities f
                    JOIN cri_scores c ON f.id = c.facility_id
                    LEFT JOIN country_policies cp ON f.country = cp.country
                    GROUP BY f.country
                    ORDER BY facility_count DESC
                    """
                ).fetchall()
                self._send_json(200, {"countries": [dict(r) for r in rows]})
            finally:
                conn.close()
            return

        if parsed.path == "/api/sentiment":
            country_filter = (params.get("country", [""])[0] or "").upper()
            state_filter = (params.get("state", [""])[0] or "").upper()
            source_type = (params.get("type", [""])[0] or "").lower()
            limit = min(100, max(1, int(params.get("limit", ["40"])[0])))
            conn = get_db()
            try:
                clauses, args = [], []
                if country_filter:
                    clauses.append("country = ?")
                    args.append(country_filter)
                if state_filter:
                    clauses.append("state = ?")
                    args.append(state_filter)
                if source_type in ("reddit", "news"):
                    clauses.append("source_type = ?")
                    args.append(source_type)
                where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
                rows = conn.execute(
                    f"SELECT * FROM sentiment_items {where} ORDER BY COALESCE(published_at,'0000-00-00') DESC, engagement DESC LIMIT ?",
                    (*args, limit),
                ).fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["topics"] = json.loads(d.pop("topics_json") or "[]")
                    out.append(d)
                self._send_json(200, {"count": len(out), "items": out})
            finally:
                conn.close()
            return

        self._send_json(404, {"error": "Unknown endpoint", "endpoints": ["/api/health", "/api/nearby", "/api/facilities/<id>", "/api/countries", "/api/states", "/api/sentiment"]})


def main() -> None:
    port = int(os.environ.get("ATLAS_API_PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), AtlasAPIHandler)
    print(f"DataCentersInfo API listening on http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
