# Data Sources, Attribution & Licensing

The **Global Data Center Atlas & Community Reception Index (`datacentersinfo.com`)** centralizes data from open civic, academic, governmental, and community sources worldwide. Every record stored in `data/processed/atlas.sqlite` and exported to the web application tracks its upstream provenance and primary source URLs.

## 1. Global Facility Locations

| Source | Coverage | License | Attribution |
| --- | --- | --- | --- |
| **PeeringDB & CAIDA PeeringDB Archive** | ~5,280 geocoded interconnection & colocation facilities across 145+ countries | Open Community Database (CC0 / PeeringDB Data Policy); CAIDA Daily Archive | [PeeringDB](https://www.peeringdb.com/) & [CAIDA PeeringDB Dataset](https://publicdata.caida.org/datasets/peeringdb/) |
| **ATLAS (Global Data Center Map)** | ~5,990 geocoded facilities across 115+ countries (colocation, cloud & enterprise operators) | Free to use with Attribution | Data centers © Ringmast4r — [Ringmast4r/Global-Data-Center-Map](https://github.com/Ringmast4r/Global-Data-Center-Map) |
| **IM3 Open Source Data Center Atlas** | ~1,850 U.S. data center centroids & footprints (derived from OpenStreetMap + U.S. Census TIGER/Line) | BSD 2-Clause (software/atlas) & ODbL 1.0 (OSM location data) | Battelle Memorial Institute / Pacific Northwest National Laboratory (DOE IM3), [IMMM-SFA/datacenter-atlas](https://github.com/IMMM-SFA/datacenter-atlas); © OpenStreetMap contributors |
| **Global & U.S. Landmark Hyperscale Seeds** | 38 flagship 2025–2026 operating, under-construction, proposed, and cancelled AI/hyperscale campuses worldwide | Curated public-record summaries | Cited individually per record (`data/seed/landmark_facilities.json` & `data/seed/global_landmark_facilities.json`) |
| **Proposed & Contested Sites from Civic Actions** | Newly proposed or withdrawn projects documented in local permit, zoning, or moratorium filings | CC BY 4.0 | Derived from [DataCenterTracker.org](https://datacentertracker.org/) |

> **ODbL Notice:** Because facility records incorporate OpenStreetMap-derived coordinates via the IM3 Atlas, any derivative location dataset redistributed from this repository maintains attribution to OpenStreetMap contributors under ODbL 1.0.

## 2. Civic Actions, Local Activism & Legislation

| Source | Coverage | License | Attribution |
| --- | --- | --- | --- |
| **DataCenterTracker.org** | 1,486+ U.S. local & state moratoriums, zoning restrictions, lawsuits, public comments, petitions, utility rate cases, and legislative bills | **CC BY 4.0** | [DataCenterTracker.org](https://datacentertracker.org/) — *Tracking American AI Data Center Buildout* |
| **International Civic Actions & 2026 Ballot Measures** | 45 curated 2024–2026 grid freezes (Sweden Svenska kraftnät, Norway Statnett, Denmark L 23, EirGrid Dublin), bans, Stop Dirty Data Centres Europe-wide protests, water disputes, sovereign approvals, Loudoun County & Illinois pauses, and 2026 local ballot referendums | Curated public-record summaries | Cited per action (`data/seed/global_civic_actions.json`) |
| **46-Country Global Policy & Grid Regulation Registry** | National regulatory stance, energy-efficiency mandates, grid moratoriums, and sovereign AI incentives across Europe, Americas, APAC, and MENA | Curated public-policy research | Compiled from EU EED, EirGrid/CRU, Dutch Rijksoverheid, German EnEfG, Svenska kraftnät, Statnett, Spain RD 1032/2026, Singapore IMDA, UK planning notices (`data/seed/country_policies.json`) |
| **50-State U.S. Policy & Tax Incentive Registry** | All 50 states + DC sales-tax exemptions, 2026 pauses/repeals (AZ, IL, OH, OR, NY EO #62), and siting guardrails | Curated public-policy research | Compiled from [NCSL](https://www.ncsl.org/fiscal/policy-snapshot-data-center-incentives), [Tax Foundation](https://taxfoundation.org/research/all/state/data-centers-taxation/), [MultiState](https://www.multistate.us/), and state comptroller records (`data/seed/state_policies.json`) |
| **LegiScan / OpenStates APIs (Optional)** | Live 50-state bill text, sponsors, and status updates when `LEGISCAN_API_KEY` or `OPENSTATES_API_KEY` is configured | Upstream API Terms | [LegiScan](https://legiscan.com/) / [OpenStates](https://openstates.org/) |

## 3. Public Opinion Polling

Curated in `data/seed/polls.json` (18 verified surveys) with direct citations, sample sizes, margins of error, and field dates, including:
- **Global & Regional:** **Pew Research Center** 25-nation AI survey (Oct 2025, n=28,333, global baseline proxy); **Savanta / Beyond Fossil Fuels** European data-center survey (Oct 2025, n=5,032, EU)
- **International Country Polls:** **The Irish Times / Ipsos B&A** (Sept 2026, IE); **DemosAU / Capital Brief** (Aug 2026, n=1,562, AU); **Telehouse UK / Censuswide** (May 2026, n=2,000, GB)
- **U.S. National:** **CBS News 2026 Midterm National Exit Poll** (Nov 2026), **Gallup** (March 2026, n=1,000), **Annenberg Public Policy Center / SSRS** (Aug 2026), **UVA National Security Institute** (Sept 2026), **Heatmap Pro / Embold Research** (Oct 2026), **Change Research** (April 2026, n=2,702), **The Economist / YouGov** (Aug 2026), **Heatmap News** (Feb 2026)
- **U.S. State Polls:** **Marquette Law School Poll** (WI), **UT Texas Politics Project** (TX), **WaPo / Schar School** & **Virginia LCV / Public Policy Polling (PPP)** (VA), **DRCC Michigan Survey** (MI)

## 4. Public Sentiment, Reddit Discussions & Local News

| Source | Coverage | Access Method |
| --- | --- | --- |
| **Global & U.S. Reddit Discussions** | Community posts from 48 subreddits across the U.S. (`r/nova`, `r/Virginia`, `r/texas`, `r/Ohio`, `r/datacenter`, etc.) and international hubs (`r/ireland`, `r/Dublin`, `r/unitedkingdom`, `r/thenetherlands`, `r/germany`, `r/canada`, `r/australia`, `r/singapore`, `r/malaysia`, `r/europe`, `r/chile`, `r/mexico`, `r/brasil`, `r/india`, `r/japan`) | Official Reddit OAuth API when `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` are set; automatic fallback to the public **Arctic Shift** Reddit archive API (title search + rolling 90-day window with retry backoff) |
| **Local & Global News Coverage** | 44-market RSS ingestion (22 U.S. states + 22 international data center markets) covering approvals, grid freezes, water disputes, utility rate hikes, and investment announcements | Google News RSS Search (with polite throttling and 429 exponential backoff) |

## 5. Physical Impact Context Overlays, Geocoding & Basemap Tiles

- **Water Stress Basins Overlay:** 16 high & extremely-high baseline water-stress data center basins derived from **World Resources Institute (WRI) Aqueduct 4.0** (`data/seed/physical_impact_layers.json`).
- **Grid Bottleneck Zones Overlay:** 12 major transmission congestion & large-load queue corridors summarized from public ISO/TSO notices (**PJM**, **ERCOT**, **MISO**, **EirGrid**, **TenneT**, **National Grid UK**, **Amprion**, **KEPCO**, **TEPCO**, **EMA/TNB**, **Hydro-Québec**, **Southern Co./Duke Energy**).
- **Global Address Geocoding:** [OpenStreetMap Nominatim](https://nominatim.openstreetmap.org/) (ODbL) with automatic fallback to [Komoot Photon](https://photon.komoot.io/) global geocoder.
- **Map Tiles:** [CARTO Basemaps](https://carto.com/basemaps/) (Positron Light / Dark Matter / Voyager) over © OpenStreetMap contributors, rendered via [MapLibre GL JS](https://maplibre.org/).
