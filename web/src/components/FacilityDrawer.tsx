import { useState } from 'react';
import { Check, ExternalLink, MapPin, Share2, ShieldAlert, X } from 'lucide-react';
import type {
  CivicActionDetail,
  CountrySummary,
  FacilityFeature,
  PollRecord,
  SentimentItem,
  StateSummary,
  UserLocation,
} from '../types';
import {
  CONFIDENCE_LABELS,
  CRI_LABELS,
  INCENTIVE_LABELS,
  STATUS_LABELS,
  formatActionType,
  formatIssueLabel,
  formatNumber,
  formatOutcome,
  formatSourceName,
  getCriColor,
} from '../utils/cri';
import { formatDistance, haversineMiles } from '../utils/geo';
import { safeExternalUrl } from '../utils/url';

interface FacilityDrawerProps {
  facility: FacilityFeature;
  userLocation: UserLocation | null;
  distanceUnit: 'mi' | 'km';
  actionsIndex: Record<string, CivicActionDetail>;
  pollsById: Record<string, PollRecord>;
  sentimentById: Record<string, SentimentItem>;
  stateSummary: StateSummary | undefined;
  countrySummary: CountrySummary | undefined;
  onReportSignal: (facility: FacilityFeature) => void;
  onCopyFacilityLink: (facilityId: string) => Promise<boolean>;
  onClose: () => void;
}

export function FacilityDrawer({
  facility,
  userLocation,
  distanceUnit,
  actionsIndex,
  pollsById,
  sentimentById,
  stateSummary,
  countrySummary,
  onReportSignal,
  onCopyFacilityLink,
  onClose,
}: FacilityDrawerProps) {
  const [copiedLink, setCopiedLink] = useState(false);
  const p = facility.properties;
  const [lng, lat] = facility.geometry.coordinates;
  const criColor = getCriColor(p.cri);
  const isUS = p.cc === 'US';

  const distMiles = userLocation
    ? haversineMiles(userLocation.lat, userLocation.lng, lat, lng)
    : null;

  const nearbyActions = p.actIds
    .map((id) => actionsIndex[id])
    .filter((a): a is CivicActionDetail => Boolean(a));

  const matchedSentiment = p.sentIds
    .map((id) => sentimentById[id])
    .filter((s): s is SentimentItem => Boolean(s));

  const poll = p.pollId ? pollsById[p.pollId] : isUS ? stateSummary?.state_poll || null : null;
  const hasDirectPoll = p.pScope === 'state' || (!isUS && p.pScope === 'country');

  const pollDetail =
    p.pScope === 'state'
      ? `State-level survey (${p.state})`
      : p.pScope === 'country'
        ? `National survey (${p.cname})`
        : p.pScope === 'regional'
          ? `Regional survey (${p.reg})`
          : 'Global polling baseline (Pew 25-nation survey)';

  const policyDetail =
    isUS && stateSummary
      ? INCENTIVE_LABELS[stateSummary.incentive_status] || stateSummary.incentive_status
      : countrySummary
        ? INCENTIVE_LABELS[countrySummary.incentive_status] || countrySummary.incentive_status
        : `${p.cname} / ${p.reg} policy baseline`;

  const pillars = [
    {
      name: 'Local Activism & Civic Actions',
      weight: hasDirectPoll ? '35%' : '39%',
      score: p.pAct,
      detail:
        p.nAct > 0
          ? `${p.nAct} tracked action${p.nAct > 1 ? 's' : ''} within 25 mi${p.nMor > 0 ? ` (${p.nMor} moratorium${p.nMor > 1 ? 's' : ''})` : ''}`
          : 'No local moratoriums or opposition filings recorded within 25 mi',
    },
    {
      name: isUS ? 'Legislation & Tax Policy' : 'National Policy & Grid Regulation',
      weight: hasDirectPoll ? '25%' : '29%',
      score: p.pLeg,
      detail: policyDetail,
    },
    {
      name: 'Public Opinion Polling',
      weight: hasDirectPoll ? '20%' : '12%',
      score: p.pPoll,
      detail: pollDetail,
    },
    {
      name: 'Popular Sentiment (Reddit & News)',
      weight: '20%',
      score: p.pSent,
      detail:
        matchedSentiment.length > 0
          ? `${matchedSentiment.length} regional discussions & news reports matched`
          : 'Baseline from regional climate',
    },
  ];

  const rawLocParts = isUS
    ? [p.addr, p.city, p.cnty, p.state, p.zip, 'United States']
    : [p.addr, p.city, p.state, p.zip, p.cname];
  const seenParts = new Set<string>();
  const locationLine = rawLocParts
    .filter((part): part is string => {
      if (!part) return false;
      const key = part.trim().toLowerCase();
      if (!key || seenParts.has(key)) return false;
      seenParts.add(key);
      return true;
    })
    .join(', ');

  const pollScopeHeading = poll
    ? poll.scope === 'state'
      ? `${poll.state} State Poll`
      : poll.scope === 'country'
        ? `${p.cname} National Poll`
        : poll.scope === 'regional'
          ? 'European Regional Poll'
          : 'Global Baseline Poll'
    : '';

  const handleCopyLink = async () => {
    const ok = await onCopyFacilityLink(p.id);
    if (ok) {
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    }
  };

  return (
    <>
      <div
        className="drawer-mobile-backdrop"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className="facility-drawer" aria-label="Facility Community Reception Index details" id="facility-detail-drawer">
        <div className="drawer-mobile-handle" aria-hidden="true">
          <span className="sheet-grab-pill" />
        </div>
        <header className="drawer-header">
        <div>
          <h2>{p.name}</h2>
          <div className="drawer-meta-line">
            <span style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>{p.op}</span>
            <span className={`status-tag ${p.st}`}>{STATUS_LABELS[p.st] || p.st}</span>
            {distMiles !== null && (
              <span className="distance-badge">
                <MapPin size={10} style={{ verticalAlign: '-1px', marginRight: 3 }} />
                {formatDistance(distMiles, distanceUnit)} away
              </span>
            )}
          </div>
          {locationLine && (
            <div style={{ marginTop: 5, fontSize: 12, color: 'var(--ink-muted)' }}>
              {locationLine}
            </div>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
          <button
            id="btn-share-facility"
            type="button"
            className="icon-btn"
            onClick={handleCopyLink}
            title={copiedLink ? 'Link copied!' : 'Copy direct link to this facility'}
            aria-label="Copy direct link to this facility"
          >
            {copiedLink ? <Check size={15} style={{ color: 'var(--wel-strong)' }} /> : <Share2 size={15} />}
          </button>
          <button
            id="btn-close-drawer"
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close facility details"
          >
            <X size={16} />
          </button>
        </div>
      </header>

      <div className="drawer-body">
        {/* CRI Hero Gauge */}
        <section className="cri-hero" aria-label="Community Reception Index score">
          <div className="cri-hero-top">
            <div className="cri-big-score">
              <span className="cri-big-number" style={{ color: criColor }}>
                {p.cri.toFixed(0)}
              </span>
              <span className="cri-big-denom">/ 100 CRI</span>
            </div>
            <span className="cri-tier-title" style={{ color: criColor }}>
              {CRI_LABELS[p.tier]}
            </span>
          </div>

          <div className="cri-spectrum-track">
            <div className="cri-spectrum-marker" style={{ left: `${p.cri}%` }} />
          </div>
          <div className="cri-spectrum-ends">
            <span>Resistant</span>
            <span>Mixed</span>
            <span>Welcoming</span>
          </div>

          <div className="cri-confidence-row">
            <span>
              Signal Confidence:{' '}
              <strong style={{ color: 'var(--ink-primary)' }}>
                {CONFIDENCE_LABELS[p.confT]} ({Math.round(p.conf * 100)}%)
              </strong>
            </span>
            <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>
              {p.srcN} location source{p.srcN > 1 ? 's' : ''}
            </span>
          </div>
        </section>

        {/* Facility Technical Specs */}
        <div className="spec-grid">
          <div className="spec-cell">
            <div className="spec-label">Facility Type</div>
            <div className="spec-value" style={{ textTransform: 'capitalize' }}>
              {p.tp}
            </div>
          </div>
          <div className="spec-cell">
            <div className="spec-label">Power Capacity</div>
            <div className="spec-value">{p.mw ? `${formatNumber(p.mw)} MW` : 'Undisclosed'}</div>
          </div>
          <div className="spec-cell">
            <div className="spec-label">Footprint / Investment</div>
            <div className="spec-value">
              {p.inv
                ? `$${formatNumber(p.inv)}M`
                : p.sqft
                  ? `${formatNumber(p.sqft)} sq ft`
                  : 'Undisclosed'}
            </div>
          </div>
          <div className="spec-cell">
            <div className="spec-label">Coordinates</div>
            <div className="spec-value">
              {lat.toFixed(4)}, {lng.toFixed(4)}
            </div>
          </div>
        </div>

        {/* 4-Pillar CRI Breakdown */}
        <h3 className="section-heading">4-Pillar Reception Breakdown</h3>
        <div className="pillar-list">
          {pillars.map((pil) => {
            const color = getCriColor(pil.score);
            return (
              <div key={pil.name} className="pillar-row">
                <div className="pillar-label-row">
                  <span>
                    <span className="pillar-name">{pil.name}</span>
                    <span className="pillar-weight">({pil.weight})</span>
                  </span>
                  <span className="pillar-val" style={{ color }}>
                    {pil.score.toFixed(0)}
                  </span>
                </div>
                <div className="pillar-bar-bg">
                  <div className="pillar-bar-mid" />
                  <div
                    className="pillar-bar-fill"
                    style={{ width: `${pil.score}%`, background: color }}
                  />
                </div>
                <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>{pil.detail}</div>
              </div>
            );
          })}
        </div>

        {/* Top Local Issues */}
        {p.iss.length > 0 && (
          <>
            <h3 className="section-heading">Primary Community Topics</h3>
            <div className="tag-cloud">
              {p.iss.map((iss) => (
                <span key={iss} className="issue-tag">
                  {formatIssueLabel(iss)}
                </span>
              ))}
            </div>
          </>
        )}

        {/* Pillar 1 Evidence: Nearby Local Activism & Civic Actions */}
        <h3 className="section-heading">
          Local Activism, Moratoriums &amp; Filings ({p.nAct} within 25 mi)
        </h3>
        {nearbyActions.length === 0 ? (
          <div className="evidence-item">
            <p className="evidence-summary" style={{ margin: 0 }}>
              No local moratoriums, lawsuits, or zoning challenges are currently recorded within 25 miles of this site.
            </p>
          </div>
        ) : (
          nearbyActions.slice(0, 5).map((act) => {
            const out = formatOutcome(act.outcome);
            const toneColor =
              out.tone === 'resistant'
                ? 'var(--res-strong)'
                : out.tone === 'welcoming'
                  ? 'var(--wel-strong)'
                  : 'var(--mid-neutral)';
            return (
              <div key={act.id} className="evidence-item">
                <div className="evidence-top">
                  <span style={{ fontWeight: 700, color: toneColor }}>
                    {act.action_types.map(formatActionType).join(' · ') || 'Civic Action'}
                  </span>
                  <span style={{ fontFamily: 'var(--font-mono)' }}>{act.date || 'Recent'}</span>
                </div>
                <div className="evidence-title">{act.jurisdiction}</div>
                <div style={{ fontSize: 11.5, color: toneColor, fontWeight: 600, marginBottom: 5 }}>
                  Outcome: {out.label}
                  {act.petition_signatures ? ` · ${act.petition_signatures.toLocaleString()} petition signatures` : ''}
                </div>
                {act.opposition_groups.length > 0 && (
                  <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', marginBottom: 4 }}>
                    <ShieldAlert size={11} style={{ verticalAlign: '-1px', marginRight: 4 }} />
                    Groups: {act.opposition_groups.join(', ')}
                  </div>
                )}
                {act.summary && <p className="evidence-summary">{act.summary}</p>}
                {(() => {
                  const actUrl = safeExternalUrl(act.sources[0]?.url);
                  return actUrl ? (
                    <a
                      href={actUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="evidence-link"
                    >
                      <span>{act.sources[0].title || 'Primary filing / news source'}</span>
                      <ExternalLink size={11} />
                    </a>
                  ) : null;
                })()}
              </div>
            );
          })
        )}

        {/* Pillar 2 Evidence: U.S. State or National Legislation & Policy */}
        {isUS && stateSummary ? (
          <>
            <h3 className="section-heading">
              {stateSummary.state_name} Legislation &amp; Tax Policy
            </h3>
            <div className="evidence-item">
              <div className="evidence-top">
                <span style={{ fontWeight: 700, color: 'var(--ink-primary)' }}>
                  {INCENTIVE_LABELS[stateSummary.incentive_status] || stateSummary.incentive_status}
                </span>
                <span style={{ fontFamily: 'var(--font-mono)' }}>
                  Policy {stateSummary.policy_score.toFixed(0)}/100
                </span>
              </div>
              <p className="evidence-summary">{stateSummary.policy_summary}</p>
              {stateSummary.key_policies.length > 0 && (
                <ul style={{ margin: '0 0 8px', paddingLeft: 16, fontSize: 12, color: 'var(--ink-secondary)' }}>
                  {stateSummary.key_policies.map((kp) => (
                    <li key={kp} style={{ marginBottom: 3 }}>{kp}</li>
                  ))}
                </ul>
              )}
              {stateSummary.recent_legislation.slice(0, 2).map((bill) => (
                <div
                  key={bill.id}
                  style={{
                    marginTop: 8,
                    paddingTop: 8,
                    borderTop: '1px solid var(--hairline)',
                    fontSize: 12,
                  }}
                >
                  <div style={{ fontWeight: 600 }}>{bill.jurisdiction}</div>
                  {bill.summary && (
                    <div style={{ color: 'var(--ink-secondary)', marginTop: 2 }}>
                      {bill.summary.slice(0, 170)}
                      {bill.summary.length > 170 ? '…' : ''}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </>
        ) : countrySummary ? (
          <>
            <h3 className="section-heading">
              {countrySummary.country_name} National Policy &amp; Grid Regulation
            </h3>
            <div className="evidence-item">
              <div className="evidence-top">
                <span style={{ fontWeight: 700, color: 'var(--ink-primary)' }}>
                  {INCENTIVE_LABELS[countrySummary.incentive_status] || countrySummary.incentive_status}
                </span>
                <span style={{ fontFamily: 'var(--font-mono)' }}>
                  Policy {countrySummary.policy_score.toFixed(0)}/100
                </span>
              </div>
              <p className="evidence-summary">{countrySummary.policy_summary}</p>
              {countrySummary.key_policies.length > 0 && (
                <ul style={{ margin: '0 0 8px', paddingLeft: 16, fontSize: 12, color: 'var(--ink-secondary)' }}>
                  {countrySummary.key_policies.map((kp) => (
                    <li key={kp} style={{ marginBottom: 3 }}>{kp}</li>
                  ))}
                </ul>
              )}
              {(() => {
                const policyUrl = safeExternalUrl(countrySummary.policy_sources[0]);
                return policyUrl ? (
                  <a
                    href={policyUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="evidence-link"
                  >
                    <span>National regulatory / policy source</span>
                    <ExternalLink size={11} />
                  </a>
                ) : null;
              })()}
            </div>
          </>
        ) : null}

        {/* Pillar 3 Evidence: Public Polling */}
        {poll && (
          <>
            <h3 className="section-heading">
              Public Polling ({pollScopeHeading})
            </h3>
            <div className="evidence-item">
              <div className="evidence-top">
                <span style={{ fontWeight: 700, color: 'var(--ink-primary)' }}>{poll.pollster}</span>
                <span style={{ fontFamily: 'var(--font-mono)' }}>{poll.field_date}</span>
              </div>
              <div className="evidence-title">{poll.title}</div>
              <div className="poll-bar-split" aria-label="Support versus oppose percentage bar">
                <div className="poll-seg-support" style={{ width: `${poll.support_pct}%` }} />
                <div
                  className="poll-seg-neutral"
                  style={{ width: `${Math.max(0, 100 - poll.support_pct - poll.oppose_pct)}%` }}
                />
                <div className="poll-seg-oppose" style={{ width: `${poll.oppose_pct}%` }} />
              </div>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontFamily: 'var(--font-mono)',
                  fontSize: 11.5,
                  marginBottom: 6,
                }}
              >
                <span style={{ color: 'var(--wel-strong)', fontWeight: 600 }}>
                  {poll.support_pct}% Support
                </span>
                {poll.sample_size && (
                  <span style={{ color: 'var(--ink-muted)' }}>n={poll.sample_size.toLocaleString()}</span>
                )}
                <span style={{ color: 'var(--res-strong)', fontWeight: 600 }}>
                  {poll.oppose_pct}% Oppose
                </span>
              </div>
              <p className="evidence-summary">{poll.question_summary}</p>
              {(() => {
                const pollUrl = safeExternalUrl(poll.url);
                return pollUrl ? (
                  <a
                    href={pollUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="evidence-link"
                  >
                    <span>View original poll release</span>
                    <ExternalLink size={11} />
                  </a>
                ) : null;
              })()}
            </div>
          </>
        )}

        {/* Pillar 4 Evidence: Reddit Posts, Complaints & Local News */}
        <h3 className="section-heading">
          Reddit Discussions, Complaints &amp; Local News ({matchedSentiment.length})
        </h3>
        {matchedSentiment.length === 0 ? (
          <div className="evidence-item">
            <p className="evidence-summary" style={{ margin: 0 }}>
              No direct Reddit threads or local news articles matched this site yet.
            </p>
          </div>
        ) : (
          matchedSentiment.slice(0, 5).map((item) => {
            const toneColor =
              item.sentiment_label === 'resistant'
                ? 'var(--res-strong)'
                : item.sentiment_label === 'welcoming'
                  ? 'var(--wel-strong)'
                  : 'var(--mid-neutral)';
            const itemUrl = safeExternalUrl(item.url);
            return (
              <div key={item.id} className="evidence-item">
                <div className="evidence-top">
                  <span className={`pulse-source-badge ${item.source_type}`}>
                    {item.source_name}
                  </span>
                  <span style={{ fontFamily: 'var(--font-mono)', color: toneColor, fontWeight: 600 }}>
                    {item.sentiment_label}
                    {item.published_at ? ` · ${item.published_at}` : ''}
                  </span>
                </div>
                <div className="evidence-title">{item.title}</div>
                {item.snippet && (
                  <p className="evidence-summary">{item.snippet.slice(0, 160)}…</p>
                )}
                {itemUrl && (
                  <a
                    href={itemUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="evidence-link"
                  >
                    <span>Open source thread / article</span>
                    <ExternalLink size={11} />
                  </a>
                )}
              </div>
            );
          })
        )}

        {/* Provenance & Community Contribution */}
        <h3 className="section-heading">Centralized Location Provenance</h3>
        <div className="evidence-item">
          <div className="tag-cloud" style={{ marginBottom: 8 }}>
            {p.srcs.map((s) => {
              const srcUrl = safeExternalUrl(s.url);
              return srcUrl ? (
                <a
                  key={`${s.source}-${s.source_id}`}
                  href={srcUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="issue-tag"
                  style={{ textDecoration: 'none' }}
                >
                  {formatSourceName(s.source)}
                </a>
              ) : (
                <span key={`${s.source}-${s.source_id}`} className="issue-tag">
                  {formatSourceName(s.source)}
                </span>
              );
            })}
          </div>
          {(() => {
            const webUrl = safeExternalUrl(p.web);
            return webUrl ? (
              <div style={{ marginBottom: 8 }}>
                <a
                  href={webUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="evidence-link"
                >
                  <span>Operator website</span>
                  <ExternalLink size={11} />
                </a>
              </div>
            ) : null;
          })()}
          <button
            id="btn-drawer-report-signal"
            type="button"
            className="evidence-link"
            style={{
              background: 'none',
              border: 'none',
              padding: 0,
              cursor: 'pointer',
              color: 'var(--ink-secondary)',
            }}
            onClick={() => onReportSignal(facility)}
          >
            <span>Submit a correction, local hearing, or community signal →</span>
          </button>
        </div>
      </div>
    </aside>
    </>
  );
}
