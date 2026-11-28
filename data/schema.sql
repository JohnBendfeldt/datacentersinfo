-- Centralized U.S. Data Center Atlas & Community Reception Index Schema
-- SQLite 3 (WAL mode recommended)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    facilities_count INTEGER DEFAULT 0,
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
    state TEXT NOT NULL,                      -- 2-letter US state/DC code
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
    sources_json TEXT NOT NULL DEFAULT '[]',  -- JSON array of {source, source_id, url}
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_facilities_state ON facilities(state);
CREATE INDEX IF NOT EXISTS idx_facilities_status ON facilities(status);
CREATE INDEX IF NOT EXISTS idx_facilities_coords ON facilities(lat, lng);

CREATE TABLE IF NOT EXISTS civic_actions (
    id TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL,
    state TEXT NOT NULL,
    county TEXT,
    lat REAL,
    lng REAL,
    scope TEXT NOT NULL DEFAULT 'local',      -- local | statewide | federal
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

CREATE INDEX IF NOT EXISTS idx_actions_state ON civic_actions(state);
CREATE INDEX IF NOT EXISTS idx_actions_scope ON civic_actions(scope);
CREATE INDEX IF NOT EXISTS idx_actions_coords ON civic_actions(lat, lng);

CREATE TABLE IF NOT EXISTS state_policies (
    state TEXT PRIMARY KEY,
    state_name TEXT NOT NULL,
    incentive_status TEXT NOT NULL,           -- active_generous | active_with_guardrails | under_review | paused_or_repealed | none_or_moratorium
    sales_tax_exemption INTEGER NOT NULL DEFAULT 0,
    policy_score REAL NOT NULL,               -- 0..100 (0 = strongly restrictive, 50 = neutral, 100 = strongly welcoming)
    summary TEXT NOT NULL,
    key_policies_json TEXT NOT NULL DEFAULT '[]',
    source_urls_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS polls (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,                      -- national | state | county
    state TEXT,                               -- NULL for national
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
    poll_score REAL NOT NULL                  -- 0..100 derived from net support
);

CREATE INDEX IF NOT EXISTS idx_polls_scope_state ON polls(scope, state);

CREATE TABLE IF NOT EXISTS sentiment_items (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,                -- reddit | news | complaint
    source_name TEXT NOT NULL,                -- subreddit (e.g. r/nova) or publication name
    title TEXT NOT NULL,
    snippet TEXT,
    url TEXT NOT NULL,
    published_at TEXT,
    state TEXT,                               -- 2-letter US code or 'US'
    city_or_county TEXT,
    lat REAL,
    lng REAL,
    engagement INTEGER DEFAULT 0,             -- upvotes + comments or relevance weight
    sentiment_score REAL NOT NULL,            -- -1.0 (strong complaint/resistance) to +1.0 (welcoming/supportive)
    sentiment_label TEXT NOT NULL,            -- resistant | mixed | welcoming
    topics_json TEXT NOT NULL DEFAULT '[]',   -- e.g. ["power_bills", "water_usage", "noise_light"]
    matched_facility_id TEXT,
    collected_at TEXT NOT NULL,
    FOREIGN KEY (matched_facility_id) REFERENCES facilities(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_sentiment_state ON sentiment_items(state);
CREATE INDEX IF NOT EXISTS idx_sentiment_type ON sentiment_items(source_type);
CREATE INDEX IF NOT EXISTS idx_sentiment_facility ON sentiment_items(matched_facility_id);

CREATE TABLE IF NOT EXISTS cri_scores (
    facility_id TEXT PRIMARY KEY,
    cri_score REAL NOT NULL,                  -- 0..100 (0 = Strongly Resistant, 50 = Mixed/Neutral, 100 = Strongly Welcoming)
    cri_tier TEXT NOT NULL,                   -- strongly_resistant | leaning_resistant | mixed | leaning_welcoming | strongly_welcoming
    activism_score REAL NOT NULL,             -- Pillar 1 (0..100)
    legislation_score REAL NOT NULL,          -- Pillar 2 (0..100)
    polling_score REAL NOT NULL,              -- Pillar 3 (0..100)
    sentiment_score REAL NOT NULL,            -- Pillar 4 (0..100)
    confidence REAL NOT NULL,                 -- 0.0..1.0
    confidence_tier TEXT NOT NULL,            -- high | medium | baseline
    nearby_actions_count INTEGER NOT NULL DEFAULT 0,
    nearby_moratoriums_count INTEGER NOT NULL DEFAULT 0,
    nearby_lawsuits_count INTEGER NOT NULL DEFAULT 0,
    matched_sentiment_count INTEGER NOT NULL DEFAULT 0,
    poll_scope TEXT NOT NULL,                 -- state | national
    poll_id TEXT,
    top_issues_json TEXT NOT NULL DEFAULT '[]',
    nearby_action_ids_json TEXT NOT NULL DEFAULT '[]',
    matched_sentiment_ids_json TEXT NOT NULL DEFAULT '[]',
    computed_at TEXT NOT NULL,
    FOREIGN KEY (facility_id) REFERENCES facilities(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_cri_score ON cri_scores(cri_score);
CREATE INDEX IF NOT EXISTS idx_cri_tier ON cri_scores(cri_tier);
