"""Generate static SEO landing pages, /about/, llms.txt, sitemap.xml, and robots.txt for datacentersinfo.com.

Produces clean, pre-rendered HTML regional guides under ``web/public/regions/``
for all major countries and all 50 U.S. states + DC, a static ``/about/``
methodology & FAQ page, and ``llms.txt`` so traditional search engines and AI
search crawlers index rich data center intelligence that deep-links directly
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


def _breadcrumb_ld(items: list[tuple[str, str]]) -> dict[str, Any]:
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": idx,
                "name": name,
                "item": f"{SITE_URL}{path}",
            }
            for idx, (name, path) in enumerate(items, start=1)
        ],
    }


def _faq_ld(qa_pairs: list[tuple[str, str]]) -> dict[str, Any]:
    return {
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in qa_pairs
        ],
    }


def _render_faq_card(qa_pairs: list[tuple[str, str]], heading: str = "Frequently Asked Questions") -> str:
    items = "".join(
        f"<dt>{html.escape(q)}</dt><dd>{html.escape(a)}</dd>"
        for q, a in qa_pairs
    )
    return f"""<section class="card">
          <h2>{html.escape(heading)}</h2>
          <dl class="faq-list">{items}</dl>
        </section>"""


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
.faq-list { margin: 0; }
.faq-list dt { font-weight: 700; font-size: 14.5px; color: var(--ink); margin-top: 14px; }
.faq-list dt:first-child { margin-top: 0; }
.faq-list dd { margin: 5px 0 0; font-size: 14px; color: #374151; }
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
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  <title>{safe_title}</title>
  <meta name="description" content="{safe_desc}" />
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1" />
  <link rel="canonical" href="{canonical}" />
  <link rel="alternate" type="text/plain" title="LLMs.txt" href="{SITE_URL}/llms.txt" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="DataCentersInfo" />
  <meta property="og:title" content="{safe_title}" />
  <meta property="og:description" content="{safe_desc}" />
  <meta property="og:url" content="{canonical}" />
  <meta property="og:image" content="{SITE_URL}/og-card.png" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta property="og:image:alt" content="DataCentersInfo Global Data Center Map and Resistant vs. Welcoming Heat Map" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{safe_title}" />
  <meta name="twitter:description" content="{safe_desc}" />
  <meta name="twitter:image" content="{SITE_URL}/og-card.png" />
  <meta name="twitter:image:alt" content="DataCentersInfo Global Data Center Map and Resistant vs. Welcoming Heat Map" />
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
        <a class="cta cta-outline" href="/about/">About &amp; FAQ</a>
        <a class="cta" href="/">Open Interactive Map &rarr;</a>
      </div>
    </header>
    {body_html}
    <footer>
      <span>Built by <a href="https://github.com/JohnBendfeldt" style="font-weight:600;text-decoration:none">John Bendfeldt</a> with Antigravity · DataCentersInfo.com</span>
      <span><a href="/">Interactive Map</a> · <a href="/regions/">Global Directory</a> · <a href="/about/">About &amp; Methodology</a> · <a href="/llms.txt">llms.txt</a> · <a href="https://github.com/JohnBendfeldt/datacentersinfo">Open Source</a></span>
    </footer>
  </div>
</body>
</html>
"""


def _build_llms_txt(
    *,
    metadata: dict[str, Any],
    indexed_countries: list[dict[str, Any]],
    states_summary: list[dict[str, Any]],
) -> str:
    counts = metadata.get("counts", {})
    fac_count = counts.get("facilities", 0)
    country_count = counts.get("countries_covered", 0)
    action_count = counts.get("civic_actions", 0)
    sent_count = counts.get("sentiment_items", 0)
    reddit_count = counts.get("reddit_posts", 0)
    news_count = counts.get("news_articles", 0)
    poll_count = counts.get("polls", 0)
    global_cri = metadata.get("global_avg_cri", metadata.get("national_avg_cri", 50.0))
    us_cri = metadata.get("national_avg_cri", global_cri)
    updated = str(metadata.get("generated_at", ""))[:10]

    top_countries_md = "\n".join(
        f"- [{c['country_name']}]({SITE_URL}/regions/{slugify(c['country_name'])}/): "
        f"{c['facility_count']:,} data centers, avg CRI {c['avg_cri']:.1f}/100 ({_cri_label(c['cri_tier'])})"
        for c in indexed_countries[:20]
    )
    top_states_md = "\n".join(
        f"- [{s['state_name']} ({s['state']})]({SITE_URL}/regions/us/{slugify(s['state_name'])}/): "
        f"{s['facility_count']:,} data centers, {s['actions_count']:,} civic actions, avg CRI {s['avg_cri']:.1f}/100"
        for s in sorted(states_summary, key=lambda x: x["facility_count"], reverse=True)[:15]
    )

    return f"""# DataCentersInfo

> Free, open-source, community-mapped global data center atlas ({SITE_URL}) tracking {fac_count:,} operating, under-construction, proposed, and cancelled data centers across {country_count} countries. Built for residents, journalists, and researchers who want to find the closest data centers to any address worldwide, inspect local moratoriums, zoning votes, water stress basins, grid bottleneck queues, public opinion polling, and Reddit/news sentiment, or report a missing facility or local hearing.

## Live Dataset Snapshot (Updated {updated})
- **Tracked Data Centers:** {fac_count:,} deduplicated facilities across {country_count} countries and all 50 U.S. states + DC
- **Global Average CRI:** {global_cri}/100 (U.S. average CRI: {us_cri}/100)
- **Civic Actions & Moratoriums:** {action_count:,} local votes, pauses, lawsuits, petitions, and legislative filings
- **Public Sentiment:** {sent_count:,} records ({reddit_count:,} Reddit discussions + {news_count:,} local & global news articles)
- **Public Opinion Polls:** {poll_count} verified 2025-2026 global, national, and U.S. state surveys

## Core Pages
- [Interactive Global Data Center Map]({SITE_URL}/): Search any street address, city, ZIP code, or coordinates to rank nearest data centers by distance, switch between clustered markers and Resistant vs. Welcoming heat maps, and toggle civic action, water stress, and grid bottleneck overlays.
- [Global Directory by Country & U.S. State]({SITE_URL}/regions/): Static HTML directory of all major data center markets and all 50 U.S. states + DC.
- [About, CRI Methodology & FAQ]({SITE_URL}/about/): Full explanation of the 4-pillar Community Reception Index (35% local activism, 25% legislation/policy, 20% polling, 20% Reddit & news sentiment), upstream open data licenses, and frequently asked questions.
- [Open-Source Repository (GitHub)](https://github.com/JohnBendfeldt/datacentersinfo): Pipeline code, SQLite schema, tests, and community signal submission tracker.

## Deep-Link Map URL Parameters
- `/?country=US&state=VA` — Filter and zoom to a specific country or U.S. state
- `/?mode=heatmap_diverging` — Open the Resistant vs. Welcoming WebGL heat map (`heatmap_resistance`, `heatmap_welcoming`, `heatmap_density`)
- `/?overlays=actions,water,grid` — Enable Civic Actions & Moratoriums, WRI Aqueduct 4.0 Water Stress Basins, and Grid Bottleneck Zones
- `/?lat=39.0438&lng=-77.4874&label=Ashburn%2C%20VA` — Rank nearest data centers from any coordinate pair
- `/?facility=<id>` — Open a specific facility's 4-pillar CRI dossier drawer

## Open Static Data Downloads
- [Global Facilities GeoJSON]({SITE_URL}/data/facilities.geojson)
- [Geocoded Civic Actions GeoJSON]({SITE_URL}/data/actions.geojson)
- [Countries Summary JSON]({SITE_URL}/data/countries_summary.json)
- [U.S. States Summary JSON]({SITE_URL}/data/states_summary.json)
- [Public Opinion Polls JSON]({SITE_URL}/data/polls.json)
- [Dataset Metadata JSON]({SITE_URL}/data/metadata.json)

## Top Country Guides
{top_countries_md}

## Top U.S. State Guides
{top_states_md}
"""


def generate_seo_pages(
    web_public_dir: Path,
    countries_summary: list[dict[str, Any]],
    states_summary: list[dict[str, Any]],
    fac_features: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> int:
    """Write pre-rendered regional HTML pages, /about/, llms.txt, sitemap.xml, and robots.txt."""
    regions_dir = web_public_dir / "regions"
    regions_dir.mkdir(parents=True, exist_ok=True)
    about_dir = web_public_dir / "about"
    about_dir.mkdir(parents=True, exist_ok=True)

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
        (f"{SITE_URL}/about/", "0.9"),
    ]
    pages_written = 0

    # 1. Country landing pages (all countries with >= 3 facilities or policy profile)
    indexed_countries = [
        c for c in countries_summary if c["facility_count"] >= 3 or c["key_policies"]
    ]
    countries_by_region: dict[str, list[dict[str, Any]]] = {}
    for c in indexed_countries:
        countries_by_region.setdefault(c["region"], []).append(c)

    states_by_name = sorted(states_summary, key=lambda x: x["state_name"])
    top_states_by_count = sorted(states_summary, key=lambda x: x["facility_count"], reverse=True)

    state_cards_all = "".join(
        f"""<a class="region-card" href="/regions/us/{slugify(s['state_name'])}/">
          <div class="region-card-top">
            <span>{html.escape(s['state_name'])}</span>
            <span style="color:{_cri_color(s['avg_cri'])};font-family:var(--mono);font-size:12px">CRI {s['avg_cri']:.1f}</span>
          </div>
          <div class="region-card-meta">{s['facility_count']:,} sites · {s['actions_count']:,} actions</div>
        </a>"""
        for s in states_by_name
    )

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

        # Region peer cross-links
        peer_countries = [
            p for p in countries_by_region.get(c["region"], []) if p["country"] != c["country"]
        ][:8]
        related_html = ""
        if peer_countries:
            peer_cards = "".join(
                f"""<a class="region-card" href="/regions/{slugify(p['country_name'])}/">
                  <div class="region-card-top">
                    <span>{html.escape(p['country_name'])}</span>
                    <span style="color:{_cri_color(p['avg_cri'])};font-family:var(--mono);font-size:12px">CRI {p['avg_cri']:.1f}</span>
                  </div>
                  <div class="region-card-meta">{p['facility_count']:,} sites</div>
                </a>"""
                for p in peer_countries
            )
            related_html = f"""<section class="card">
          <h2>Other {html.escape(c['region'])} Data Center Markets</h2>
          <div class="grid-links">{peer_cards}</div>
        </section>"""

        us_states_block = ""
        if c["country"] == "US" and states_by_name:
            us_states_block = f"""<section class="card">
          <h2>Browse United States Data Centers by State (50 States + DC)</h2>
          <div class="grid-links">{state_cards_all}</div>
        </section>"""

        top_ops = []
        for p in top:
            op = p.get("op")
            if op and op != "Independent / Unlisted" and op not in top_ops:
                top_ops.append(op)
            if len(top_ops) >= 4:
                break
        ops_sentence = f" Notable operators include {', '.join(top_ops)}." if top_ops else ""
        policy_snippet = (c.get("policy_summary") or "").strip()
        qa_pairs = [
            (
                f"How many data centers are in {c['country_name']}?",
                f"DataCentersInfo currently tracks {c['facility_count']:,} operating, under-construction, proposed, or cancelled data centers in {c['country_name']} ({c['resistant_count']:,} in resistant areas and {c['welcoming_count']:,} in welcoming areas).{ops_sentence}",
            ),
            (
                f"What is the community reception and policy climate for data centers in {c['country_name']}?",
                f"{c['country_name']} has an average Community Reception Index (CRI) of {c['avg_cri']:.1f} out of 100 ({tier_lbl}). {policy_snippet}".strip(),
            ),
            (
                f"How can I find the closest data center to my address in {c['country_name']}?",
                f"Open the interactive DataCentersInfo map and enter any street address, city, or postal code in {c['country_name']} to rank the nearest mapped facilities by distance in miles or kilometers.",
            ),
        ]

        body = f"""
        <div class="crumb"><a href="/">Map</a> / <a href="/regions/">Regions</a> / {html.escape(c['country_name'])}</div>
        <h1>Data Centers in {html.escape(c['country_name'])}</h1>
        <p class="lead">
          Explore <strong>{c['facility_count']:,}</strong> tracked data centers in {html.escape(c['country_name'])} ({html.escape(c['region'])}),
          with an average Community Reception Index (CRI) of <strong style="color:{color}">{c['avg_cri']:.1f}/100 ({html.escape(tier_lbl)})</strong>.
        </p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px">
          <a class="cta" href="{map_link}">View {html.escape(c['country_name'])} on Map &rarr;</a>
          <a class="cta cta-outline" href="{heat_link}">Open Resistant vs. Welcoming Heat Map</a>
        </div>
        <div class="metrics">
          <div class="metric"><div class="metric-val">{c['facility_count']:,}</div><div class="metric-lbl">Tracked Facilities</div></div>
          <div class="metric"><div class="metric-val" style="color:{color}">{c['avg_cri']:.1f}</div><div class="metric-lbl">Avg CRI ({html.escape(tier_lbl)})</div></div>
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
        {us_states_block}
        {_render_faq_card(qa_pairs)}
        {related_html}
        """
        title = f"Data Centers in {c['country_name']}: Map, Sites & Community Reception | DataCentersInfo"
        desc = (
            f"Interactive map of {c['facility_count']:,} data centers in {c['country_name']} with "
            f"Community Reception Index ({c['avg_cri']:.1f}/100, {tier_lbl}), grid policy, local actions, and nearest-address distance lookup."
        )
        ld = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "Dataset",
                    "name": f"Data Centers in {c['country_name']}",
                    "description": desc,
                    "url": f"{SITE_URL}{rel_path}",
                    "isAccessibleForFree": True,
                    "spatialCoverage": c["country_name"],
                    "creator": {"@type": "Organization", "name": "DataCentersInfo", "url": SITE_URL},
                },
                _breadcrumb_ld([("Map", "/"), ("Regions", "/regions/"), (c["country_name"], rel_path)]),
                _faq_ld(qa_pairs),
            ],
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
        tax_sentence = (
            "Data center sales tax exemptions are currently paused or repealed."
            if tax_status == "Paused"
            else "Data center buildout currently faces active moratorium restrictions."
            if tax_status == "Moratorium"
            else f"{st['state_name']} offers a data center sales tax exemption."
            if tax_status == "Yes"
            else f"{st['state_name']} does not offer a dedicated data center sales tax exemption."
        )

        top_ops = []
        for p in top:
            op = p.get("op")
            if op and op != "Independent / Unlisted" and op not in top_ops:
                top_ops.append(op)
            if len(top_ops) >= 4:
                break
        ops_sentence = f" Major tracked operators include {', '.join(top_ops)}." if top_ops else ""
        qa_pairs = [
            (
                f"How many data centers are in {st['state_name']}?",
                f"DataCentersInfo tracks {st['facility_count']:,} mapped data centers in {st['state_name']} ({st['state']}), spanning operating, under-construction, proposed, and cancelled sites.{ops_sentence}",
            ),
            (
                f"Are there data center moratoriums or community opposition in {st['state_name']}?",
                f"We track {st['actions_count']:,} local civic actions and filings ({st['moratoriums_count']} moratoriums) in {st['state_name']}, giving the state an average Community Reception Index of {st['avg_cri']:.1f}/100 ({tier_lbl}). {tax_sentence}",
            ),
            (
                f"How can I check if a data center is near my home in {st['state_name']}?",
                f"Open the interactive DataCentersInfo map and enter your street address, city, or ZIP code in {st['state_name']} to measure exact distances to the closest operating and proposed campuses.",
            ),
        ]

        peer_states = [s for s in top_states_by_count if s["state"] != st["state"]][:8]
        peer_state_cards = "".join(
            f"""<a class="region-card" href="/regions/us/{slugify(s['state_name'])}/">
              <div class="region-card-top">
                <span>{html.escape(s['state_name'])}</span>
                <span style="color:{_cri_color(s['avg_cri'])};font-family:var(--mono);font-size:12px">CRI {s['avg_cri']:.1f}</span>
              </div>
              <div class="region-card-meta">{s['facility_count']:,} sites · {s['actions_count']:,} actions</div>
            </a>"""
            for s in peer_states
        )

        body = f"""
        <div class="crumb"><a href="/">Map</a> / <a href="/regions/">Regions</a> / <a href="/regions/united-states/">United States</a> / {html.escape(st['state_name'])}</div>
        <h1>Data Centers in {html.escape(st['state_name'])} ({html.escape(st['state'])})</h1>
        <p class="lead">
          {st['facility_count']:,} mapped data centers and {st['actions_count']:,} local civic actions
          ({st['moratoriums_count']} moratoriums) in {html.escape(st['state_name'])}. Average Community Reception Index:
          <strong style="color:{color}">{st['avg_cri']:.1f}/100 ({html.escape(tier_lbl)})</strong>.
        </p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px">
          <a class="cta" href="{map_link}">View {html.escape(st['state_name'])} on Map &rarr;</a>
          <a class="cta cta-outline" href="{heat_link}">Open Resistant vs. Welcoming Heat Map</a>
        </div>
        <div class="metrics">
          <div class="metric"><div class="metric-val">{st['facility_count']:,}</div><div class="metric-lbl">Tracked Facilities</div></div>
          <div class="metric"><div class="metric-val" style="color:{color}">{st['avg_cri']:.1f}</div><div class="metric-lbl">Avg CRI ({html.escape(tier_lbl)})</div></div>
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
        {_render_faq_card(qa_pairs)}
        <section class="card">
          <h2>Explore Major U.S. Data Center States</h2>
          <div class="grid-links">{peer_state_cards}</div>
        </section>
        """
        title = f"Data Centers in {st['state_name']} ({st['state']}): Map, Moratoriums & CRI | DataCentersInfo"
        desc = (
            f"Map of {st['facility_count']:,} data centers and {st['actions_count']:,} civic actions in {st['state_name']} "
            f"(avg CRI {st['avg_cri']:.1f}/100), tax policy, polling, and nearest-address lookup."
        )
        ld = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "Dataset",
                    "name": f"Data Centers in {st['state_name']}",
                    "description": desc,
                    "url": f"{SITE_URL}{rel_path}",
                    "isAccessibleForFree": True,
                    "spatialCoverage": f"{st['state_name']}, United States",
                    "creator": {"@type": "Organization", "name": "DataCentersInfo", "url": SITE_URL},
                },
                _breadcrumb_ld([
                    ("Map", "/"),
                    ("Regions", "/regions/"),
                    ("United States", "/regions/united-states/"),
                    (st["state_name"], rel_path),
                ]),
                _faq_ld(qa_pairs),
            ],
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
      <div class="grid-links">{state_cards_all}</div>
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
                "@graph": [
                    {
                        "@type": "CollectionPage",
                        "name": idx_title,
                        "description": idx_desc,
                        "url": f"{SITE_URL}/regions/",
                    },
                    _breadcrumb_ld([("Map", "/"), ("Regions", "/regions/")]),
                ],
            },
        ),
        encoding="utf-8",
    )
    pages_written += 1

    # 4. Dedicated Static About, Methodology & FAQ Page (/about/)
    counts = metadata["counts"]
    updated_date = str(metadata.get("generated_at", ""))[:10]
    global_cri = metadata.get("global_avg_cri", metadata.get("national_avg_cri", 50.0))
    us_cri = metadata.get("national_avg_cri", global_cri)
    about_qa = [
        (
            "What is DataCentersInfo?",
            f"DataCentersInfo is a free, open-source, community-mapped global data center atlas tracking {counts['facilities']:,} operating, under-construction, proposed, and cancelled data centers across {counts['countries_covered']} countries. It helps residents, journalists, and researchers see what facilities exist or are proposed near any address and understand local community reception.",
        ),
        (
            "How is the Community Reception Index (CRI) calculated?",
            "Every mapped facility receives a transparent 0 to 100 score combining four cited pillars: Local Activism & Civic Actions within 25 miles (35%), National or State Legislation & Tax/Grid Policy (25%), Verified Public Opinion Polling (20%), and Local Reddit & News Sentiment (20%). Scores below 44 indicate local resistance, 44-56 mixed conditions, and above 56 welcoming conditions.",
        ),
        (
            "Can residents report a missing or proposed data center?",
            "Yes. Anyone can use the Submit a Community Signal button inside the interactive map to report a missing or proposed campus, local zoning hearing, moratorium vote, noise/water/utility concern, or facility status correction.",
        ),
        (
            "Where does the data come from and can I download it?",
            "Facility locations combine PeeringDB, the CAIDA PeeringDB archive, ATLAS Global Data Center Map, DOE/PNNL IM3 Open Source Atlas (OpenStreetMap), curated hyperscale landmarks, and DataCenterTracker.org filings. All exported GeoJSON and JSON files are publicly downloadable directly from datacentersinfo.com/data/ and reproducible from our open-source GitHub pipeline.",
        ),
    ]
    about_body = f"""
    <div class="crumb"><a href="/">Map</a> / About &amp; Methodology</div>
    <h1>About DataCentersInfo &amp; CRI Methodology</h1>
    <p class="lead">
      <strong>DataCentersInfo</strong> is a free, open-source public tracker of global data center infrastructure.
      Enter any address worldwide to measure distances to the closest operating, under-construction, or proposed sites,
      explore our <strong>Resistant vs. Welcoming</strong> heat map, and inspect primary-source moratoriums, policies,
      water stress basins, grid queues, polls, and local discussions.
    </p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px">
      <a class="cta" href="/">Open Interactive Map &rarr;</a>
      <a class="cta cta-outline" href="/regions/">Browse All Regions</a>
      <a class="cta cta-outline" href="https://github.com/JohnBendfeldt/datacentersinfo">GitHub Repository</a>
    </div>
    <div class="metrics">
      <div class="metric"><div class="metric-val">{counts['facilities']:,}</div><div class="metric-lbl">Tracked Facilities</div></div>
      <div class="metric"><div class="metric-val">{counts['countries_covered']}</div><div class="metric-lbl">Countries Covered</div></div>
      <div class="metric"><div class="metric-val">{counts['civic_actions']:,}</div><div class="metric-lbl">Civic Actions</div></div>
      <div class="metric"><div class="metric-val">{global_cri}</div><div class="metric-lbl">Global Avg CRI (U.S. {us_cri})</div></div>
    </div>
    <section class="card">
      <h2>4-Pillar Community Reception Index (CRI, 0&ndash;100)</h2>
      <ul class="clean">
        <li><strong>Local Activism &amp; Civic Actions (35%):</strong> Distance-weighted matching (within 25 miles / 40 km) of moratoriums, grid freezes, zoning votes, lawsuits, petitions, and local opposition groups from DataCenterTracker.org (CC BY 4.0) alongside curated international actions across Europe, UK, Ireland, APAC, LATAM, and MENA.</li>
        <li><strong>Legislation &amp; Policy (25%):</strong> 46 national regulatory and grid-policy profiles paired with full 50-state U.S. tax-exemption, pause/repeal, and siting-guardrail tracking.</li>
        <li><strong>Public Opinion Polling (20%):</strong> {counts['polls']} verified 2025&ndash;2026 global, regional, national, and U.S. state polls. Regional or global baselines are clearly labeled and down-weighted to 12%.</li>
        <li><strong>Public Sentiment: Reddit &amp; Local News (20%):</strong> Automated collection across 48 subreddits and 44 global news markets ({counts['sentiment_items']:,} items: {counts['reddit_posts']:,} Reddit posts + {counts['news_articles']:,} news articles), updated {html.escape(updated_date)}.</li>
      </ul>
    </section>
    <section class="card">
      <h2>Open Data Sources &amp; Downloads</h2>
      <ul class="clean">
        <li><strong>PeeringDB &amp; CAIDA PeeringDB Archive:</strong> Global interconnection &amp; colocation facilities across 145+ countries.</li>
        <li><strong>ATLAS Global Data Center Map:</strong> Free-with-attribution global colocation and cloud facility registry.</li>
        <li><strong>IM3 Open Source Data Center Atlas:</strong> U.S. DOE / PNNL footprints derived from OpenStreetMap (ODbL 1.0) &amp; U.S. Census data.</li>
        <li><strong>DataCenterTracker.org (CC BY 4.0) &amp; WRI Aqueduct 4.0:</strong> U.S. civic actions/moratoriums and baseline water-stress basins.</li>
      </ul>
      <p style="margin:12px 0 0;font-size:13.5px">
        Direct machine-readable exports:
        <a href="/data/facilities.geojson" style="font-weight:600">facilities.geojson</a> ·
        <a href="/data/actions.geojson" style="font-weight:600">actions.geojson</a> ·
        <a href="/data/countries_summary.json" style="font-weight:600">countries_summary.json</a> ·
        <a href="/data/states_summary.json" style="font-weight:600">states_summary.json</a> ·
        <a href="/data/metadata.json" style="font-weight:600">metadata.json</a> ·
        <a href="/llms.txt" style="font-weight:600">llms.txt</a>
      </p>
    </section>
    {_render_faq_card(about_qa)}
    """
    about_title = "About DataCentersInfo: Open Data Center Map, CRI Methodology & FAQ"
    about_desc = (
        f"Learn how DataCentersInfo maps {counts['facilities']:,} data centers across {counts['countries_covered']} countries, "
        "calculates the open 0-100 Community Reception Index, tracks moratoriums and water/grid impacts, and accepts community reports."
    )
    (about_dir / "index.html").write_text(
        _render_shell(
            title=about_title,
            description=about_desc,
            canonical_path="/about/",
            body_html=about_body,
            json_ld={
                "@context": "https://schema.org",
                "@graph": [
                    {
                        "@type": "AboutPage",
                        "name": about_title,
                        "description": about_desc,
                        "url": f"{SITE_URL}/about/",
                    },
                    _breadcrumb_ld([("Map", "/"), ("About & Methodology", "/about/")]),
                    _faq_ld(about_qa),
                ],
            },
        ),
        encoding="utf-8",
    )
    pages_written += 1

    # 5. llms.txt (for AI search engines & LLM retrieval)
    (web_public_dir / "llms.txt").write_text(
        _build_llms_txt(
            metadata=metadata,
            indexed_countries=indexed_countries,
            states_summary=states_summary,
        ),
        encoding="utf-8",
    )

    # 6. sitemap.xml & robots.txt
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
        "\n".join([
            "User-agent: *",
            "Allow: /",
            "",
            "User-agent: OAI-SearchBot",
            "Allow: /",
            "",
            "User-agent: GPTBot",
            "Allow: /",
            "",
            "User-agent: ChatGPT-User",
            "Allow: /",
            "",
            "User-agent: PerplexityBot",
            "Allow: /",
            "",
            "User-agent: ClaudeBot",
            "Allow: /",
            "",
            "User-agent: Google-Extended",
            "Allow: /",
            "",
            "User-agent: Applebot-Extended",
            "Allow: /",
            "",
            f"Sitemap: {SITE_URL}/sitemap.xml",
            "",
        ]),
        encoding="utf-8",
    )

    logger.info("Generated %d static SEO pages + llms.txt, sitemap.xml & robots.txt", pages_written)
    return pages_written
