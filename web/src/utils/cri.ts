import type { ConfidenceTier, CriTier, FacilityStatus } from '../types';

export const CRI_COLORS: Record<CriTier, string> = {
  strongly_resistant: '#B91C1C',
  leaning_resistant: '#D95F36',
  mixed: '#9A8A76',
  leaning_welcoming: '#238275',
  strongly_welcoming: '#0F6B5D',
};

export const CRI_LABELS: Record<CriTier, string> = {
  strongly_resistant: 'Strongly Resistant',
  leaning_resistant: 'Leaning Resistant',
  mixed: 'Mixed / Contested',
  leaning_welcoming: 'Leaning Welcoming',
  strongly_welcoming: 'Strongly Welcoming',
};

export const STATUS_LABELS: Record<FacilityStatus, string> = {
  operating: 'Operating',
  under_construction: 'Under Construction',
  proposed: 'Proposed',
  cancelled: 'Cancelled / Blocked',
  unknown: 'Unverified',
};

export const INCENTIVE_LABELS: Record<string, string> = {
  active_generous: 'Active Generous Tax / Grid Incentives',
  active_with_guardrails: 'Active Incentives w/ Guardrails',
  under_review: 'Policy & Grid Access Under Review',
  paused_or_repealed: 'Incentives Curbed / Grid Restrictions',
  none_or_moratorium: 'Moratorium / Strict Expansion Cap',
};

export const CONFIDENCE_LABELS: Record<ConfidenceTier, string> = {
  high: 'High Local Signal',
  medium: 'Moderate Local Signal',
  baseline: 'National / Regional Baseline',
};

const ISSUE_LABEL_MAP: Record<string, string> = {
  power_bills: 'Power & Utility Rates',
  grid_energy: 'Grid & Energy',
  ratepayer: 'Ratepayer Costs',
  water_usage: 'Water & Aquifers',
  water: 'Water & Aquifers',
  noise_light: 'Noise & Light',
  noise: 'Noise',
  zoning_farmland: 'Zoning & Land Use',
  zoning: 'Zoning',
  farmland: 'Farmland & Rural Land',
  environmental: 'Environment',
  air_quality: 'Air Quality',
  transparency_nda: 'NDAs & Transparency',
  transparency: 'Transparency',
  moratorium_ban: 'Moratoriums & Bans',
  jobs_tax_revenue: 'Jobs & Tax Revenue',
  tax_incentive: 'Tax Incentives',
  community_impact: 'Community Impact',
  property_values: 'Property Values',
  traffic: 'Traffic',
  anti_ai: 'AI Concerns',
  design_standards: 'Design Standards',
};

const ACTION_TYPE_MAP: Record<string, string> = {
  moratorium: 'Moratorium',
  zoning_restriction: 'Zoning Restriction',
  ordinance: 'Local Ordinance',
  lawsuit: 'Lawsuit',
  legislation: 'Legislation',
  public_comment: 'Public Hearing',
  project_withdrawal: 'Project Withdrawal',
  permit_denial: 'Permit Denial',
  utility_regulation: 'Utility / Rate Case',
  regulatory_action: 'Regulatory Action',
  executive_order: 'Executive Order',
  executive_action: 'Executive Action',
  study_or_report: 'Impact Study',
  other_opposition: 'Local Opposition',
  infrastructure_opposition: 'Grid/Infra Pushback',
};

export function getCriColor(score: number): string {
  if (score < 30) return CRI_COLORS.strongly_resistant;
  if (score < 44) return CRI_COLORS.leaning_resistant;
  if (score <= 56) return CRI_COLORS.mixed;
  if (score < 70) return CRI_COLORS.leaning_welcoming;
  return CRI_COLORS.strongly_welcoming;
}

export function getCriTier(score: number): CriTier {
  if (score < 30) return 'strongly_resistant';
  if (score < 44) return 'leaning_resistant';
  if (score <= 56) return 'mixed';
  if (score < 70) return 'leaning_welcoming';
  return 'strongly_welcoming';
}

export function formatIssueLabel(raw: string): string {
  const key = raw.toLowerCase().replace(/\s+/g, '_');
  return ISSUE_LABEL_MAP[key] || raw.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatActionType(raw: string): string {
  const key = raw.toLowerCase().replace(/\s+/g, '_');
  return ACTION_TYPE_MAP[key] || raw.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatOutcome(outcome: string | null): { label: string; tone: 'resistant' | 'welcoming' | 'mixed' } {
  if (!outcome) return { label: 'Pending', tone: 'mixed' };
  const o = outcome.toLowerCase();
  if (o === 'win') return { label: 'Community Curbed / Blocked', tone: 'resistant' };
  if (o === 'loss') return { label: 'Approved / Proceeding', tone: 'welcoming' };
  if (o === 'mixed') return { label: 'Mixed / Guardrails Added', tone: 'mixed' };
  return { label: 'Pending Decision', tone: 'mixed' };
}

export function formatNumber(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return '—';
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 }).format(n);
}

export function formatSourceName(src: string): string {
  const map: Record<string, string> = {
    im3_atlas: 'DOE IM3 Atlas (OSM)',
    peeringdb: 'PeeringDB',
    atlas_map: 'ATLAS Map',
    landmark: 'Public Filings / Hyperscale Registry',
    datacentertracker: 'DataCenterTracker.org',
  };
  return map[src] || src;
}
