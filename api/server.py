"""Lightweight zero-dependency HTTP API over the centralized atlas.sqlite database.

Run locally with:
    python3 api/server.py

Provides spatial nearest-facility search, full facility CRI details, state summaries,
and live community sentiment filtering for datacentersinfo.com or third-party consumers.
"""

from __future__ import annotations

import ipaddress
import json
import math
import os
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = REPO_ROOT / "data" / "processed" / "atlas.sqlite"
EARTH_RADIUS_MILES = 3958.7613
MAX_BODY_BYTES = 32768
MAX_IN_CLAUSE_IDS = 50
DEFAULT_ALLOWED_POST_ORIGINS = frozenset({
    "https://datacentersinfo.com",
    "https://www.datacentersinfo.com",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
})


def _get_allowed_post_origins() -> set[str]:
    raw = os.environ.get("ATLAS_CORS_ORIGINS", "").strip()
    if not raw:
        return set(DEFAULT_ALLOWED_POST_ORIGINS)
    return {
        item.strip().rstrip("/")
        for item in raw.split(",")
        if item.strip() and item.strip() != "*"
    }


def _is_loopback_address(addr: str) -> bool:
    try:
        return ipaddress.ip_address(addr).is_loopback
    except ValueError:
        return False


def sanitize_http_url(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    if any(ord(ch) <= 0x1F or ord(ch) == 0x7F for ch in raw):
        return None
    cleaned = raw.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        return None
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return None
    return cleaned[:500]


def _parse_finite_float(raw: object, lo: float, hi: float) -> float | None:
    if isinstance(raw, bool):
        return None
    try:
        val = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val) or not (lo <= val <= hi):
        return None
    return val


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP rate limiter for write endpoints."""

    def __init__(
        self,
        max_requests: int = 15,
        window_seconds: int = 600,
        max_keys: int = 4096,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max(1, max_keys)
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, now: float | None = None) -> tuple[bool, int]:
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        with self._lock:
            if key not in self._hits and len(self._hits) >= self.max_keys:
                stale = [k for k, dq in self._hits.items() if not dq or dq[-1] <= cutoff]
                for k in stale:
                    del self._hits[k]
                while len(self._hits) >= self.max_keys:
                    oldest_key = next(iter(self._hits))
                    del self._hits[oldest_key]
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(math.ceil(bucket[0] + self.window_seconds - ts)))
                return False, retry_after
            bucket.append(ts)
            # Prune idle keys periodically to keep memory bounded
            if len(self._hits) > min(2048, self.max_keys):
                stale = [k for k, dq in self._hits.items() if not dq or dq[-1] <= cutoff]
                for k in stale:
                    del self._hits[k]
            return True, 0


SUBMISSION_RATE_LIMITER = SlidingWindowRateLimiter(
    max_requests=max(1, int(os.environ.get("ATLAS_RATE_LIMIT_MAX", "15"))),
    window_seconds=max(10, int(os.environ.get("ATLAS_RATE_LIMIT_WINDOW", "600"))),
)


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


class AtlasAPIHandler(BaseHTTPRequestHandler):
    timeout = 15

    def version_string(self) -> str:
        return "datacentersinfo-api"

    def _resolve_post_cors_origin(self) -> str | None:
        allowed = _get_allowed_post_origins()
        origin = (self.headers.get("Origin") or "").strip().rstrip("/")
        if origin and origin != "*" and origin in allowed:
            return origin
        return None

    def _resolve_client_ip(self) -> str:
        peer_ip = self.client_address[0] if self.client_address else "unknown"
        if os.environ.get("ATLAS_TRUST_CF_PROXY", "").strip() == "1" and _is_loopback_address(peer_ip):
            cf_ip = (self.headers.get("CF-Connecting-IP") or "").strip()
            if cf_ip:
                try:
                    return str(ipaddress.ip_address(cf_ip))
                except ValueError:
                    pass
        return peer_ip

    def _send_security_headers(self, *, no_store: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if no_store:
            self.send_header("Cache-Control", "no-store")

    def _send_json(
        self,
        status: int,
        payload: object,
        *,
        cors_origin: str | None = "*",
        extra_headers: dict[str, str] | None = None,
        no_store: bool = False,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if cors_origin:
            self.send_header("Access-Control-Allow-Origin", cors_origin)
            if cors_origin != "*":
                self.send_header("Vary", "Origin")
        self._send_security_headers(no_store=no_store or status >= 400)
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/submissions":
            cors_origin = self._resolve_post_cors_origin()
            self.send_response(204)
            if cors_origin:
                self.send_header("Access-Control-Allow-Origin", cors_origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self._send_security_headers(no_store=True)
            self.end_headers()
            return

        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self._send_security_headers()
        self.end_headers()

    def do_POST(self) -> None:
        try:
            self._handle_post()
        except Exception:
            self.log_error("Unhandled exception during POST %s", self.path)
            self._send_json(
                500,
                {"error": "Internal server error"},
                cors_origin=None,
                no_store=True,
            )

    def _handle_post(self) -> None:
        parsed = urlparse(self.path)
        cors_origin = self._resolve_post_cors_origin()
        if parsed.path != "/api/submissions":
            self._send_json(
                404,
                {"error": "Unknown POST endpoint", "endpoints": ["/api/submissions"]},
                cors_origin=cors_origin,
                no_store=True,
            )
            return

        raw_origin = self.headers.get("Origin")
        if raw_origin is not None:
            normalized_origin = raw_origin.strip().rstrip("/")
            if not normalized_origin or normalized_origin not in _get_allowed_post_origins():
                self._send_json(
                    403,
                    {"error": "Origin not allowed"},
                    cors_origin=None,
                    no_store=True,
                )
                return

        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self._send_json(
                415,
                {"error": "Unsupported Media Type: expected application/json"},
                cors_origin=cors_origin,
                no_store=True,
            )
            return

        if not DB_PATH.exists():
            self._send_json(
                503,
                {"error": "Centralized database not built yet."},
                cors_origin=cors_origin,
                no_store=True,
            )
            return

        client_ip = self._resolve_client_ip()
        allowed, retry_after = SUBMISSION_RATE_LIMITER.allow(client_ip)
        if not allowed:
            self._send_json(
                429,
                {"error": "Too many submissions from this address. Please try again later."},
                cors_origin=cors_origin,
                extra_headers={"Retry-After": str(retry_after)},
                no_store=True,
            )
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY_BYTES:
            self._send_json(
                400,
                {"error": "Invalid request payload size"},
                cors_origin=cors_origin,
                no_store=True,
            )
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(
                400,
                {"error": "Malformed JSON payload"},
                cors_origin=cors_origin,
                no_store=True,
            )
            return
        if not isinstance(payload, dict):
            self._send_json(
                400,
                {"error": "JSON payload must be an object"},
                cors_origin=cors_origin,
                no_store=True,
            )
            return

        signal_type = str(payload.get("signal_type", "")).strip()
        location = str(payload.get("location", "")).strip()
        details = str(payload.get("details", "")).strip()
        if signal_type not in {"missing_site", "civic_action", "complaint", "correction"}:
            self._send_json(400, {"error": "Invalid signal_type"}, cors_origin=cors_origin, no_store=True)
            return
        if not location or len(details) < 10:
            self._send_json(
                400,
                {"error": "Location and at least 10 characters of details are required"},
                cors_origin=cors_origin,
                no_store=True,
            )
            return

        raw_fid = payload.get("facility_id")
        if raw_fid is not None and not isinstance(raw_fid, str):
            self._send_json(400, {"error": "Invalid facility_id"}, cors_origin=cors_origin, no_store=True)
            return
        facility_id = raw_fid.strip()[:120] if isinstance(raw_fid, str) and raw_fid.strip() else None

        raw_lat = payload.get("lat")
        raw_lng = payload.get("lng")
        lat: float | None = None
        lng: float | None = None
        if raw_lat is not None or raw_lng is not None:
            lat = _parse_finite_float(raw_lat, -90.0, 90.0)
            lng = _parse_finite_float(raw_lng, -180.0, 180.0)
            if lat is None or lng is None:
                self._send_json(
                    400,
                    {"error": "Invalid coordinates: lat must be in [-90, 90] and lng in [-180, 180]"},
                    cors_origin=cors_origin,
                    no_store=True,
                )
                return

        raw_url = payload.get("source_url")
        source_url: str | None = None
        if raw_url is not None and str(raw_url).strip():
            source_url = sanitize_http_url(raw_url)
            if source_url is None:
                self._send_json(
                    400,
                    {"error": "Invalid source_url: must be an http:// or https:// URL"},
                    cors_origin=cors_origin,
                    no_store=True,
                )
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
                    facility_id,
                    (str(payload.get("facility_name") or "").strip()[:200] or None),
                    location[:250],
                    (str(payload.get("country") or "").strip()[:4].upper() or None),
                    (str(payload.get("state") or "").strip()[:60] or None),
                    lat,
                    lng,
                    details[:4000],
                    source_url,
                    (str(payload.get("reporter_role") or "").strip()[:80] or None),
                    now,
                ),
            )
            conn.commit()
            self._send_json(
                201,
                {"status": "received", "id": cur.lastrowid, "submitted_at": now},
                cors_origin=cors_origin,
                no_store=True,
            )
        finally:
            conn.close()

    def do_GET(self) -> None:
        try:
            self._handle_get()
        except Exception:
            self.log_error("Unhandled exception during GET %s", self.path)
            self._send_json(500, {"error": "Internal server error"}, no_store=True)

    def _handle_get(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if not DB_PATH.exists():
            self._send_json(503, {"error": "Centralized database not built yet. Run atlas_pipeline first."})
            return

        if parsed.path == "/api/health":
            conn = get_db()
            try:
                run = conn.execute("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 1").fetchone()
                latest_run = dict(run) if run else None
                if latest_run is not None:
                    latest_run.pop("notes", None)
                self._send_json(200, {"status": "ok", "site": "datacentersinfo.com", "latest_run": latest_run})
            finally:
                conn.close()
            return

        if parsed.path == "/api/nearby":
            lat = _parse_finite_float((params.get("lat") or [None])[0], -90.0, 90.0)
            lng = _parse_finite_float((params.get("lng") or [None])[0], -180.0, 180.0)
            if lat is None or lng is None:
                self._send_json(400, {"error": "Required numeric query parameters: lat [-90, 90], lng [-180, 180]"})
                return
            radius = _parse_finite_float((params.get("radius") or ["50"])[0], 1.0, 500.0)
            if radius is None:
                self._send_json(400, {"error": "Invalid radius parameter: must be a finite number in [1, 500]"})
                return
            try:
                limit = min(100, max(1, int((params.get("limit") or ["25"])[0])))
            except ValueError:
                self._send_json(400, {"error": "Invalid limit parameter: must be an integer"})
                return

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
            if not fid or len(fid) > 120:
                self._send_json(400, {"error": "Invalid facility id"})
                return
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
                raw_act_ids = json.loads(item.pop("nearby_action_ids_json") or "[]")
                raw_sent_ids = json.loads(item.pop("matched_sentiment_ids_json") or "[]")
                act_ids = [x for x in raw_act_ids if isinstance(x, str)][:MAX_IN_CLAUSE_IDS] if isinstance(raw_act_ids, list) else []
                sent_ids = [x for x in raw_sent_ids if isinstance(x, str)][:MAX_IN_CLAUSE_IDS] if isinstance(raw_sent_ids, list) else []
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
                    LEFT JOIN facilities f ON p.state = f.state AND f.country = 'US'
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
            country_filter = (params.get("country", [""])[0] or "").strip().upper()[:4]
            state_filter = (params.get("state", [""])[0] or "").strip().upper()[:16]
            source_type = (params.get("type", [""])[0] or "").strip().lower()
            try:
                limit = min(100, max(1, int((params.get("limit") or ["40"])[0])))
            except ValueError:
                self._send_json(400, {"error": "Invalid limit parameter: must be an integer"})
                return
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
    host = os.environ.get("ATLAS_API_HOST", "127.0.0.1")
    port = int(os.environ.get("ATLAS_API_PORT", "8000"))
    server = ThreadingHTTPServer((host, port), AtlasAPIHandler)
    server.daemon_threads = True
    print(f"DataCentersInfo API listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
