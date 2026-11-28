# Data Sources, Attribution & Licensing

The **U.S. Data Center Atlas & Community Reception Index** centralizes data from multiple open civic, academic, governmental, and community sources. Every record stored in `data/processed/atlas.sqlite` and exported to the web application tracks its upstream provenance and primary source URLs.

## 1. Facility Locations

| Source | Coverage | License | Attribution |
| --- | --- | --- | --- |
| **IM3 Open Source Data Center Atlas** | ~1,850 U.S. data center centroids & footprints (derived from OpenStreetMap + U.S. Census TIGER/Line) | BSD 2-Clause (software/atlas) & ODbL 1.0 (OSM location data) | Battelle Memorial Institute / Pacific Northwest National Laboratory (DOE IM3), [IMMM-SFA/datacenter-atlas](https://github.com/IMMM-SFA/datacenter-atlas); © OpenStreetMap contributors |
| **PeeringDB** | ~1,380 U.S. colocation & interconnection facilities with addresses & coordinates | Open Community Database (CC0 / PeeringDB Data Policy) | [PeeringDB](https://www.peeringdb.com/) |
| **ATLAS (Global Data Center Map)** | ~2,960 geocoded U.S. facilities across colocation, cloud & enterprise operators | Free to use with Attribution | Data centers © Ringmast4r — [Ringmast4r/Global-Data-Center-Map](https://github.com/Ringmast4r/Global-Data-Center-Map) |
| **Landmark Hyperscale Seed** | Major 2025–2026 operating, under-construction, proposed, and cancelled AI/hyperscale campuses | Curated public-record summaries | Cited individually per record (`data/seed/landmark_facilities.json`) |
| **Proposed & Contested Sites from Civic Actions** | Newly proposed or withdrawn projects documented in local permit, zoning, or moratorium filings | CC BY 4.0 | Derived from [DataCenterTracker.org](https://datacentertracker.org/) |

> **ODbL Notice:** Because facility records incorporate OpenStreetMap-derived coordinates via the IM3 Atlas, any derivative location dataset redistributed from this repository maintains attribution to OpenStreetMap contributors under ODbL 1.0.

## 2. Civic Actions, Local Activism & Legislation

| Source | Coverage | License | Attribution |
| --- | --- | --- | --- |
| **DataCenterTracker.org** | 1,480+ U.S. local & state moratoriums, zoning restrictions, lawsuits, public comments, petitions, utility rate cases, and legislative bills | **CC BY 4.0** | [DataCenterTracker.org](https://datacentertracker.org/) — *Tracking American AI Data Center Buildout* |
| **50-State Policy & Tax Incentive Registry** | All 50 states + DC sales-tax exemptions, 2026 pauses/repeals, and siting guardrails | Curated public-policy research | Compiled from [NCSL](https://www.ncsl.org/fiscal/policy-snapshot-data-center-incentives), [Tax Foundation](https://taxfoundation.org/research/all/state/data-centers-taxation/), [MultiState](https://www.multistate.us/), and state comptroller records (`data/seed/state_policies.json`) |
| **LegiScan / OpenStates APIs (Optional)** | Live 50-state bill text, sponsors, and status updates when `LEGISCAN_API_KEY` or `OPENSTATES_API_KEY` is configured | Upstream API Terms | [LegiScan](https://legiscan.com/) / [OpenStates](https://openstates.org/) |

## 3. Public Opinion Polling

Curated in `data/seed/polls.json` with direct citations, sample sizes, margins of error, and field dates, including:
- **Gallup** (March 2026, n=1,000)
- **Annenberg Public Policy Center / SSRS** (Aug 2026)
- **Change Research** (April 2026, n=2,702)
- **The Economist / YouGov** (Aug 2026)
- **University of Texas / Texas Politics Project** (June 2026, TX)
- **Washington Post / Schar School & Virginia LCV** (Spring/Summer 2026, VA)
- **CBS News 2026 Election Exit Polling** (Nov 2026, OH & GA)
- **Council of State Governments (CSG) state poll syntheses** (PA Emerson, MI DRCC, AZ/CA/NY Pollfish)

## 4. Public Sentiment, Reddit Discussions & Local News

| Source | Coverage | Access Method |
| --- | --- | --- |
| **Reddit Discussions & Local Complaints** | Community posts from 25+ U.S. state/metro subreddits (`r/nova`, `r/Virginia`, `r/texas`, `r/Georgia`, `r/Atlanta`, `r/Ohio`, `r/Columbus`, `r/Indiana`, `r/Pennsylvania`, `r/phoenix`, `r/wisconsin`, `r/memphis`, `r/iowa`, `r/oregon`, `r/SaltLakeCity`, `r/newjersey`, `r/maryland`, `r/Michigan`, `r/Minnesota`, `r/datacenter`, etc.) | Official Reddit OAuth API when `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` are set; automatic fallback to the public **Arctic Shift** Reddit archive API and Google News `site:reddit.com` RSS |
| **Local & National News Coverage** | State- and topic-targeted RSS ingestion covering approvals, tax breaks, moratoriums, utility rate hikes, water use, and noise complaints | Google News RSS Search |

## 5. Geocoding & Basemap Tiles

- **Address Geocoding:** [U.S. Census Bureau Geocoder](https://geocoding.geo.census.gov/geocoder/) (public domain) with automatic fallback to [OpenStreetMap Nominatim](https://nominatim.openstreetmap.org/) (ODbL).
- **Map Tiles:** [CARTO Basemaps](https://carto.com/basemaps/) (Positron Light / Dark Matter / Voyager) over © OpenStreetMap contributors, rendered via [MapLibre GL JS](https://maplibre.org/).
