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
            <strong>DataCentersInfo</strong> centralizes open global data center locations, local civic actions,
            national &amp; U.S. state regulatory policies, verified public opinion polls, Reddit discussions, and local
            journalism into a neutral <strong>0–100 Community Reception Index</strong> where <strong>0</strong> signals
            strong local resistance, <strong>50</strong> signals mixed or contested conditions, and <strong>100</strong>{' '}
            signals a strongly welcoming environment.
          </p>

          <h3>Four Transparent Pillars</h3>
          <ul>
            <li>
              <strong>Local Activism &amp; Civic Actions (35%):</strong> Distance-weighted matching (within 25 miles /
              40 km) of municipal moratoriums, grid connection freezes, zoning denials/approvals, lawsuits, petitions,
              and opposition groups from <em>DataCenterTracker.org</em> (CC BY 4.0) plus curated international filings
              across Europe, Latin America, Asia-Pacific, and MENA.
            </li>
            <li>
              <strong>Legislation &amp; Policy (25%):</strong> 46 national data center regulatory &amp; grid-policy
              profiles (EU, UK, Ireland, Netherlands, Germany, Nordics, APAC, LATAM, MENA) combined with full 50-state
              U.S. tax-exemption and legislative tracking.
            </li>
            <li>
              <strong>Public Opinion Polling (20%):</strong> Verified 2025–2026 international, European, national, and
              U.S. state surveys (Pew Global 25-nation AI survey, Irish Times/Ipsos B&amp;A, DemosAU Australia, UK
              Telehouse, Savanta/Beyond Fossil Fuels EU poll, Gallup, Annenberg, Change Research, Economist/YouGov, UVA
              NSI, Heatmap Pro/Embold, CBS News Exit Polls, UT Texas, WaPo/Schar, Virginia LCV, Marquette WI, DRCC MI).
              National U.S., regional, or global fallbacks are transparently labeled and down-weighted to 12%.
            </li>
            <li>
              <strong>Popular Sentiment — Reddit, Complaints &amp; News (20%):</strong> Automated ingestion across 48
              U.S. and international subreddits and 44 global news markets, classified by transparent lexicons covering
              grid/energy bills, water &amp; aquifers, noise/light, land use, transparency, and local investment.
            </li>
          </ul>

          <h3>Centralized Dataset Snapshot</h3>
          {metadata && (
            <ul>
              <li>
                <strong>{metadata.counts.facilities.toLocaleString()}</strong> deduplicated global facilities across{' '}
                <strong>{metadata.counts.countries_covered}</strong> countries &amp;{' '}
                <strong>{metadata.counts.states_covered}</strong> U.S. states (global avg CRI:{' '}
                <strong>{metadata.global_avg_cri ?? metadata.national_avg_cri}</strong>)
              </li>
              <li>
                <strong>{metadata.counts.civic_actions.toLocaleString()}</strong> civic &amp; legislative actions (
                {metadata.counts.geocoded_actions.toLocaleString()} geocoded)
              </li>
              <li>
                <strong>{metadata.counts.sentiment_items.toLocaleString()}</strong> sentiment records (
                {metadata.counts.reddit_posts} Reddit discussions + {metadata.counts.news_articles} local/global news
                articles)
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
              <strong>PeeringDB &amp; CAIDA PeeringDB Archive</strong> (Global Open Interconnection Database, 145+
              countries)
            </li>
            <li>
              <strong>ATLAS Global Data Center Map</strong> (© Ringmast4r, Attribution License, 115+ countries)
            </li>
            <li>
              <strong>IM3 Open Source Data Center Atlas</strong> (U.S. DOE / PNNL, BSD 2-Clause; © OpenStreetMap
              contributors under ODbL 1.0)
            </li>
            <li>
              <strong>DataCenterTracker.org</strong> (CC BY 4.0) + curated international regulatory &amp; news records
            </li>
          </ul>

          <h3>About This Project</h3>
          <p style={{ marginTop: 4 }}>
            Created by{' '}
            <a
              href="https://github.com/JohnBendfeldt"
              target="_blank"
              rel="noopener noreferrer"
              style={{ fontWeight: 600 }}
            >
              John Bendfeldt
            </a>{' '}
            (built with Antigravity) as a free, open civic resource — alongside other free projects like{' '}
            <a
              href="https://basiclanguage.school"
              target="_blank"
              rel="noopener noreferrer"
              style={{ fontWeight: 600 }}
            >
              Basic Language School
            </a>{' '}
            and{' '}
            <a
              href="https://jbfit.studio"
              target="_blank"
              rel="noopener noreferrer"
              style={{ fontWeight: 600 }}
            >
              JB Fit Studio
            </a>{' '}
            (FTMS workout app).
          </p>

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
