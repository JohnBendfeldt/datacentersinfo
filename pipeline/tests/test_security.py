"""Security regression tests for API validation, rate limiting, XML parsing, URL sanitization, and SEO escaping."""

from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[2] / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

import server as api_server  # noqa: E402
from atlas_pipeline.collectors.http_cache import redact_url, safe_parse_xml  # noqa: E402
from atlas_pipeline.db import init_db, utc_now_iso  # noqa: E402
from atlas_pipeline.normalize import RawFacility, deduplicate_facilities, sanitize_http_url  # noqa: E402
from atlas_pipeline.seo_pages import _render_shell, _safe_json_ld  # noqa: E402


def test_sanitize_http_url_rejects_dangerous_schemes():
    for sanitizer in (sanitize_http_url, api_server.sanitize_http_url):
        assert sanitizer("https://datacentersinfo.com/regions/") == "https://datacentersinfo.com/regions/"
        assert sanitizer("http://example.org/test") == "http://example.org/test"
        assert sanitizer("javascript:alert(1)") is None
        assert sanitizer("JAVASCRIPT:alert(document.cookie)") is None
        assert sanitizer("data:text/html,<script>alert(1)</script>") is None
        assert sanitizer("vbscript:msgbox(1)") is None
        assert sanitizer("file:///etc/passwd") is None
        assert sanitizer("not-a-url") is None
        assert sanitizer("") is None
        assert sanitizer(None) is None
        # L-4: reject credentialed URLs, control chars, and whitespace
        assert sanitizer("https://user:pass@example.org/path") is None
        assert sanitizer("https://user@example.org/path") is None
        assert sanitizer("https://@example.org/path") is None
        assert sanitizer("https://example.org/foo bar") is None
        assert sanitizer("https://example.org/foo\tbar") is None
        assert sanitizer("https://example.org/\x00evil") is None
        assert sanitizer("https://example.org/a\r\nX-Injected: 1") is None
        assert sanitizer("https://example.org/a\x7fb") is None


def test_deduplication_strips_unsafe_website_and_source_urls():
    raw = [
        RawFacility(
            source="peeringdb",
            source_id="pdb-xss",
            name="Evil URL Test Facility",
            operator="Example Colo",
            country="US",
            state="VA",
            city="Ashburn",
            lat=39.0438,
            lng=-77.4874,
            website="javascript:alert(1)",
            source_url="data:text/html,boom",
            priority=80,
        )
    ]
    merged = deduplicate_facilities(raw)
    assert len(merged) == 1
    assert merged[0].website is None
    assert merged[0].sources[0]["url"] == ""


def test_redact_url_strips_api_keys_and_tokens():
    raw = "https://api.legiscan.com/?key=super-secret-123&op=getSearch&token=abc999&state=VA"
    redacted = redact_url(raw)
    assert "super-secret-123" not in redacted
    assert "abc999" not in redacted
    assert "key=REDACTED" in redacted
    assert "token=REDACTED" in redacted
    assert "state=VA" in redacted


def test_safe_parse_xml_allows_rss_and_blocks_doctype_xxe():
    valid_rss = "<rss><channel><item><title>Data center approved</title><link>https://example.org/1</link></item></channel></rss>"
    root = safe_parse_xml(valid_rss)
    assert root.findtext(".//title") == "Data center approved"

    xxe_payload = """<?xml version="1.0"?>
    <!DOCTYPE foo [ <!ENTITY xxe SYSTEM "file:///etc/passwd"> ]>
    <rss><channel><item><title>&xxe;</title></item></channel></rss>
    """
    with pytest.raises(ET.ParseError):
        safe_parse_xml(xxe_payload)

    billion_laughs = """<?xml version="1.0"?>
    <!DOCTYPE lolz [
      <!ENTITY lol "lol">
      <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
    ]>
    <rss>&lol2;</rss>
    """
    with pytest.raises(ET.ParseError):
        safe_parse_xml(billion_laughs)


def test_seo_json_ld_escapes_script_breakout():
    payload = {
        "@context": "https://schema.org",
        "name": 'Test </script><script>alert("xss")</script> & More',
    }
    encoded = _safe_json_ld(payload)
    assert "</script>" not in encoded
    assert "<script>" not in encoded
    assert "\\u003c/script\\u003e" in encoded

    html_doc = _render_shell(
        title='Test "Quote" <Tag>',
        description="Safe desc",
        canonical_path="/regions/test/",
        body_html="<p>Body</p>",
        json_ld=payload,
    )
    assert "</script><script>" not in html_doc


def _start_test_api(tmp_path: Path, monkeypatch, *, max_reqs: int = 15):
    db_path = tmp_path / "sec_test.sqlite"
    conn = init_db(db_path, reset=True)
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO facilities VALUES (
            'va-sec-1', 'Security Test Campus', 'Equinix', 'operating', 'colocation',
            '100 Test Way', 'Ashburn', 'Loudoun County', 'VA', 'US', 'United States',
            'North America', '20147', 39.0164, -77.4590, 80, NULL, NULL, 200, NULL, NULL,
            NULL, 1, 'test', '[]', ?, ?
        )
        """,
        (now, now),
    )
    conn.execute(
        """
        INSERT INTO cri_scores VALUES (
            'va-sec-1', 42.0, 'leaning_resistant', 35.0, 46.0, 38.0, 48.0, 0.8, 'high',
            1, 0, 0, 1, 'state', NULL, '["grid_energy"]', '[]', '[]', ?
        )
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT INTO pipeline_runs (started_at, finished_at, status, facilities_count, notes)
        VALUES (?, ?, 'completed', 1, 'internal secret debug note')
        """,
        (now, now),
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(api_server, "DB_PATH", db_path)
    monkeypatch.setattr(
        api_server,
        "SUBMISSION_RATE_LIMITER",
        api_server.SlidingWindowRateLimiter(max_requests=max_reqs, window_seconds=60),
    )
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), api_server.AtlasAPIHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def test_api_security_headers_and_input_validation(tmp_path: Path, monkeypatch):
    httpd, port = _start_test_api(tmp_path, monkeypatch, max_reqs=10)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            assert headers.get("x-content-type-options") == "nosniff"
            assert headers.get("x-frame-options") == "DENY"
            assert "default-src 'none'" in (headers.get("content-security-policy") or "")
            assert "x-powered-by" not in headers
            assert "python" not in (headers.get("server") or "").lower()
            health_body = json.loads(resp.read().decode("utf-8"))
            assert health_body["latest_run"] is not None
            assert "notes" not in health_body["latest_run"]

        # NaN / out-of-range / non-numeric query params must return 400 (never 500)
        for bad_qs in [
            "lat=nan&lng=-77.4",
            "lat=95&lng=-77.4",
            "lat=39.0&lng=-77.4&radius=abc",
            "lat=39.0&lng=-77.4&limit=notanint",
        ]:
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/nearby?{bad_qs}", timeout=5)
            assert exc_info.value.code == 400

        # Non-int limit on /api/sentiment returns 400
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/sentiment?limit=xyz", timeout=5)
        assert exc_info.value.code == 400

        # Malicious POST payloads (non-object JSON, javascript: source_url, credentialed URL, bad coords) return 400
        bad_bodies = [
            json.dumps(["not", "an", "object"]),
            json.dumps({
                "signal_type": "complaint",
                "location": "Ashburn, VA",
                "details": "Testing javascript URI rejection in source_url.",
                "source_url": "javascript:alert(1)",
            }),
            json.dumps({
                "signal_type": "complaint",
                "location": "Ashburn, VA",
                "details": "Testing credentialed URL rejection in source_url.",
                "source_url": "https://user:secret@example.org/report",
            }),
            json.dumps({
                "signal_type": "complaint",
                "location": "Ashburn, VA",
                "details": "Testing out of bounds latitude rejection.",
                "lat": 999.0,
                "lng": -77.4,
            }),
        ]
        for body in bad_bodies:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/submissions",
                data=body.encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(req, timeout=5)
            assert exc_info.value.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_api_submission_rate_limit_and_post_cors(tmp_path: Path, monkeypatch):
    httpd, port = _start_test_api(tmp_path, monkeypatch, max_reqs=2)
    try:
        valid_body = json.dumps({
            "signal_type": "civic_action",
            "location": "Ashburn, VA",
            "details": "County planning board announced a 90-day zoning review hearing.",
            "source_url": "https://example.org/zoning",
        }).encode("utf-8")

        # Allowed origin + application/json -> 201 and echoed Access-Control-Allow-Origin
        req1 = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Origin": "https://datacentersinfo.com",
            },
            method="POST",
        )
        with urllib.request.urlopen(req1, timeout=5) as resp1:
            assert resp1.status == 201
            assert resp1.headers.get("Access-Control-Allow-Origin") == "https://datacentersinfo.com"

        # Untrusted origin is rejected with 403 Forbidden and no Access-Control-Allow-Origin
        req_untrusted = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_untrusted:
            urllib.request.urlopen(req_untrusted, timeout=5)
        assert exc_untrusted.value.code == 403
        assert exc_untrusted.value.headers.get("Access-Control-Allow-Origin") is None

        # Non-JSON Content-Type (e.g. text/plain CSRF bypass) is rejected with 415 Unsupported Media Type
        req_text = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={"Content-Type": "text/plain", "Origin": "https://datacentersinfo.com"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_text:
            urllib.request.urlopen(req_text, timeout=5)
        assert exc_text.value.code == 415

        # Wildcard '*' in ATLAS_CORS_ORIGINS is never honored for POST routes
        monkeypatch.setenv("ATLAS_CORS_ORIGINS", "*")
        req_wild = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={"Content-Type": "application/json", "Origin": "https://datacentersinfo.com"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_wild:
            urllib.request.urlopen(req_wild, timeout=5)
        assert exc_wild.value.code == 403
        assert exc_wild.value.headers.get("Access-Control-Allow-Origin") is None
        monkeypatch.delenv("ATLAS_CORS_ORIGINS", raising=False)

        # Second valid submission succeeds (2/2)
        req2 = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req2, timeout=5) as resp2:
            assert resp2.status == 201

        # Third submission from same IP trips rate limit -> 429 + Retry-After
        req3 = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req3, timeout=5)
        assert exc_info.value.code == 429
        assert exc_info.value.headers.get("Retry-After") is not None
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_rate_limiter_max_keys_cap_evicts_oldest():
    limiter = api_server.SlidingWindowRateLimiter(max_requests=5, window_seconds=600, max_keys=3)
    for i in range(6):
        ok, _ = limiter.allow(f"198.51.100.{i}", now=100.0 + i)
        assert ok is True
        assert len(limiter._hits) <= 3
    assert set(limiter._hits.keys()) == {"198.51.100.3", "198.51.100.4", "198.51.100.5"}


def test_api_unhandled_exception_returns_generic_500_without_traceback(tmp_path: Path, monkeypatch):
    httpd, port = _start_test_api(tmp_path, monkeypatch, max_reqs=5)
    try:
        def _boom():
            raise RuntimeError("sensitive_db_path=/var/lib/secret.sqlite")

        monkeypatch.setattr(api_server, "get_db", _boom)
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5)
        assert exc_info.value.code == 500
        body = exc_info.value.read().decode("utf-8")
        assert json.loads(body) == {"error": "Internal server error"}
        assert "secret.sqlite" not in body
        assert "Traceback" not in body
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_http_cache_redirect_ssrf_and_cross_origin_header_stripping(tmp_path: Path, monkeypatch):
    from unittest.mock import MagicMock
    from atlas_pipeline.collectors import http_cache

    monkeypatch.setattr(http_cache, "RAW_DIR", tmp_path)
    monkeypatch.setattr(http_cache.time, "sleep", lambda _s: None)

    def _fake_getaddrinfo(host, port, *_args, **_kwargs):
        ip_map = {
            "api.source.example": "93.184.216.34",
            "cdn.other.example": "93.184.216.35",
            "internal.evil.example": "169.254.169.254",
            "private.evil.example": "10.0.0.5",
        }
        ip = ip_map.get(host, "127.0.0.1")
        return [(2, 1, 6, "", (ip, port))]

    monkeypatch.setattr(http_cache.socket, "getaddrinfo", _fake_getaddrinfo)

    def _resp(status: int, body: bytes = b"ok", headers: dict[str, str] | None = None):
        r = MagicMock()
        r.status_code = status
        r.headers = headers or {}
        r.encoding = "utf-8"
        r.iter_content.return_value = [body]
        r.__enter__.return_value = r
        r.__exit__.return_value = False
        return r

    # 1. Cross-origin HTTPS redirect strips Authorization and X-API-KEY
    seen_calls: list[tuple[str, dict[str, str]]] = []
    responses = [
        _resp(302, b"", {"Location": "https://cdn.other.example/feed.json"}),
        _resp(200, b'{"ok":true}'),
    ]

    def _mock_get(url, headers=None, **_kwargs):
        seen_calls.append((url, dict(headers or {})))
        return responses.pop(0)

    monkeypatch.setattr(http_cache.requests, "get", _mock_get)
    result = http_cache.fetch_text(
        "https://api.source.example/start",
        "redirect_strip_test",
        refresh=True,
        retries=1,
        headers={"Authorization": "Bearer topsecret", "X-API-KEY": "apikey123"},
    )
    assert result == '{"ok":true}'
    assert len(seen_calls) == 2
    assert seen_calls[0][1]["Authorization"] == "Bearer topsecret"
    assert seen_calls[0][1]["X-API-KEY"] == "apikey123"
    assert "Authorization" not in seen_calls[1][1]
    assert "X-API-KEY" not in seen_calls[1][1]

    # 2. Redirect to link-local/metadata IP, private IP, loopback, or HTTP downgrade is blocked
    for bad_location in [
        "https://internal.evil.example/latest/meta-data/",
        "https://private.evil.example/admin",
        "https://127.0.0.1/secret",
        "http://cdn.other.example/downgrade",
    ]:
        calls_bad = [_resp(302, b"", {"Location": bad_location})]
        monkeypatch.setattr(http_cache.requests, "get", lambda *a, **k: calls_bad.pop(0))
        blocked = http_cache.fetch_text(
            "https://api.source.example/start",
            "redirect_block_test",
            refresh=True,
            retries=1,
        )
        assert blocked is None


def test_caida_filename_validation_and_reddit_oauth_status_guard(monkeypatch):
    from unittest.mock import MagicMock
    from atlas_pipeline.collectors import peeringdb, reddit

    html_listing = """
    <a href="peeringdb_2_dump_2026_12_01.json">ok</a>
    <a href="peeringdb_2_dump_.._escape.json">bad traversal</a>
    <a href="peeringdb_2_dump_2026/../../etc/passwd.json">bad slash</a>
    <a href="peeringdb_2_dump_foo?bar=1.json">bad query</a>
    <a href="peeringdb_2_dump_2026_12_02.json">ok newer</a>
    """
    files = peeringdb._extract_caida_dump_filenames(html_listing)
    assert files == [
        "peeringdb_2_dump_2026_12_01.json",
        "peeringdb_2_dump_2026_12_02.json",
    ]

    # Reddit OAuth checks auth_resp.status_code == 200 before parsing JSON
    monkeypatch.setenv("REDDIT_CLIENT_ID", "cid")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "csec")
    bad_auth = MagicMock()
    bad_auth.status_code = 401
    bad_auth.iter_content.return_value = [b"<html>Unauthorized</html>"]
    bad_auth.__enter__.return_value = bad_auth
    bad_auth.__exit__.return_value = False
    monkeypatch.setattr(reddit.requests, "post", lambda *a, **k: bad_auth)
    assert reddit._collect_reddit_oauth() == []


def test_root_index_seo_shell_and_static_crawl_assets():
    import re

    repo_root = Path(__file__).resolve().parents[2]
    web_dir = repo_root / "web"
    pub_dir = web_dir / "public"
    index_html = (web_dir / "index.html").read_text(encoding="utf-8")

    # Non-empty semantic pre-rendered shell, scrollable wrapper, and noscript fallback
    assert "<main>" in index_html
    assert "<h1" in index_html
    assert "<noscript>" in index_html
    assert "overflow-y:auto" in index_html
    assert 'href="/regions/"' in index_html
    assert 'href="/about/"' in index_html

    # Open Graph & Twitter card metadata
    for required_meta in (
        'property="og:title"',
        'property="og:description"',
        'property="og:image"',
        'name="twitter:card"',
        'name="twitter:image:alt"',
        'rel="canonical"',
    ):
        assert required_meta in index_html, f"Missing {required_meta} in web/index.html"

    # Valid JSON-LD structured data and no inline executable scripts (CSP compliance)
    ld_matches = re.findall(
        r'<script\s+type="application/ld\+json">(.*?)</script>',
        index_html,
        flags=re.DOTALL,
    )
    assert len(ld_matches) == 1
    ld_data = json.loads(ld_matches[0])
    graph_types = {node.get("@type") for node in ld_data.get("@graph", [])}
    assert {"WebSite", "WebApplication", "Dataset", "FAQPage"}.issubset(graph_types)

    for tag in re.findall(r"<script\b[^>]*>", index_html):
        assert 'type="application/ld+json"' in tag or "src=" in tag, (
            f"Unexpected inline executable script in web/index.html: {tag}"
        )

    # Every pre-rendered /regions/... and /about/ link resolves to an existing static page
    internal_hrefs = set(re.findall(r'href="(/(?:regions|about)/[^"]*)"', index_html))
    assert len(internal_hrefs) >= 10
    for href in internal_hrefs:
        target = pub_dir / href.strip("/") / "index.html"
        assert target.exists(), f"Broken static link in web/index.html: {href}"

    # robots.txt and sitemap.xml exist and every sitemap URL resolves
    robots_txt = (pub_dir / "robots.txt").read_text(encoding="utf-8")
    assert "Sitemap: https://datacentersinfo.com/sitemap.xml" in robots_txt

    sitemap_root = ET.fromstring((pub_dir / "sitemap.xml").read_text(encoding="utf-8"))
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in sitemap_root.findall(".//s:loc", ns) if el.text]
    assert "https://datacentersinfo.com/" in locs
    assert "https://datacentersinfo.com/regions/" in locs
    assert "https://datacentersinfo.com/about/" in locs
    for loc in locs:
        rel = loc.replace("https://datacentersinfo.com", "")
        if rel == "/":
            continue
        assert (pub_dir / rel.strip("/") / "index.html").exists(), f"Missing sitemap target: {loc}"


def test_cloudflare_worker_canonical_redirects_and_security_headers():
    """Verify Wrangler config and web/worker.mjs enforce canonical HTTPS apex redirects and security headers."""
    import shutil
    import subprocess

    repo_root = Path(__file__).resolve().parents[2]
    root_wrangler = json.loads((repo_root / "wrangler.jsonc").read_text(encoding="utf-8"))
    web_wrangler = json.loads((repo_root / "web" / "wrangler.jsonc").read_text(encoding="utf-8"))

    assert root_wrangler["main"] == "./web/worker.mjs"
    assert root_wrangler["assets"]["binding"] == "ASSETS"
    assert "/*" in root_wrangler["assets"]["run_worker_first"]

    assert web_wrangler["main"] == "./worker.mjs"
    assert web_wrangler["assets"]["binding"] == "ASSETS"
    assert "/*" in web_wrangler["assets"]["run_worker_first"]

    headers_txt = (repo_root / "web" / "public" / "_headers").read_text(encoding="utf-8")
    assert "/sitemap.xml" in headers_txt
    assert "application/xml; charset=utf-8" in headers_txt

    worker_path = repo_root / "web" / "worker.mjs"
    assert worker_path.exists()

    if shutil.which("node"):
        script = f"""
        import assert from 'node:assert/strict';
        import worker from {json.dumps(worker_path.as_uri())};

        const mockEnv = {{
          ASSETS: {{
            async fetch(req) {{
              return new Response('ok:' + new URL(req.url).pathname, {{
                status: 200,
                headers: {{ 'Content-Type': 'text/html; charset=utf-8' }},
              }});
            }},
          }},
        }};

        // 1. www HTTPS -> apex HTTPS 301
        let res = await worker.fetch(new Request('https://www.datacentersinfo.com/regions/finland/?tab=1'), mockEnv);
        assert.equal(res.status, 301);
        assert.equal(res.headers.get('Location'), 'https://datacentersinfo.com/regions/finland/?tab=1');

        // 2. apex HTTP -> apex HTTPS 301
        res = await worker.fetch(new Request('http://datacentersinfo.com/about/'), mockEnv);
        assert.equal(res.status, 301);
        assert.equal(res.headers.get('Location'), 'https://datacentersinfo.com/about/');

        // 3. www HTTP -> apex HTTPS 301 with collapsed leading slashes
        res = await worker.fetch(new Request('http://www.datacentersinfo.com//regions/'), mockEnv);
        assert.equal(res.status, 301);
        assert.equal(res.headers.get('Location'), 'https://datacentersinfo.com/regions/');

        // 4. Canonical apex serves asset with OWASP headers and no X-Robots-Tag noindex
        res = await worker.fetch(new Request('https://datacentersinfo.com/regions/finland/'), mockEnv);
        assert.equal(res.status, 200);
        assert.equal(res.headers.get('X-Frame-Options'), 'DENY');
        assert.equal(res.headers.get('X-Content-Type-Options'), 'nosniff');
        assert.match(res.headers.get('Content-Security-Policy') || '', /default-src 'self'/);
        assert.equal(res.headers.get('X-Robots-Tag'), null);

        // 5. sitemap.xml gets explicit XML Content-Type
        res = await worker.fetch(new Request('https://datacentersinfo.com/sitemap.xml'), mockEnv);
        assert.equal(res.headers.get('Content-Type'), 'application/xml; charset=utf-8');

        // 6. og-card.png keeps cross-origin CORP
        res = await worker.fetch(new Request('https://datacentersinfo.com/og-card.png'), mockEnv);
        assert.equal(res.headers.get('Cross-Origin-Resource-Policy'), 'cross-origin');

        // 7. *.workers.dev preview URLs do not redirect and send X-Robots-Tag: noindex, nofollow
        res = await worker.fetch(new Request('https://pr-17-us-datacenter-atlas.example.workers.dev/'), mockEnv);
        assert.equal(res.status, 200);
        assert.equal(res.headers.get('X-Robots-Tag'), 'noindex, nofollow');

        const VALID_TOKEN = '0123456789abcdef0123456789abcdef';
        const EXPECTED_SNIPPET = `<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='${{JSON.stringify({{ token: VALID_TOKEN }})}}'></script>`;
        const htmlBody = '<html><body><h1>Atlas</h1></body></html>';

        const makeEnv = (token, handler) => ({{
          ...(token !== undefined ? {{ CF_WEB_ANALYTICS_TOKEN: token }} : {{}}),
          ASSETS: {{
            async fetch(req) {{
              if (handler) return handler(req);
              return new Response(htmlBody, {{
                status: 200,
                headers: {{
                  'Content-Type': 'text/html; charset=utf-8',
                  'Content-Length': String(htmlBody.length),
                }},
              }});
            }},
          }},
        }});

        // 8. Unset token: no beacon injected
        res = await worker.fetch(new Request('https://datacentersinfo.com/'), makeEnv(undefined));
        assert.equal(res.status, 200);
        assert.equal((await res.text()).includes('cloudflareinsights.com/beacon.min.js'), false);

        // 9. Valid token on canonical apex GET 200 HTML injects beacon before </body> and strips Content-Length
        res = await worker.fetch(new Request('https://datacentersinfo.com/'), makeEnv(VALID_TOKEN));
        assert.equal(res.status, 200);
        assert.equal(res.headers.get('Content-Length'), null);
        const csp = res.headers.get('Content-Security-Policy') || '';
        assert.match(csp, /https:\\/\\/static\\.cloudflareinsights\\.com/);
        assert.match(csp, /https:\\/\\/cloudflareinsights\\.com/);
        assert.equal(await res.text(), `<html><body><h1>Atlas</h1>${{EXPECTED_SNIPPET}}</body></html>`);

        // 10. Preview *.workers.dev host with valid token does NOT inject beacon and keeps noindex
        res = await worker.fetch(
          new Request('https://pr-17-us-datacenter-atlas.example.workers.dev/'),
          makeEnv(VALID_TOKEN),
        );
        assert.equal(res.status, 200);
        assert.equal(res.headers.get('X-Robots-Tag'), 'noindex, nofollow');
        assert.equal((await res.text()).includes('cloudflareinsights.com/beacon.min.js'), false);

        // 11. Non-HTML responses (/sitemap.xml and JSON asset) are NOT modified
        res = await worker.fetch(
          new Request('https://datacentersinfo.com/sitemap.xml'),
          makeEnv(VALID_TOKEN, () => new Response('<urlset></urlset>', {{
            status: 200,
            headers: {{ 'Content-Type': 'application/xml; charset=utf-8' }},
          }})),
        );
        assert.equal(await res.text(), '<urlset></urlset>');

        res = await worker.fetch(
          new Request('https://datacentersinfo.com/data/metadata.json'),
          makeEnv(VALID_TOKEN, () => new Response('{{"ok":true}}', {{
            status: 200,
            headers: {{ 'Content-Type': 'application/json' }},
          }})),
        );
        assert.equal(await res.text(), '{{"ok":true}}');

        // 12. HEAD request and non-200 (404) HTML response with valid token do NOT inject beacon
        res = await worker.fetch(
          new Request('https://datacentersinfo.com/', {{ method: 'HEAD' }}),
          makeEnv(VALID_TOKEN, () => new Response(null, {{
            status: 200,
            headers: {{ 'Content-Type': 'text/html; charset=utf-8' }},
          }})),
        );
        assert.equal(res.status, 200);
        assert.equal(await res.text(), '');

        res = await worker.fetch(
          new Request('https://datacentersinfo.com/missing/'),
          makeEnv(VALID_TOKEN, () => new Response('<html><body>404</body></html>', {{
            status: 404,
            headers: {{ 'Content-Type': 'text/html; charset=utf-8' }},
          }})),
        );
        assert.equal(res.status, 404);
        assert.equal((await res.text()).includes('cloudflareinsights.com/beacon.min.js'), false);

        // 13. Invalid or malicious tokens are rejected with no injection
        for (const badToken of ['bad"><script>alert(1)</script>', '   ']) {{
          res = await worker.fetch(new Request('https://datacentersinfo.com/'), makeEnv(badToken));
          assert.equal((await res.text()).includes('cloudflareinsights.com/beacon.min.js'), false);
        }}

        // 14. Duplicate guard: existing beacon script is not injected a second time
        const existingHtml = `<html><body><h1>Atlas</h1>${{EXPECTED_SNIPPET}}</body></html>`;
        res = await worker.fetch(
          new Request('https://datacentersinfo.com/'),
          makeEnv(VALID_TOKEN, () => new Response(existingHtml, {{
            status: 200,
            headers: {{ 'Content-Type': 'text/html; charset=utf-8' }},
          }})),
        );
        const dupBody = await res.text();
        assert.equal(dupBody.split('cloudflareinsights.com/beacon.min.js').length - 1, 1);

        // 15. HTMLRewriter code path (Cloudflare Workers runtime)
        let beforeCalls = [];
        const registered = [];
        globalThis.HTMLRewriter = class MockHTMLRewriter {{
          on(selector, handlers) {{
            registered.push({{ selector, handlers }});
            return this;
          }}
          transform(response) {{
            const scriptHandler = registered.find((r) => r.selector === 'script[src]');
            const bodyHandler = registered.find((r) => r.selector === 'body');
            assert.ok(scriptHandler, 'Expected script[src] handler');
            assert.ok(bodyHandler, 'Expected body handler');
            scriptHandler.handlers.element({{ getAttribute: () => '/src/main.tsx' }});
            let endTagCallback = null;
            bodyHandler.handlers.element({{
              onEndTag(cb) {{ endTagCallback = cb; }},
              append() {{ assert.fail('Should prefer onEndTag over append'); }},
            }});
            assert.equal(typeof endTagCallback, 'function');
            endTagCallback({{
              before(html, opts) {{
                beforeCalls.push({{ html, opts }});
              }},
            }});
            return response;
          }}
        }};
        try {{
          res = await worker.fetch(new Request('https://datacentersinfo.com/'), makeEnv(VALID_TOKEN));
          assert.equal(res.status, 200);
          assert.deepEqual(beforeCalls, [{{ html: EXPECTED_SNIPPET, opts: {{ html: true }} }}]);
        }} finally {{
          delete globalThis.HTMLRewriter;
        }}
        """
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Worker test failed: {proc.stderr}"


