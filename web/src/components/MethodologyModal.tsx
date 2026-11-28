import { ExternalLink, X } from 'lucide-react';
import type { AtlasMetadata } from '../types';

interface MethodologyModalProps {
  metadata: AtlasMetadata | null;
  onClose: () => void;
}

export function MethodologyModal({ metadata, onClose }: MethodologyModalProps) {
  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="methodology-title"
      onClick={onClose}
    >
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <header className="drawer-header">
          <div>
            <h2 id="methodology-title">Community Reception Index (CRI)</h2>
            <div className="drawer-meta-line">
              <span>datacentersinfo.com · Open Methodology &amp; Data Attribution</span>
            </div>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close methodology modal"
          >
            <X size={16} />
          </button>
        </header>

        <div className="modal-body">
          <p style={{ marginTop: 0 }}>
            <strong>DataCentersInfo</strong> centralizes open U.S. data center locations, civic actions, state tax
            policies, verified public opinion polls, Reddit discussions, and local journalism into a neutral{' '}
            <strong>0–100 Community Reception Index</strong> where <strong>0</strong> signals strong local resistance,{' '}
            <strong>50</strong> signals mixed or contested conditions, and <strong>100</strong> signals a strongly
            welcoming environment.
          </p>

          <h3>Four Transparent Pillars</h3>
          <ul>
            <li>
              <strong>Local Activism &amp; Civic Actions (35%):</strong> Distance-weighted matching (within 25 miles) of
              municipal moratoriums, zoning denials/approvals, lawsuits, petitions, and local opposition groups from{' '}
              <em>DataCenterTracker.org</em> (CC BY 4.0).
            </li>
            <li>
              <strong>Legislation &amp; Tax Policy (25%):</strong> 50-state data center sales-tax exemption status,
              regulatory guardrails, statewide pauses/moratoriums, and tracked legislative bills (supports optional
              LegiScan &amp; OpenStates API keys).
            </li>
            <li>
              <strong>Public Opinion Polling (20%):</strong> Verified 2025–2026 national &amp; state surveys (Gallup,
              Annenberg, Change Research, Economist/YouGov, UT Texas Politics Project, WaPo/Schar, VCU, CBS Exit Polls,
              CSG). When a state lacks its own survey, the index labels it clearly as a national baseline and reduces
              its weight to 12%.
            </li>
            <li>
              <strong>Popular Sentiment — Reddit, Complaints &amp; News (20%):</strong> Automated ingestion across 30+
              state/city subreddits and 24 state news feeds, classified by transparent domain lexicons for water,
              utility bills, noise/light, farmland/zoning, transparency, and local jobs/tax revenue.
            </li>
          </ul>

          <h3>Centralized Dataset Snapshot</h3>
          {metadata && (
            <ul>
              <li>
                <strong>{metadata.counts.facilities.toLocaleString()}</strong> deduplicated U.S. facilities across{' '}
                <strong>{metadata.counts.states_covered}</strong> states + DC (national avg CRI:{' '}
                <strong>{metadata.national_avg_cri}</strong>)
              </li>
              <li>
                <strong>{metadata.counts.civic_actions.toLocaleString()}</strong> civic &amp; legislative actions (
                {metadata.counts.geocoded_actions.toLocaleString()} geocoded)
              </li>
              <li>
                <strong>{metadata.counts.sentiment_items.toLocaleString()}</strong> sentiment records (
                {metadata.counts.reddit_posts} Reddit discussions + {metadata.counts.news_articles} local news articles)
              </li>
              <li>
                <strong>{metadata.counts.polls}</strong> verified public polls · Updated{' '}
                <code>{metadata.generated_at.slice(0, 10)}</code>
              </li>
            </ul>
          )}

          <h3>Upstream Open Licenses &amp; Credits</h3>
          <ul>
            <li>
              <strong>IM3 Open Source Data Center Atlas</strong> (U.S. DOE / PNNL, BSD 2-Clause; © OpenStreetMap
              contributors under ODbL 1.0)
            </li>
            <li>
              <strong>PeeringDB</strong> (Open Community Interconnection Database)
            </li>
            <li>
              <strong>ATLAS Global Data Center Map</strong> (© Ringmast4r, Attribution License)
            </li>
            <li>
              <strong>DataCenterTracker.org</strong> (CC BY 4.0)
            </li>
          </ul>

          <p style={{ marginBottom: 0 }}>
            <a
              href="https://github.com/JohnBendfeldt/us-datacenter-atlas"
              target="_blank"
              rel="noopener noreferrer"
              className="evidence-link"
            >
              <span>Inspect the open-source pipeline &amp; SQLite schema on GitHub</span>
              <ExternalLink size={12} />
            </a>
          </p>
        </div>
      </div>
    </div>
  );
}
