export type CriTier =
  | 'strongly_resistant'
  | 'leaning_resistant'
  | 'mixed'
  | 'leaning_welcoming'
  | 'strongly_welcoming';

export type FacilityStatus =
  | 'operating'
  | 'under_construction'
  | 'proposed'
  | 'cancelled'
  | 'unknown';

export type ConfidenceTier = 'high' | 'medium' | 'baseline';

export type MapMode =
  | 'markers'
  | 'heatmap_diverging'
  | 'heatmap_resistance'
  | 'heatmap_welcoming'
  | 'heatmap_density';

export type BasemapTheme = 'light' | 'dark' | 'voyager';

export type MobileSheetState = 'peek' | 'half' | 'full';

export interface SourceRef {
  source: string;
  source_id: string;
  url: string;
}

export interface FacilityProperties {
  id: string;
  name: string;
  op: string;
  st: FacilityStatus;
  tp: string;
  addr: string | null;
  city: string | null;
  cnty: string | null;
  state: string;
  cc: string;
  cname: string;
  reg: string;
  zip: string | null;
  mw: number | null;
  sqft: number | null;
  inv: number | null;
  web: string | null;
  srcN: number;
  srcs: SourceRef[];
  cri: number;
  tier: CriTier;
  pAct: number;
  pLeg: number;
  pPoll: number;
  pSent: number;
  conf: number;
  confT: ConfidenceTier;
  nAct: number;
  nMor: number;
  nLaw: number;
  nSent: number;
  pScope: 'state' | 'country' | 'regional' | 'global';
  pollId: string | null;
  iss: string[];
  actIds: string[];
  sentIds: string[];
  wRes: number;
  wWel: number;
}

export interface FacilityFeature {
  type: 'Feature';
  geometry: {
    type: 'Point';
    coordinates: [number, number]; // [lng, lat]
  };
  properties: FacilityProperties;
}

export interface FacilityGeoJSON {
  type: 'FeatureCollection';
  features: FacilityFeature[];
}

export interface FacilityWithDistance {
  feature: FacilityFeature;
  distanceMiles: number;
}

export interface CivicActionDetail {
  id: string;
  jurisdiction: string;
  country: string;
  state: string | null;
  county: string | null;
  scope: string;
  action_types: string[];
  issues: string[];
  date: string | null;
  status: string | null;
  outcome: string | null;
  company: string | null;
  project_name: string | null;
  mw: number | null;
  inv: number | null;
  opposition_groups: string[];
  petition_url: string | null;
  petition_signatures: number | null;
  summary: string;
  sources: { title: string; url: string }[];
  stance: number;
  data_source: string;
}

export interface ActionGeoJSON {
  type: 'FeatureCollection';
  features: {
    type: 'Feature';
    geometry: { type: 'Point'; coordinates: [number, number] };
    properties: {
      id: string;
      jurisdiction: string;
      country: string;
      state: string;
      scope: string;
      types: string[];
      primary_type: string;
      date: string | null;
      outcome: string;
      company: string | null;
      stance: number;
      sigs: number;
    };
  }[];
}

export interface PollRecord {
  id: string;
  scope: 'global' | 'regional' | 'country' | 'state' | 'county';
  country: string | null;
  state: string | null;
  county: string | null;
  pollster: string;
  title: string;
  field_date: string;
  sample_size: number | null;
  margin_of_error: number | null;
  support_pct: number;
  oppose_pct: number;
  neutral_pct: number | null;
  question_summary: string;
  url: string;
  poll_score: number;
}

export interface PollsPayload {
  list: PollRecord[];
  by_id: Record<string, PollRecord>;
}

export interface SentimentItem {
  id: string;
  source_type: 'reddit' | 'news' | 'complaint';
  source_name: string;
  title: string;
  snippet: string | null;
  url: string;
  published_at: string | null;
  country: string;
  state: string | null;
  city_or_county: string | null;
  engagement: number;
  sentiment_score: number;
  sentiment_label: 'resistant' | 'mixed' | 'welcoming';
  topics: string[];
  matched_facility_id: string | null;
}

export interface SentimentPayload {
  items: SentimentItem[];
  by_id: Record<string, SentimentItem>;
}

export interface StateSummary {
  state: string;
  state_name: string;
  lat: number;
  lng: number;
  facility_count: number;
  avg_cri: number;
  cri_tier: CriTier;
  resistant_count: number;
  mixed_count: number;
  welcoming_count: number;
  actions_count: number;
  moratoriums_count: number;
  sentiment_count: number;
  incentive_status: string;
  sales_tax_exemption: boolean;
  policy_score: number;
  policy_summary: string;
  key_policies: string[];
  policy_sources: string[];
  top_issues: string[];
  state_poll: PollRecord | null;
  recent_legislation: CivicActionDetail[];
}

export interface CountrySummary {
  country: string;
  country_name: string;
  region: string;
  lat: number;
  lng: number;
  facility_count: number;
  avg_cri: number;
  cri_tier: CriTier;
  resistant_count: number;
  mixed_count: number;
  welcoming_count: number;
  actions_count: number;
  moratoriums_count: number;
  sentiment_count: number;
  incentive_status: string;
  policy_score: number;
  policy_summary: string;
  key_policies: string[];
  policy_sources: string[];
  top_issues: string[];
}

export interface AtlasMetadata {
  site: string;
  scope?: string;
  generated_at: string;
  version: string;
  weights: {
    activism: number;
    legislation: number;
    polling: number;
    sentiment: number;
  };
  counts: {
    facilities: number;
    countries_covered: number;
    states_covered: number;
    civic_actions: number;
    geocoded_actions: number;
    polls: number;
    sentiment_items: number;
    reddit_posts: number;
    news_articles: number;
  };
  global_avg_cri?: number;
  national_avg_cri: number;
  tier_distribution: Record<string, number>;
  status_distribution: Record<string, number>;
}

export interface UserLocation {
  lat: number;
  lng: number;
  label: string;
}

export interface FilterState {
  query: string;
  country: string;
  state: string;
  status: string;
  tier: string;
  radiusMiles: number;
}

export interface ImpactLayersGeoJSON {
  type: 'FeatureCollection';
  features: {
    type: 'Feature';
    geometry: {
      type: 'Polygon';
      coordinates: number[][][];
    };
    properties: {
      id: string;
      layer: 'water_stress' | 'grid_corridor';
      name: string;
      country: string;
      operator?: string;
      severity: string;
      severity_label: string;
      detail: string;
    };
  }[];
}
