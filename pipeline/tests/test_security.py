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
    assert sanitize_http_url("https://datacentersinfo.com/regions/") == "https://datacentersinfo.com/regions/"
    assert sanitize_http_url("http://example.org/test") == "http://example.org/test"
    assert sanitize_http_url("javascript:alert(1)") is None
    assert sanitize_http_url("JAVASCRIPT:alert(document.cookie)") is None
    assert sanitize_http_url("data:text/html,<script>alert(1)</script>") is None
    assert sanitize_http_url("vbscript:msgbox(1)") is None
    assert sanitize_http_url("file:///etc/passwd") is None
    assert sanitize_http_url("not-a-url") is None
    assert sanitize_http_url("") is None
    assert sanitize_http_url(None) is None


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

        # Malicious POST payloads (non-object JSON, javascript: source_url, bad coords) return 400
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

        # Allowed origin gets echoed in Access-Control-Allow-Origin
        req1 = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={"Content-Type": "application/json", "Origin": "https://datacentersinfo.com"},
            method="POST",
        )
        with urllib.request.urlopen(req1, timeout=5) as resp1:
            assert resp1.status == 201
            assert resp1.headers.get("Access-Control-Allow-Origin") == "https://datacentersinfo.com"

        # Untrusted origin does NOT receive Access-Control-Allow-Origin on POST
        req2 = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/submissions",
            data=valid_body,
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
            method="POST",
        )
        with urllib.request.urlopen(req2, timeout=5) as resp2:
            assert resp2.status == 201
            assert resp2.headers.get("Access-Control-Allow-Origin") is None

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

