# DataCentersInfo — Global Data Center Atlas & Community Reception Index

**Live Domain:** [datacentersinfo.com](https://datacentersinfo.com)

An open-source, centralized **global data center intelligence platform** mapping **7,080+ data centers across 140 countries** (including all 50 U.S. states + DC). Anyone worldwide can enter their address, city, or postal code to find the closest data centers by distance, switch between crisp markers and a **Resistant vs. Welcoming heat map**, and inspect a transparent, source-cited **Community Reception Index (CRI)** built from local activism, legislation, polling, Reddit discussions, and local news.

---

## Key Features

- **Centralized Global Data Center Database (`data/processed/atlas.sqlite`):** Spatial deduplication, country bounding-box validation & ISO-3166 normalization across **PeeringDB** (with automatic **CAIDA** daily archive fallback), **ATLAS Global Data Center Map**, **DOE/PNNL IM3 Open Source Atlas**, flagship 2025–2026 global & U.S. hyperscale campuses, and proposed/cancelled projects from civic filings.
- **Worldwide Address-to-Nearest Distance Lookup:** Enter any street address, city, postal code, or coordinates worldwide (via OpenStreetMap Nominatim + Photon global fallback) or use browser geolocation to rank the closest data centers in miles or kilometers with 10/25/50-mile radius rings and visual connector lines.
- **Resistant vs. Welcoming Heat Map, Overlays & Navigation Controls:** Toggle seamlessly between clustered markers, a **dual diverging WebGL heat map** (Terracotta Crimson Resistant hotspots vs. Forest Teal Welcoming hubs), Resistant-only, Welcoming-only, and Facility Density — plus a unified **Layers** menu overlaying **1,531+ Civic Actions & Moratoriums**, **WRI Aqueduct 4.0 Water Stress Basins**, and **Grid Bottleneck Zones** (PJM, ERCOT, EirGrid, TenneT, National Grid UK, KEPCO, TEPCO). Includes a floating `+` / `−` / `↺` zoom dock, keyboard `+`/`-` shortcuts, and one-click **World / U.S. / Europe / APAC / LATAM** camera jumps.
- **Shareable Deep Links, Pre-Rendered SEO Regional Pages & Community Contributions:** Share direct links to any facility (`?facility=...`), country/state filter, address search, heatmap mode, or active overlays. Every pipeline export automatically generates **168 static SEO regional landing pages** (`/regions/`, country guides, and all 50 U.S. states + DC) with `sitemap.xml`, `robots.txt`, and a `1200×630` OpenGraph social card (`og-card.png`). Residents and researchers can report missing sites, local hearings, or complaints directly from the built-in **Submit Community Signal** modal (`POST /api/submissions` or structured GitHub Issue form).
- **Community Reception Index (CRI — 0 to 100):** Neutral four-pillar scoring model with confidence tiers and clickable primary sources:
  1. **Local Activism & Civic Actions (35%)** — Distance-weighted matching (within 25 miles / 40 km) of moratoriums, grid freezes, zoning denials/approvals, lawsuits, petitions, and opposition groups from [DataCenterTracker.org](https://datacentertracker.org/) (CC BY 4.0) plus 45 curated international actions, late-2026 grid pauses, and local ballot measures across Europe (Stop Dirty Data Centres Days of Action, Sweden/Norway/Denmark grid actions), UK, Ireland, Latin America, APAC, Canada, MENA, and the U.S.
  2. **Legislation & Policy (25%)** — **46 national regulatory & grid-policy profiles** (EU, UK, Ireland, Netherlands, Germany, Nordics, Spain, APAC, LATAM, MENA) combined with full **50-state U.S. tax-exemption & guardrail tracking** (with optional LegiScan & OpenStates API hooks).
  3. **Public Opinion Polling (20%)** — **19 verified 2025–2026 surveys** spanning global, regional, national, and U.S. state polls (Pew 25-nation AI survey, Irish Times/Ipsos B&A, DemosAU Australia, UK Telehouse, Savanta EU poll, UVA National Security Institute, Heatmap Pro/Embold, Gallup, Annenberg, Change Research, Economist/YouGov, Marquette WI, UT Texas, WaPo/Schar, Virginia LCV, CBS Exit Polls, DRCC MI) with explicit scope badges.
  4. **Popular Sentiment: Reddit, Complaints & Local News (20%)** — Automated ingestion across 48 U.S. and international subreddits (`r/ireland`, `r/Dublin`, `r/thenetherlands`, `r/germany`, `r/singapore`, `r/malaysia`, `r/australia`, `r/chile`, `r/nova`, `r/texas`, `r/datacenter`, etc.) and 44 global news markets classified by topic (`power_bills`, `water_usage`, `noise_light`, `zoning_farmland`, `environmental`, `transparency_nda`, `moratorium_ban`, `jobs_tax_revenue`).
- **Automated Weekly Data Refresh & Static/API Dual Mode:** Runs 100% standalone static on GitHub Pages / Cloudflare Pages / Vercel (`web/public/data/`) *and* ships an optional zero-dependency REST API (`api/server.py`) directly over `atlas.sqlite`.

---

## Repository Layout

```text
us-datacenter-atlas/
├── data/
│   ├── schema.sql                # Canonical global SQLite schema (countries + U.S. states)
│   ├── seed/                     # 46 country policies, 50-state policies, global/US civic actions, polls, landmarks
│   └── processed/                # Generated atlas.sqlite + GeoJSON/JSON exports
├── pipeline/
│   ├── src/atlas_pipeline/
│   │   ├── countries.py          # ISO 3166-1 alpha-2 country & world-region normalizer
│   │   ├── collectors/           # PeeringDB (+CAIDA mirror), ATLAS, IM3, DataCenterTracker, Reddit, News
│   │   ├── normalize.py          # Global & U.S. coordinate validation, operator normalization & spatial dedup
│   │   ├── sentiment.py          # Transparent domain sentiment & complaint-topic classifier
│   │   ├── scoring.py            # Hierarchical global 4-pillar Community Reception Index (CRI) engine
│   │   ├── export.py             # Generates web-optimized global GeoJSON/JSON artifacts
│   │   └── cli.py                # CLI entry point (`python -m atlas_pipeline run`)
│   └── tests/                    # Pytest suite (global & U.S. normalization, sentiment, CRI scoring, API)
├── api/
│   └── server.py                 # Optional local REST API over data/processed/atlas.sqlite
├── web/                          # Vite + React + TypeScript + MapLibre GL JS + Vanilla CSS
│   └── public/CNAME              # Custom domain binding for datacentersinfo.com
└── .github/workflows/            # CI, weekly automated data refresh, and Pages deployment
```

---

## Quick Start

### 1. Run the Centralized Global Data Pipeline
```bash
pip install -r pipeline/requirements.txt

# Run full global ingestion -> deduplication -> CRI scoring -> GeoJSON/JSON export
PYTHONPATH=pipeline/src python3 -m atlas_pipeline run

# Force a fresh network fetch (bypassing 24h cache in data/raw/)
PYTHONPATH=pipeline/src python3 -m atlas_pipeline run --refresh

# View global database summary stats (top countries & run counts)
PYTHONPATH=pipeline/src python3 -m atlas_pipeline stats
```

> **Optional Live API Keys:** Copy `.env.example` to `.env` and set `PEERINGDB_API_KEY`, `LEGISCAN_API_KEY`, `OPENSTATES_API_KEY`, or `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` to augment the zero-key open collectors.

### 2. Launch the Interactive Map App
```bash
cd web
npm install
npm run dev
```

### 3. (Optional) Run the Centralized SQLite REST API
```bash
python3 api/server.py
# Endpoints:
#   GET /api/health
#   GET /api/nearby?lat=53.3498&lng=-6.2603&radius=25&limit=20
#   GET /api/facilities/<facility_id>
#   GET /api/countries
#   GET /api/states
#   GET /api/sentiment?country=IE&type=reddit
```

### 4. Run Tests
```bash
PYTHONPATH=pipeline/src pytest -v pipeline/tests
```

---

## Community Reception Index (CRI) Methodology

Every facility receives a score from **0** (*Strongly Resistant*) to **100** (*Strongly Welcoming*), with **50** representing a contested or balanced environment:

| CRI Range | Tier | Interpretation |
| --- | --- | --- |
| **0 – 29** | Strongly Resistant | Active local moratoriums/grid bans, permit denials, lawsuits, cancelled projects, or strong opposition |
| **30 – 43** | Leaning Resistant | Active zoning/grid/ratepayer pushback, restrictive policy shift, or opposing local sentiment |
| **44 – 56** | Mixed / Contested | Competing incentives and local concerns, pending decisions, or balanced reception |
| **57 – 69** | Leaning Welcoming | Active national/state incentives, established operations, and low local friction |
| **70 – 100** | Strongly Welcoming | Generous pro-buildout policy framework, sovereign AI/grid support, and welcoming community sentiment |

Every score includes a **Confidence Tier** (`High`, `Medium`, `Baseline`) reflecting how much local facility/regional evidence was matched vs. national/global context, and links directly to upstream primary sources.

---

## Licensing & Attribution

- **Source Code:** MIT License (`LICENSE`).
- **Datasets:** Upstream open datasets retain their respective licenses (ODbL 1.0, BSD 2-Clause, CC BY 4.0, attribution). See [DATA_SOURCES.md](./DATA_SOURCES.md) for complete credits.
