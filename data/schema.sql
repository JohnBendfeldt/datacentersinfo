-- Centralized Global Data Center Atlas & Community Reception Index Schema
-- SQLite 3 (datacentersinfo.com)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    facilities_count INTEGER DEFAULT 0,
    countries_count INTEGER DEFAULT 0,
    actions_count INTEGER DEFAULT 0,
    sentiment_count INTEGER DEFAULT 0,
    polls_count INTEGER DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS facilities (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    operator TEXT,
    status TEXT NOT NULL DEFAULT 'operating', -- operating | under_construction | proposed | cancelled | unknown
    facility_type TEXT DEFAULT 'colocation',  -- hyperscale | colocation | enterprise | crypto | campus | unknown
    address TEXT,
    city TEXT,
    county TEXT,
    state TEXT,                               -- 2-letter US state/DC code or sub-national region
    country TEXT NOT NULL DEFAULT 'US',       -- ISO 3166-1 alpha-2 country code
    country_name TEXT NOT NULL DEFAULT 'United States',
    region TEXT NOT NULL DEFAULT 'North America',
    zip_code TEXT,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    power_mw REAL,
    sqft REAL,
    acreage REAL,
    investment_million_usd REAL,
    water_gpd REAL,
    jobs_promised INTEGER,
    website TEXT,
    source_count INTEGER NOT NULL DEFAULT 1,
    primary_source TEXT NOT NULL,
    sources_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_facilities_country ON facilities(country);
CREATE INDEX IF NOT EXISTS idx_facilities_state ON facilities(state);
CREATE INDEX IF NOT EXISTS idx_facilities_status ON facilities(status);
CREATE INDEX IF NOT EXISTS idx_facilities_coords ON facilities(lat, lng);

CREATE TABLE IF NOT EXISTS civic_actions (
    id TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'US',
    state TEXT,
    county TEXT,
    lat REAL,
    lng REAL,
    scope TEXT NOT NULL DEFAULT 'local',      -- local | statewide | national | regional
    action_types_json TEXT NOT NULL DEFAULT '[]',
    issue_categories_json TEXT NOT NULL DEFAULT '[]',
    action_date TEXT,
    status TEXT,
    community_outcome TEXT,                   -- win (resistant) | loss (welcoming/approved) | mixed | pending
    company TEXT,
    project_name TEXT,
    megawatts REAL,
    investment_million_usd REAL,
    opposition_groups_json TEXT NOT NULL DEFAULT '[]',
    petition_url TEXT,
    petition_signatures INTEGER,
    summary TEXT,
    sources_json TEXT NOT NULL DEFAULT '[]',
    stance_score REAL NOT NULL DEFAULT 0.0,   -- -1.0 (strong resistance) to +1.0 (strong welcoming/approval)
    data_source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_actions_country ON civic_actions(country);
CREATE INDEX IF NOT EXISTS idx_actions_state ON civic_actions(state);
CREATE INDEX IF NOT EXISTS idx_actions_scope ON civic_actions(scope);
CREATE INDEX IF NOT EXISTS idx_actions_coords ON civic_actions(lat, lng);

CREATE TABLE IF NOT EXISTS state_policies (
    state TEXT PRIMARY KEY,
    state_name TEXT NOT NULL,
    incentive_status TEXT NOT NULL,
    sales_tax_exemption INTEGER NOT NULL DEFAULT 0,
    policy_score REAL NOT NULL,
    summary TEXT NOT NULL,
    key_policies_json TEXT NOT NULL DEFAULT '[]',
    source_urls_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS country_policies (
    country TEXT PRIMARY KEY,                 -- ISO-2 code
    country_name TEXT NOT NULL,
    region TEXT NOT NULL,
    incentive_status TEXT NOT NULL,           -- active_generous | active_with_guardrails | under_review | paused_or_repealed | none_or_moratorium
    policy_score REAL NOT NULL,               -- 0..100
    summary TEXT NOT NULL,
    key_policies_json TEXT NOT NULL DEFAULT '[]',
    source_urls_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS polls (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,                      -- global | regional | country | state | county
    country TEXT,                             -- ISO-2 code (e.g. US, GB, EU, or NULL for global)
    state TEXT,                               -- US state code or NULL
    county TEXT,
    pollster TEXT NOT NULL,
    title TEXT NOT NULL,
    field_date TEXT NOT NULL,
    sample_size INTEGER,
    margin_of_error REAL,
    support_pct REAL NOT NULL,
    oppose_pct REAL NOT NULL,
    neutral_pct REAL,
    question_summary TEXT NOT NULL,
    url TEXT NOT NULL,
    poll_score REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_polls_scope_country ON polls(scope, country, state);

CREATE TABLE IF NOT EXISTS sentiment_items (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,                -- reddit | news | complaint
    source_name TEXT NOT NULL,
    title TEXT NOT NULL,
    snippet TEXT,
    url TEXT NOT NULL,
    published_at TEXT,
    country TEXT NOT NULL DEFAULT 'US',
    state TEXT,
    city_or_county TEXT,
    lat REAL,
    lng REAL,
    engagement INTEGER DEFAULT 0,
    sentiment_score REAL NOT NULL,
    sentiment_label TEXT NOT NULL,
    topics_json TEXT NOT NULL DEFAULT '[]',
    matched_facility_id TEXT,
    collected_at TEXT NOT NULL,
    FOREIGN KEY (matched_facility_id) REFERENCES facilities(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_sentiment_country ON sentiment_items(country);
CREATE INDEX IF NOT EXISTS idx_sentiment_state ON sentiment_items(state);
CREATE INDEX IF NOT EXISTS idx_sentiment_type ON sentiment_items(source_type);
CREATE INDEX IF NOT EXISTS idx_sentiment_facility ON sentiment_items(matched_facility_id);

CREATE TABLE IF NOT EXISTS cri_scores (
    facility_id TEXT PRIMARY KEY,
    cri_score REAL NOT NULL,
    cri_tier TEXT NOT NULL,
    activism_score REAL NOT NULL,
    legislation_score REAL NOT NULL,
    polling_score REAL NOT NULL,
    sentiment_score REAL NOT NULL,
    confidence REAL NOT NULL,
    confidence_tier TEXT NOT NULL,
    nearby_actions_count INTEGER NOT NULL DEFAULT 0,
    nearby_moratoriums_count INTEGER NOT NULL DEFAULT 0,
    nearby_lawsuits_count INTEGER NOT NULL DEFAULT 0,
    matched_sentiment_count INTEGER NOT NULL DEFAULT 0,
    poll_scope TEXT NOT NULL,                 -- state | country | regional | global
    poll_id TEXT,
    top_issues_json TEXT NOT NULL DEFAULT '[]',
    nearby_action_ids_json TEXT NOT NULL DEFAULT '[]',
    matched_sentiment_ids_json TEXT NOT NULL DEFAULT '[]',
    computed_at TEXT NOT NULL,
    FOREIGN KEY (facility_id) REFERENCES facilities(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_cri_score ON cri_scores(cri_score);
CREATE INDEX IF NOT EXISTS idx_cri_tier ON cri_scores(cri_tier);

CREATE TABLE IF NOT EXISTS community_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_type TEXT NOT NULL,                -- missing_site | civic_action | complaint | correction
    facility_id TEXT,
    facility_name TEXT,
    location TEXT NOT NULL,
    country TEXT,
    state TEXT,
    lat REAL,
    lng REAL,
    details TEXT NOT NULL,
    source_url TEXT,
    reporter_role TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    submitted_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_submissions_status ON community_submissions(status);
