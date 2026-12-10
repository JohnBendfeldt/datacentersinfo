"""Generate static SEO landing pages, sitemap.xml, and robots.txt for datacentersinfo.com.

Produces clean, pre-rendered HTML regional guides under ``web/public/regions/``
for all major countries and all 50 U.S. states + DC so search engines and social
previews index rich regional data center intelligence that deep-links directly
into the interactive map.
"""

from __future__ import annotations

import html
import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote
from xml.sax.saxutils import escape as xml_escape

from .config import SITE_DOMAIN

logger = logging.getLogger(__name__)

SITE_URL = f"https://{SITE_DOMAIN}"


def _safe_json_ld(data: dict[str, Any]) -> str:
    """Serialize JSON-LD safely for embedding inside <script type='application/ld+json'>."""
    raw = json.dumps(data, ensure_ascii=False)
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug or "region"


def _cri_color(score: float) -> str:
    if score < 30:
        return "#b91c1c"
    if score < 44:
        return "#d95f36"
    if score <= 56:
        return "#8e7f6d"
    if score < 70:
        return "#238275"
    return "#0f6b5d"


def _cri_label(tier: str) -> str:
    return {
        "strongly_resistant": "Strongly Resistant",
        "leaning_resistant": "Leaning Resistant",
        "mixed": "Mixed / Contested",
        "leaning_welcoming": "Leaning Welcoming",
        "strongly_welcoming": "Strongly Welcoming",
    }.get(tier, tier.replace("_", " ").title())


BASE_CSS = """
:root {
  --bg: #f2f0eb; --card: #ffffff; --subtle: #f7f5f0;
  --ink: #14181f; --muted: #5a6372; --hair: rgba(20,24,31,.11);
  --serif: 'Instrument Serif', Georgia, serif;
  --sans: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
  --mono: 'JetBrains Mono', ui-monospace, monospace;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font-family: var(--sans); line-height: 1.55; }
a { color: inherit; }
.wrap { max-width: 1020px; margin: 0 auto; padding: 28px 20px 64px; }
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding-bottom: 18px; border-bottom: 1px solid var(--hair); margin-bottom: 28px; flex-wrap: wrap; }
.brand { text-decoration: none; font-family: var(--serif); font-size: 28px; line-height: 1; }
.brand small { display: block; font-family: var(--mono); font-size: 11px; color: var(--muted); letter-spacing: .05em; text-transform: uppercase; margin-top: 3px; }
.cta { display: inline-flex; align-items: center; gap: 8px; padding: 10px 16px; border-radius: 9px; background: #14181f; color: #fff; text-decoration: none; font-weight: 600; font-size: 13.5px; }
.cta:hover { opacity: .9; }
.cta-outline { background: var(--card); color: var(--ink); border: 1px solid var(--hair); }
.crumb { font-family: var(--mono); font-size: 12px; color: var(--muted); margin-bottom: 10px; }
.crumb a { text-decoration: none; }
.crumb a:hover { text-decoration: underline; }
h1 { font-family: var(--serif); font-size: clamp(32px, 5vw, 48px); font-weight: 400; line-height: 1.08; margin: 0 0 12px; }
.lead { font-size: 16px; color: var(--muted); max-width: 72ch; margin: 0 0 22px; }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 22px 0 28px; }
.metric { background: var(--card); border: 1px solid var(--hair); border-radius: 12px; padding: 14px 16px; }
.metric-val { font-family: var(--mono); font-size: 24px; font-weight: 600; line-height: 1.15; }
.metric-lbl { font-size: 11.5px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); margin-top: 4px; }
.card { background: var(--card); border: 1px solid var(--hair); border-radius: 14px; padding: 20px 22px; margin-bottom: 18px; }
.card h2 { font-family: var(--serif); font-size: 25px; font-weight: 400; margin: 0 0 10px; }
.pill { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-family: var(--mono); font-size: 12px; font-weight: 600; }
.grid-links { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px; }
.region-card { display: block; text-decoration: none; background: var(--subtle); border: 1px solid var(--hair); border-radius: 10px; padding: 12px 14px; transition: border-color .15s ease; }
.region-card:hover { border-color: rgba(20,24,31,.35); background: #fff; }
.region-card-top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-weight: 600; }
.region-card-meta { font-size: 12px; color: var(--muted); margin-top: 4px; font-family: var(--mono); }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--hair); }
th { font-family: var(--mono); font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
td a { text-decoration: none; font-weight: 600; }
td a:hover { text-decoration: underline; }
ul.clean { margin: 8px 0 0; padding-left: 18px; color: #374151; }
ul.clean li { margin-bottom: 6px; }
footer { margin-top: 40px; padding-top: 18px; border-top: 1px solid var(--hair); font-size: 12.5px; color: var(--muted); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
@media (max-width: 640px) { .hide-sm { display: none; } }
"""


def _render_shell(
    *,
    title: str,
    description: str,
    canonical_path: str,
    body_html: str,
    json_ld: dict[str, Any],
) -> str:
    canonical = html.escape(f"{SITE_URL}{canonical_path}", quote=True)
    safe_title = html.escape(title, quote=True)
    safe_desc = html.escape(description, quote=True)
    ld_str = _safe_json_ld(json_ld)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
  <meta name="description" content="{safe_desc}" />
  <link rel="canonical" href="{canonical}" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="DataCentersInfo" />
  <meta property="og:title" content="{safe_title}" />
  <meta property="og:description" content="{safe_desc}" />
  <meta property="og:url" content="{canonical}" />
  <meta property="og:image" content="{SITE_URL}/og-card.png" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{safe_title}" />
  <meta name="twitter:description" content="{safe_desc}" />
  <meta name="twitter:image" content="{SITE_URL}/og-card.png" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif&family=JetBrains+Mono:wght@400;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <script type="application/ld+json">{ld_str}</script>
  <style>{BASE_CSS}</style>
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <a class="brand" href="/">DataCentersInfo<small>datacentersinfo.com · Global Data Center Atlas</small></a>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="cta cta-outline" href="/regions/">All Regions</a>
        <a class="cta" href="/">Open Interactive Map &rarr;</a>
      </div>
    </header>
    {body_html}
    <footer>
      <span>Built by <a href="https://github.com/JohnBendfeldt" style="font-weight:600;text-decoration:none">John Bendfeldt</a> with Antigravity · DataCentersInfo.com</span>
      <span><a href="/">Interactive Map</a> · <a href="/regions/">Global Directory</a> · <a href="https://github.com/JohnBendfeldt/us-datacenter-atlas">Open Source</a></span>
    </footer>
  </div>
</body>
</html>
"""


def generate_seo_pages(
    web_public_dir: Path,
    countries_summary: list[dict[str, Any]],
    states_summary: list[dict[str, Any]],
    fac_features: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> int:
    """Write pre-rendered regional HTML pages, sitemap.xml, and robots.txt into web/public."""
    regions_dir = web_public_dir / "regions"
    regions_dir.mkdir(parents=True, exist_ok=True)

    # Index facilities by country and US state for top-sites tables
    facs_by_country: dict[str, list[dict[str, Any]]] = {}
    facs_by_state: dict[str, list[dict[str, Any]]] = {}
    for f in fac_features:
        p = f["properties"]
        facs_by_country.setdefault(p["cc"], []).append(p)
        if p["cc"] == "US" and p.get("state"):
            facs_by_state.setdefault(p["state"], []).append(p)

    def _top_sites(items: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
        return sorted(
            items,
            key=lambda p: (
                1000 if str(p["id"]).startswith("landmark-") else 0
            )
            + (p.get("mw") or 0) * 0.2
            + p.get("srcN", 1) * 20
            + p.get("nAct", 0) * 6,
            reverse=True,
        )[:limit]

    urls_for_sitemap: list[tuple[str, str]] = [
        (f"{SITE_URL}/", "1.0"),
        (f"{SITE_URL}/regions/", "0.9"),
    ]
    pages_written = 0

    # 1. Country landing pages (all countries with >= 3 facilities or policy profile)
    indexed_countries = [
        c for c in countries_summary if c["facility_count"] >= 3 or c["key_policies"]
    ]
    for c in indexed_countries:
        slug = slugify(c["country_name"])
        rel_path = f"/regions/{slug}/"
        urls_for_sitemap.append((f"{SITE_URL}{rel_path}", "0.8"))

        color = _cri_color(c["avg_cri"])
        tier_lbl = _cri_label(c["cri_tier"])
        top = _top_sites(facs_by_country.get(c["country"], []))
        cc_q = quote(str(c["country"]), safe="")
        map_link = html.escape(f"/?country={cc_q}", quote=True)
        heat_link = html.escape(f"/?country={cc_q}&mode=heatmap_diverging", quote=True)

        policies_html = ""
        if c.get("key_policies"):
            items = "".join(f"<li>{html.escape(kp)}</li>" for kp in c["key_policies"])
            policies_html = f'<ul class="clean">{items}</ul>'

        rows_html = "".join(
            f"""<tr>
              <td><a href="/?facility={html.escape(quote(str(p['id']), safe=''), quote=True)}">{html.escape(p['name'])}</a></td>
              <td>{html.escape(p.get('op') or '—')}</td>
              <td class="hide-sm">{html.escape(p.get('city') or p.get('state') or c['country_name'])}</td>
              <td><span class="pill" style="color:{_cri_color(p['cri'])};background:{_cri_color(p['cri'])}18">CRI {p['cri']:.0f}</span></td>
            </tr>"""
            for p in top
        )

        body = f"""
        <div class="crumb"><a href="/">Map</a> / <a href="/regions/">Regions</a> / {html.escape(c['country_name'])}</div>
        <h1>Data Centers in {html.escape(c['country_name'])}</h1>
        <p class="lead">
          Explore <strong>{c['facility_count']:,}</strong> tracked data centers in {html.escape(c['country_name'])} ({html.escape(c['region'])}),
          with an average Community Reception Index (CRI) of <strong style="color:{color}">{c['avg_cri']:.1f}/100 ({tier_lbl})</strong>.
        </p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px">
          <a class="cta" href="{map_link}">View {html.escape(c['country_name'])} on Map &rarr;</a>
          <a class="cta cta-outline" href="{heat_link}">Open Resistant vs. Welcoming Heat Map</a>
        </div>
        <div class="metrics">
          <div class="metric"><div class="metric-val">{c['facility_count']:,}</div><div class="metric-lbl">Tracked Facilities</div></div>
          <div class="metric"><div class="metric-val" style="color:{color}">{c['avg_cri']:.1f}</div><div class="metric-lbl">Avg CRI ({tier_lbl})</div></div>
          <div class="metric"><div class="metric-val" style="color:#b91c1c">{c['resistant_count']:,}</div><div class="metric-lbl">Resistant Sites</div></div>
          <div class="metric"><div class="metric-val" style="color:#0f6b5d">{c['welcoming_count']:,}</div><div class="metric-lbl">Welcoming Sites</div></div>
        </div>
        <section class="card">
          <h2>National Policy &amp; Community Climate</h2>
          <p style="margin:0 0 8px">{html.escape(c.get('policy_summary') or '')}</p>
          {policies_html}
        </section>
        <section class="card">
          <h2>Notable Data Centers in {html.escape(c['country_name'])}</h2>
          <table>
            <thead><tr><th>Facility</th><th>Operator</th><th class="hide-sm">Location</th><th>CRI Score</th></tr></thead>
            <tbody>{rows_html}</tbody>
          </table>
        </section>
        """
        title = f"Data Centers in {c['country_name']} — Map & Community Reception Index | DataCentersInfo"
        desc = (
            f"Interactive map of {c['facility_count']} data centers in {c['country_name']} with "
            f"Community Reception Index ({c['avg_cri']:.1f}/100, {tier_lbl}), grid policy, local actions, and nearest-address distance lookup."
        )
        ld = {
            "@context": "https://schema.org",
            "@type": "Dataset",
            "name": f"Data Centers in {c['country_name']}",
            "description": desc,
            "url": f"{SITE_URL}{rel_path}",
            "creator": {"@type": "Organization", "name": "DataCentersInfo", "url": SITE_URL},
        }
        out = regions_dir / slug / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            _render_shell(title=title, description=desc, canonical_path=rel_path, body_html=body, json_ld=ld),
            encoding="utf-8",
        )
        pages_written += 1

    # 2. All 51 U.S. State + DC landing pages under /regions/us/<state-slug>/
    us_dir = regions_dir / "us"
    for st in states_summary:
        slug = slugify(st["state_name"])
        rel_path = f"/regions/us/{slug}/"
        urls_for_sitemap.append((f"{SITE_URL}{rel_path}", "0.8"))

        color = _cri_color(st["avg_cri"])
        tier_lbl = _cri_label(st["cri_tier"])
        top = _top_sites(facs_by_state.get(st["state"], []))
        st_q = quote(str(st["state"]), safe="")
        map_link = html.escape(f"/?country=US&state={st_q}", quote=True)
        heat_link = html.escape(f"/?country=US&state={st_q}&mode=heatmap_diverging", quote=True)

        policies_html = ""
        if st.get("key_policies"):
            items = "".join(f"<li>{html.escape(kp)}</li>" for kp in st["key_policies"])
            policies_html = f'<ul class="clean">{items}</ul>'

        rows_html = "".join(
            f"""<tr>
              <td><a href="/?facility={html.escape(quote(str(p['id']), safe=''), quote=True)}">{html.escape(p['name'])}</a></td>
              <td>{html.escape(p.get('op') or '—')}</td>
              <td class="hide-sm">{html.escape(p.get('city') or p.get('cnty') or st['state'])}</td>
              <td><span class="pill" style="color:{_cri_color(p['cri'])};background:{_cri_color(p['cri'])}18">CRI {p['cri']:.0f}</span></td>
            </tr>"""
            for p in top
        )

        tax_status = (
            "Paused"
            if st.get("sales_tax_exemption") and st.get("incentive_status") == "paused_or_repealed"
            else "Moratorium"
            if st.get("sales_tax_exemption") and st.get("incentive_status") == "none_or_moratorium"
            else "Yes"
            if st.get("sales_tax_exemption")
            else "No"
        )
        body = f"""
        <div class="crumb"><a href="/">Map</a> / <a href="/regions/">Regions</a> / <a href="/regions/united-states/">United States</a> / {html.escape(st['state_name'])}</div>
        <h1>Data Centers in {html.escape(st['state_name'])} ({html.escape(st['state'])})</h1>
        <p class="lead">
          {st['facility_count']:,} mapped data centers and {st['actions_count']:,} local civic actions
          ({st['moratoriums_count']} moratoriums) in {html.escape(st['state_name'])}. Average Community Reception Index:
          <strong style="color:{color}">{st['avg_cri']:.1f}/100 ({tier_lbl})</strong>.
        </p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px">
          <a class="cta" href="{map_link}">View {html.escape(st['state_name'])} on Map &rarr;</a>
          <a class="cta cta-outline" href="{heat_link}">Open Resistant vs. Welcoming Heat Map</a>
        </div>
        <div class="metrics">
          <div class="metric"><div class="metric-val">{st['facility_count']:,}</div><div class="metric-lbl">Tracked Facilities</div></div>
          <div class="metric"><div class="metric-val" style="color:{color}">{st['avg_cri']:.1f}</div><div class="metric-lbl">Avg CRI ({tier_lbl})</div></div>
          <div class="metric"><div class="metric-val">{st['actions_count']:,}</div><div class="metric-lbl">Local Civic Actions</div></div>
          <div class="metric"><div class="metric-val">{tax_status}</div><div class="metric-lbl">Sales Tax Exemption</div></div>
        </div>
        <section class="card">
          <h2>{html.escape(st['state_name'])} Legislation &amp; Tax Policy</h2>
          <p style="margin:0 0 8px">{html.escape(st.get('policy_summary') or '')}</p>
          {policies_html}
        </section>
        <section class="card">
          <h2>Notable Data Centers in {html.escape(st['state_name'])}</h2>
          <table>
            <thead><tr><th>Facility</th><th>Operator</th><th class="hide-sm">City / County</th><th>CRI Score</th></tr></thead>
            <tbody>{rows_html}</tbody>
          </table>
        </section>
        """
        title = f"Data Centers in {st['state_name']} ({st['state']}) — Map, Moratoriums & CRI | DataCentersInfo"
        desc = (
            f"Map of {st['facility_count']} data centers and {st['actions_count']} civic actions in {st['state_name']} "
            f"(avg CRI {st['avg_cri']:.1f}/100), tax policy, polling, and nearest-address lookup."
        )
        ld = {
            "@context": "https://schema.org",
            "@type": "Dataset",
            "name": f"Data Centers in {st['state_name']}",
            "description": desc,
            "url": f"{SITE_URL}{rel_path}",
            "creator": {"@type": "Organization", "name": "DataCentersInfo", "url": SITE_URL},
        }
        out = us_dir / slug / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            _render_shell(title=title, description=desc, canonical_path=rel_path, body_html=body, json_ld=ld),
            encoding="utf-8",
        )
        pages_written += 1

    # 3. Directory Index Page (/regions/)
    country_cards = "".join(
        f"""<a class="region-card" href="/regions/{slugify(c['country_name'])}/">
          <div class="region-card-top">
            <span>{html.escape(c['country_name'])}</span>
            <span style="color:{_cri_color(c['avg_cri'])};font-family:var(--mono);font-size:12px">CRI {c['avg_cri']:.1f}</span>
          </div>
          <div class="region-card-meta">{c['facility_count']:,} sites · {html.escape(c['region'])}</div>
        </a>"""
        for c in indexed_countries
    )
    state_cards = "".join(
        f"""<a class="region-card" href="/regions/us/{slugify(s['state_name'])}/">
          <div class="region-card-top">
            <span>{html.escape(s['state_name'])}</span>
            <span style="color:{_cri_color(s['avg_cri'])};font-family:var(--mono);font-size:12px">CRI {s['avg_cri']:.1f}</span>
          </div>
          <div class="region-card-meta">{s['facility_count']:,} sites · {s['actions_count']:,} actions</div>
        </a>"""
        for s in sorted(states_summary, key=lambda x: x["state_name"])
    )
    idx_body = f"""
    <div class="crumb"><a href="/">Map</a> / Regions Directory</div>
    <h1>Global Data Center Directory by Country &amp; U.S. State</h1>
    <p class="lead">
      Browse <strong>{metadata['counts']['facilities']:,}</strong> centralized data centers across
      <strong>{metadata['counts']['countries_covered']}</strong> countries and all 50 U.S. states + DC,
      scored by the open Community Reception Index (CRI).
    </p>
    <section class="card">
      <h2>Countries ({len(indexed_countries)} Major Markets)</h2>
      <div class="grid-links">{country_cards}</div>
    </section>
    <section class="card">
      <h2>United States (50 States + DC)</h2>
      <div class="grid-links">{state_cards}</div>
    </section>
    """
    idx_title = "Global Data Center Directory by Country & U.S. State | DataCentersInfo"
    idx_desc = f"Browse {metadata['counts']['facilities']:,} data centers across {metadata['counts']['countries_covered']} countries and 50 U.S. states with Community Reception Index scores."
    (regions_dir / "index.html").write_text(
        _render_shell(
            title=idx_title,
            description=idx_desc,
            canonical_path="/regions/",
            body_html=idx_body,
            json_ld={
                "@context": "https://schema.org",
                "@type": "CollectionPage",
                "name": idx_title,
                "url": f"{SITE_URL}/regions/",
            },
        ),
        encoding="utf-8",
    )
    pages_written += 1

    # 4. sitemap.xml & robots.txt
    lastmod = xml_escape(str(metadata.get("generated_at", ""))[:10] or "2026-11-28")
    url_nodes = "\n".join(
        f"  <url><loc>{xml_escape(loc)}</loc><lastmod>{lastmod}</lastmod><priority>{xml_escape(prio)}</priority></url>"
        for loc, prio in urls_for_sitemap
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{url_nodes}\n"
        "</urlset>\n"
    )
    (web_public_dir / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")
    (web_public_dir / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n",
        encoding="utf-8",
    )

    logger.info("Generated %d static SEO regional pages + sitemap.xml & robots.txt", pages_written)
    return pages_written
