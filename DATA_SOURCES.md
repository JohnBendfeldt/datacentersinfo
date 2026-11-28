# Data Sources, Attribution & Licensing

The **Global Data Center Atlas & Community Reception Index (`datacentersinfo.com`)** centralizes data from open civic, academic, governmental, and community sources worldwide. Every record stored in `data/processed/atlas.sqlite` and exported to the web application tracks its upstream provenance and primary source URLs.

## 1. Global Facility Locations

| Source | Coverage | License | Attribution |
| --- | --- | --- | --- |
| **PeeringDB & CAIDA PeeringDB Archive** | ~5,280 geocoded interconnection & colocation facilities across 145+ countries | Open Community Database (CC0 / PeeringDB Data Policy); CAIDA Daily Archive | [PeeringDB](https://www.peeringdb.com/) & [CAIDA PeeringDB Dataset](https://publicdata.caida.org/datasets/peeringdb/) |
| **ATLAS (Global Data Center Map)** | ~5,990 geocoded facilities across 115+ countries (colocation, cloud & enterprise operators) | Free to use with Attribution | Data centers © Ringmast4r — [Ringmast4r/Global-Data-Center-Map](https://github.com/Ringmast4r/Global-Data-Center-Map) |
| **IM3 Open Source Data Center Atlas** | ~1,850 U.S. data center centroids & footprints (derived from OpenStreetMap + U.S. Census TIGER/Line) | BSD 2-Clause (software/atlas) & ODbL 1.0 (OSM location data) | Battelle Memorial Institute / Pacific Northwest National Laboratory (DOE IM3), [IMMM-SFA/datacenter-atlas](https://github.com/IMMM-SFA/datacenter-atlas); © OpenStreetMap contributors |
| **Global & U.S. Landmark Hyperscale Seeds** | 37 flagship 2025–2026 operating, under-construction, proposed, and cancelled AI/hyperscale campuses worldwide | Curated public-record summaries | Cited individually per record (`data/seed/landmark_facilities.json` & `data/seed/global_landmark_facilities.json`) |
| **Proposed & Contested Sites from Civic Actions** | Newly proposed or withdrawn projects documented in local permit, zoning, or moratorium filings | CC BY 4.0 | Derived from [DataCenterTracker.org](https://datacentertracker.org/) |

> **ODbL Notice:** Because facility records incorporate OpenStreetMap-derived coordinates via the IM3 Atlas, any derivative location dataset redistributed from this repository maintains attribution to OpenStreetMap contributors under ODbL 1.0.

## 2. Civic Actions, Local Activism & Legislation

| Source | Coverage | License | Attribution |
| --- | --- | --- | --- |
| **DataCenterTracker.org** | 1,480+ U.S. local & state moratoriums, zoning restrictions, lawsuits, public comments, petitions, utility rate cases, and legislative bills | **CC BY 4.0** | [DataCenterTracker.org](https://datacentertracker.org/) — *Tracking American AI Data Center Buildout* |
| **International Civic Actions & Moratoriums** | Curated 2024–2026 grid freezes, bans, protests, water disputes, and sovereign approvals across IE, NL, DE, GB, ES, FR, CL, UY, MX, MY, SG, AU, KR, AE, IN | Curated public-record summaries | Cited per action (`data/seed/global_civic_actions.json`) |
| **46-Country Global Policy & Grid Regulation Registry** | National regulatory stance, energy-efficiency mandates, grid moratoriums, and sovereign AI incentives across Europe, Americas, APAC, and MENA | Curated public-policy research | Compiled from EU EED, EirGrid/CRU, Dutch Rijksoverheid, German EnEfG, Singapore IMDA, UK planning notices (`data/seed/country_policies.json`) |
| **50-State U.S. Policy & Tax Incentive Registry** | All 50 states + DC sales-tax exemptions, 2026 pauses/repeals, and siting guardrails | Curated public-policy research | Compiled from [NCSL](https://www.ncsl.org/fiscal/policy-snapshot-data-center-incentives), [Tax Foundation](https://taxfoundation.org/research/all/state/data-centers-taxation/), [MultiState](https://www.multistate.us/), and state comptroller records (`data/seed/state_policies.json`) |
| **LegiScan / OpenStates APIs (Optional)** | Live 50-state bill text, sponsors, and status updates when `LEGISCAN_API_KEY` or `OPENSTATES_API_KEY` is configured | Upstream API Terms | [LegiScan](https://legiscan.com/) / [OpenStates](https://openstates.org/) |

## 3. Public Opinion Polling

Curated in `data/seed/polls.json` with direct citations, sample sizes, margins of error, and field dates, including:
- **Global & Regional:** **Pew Research Center** 25-nation AI & infrastructure survey; **Savanta / Beyond Fossil Fuels** European data-center survey (EU); **Telehouse UK** national survey (2026, n=2,000, GB)
- **U.S. National:** **Gallup** (March 2026, n=1,000), **Annenberg Public Policy Center / SSRS** (Aug 2026), **Change Research** (April 2026, n=2,702), **The Economist / YouGov** (Aug 2026)
- **U.S. State Polls:** **UT Texas Politics Project** (TX), **WaPo / Schar School & Virginia LCV** (VA), **CBS News Exit Polling** (OH & GA), **Council of State Governments (CSG)** syntheses (PA, MI, AZ, CA, NY)

## 4. Public Sentiment, Reddit Discussions & Local News

| Source | Coverage | Access Method |
| --- | --- | --- |
| **Global & U.S. Reddit Discussions** | Community posts from 45+ subreddits across the U.S. (`r/nova`, `r/Virginia`, `r/texas`, `r/Ohio`, `r/datacenter`, etc.) and international hubs (`r/ireland`, `r/Dublin`, `r/thenetherlands`, `r/germany`, `r/ukpolitics`, `r/canada`, `r/australia`, `r/singapore`, `r/malaysia`, `r/india`, `r/chile`, `r/mexico`, `r/spain`, `r/france`, `r/sweden`) | Official Reddit OAuth API when `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` are set; automatic fallback to the public **Arctic Shift** Reddit archive API and Google News `site:reddit.com` RSS |
| **Local & Global News Coverage** | 40-market RSS ingestion (22 U.S. states + 18 international data center markets) covering approvals, grid freezes, water disputes, utility rate hikes, and investment announcements | Google News RSS Search |

## 5. Geocoding & Basemap Tiles

- **Global Address Geocoding:** [OpenStreetMap Nominatim](https://nominatim.openstreetmap.org/) (ODbL) with automatic fallback to [Komoot Photon](https://photon.komoot.io/) global geocoder.
- **Map Tiles:** [CARTO Basemaps](https://carto.com/basemaps/) (Positron Light / Dark Matter / Voyager) over © OpenStreetMap contributors, rendered via [MapLibre GL JS](https://maplibre.org/).
