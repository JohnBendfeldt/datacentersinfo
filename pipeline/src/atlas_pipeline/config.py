"""Central configuration, geographic tables, and CRI methodology constants."""

from __future__ import annotations

from pathlib import Path

SITE_DOMAIN = "datacentersinfo.com"
SITE_URL = f"https://{SITE_DOMAIN}"
USER_AGENT = f"DataCentersInfo/1.0 (+{SITE_URL}; civic research)"

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = REPO_ROOT / "data"
SEED_DIR = DATA_DIR / "seed"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SCHEMA_PATH = DATA_DIR / "schema.sql"
DB_PATH = PROCESSED_DIR / "atlas.sqlite"
WEB_PUBLIC_DATA_DIR = REPO_ROOT / "web" / "public" / "data"

# Community Reception Index (CRI) pillar weights (must sum to 1.0)
CRI_WEIGHTS = {
    "activism": 0.35,      # Local civic actions: moratoriums, zoning votes, lawsuits, petitions
    "legislation": 0.25,   # State policy/tax incentives + state/federal bills
    "polling": 0.20,       # State-specific or national polling baseline
    "sentiment": 0.20,     # Reddit discussions, resident complaints & local news sentiment
}

# Distance radius (miles) to match local civic actions to a facility
ACTION_MATCH_RADIUS_MILES = 25.0

# Deduplication radius (miles) for merging the same physical facility across sources
DEDUP_SAME_NAME_RADIUS_MILES = 0.75
DEDUP_EXACT_SITE_RADIUS_MILES = 0.12  # ~190 meters

US_STATES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii",
    "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine",
    "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska",
    "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island",
    "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}

STATE_NAME_TO_CODE: dict[str, str] = {name.lower(): code for code, name in US_STATES.items()}
STATE_NAME_TO_CODE.update({
    "washington, d.c.": "DC",
    "washington dc": "DC",
    "washington d.c.": "DC",
    "d.c.": "DC",
})

# Geographic centroids (lat, lng) per state for state-level fallback visualization
STATE_CENTROIDS: dict[str, tuple[float, float]] = {
    "AL": (32.8067, -86.7911), "AK": (64.2008, -149.4937), "AZ": (34.0489, -111.0937),
    "AR": (34.9697, -92.3731), "CA": (36.7783, -119.4179), "CO": (39.5501, -105.7821),
    "CT": (41.6032, -73.0877), "DE": (38.9108, -75.5277), "DC": (38.9072, -77.0369),
    "FL": (27.6648, -81.5158), "GA": (32.1656, -82.9001), "HI": (19.8968, -155.5828),
    "ID": (44.0682, -114.7420), "IL": (40.6331, -89.3985), "IN": (40.2672, -86.1349),
    "IA": (41.8780, -93.0977), "KS": (39.0119, -98.4842), "KY": (37.8393, -84.2700),
    "LA": (30.9843, -91.9623), "ME": (45.2538, -69.4455), "MD": (39.0458, -76.6413),
    "MA": (42.4072, -71.3824), "MI": (44.3148, -85.6024), "MN": (46.7296, -94.6859),
    "MS": (32.3547, -89.3985), "MO": (37.9643, -91.8318), "MT": (46.8797, -110.3626),
    "NE": (41.4925, -99.9018), "NV": (38.8026, -116.4194), "NH": (43.1939, -71.5724),
    "NJ": (40.0583, -74.4057), "NM": (34.5199, -105.8701), "NY": (43.2994, -74.2179),
    "NC": (35.7596, -79.0193), "ND": (47.5515, -101.0020), "OH": (40.4173, -82.9071),
    "OK": (35.0078, -97.0929), "OR": (43.8041, -120.5542), "PA": (41.2033, -77.1945),
    "RI": (41.5801, -71.4774), "SC": (33.8361, -81.1637), "SD": (43.9695, -99.9018),
    "TN": (35.5175, -86.5804), "TX": (31.9686, -99.9018), "UT": (39.3210, -111.0937),
    "VT": (44.5588, -72.5778), "VA": (37.4316, -78.6569), "WA": (47.7511, -120.7401),
    "WV": (38.5976, -80.4549), "WI": (43.7844, -88.7879), "WY": (43.0760, -107.2903),
}

# Subreddits monitored for local community sentiment, complaints & activism
STATE_SUBREDDITS: list[tuple[str, str, str | None]] = [
    ("nova", "VA", "Northern Virginia"),
    ("Virginia", "VA", None),
    ("texas", "TX", None),
    ("Dallas", "TX", "Dallas"),
    ("Austin", "TX", "Austin"),
    ("Georgia", "GA", None),
    ("Atlanta", "GA", "Atlanta"),
    ("Ohio", "OH", None),
    ("Columbus", "OH", "Columbus"),
    ("Indiana", "IN", None),
    ("Pennsylvania", "PA", None),
    ("phoenix", "AZ", "Phoenix"),
    ("Tucson", "AZ", "Tucson"),
    ("wisconsin", "WI", None),
    ("memphis", "TN", "Memphis"),
    ("Tennessee", "TN", None),
    ("Louisiana", "LA", None),
    ("Iowa", "IA", None),
    ("oregon", "OR", None),
    ("SaltLakeCity", "UT", "Salt Lake City"),
    ("newjersey", "NJ", None),
    ("maryland", "MD", None),
    ("Michigan", "MI", None),
    ("minnesota", "MN", None),
    ("NorthCarolina", "NC", None),
    ("southcarolina", "SC", None),
    ("NewYork", "NY", None),
    ("bayarea", "CA", "Bay Area"),
    ("wyoming", "WY", None),
    ("WestVirginia", "WV", None),
    ("Nebraska", "NE", None),
    ("nevada", "NV", None),
    ("datacenter", "US", None),
]

# International subreddits monitored for global community discussions & complaints
# Tuple: (subreddit, iso2_country, city_or_region_hint)
GLOBAL_SUBREDDITS: list[tuple[str, str, str | None]] = [
    ("ireland", "IE", "Dublin"),
    ("Dublin", "IE", "Dublin"),
    ("unitedkingdom", "GB", None),
    ("thenetherlands", "NL", None),
    ("germany", "DE", None),
    ("canada", "CA", None),
    ("australia", "AU", None),
    ("singapore", "SG", "Singapore"),
    ("malaysia", "MY", None),
    ("europe", "EU", None),
    ("chile", "CL", "Santiago"),
    ("mexico", "MX", None),
    ("brasil", "BR", None),
    ("india", "IN", None),
    ("japan", "JP", None),
]

