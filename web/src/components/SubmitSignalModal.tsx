import { useState, type FormEvent } from 'react';
import { Check, Copy, ExternalLink, Send, X } from 'lucide-react';
import type { FacilityFeature } from '../types';
import { safeExternalUrl } from '../utils/url';

export type SignalType = 'missing_site' | 'civic_action' | 'complaint' | 'correction';

interface SubmitSignalModalProps {
  facility: FacilityFeature | null;
  onClose: () => void;
}

const SIGNAL_LABELS: Record<SignalType, string> = {
  missing_site: 'Missing or Proposed Data Center',
  civic_action: 'Local Moratorium / Zoning Vote / Public Hearing',
  complaint: 'Resident Complaint (Noise, Water, Utility Bills)',
  correction: 'Facility Status or Data Correction',
};

const GITHUB_REPO = 'https://github.com/JohnBendfeldt/us-datacenter-atlas';

export function SubmitSignalModal({ facility, onClose }: SubmitSignalModalProps) {
  const p = facility?.properties;
  const coords = facility?.geometry.coordinates;

  const initialLoc = p
    ? [p.city || p.cnty, p.state, p.cname]
        .filter((part, idx, arr): part is string => {
          if (!part) return false;
          const lower = part.trim().toLowerCase();
          return arr.findIndex((x) => x?.trim().toLowerCase() === lower) === idx;
        })
        .join(', ')
    : '';

  const [signalType, setSignalType] = useState<SignalType>(
    facility ? 'correction' : 'missing_site',
  );
  const [facilityName, setFacilityName] = useState(p?.name || '');
  const [location, setLocation] = useState(initialLoc);
  const [sourceUrl, setSourceUrl] = useState('');
  const [reporterRole, setReporterRole] = useState('Local Resident');
  const [details, setDetails] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const buildPayload = () => ({
    signal_type: signalType,
    signal_label: SIGNAL_LABELS[signalType],
    facility_id: p?.id || null,
    facility_name: facilityName.trim() || null,
    location: location.trim(),
    country: p?.cc || null,
    state: p?.state || null,
    lat: coords ? coords[1] : null,
    lng: coords ? coords[0] : null,
    reporter_role: reporterRole,
    source_url: safeExternalUrl(sourceUrl),
    details: details.trim(),
  });

  const buildGitHubUrl = () => {
    const payload = buildPayload();
    const title = `[Signal] ${SIGNAL_LABELS[signalType]}: ${payload.facility_name || payload.location || 'Community Update'}`;
    const bodyLines = [
      `**Signal Type:** ${SIGNAL_LABELS[signalType]}`,
      `**Location:** ${payload.location || 'Not provided'}`,
      payload.facility_name ? `**Facility / Operator:** ${payload.facility_name}` : null,
      payload.facility_id ? `**Facility ID:** \`${payload.facility_id}\`` : null,
      payload.lat != null && payload.lng != null
        ? `**Coordinates:** ${payload.lat}, ${payload.lng}`
        : null,
      `**Submitted By:** ${payload.reporter_role}`,
      payload.source_url ? `**Primary Source Link:** ${payload.source_url}` : null,
      '',
      '### Details',
      payload.details || '(Add details here)',
    ]
      .filter((line): line is string => line !== null)
      .join('\n');

    return `${GITHUB_REPO}/issues/new?labels=community-signal&title=${encodeURIComponent(title)}&body=${encodeURIComponent(bodyLines)}`;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    setStatusMessage(null);

    if (!location.trim() || details.trim().length < 10) {
      setErrorMessage('Please enter a location and at least 10 characters describing the update or source.');
      return;
    }

    if (sourceUrl.trim() && !safeExternalUrl(sourceUrl)) {
      setErrorMessage('Source URL must start with https:// or http://.');
      return;
    }

    const endpoint = import.meta.env.VITE_SUBMISSION_ENDPOINT as string | undefined;
    if (endpoint) {
      setSubmitting(true);
      try {
        const res = await fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify(buildPayload()),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        setSubmitting(false);
        setStatusMessage('Thank you! Your community signal has been queued for verification.');
        return;
      } catch {
        setSubmitting(false);
        // Fall through smoothly to GitHub submission path
      }
    }

    window.open(buildGitHubUrl(), '_blank', 'noopener,noreferrer');
    setStatusMessage(
      'Opened a pre-filled verification ticket on GitHub. No GitHub account? Use "Copy Report" below to email or share it.',
    );
  };

  const handleCopyJson = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(buildPayload(), null, 2));
      setCopied(true);
      setTimeout(() => setCopied(false), 2200);
    } catch {
      setErrorMessage('Clipboard unavailable in this browser.');
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="submit-signal-title"
      onClick={onClose}
    >
      <div className="modal-card" onClick={(e) => e.stopPropagation()} id="submit-signal-modal">
        <header className="drawer-header">
          <div>
            <h2 id="submit-signal-title">Submit a Community Signal</h2>
            <div className="drawer-meta-line">
              <span>Help keep datacentersinfo.com accurate across all 140+ countries</span>
            </div>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close submission modal"
          >
            <X size={16} />
          </button>
        </header>

        <form className="modal-body signal-form" onSubmit={handleSubmit}>
          <div className="form-grid-2">
            <label className="form-field">
              <span className="form-label">Signal Type</span>
              <select
                id="select-signal-type"
                className="compact-select"
                value={signalType}
                onChange={(e) => setSignalType(e.target.value as SignalType)}
              >
                <option value="missing_site">Missing / Proposed Data Center</option>
                <option value="civic_action">Local Moratorium / Hearing / Vote</option>
                <option value="complaint">Noise, Water, or Utility Complaint</option>
                <option value="correction">Status or Facility Correction</option>
              </select>
            </label>

            <label className="form-field">
              <span className="form-label">Your Perspective</span>
              <select
                className="compact-select"
                value={reporterRole}
                onChange={(e) => setReporterRole(e.target.value)}
              >
                <option value="Local Resident">Local Resident</option>
                <option value="Journalist / Researcher">Journalist / Researcher</option>
                <option value="Municipal / Policy Official">Municipal / Policy Official</option>
                <option value="Industry / Operator">Industry / Operator</option>
              </select>
            </label>
          </div>

          <div className="form-grid-2">
            <label className="form-field">
              <span className="form-label">City, State/Region &amp; Country *</span>
              <input
                id="input-signal-location"
                type="text"
                className="compact-input"
                placeholder="e.g., Ashburn, VA, US or Dublin, Ireland"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                required
              />
            </label>

            <label className="form-field">
              <span className="form-label">Facility or Operator (optional)</span>
              <input
                id="input-signal-facility"
                type="text"
                className="compact-input"
                placeholder="e.g., AWS, Equinix, Microsoft, or project name"
                value={facilityName}
                onChange={(e) => setFacilityName(e.target.value)}
              />
            </label>
          </div>

          <label className="form-field">
            <span className="form-label">Primary Source URL (news, council agenda, petition, filing)</span>
            <input
              id="input-signal-url"
              type="url"
              className="compact-input"
              placeholder="https://..."
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
            />
          </label>

          <label className="form-field">
            <span className="form-label">Details &amp; Context *</span>
            <textarea
              id="input-signal-details"
              className="signal-textarea"
              rows={4}
              placeholder="Describe the proposed campus, moratorium vote, hearing date, water/power/noise concern, or correction..."
              value={details}
              onChange={(e) => setDetails(e.target.value)}
              required
            />
          </label>

          {errorMessage && <div className="address-error">{errorMessage}</div>}
          {statusMessage && <div className="signal-success">{statusMessage}</div>}

          <div className="signal-actions">
            <button
              id="btn-submit-signal-go"
              type="submit"
              className="primary-btn"
              disabled={submitting}
            >
              <Send size={13} />
              <span>{submitting ? 'Submitting…' : 'Submit Verified Signal'}</span>
              <ExternalLink size={12} />
            </button>
            <button
              id="btn-copy-signal-json"
              type="button"
              className="toggle-chip"
              style={{ height: 38, boxShadow: 'none' }}
              onClick={handleCopyJson}
            >
              {copied ? <Check size={13} /> : <Copy size={13} />}
              <span>{copied ? 'Copied JSON' : 'Copy Report JSON'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
