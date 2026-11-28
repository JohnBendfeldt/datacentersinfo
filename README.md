# DataCentersInfo — U.S. Data Center Atlas & Community Reception Index

**Live Domain:** [datacentersinfo.com](https://datacentersinfo.com)

An open-source, centralized U.S. data center intelligence platform that maps thousands of operating, under-construction, proposed, and cancelled data centers nationwide, lets anyone enter their address to find the closest facilities by distance, and scores local **Resistance vs. Welcoming** sentiment through a transparent, source-cited **Community Reception Index (CRI)**.

---

## Key Features

- **Centralized U.S. Data Center Database (`data/processed/atlas.sqlite`):** Spatial deduplication & normalization across DOE/PNNL's IM3 Open Source Data Center Atlas, PeeringDB, ATLAS (Global Data Center Map), flagship 2025–2026 hyperscale campuses, and proposed/cancelled sites from civic filings.
- **Address-to-Nearest Distance Lookup:** Type any U.S. street address, city, or ZIP code (via U.S. Census Bureau Geocoder + OpenStreetMap Nominatim fallback) or use your location to rank the closest data centers with exact miles/km, 10/25/50-mile radius rings, and visual connectors.
- **Resistance vs. Welcoming Heat Map:** Toggle seamlessly between crisp clustered markers, a **dual diverging WebGL heat map** (Crimson Resistance hotspots vs. Emerald Welcoming hubs), Resistance-only, Welcoming-only, Facility Density, and a live **Civic Actions & Moratoriums** overlay.
- **Community Reception Index (CRI — 0 to 100):** Transparent four-pillar scoring model with confidence tiers and clickable primary sources:
  1. **Local Activism & Civic Actions (35%)** — Moratoriums, zoning denials/approvals, lawsuits, petitions, and opposition groups within 25 miles ([DataCenterTracker.org](https://datacentertracker.org/), CC BY 4.0).
  2. **State & Local Legislation / Tax Policy (25%)** — 50-state data center sales-tax exemption & guardrail registry plus live state/federal bills (with optional LegiScan & OpenStates API hooks).
  3. **Public Opinion Polling (20%)** — Verified 2025–2026 national & state surveys (Gallup, Annenberg, Change Research, Economist/YouGov, UT Texas Politics Project, WaPo/Schar, VCU, CBS Exit Polls, CSG syntheses) with explicit scope badges.
  4. **Popular Sentiment: Reddit, Complaints & Local News (20%)** — Automated ingestion across 30+ U.S. state/metro subreddits (Reddit OAuth API / Arctic Shift public archive) and 24 state Google News RSS feeds classified by topic (`power_bills`, `water_usage`, `noise_light`, `zoning_farmland`, `environmental`, `transparency_nda`, `moratorium_ban`, `jobs_tax_revenue`).
- **Automated Weekly Data Refresh & Static/API Dual Mode:** Runs 100% standalone static on GitHub Pages / Cloudflare Pages / Vercel (`web/public/data/`) *and* ships an optional zero-dependency REST API (`api/server.py`) directly over `atlas.sqlite`.

---

## Repository Layout

```text
us-datacenter-atlas/
├── data/
│   ├── schema.sql                # Canonical centralized SQLite schema
│   ├── seed/                     # Verified polls, 50-state policy profiles, landmark campuses
│   └── processed/                # Generated atlas.sqlite + GeoJSON/JSON exports
├── pipeline/
│   ├── src/atlas_pipeline/
│   │   ├── collectors/           # IM3, PeeringDB, ATLAS, DataCenterTracker, LegiScan/OpenStates, Reddit, News
│   │   ├── normalize.py          # State/operator normalization, Haversine & spatial deduplication
│   │   ├── sentiment.py          # Transparent domain sentiment & complaint-topic classifier
│   │   ├── scoring.py            # 4-pillar Community Reception Index (CRI) engine
│   │   ├── export.py             # Generates web-optimized GeoJSON/JSON artifacts
│   │   └── cli.py                # CLI entry point (`python -m atlas_pipeline run`)
│   └── tests/                    # Pytest suite (normalization, sentiment, CRI scoring)
├── api/
│   └── server.py                 # Optional local REST API over data/processed/atlas.sqlite
├── web/                          # Vite + React + TypeScript + MapLibre GL JS + Vanilla CSS
│   └── public/CNAME              # Custom domain binding for datacentersinfo.com
└── .github/workflows/            # CI, weekly automated data refresh, and Pages deployment
```

---

## Quick Start

### 1. Run the Centralized Data Pipeline
```bash
pip install -r pipeline/requirements.txt

# Run full ingestion -> deduplication -> CRI scoring -> GeoJSON/JSON export
PYTHONPATH=pipeline/src python3 -m atlas_pipeline run

# Force a fresh network fetch (bypassing 24h cache in data/raw/)
PYTHONPATH=pipeline/src python3 -m atlas_pipeline run --refresh

# View database summary stats
PYTHONPATH=pipeline/src python3 -m atlas_pipeline stats
```

> **Optional Live API Keys:** Copy `.env.example` to `.env` and set `LEGISCAN_API_KEY`, `OPENSTATES_API_KEY`, or `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` to augment the zero-key open collectors.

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
#   GET /api/nearby?lat=39.0438&lng=-77.4874&radius=25&limit=20
#   GET /api/facilities/<facility_id>
#   GET /api/states
#   GET /api/sentiment?state=VA&type=reddit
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
| **0 – 29** | Strongly Resistant | Active local moratoriums/bans, permit denials, lawsuits, cancelled projects, or strong opposition |
| **30 – 43** | Leaning Resistant | Active zoning/ratepayer pushback, restrictive policy shift, or opposing local sentiment |
| **44 – 56** | Mixed / Contested | Competing incentives and local concerns, pending decisions, or balanced reception |
| **57 – 69** | Leaning Welcoming | Active state tax incentives, established operations, and low local friction |
| **70 – 100** | Strongly Welcoming | Generous pro-buildout policy framework, local approvals, and supportive community sentiment |

Every score includes a **Confidence Tier** (`High`, `Medium`, `Baseline`) reflecting how much local facility/county evidence was matched vs. state/national context, and links directly to upstream primary sources.

---

## Licensing & Attribution

- **Source Code:** MIT License (`LICENSE`).
- **Datasets:** Upstream open datasets retain their respective licenses (ODbL 1.0, BSD 2-Clause, CC BY 4.0, attribution). See [DATA_SOURCES.md](./DATA_SOURCES.md) for complete credits.
