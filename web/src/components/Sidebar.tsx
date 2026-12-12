import { useMemo, useRef, useState, type FormEvent, type TouchEvent } from 'react';
import {
  ChevronDown,
  ChevronLeft,
  ChevronUp,
  ExternalLink,
  Globe2,
  Info,
  LocateFixed,
  MapPin,
  MessageSquare,
  MessageSquarePlus,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import type {
  AtlasMetadata,
  CountrySummary,
  FacilityFeature,
  FacilityWithDistance,
  FilterState,
  MobileSheetState,
  SentimentItem,
  StateSummary,
  UserLocation,
} from '../types';
import {
  CRI_LABELS,
  STATUS_LABELS,
  formatIssueLabel,
  getCriColor,
} from '../utils/cri';
import { PRESET_HUBS, formatDistance } from '../utils/geo';
import { safeExternalUrl } from '../utils/url';

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileSheetState: MobileSheetState;
  onChangeMobileSheetState: (next: MobileSheetState) => void;
  onOpenMethodology: () => void;
  onOpenSubmitSignal: () => void;
  addressText: string;
  onChangeAddressText: (val: string) => void;
  userLocation: UserLocation | null;
  geocoding: boolean;
  geocodeError: string | null;
  onSearchAddress: (query: string) => void;
  onSelectPreset: (loc: UserLocation) => void;
  onUseBrowserLocation: () => void;
  onClearLocation: () => void;
  filters: FilterState;
  onChangeFilters: (next: Partial<FilterState>) => void;
  distanceUnit: 'mi' | 'km';
  onToggleUnit: () => void;
  visibleFacilities: FacilityFeature[];
  nearestList: FacilityWithDistance[];
  selectedFacilityId: string | null;
  onSelectFacility: (feature: FacilityFeature) => void;
  countriesSummary: CountrySummary[];
  onSelectCountry: (countrySummary: CountrySummary) => void;
  statesSummary: StateSummary[];
  onSelectState: (stateSummary: StateSummary) => void;
  sentimentItems: SentimentItem[];
  metadata: AtlasMetadata | null;
}

type ActiveTab = 'facilities' | 'pulse' | 'regions';
type RegionView = 'countries' | 'states';
type RegionSort = 'count' | 'resistant' | 'welcoming';

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileSheetState,
  onChangeMobileSheetState,
  onOpenMethodology,
  onOpenSubmitSignal,
  addressText,
  onChangeAddressText,
  userLocation,
  geocoding,
  geocodeError,
  onSearchAddress,
  onSelectPreset,
  onUseBrowserLocation,
  onClearLocation,
  filters,
  onChangeFilters,
  distanceUnit,
  onToggleUnit,
  visibleFacilities,
  nearestList,
  selectedFacilityId,
  onSelectFacility,
  countriesSummary,
  onSelectCountry,
  statesSummary,
  onSelectState,
  sentimentItems,
  metadata,
}: SidebarProps) {
  const [activeTab, setActiveTab] = useState<ActiveTab>('facilities');
  const [regionView, setRegionView] = useState<RegionView>('countries');
  const [pulseFilter, setPulseFilter] = useState<'all' | 'reddit' | 'news'>('all');
  const [pulseTone, setPulseTone] = useState<'all' | 'resistant' | 'welcoming'>('all');
  const [regionSort, setRegionSort] = useState<RegionSort>('count');
  const [showFilters, setShowFilters] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth > 860 : true,
  );
  const dragStartYRef = useRef<number | null>(null);
  const tabPaneRef = useRef<HTMLDivElement | null>(null);
  const [dragOffsetPx, setDragOffsetPx] = useState(0);

  const selectTab = (next: ActiveTab) => {
    setActiveTab(next);
    if (tabPaneRef.current) {
      tabPaneRef.current.scrollTop = 0;
    }
  };

  const activeFilterCount =
    (filters.query.trim() ? 1 : 0) +
    (filters.country ? 1 : 0) +
    (filters.state ? 1 : 0) +
    (filters.status ? 1 : 0) +
    (filters.tier ? 1 : 0);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (addressText.trim()) {
      onSearchAddress(addressText.trim());
      selectTab('facilities');
      if (mobileSheetState === 'peek') {
        onChangeMobileSheetState('half');
      }
    }
  };

  const handleSheetTouchStart = (e: TouchEvent<HTMLElement>) => {
    if (typeof window === 'undefined' || window.innerWidth > 860) return;
    const target = e.target as HTMLElement | null;
    if (target?.closest('button:not(.sheet-grab-bar):not(.sidebar-tab), input, select, a')) return;
    dragStartYRef.current = e.touches[0].clientY;
    setDragOffsetPx(0);
  };

  const handleSheetTouchMove = (e: TouchEvent<HTMLElement>) => {
    if (dragStartYRef.current === null) return;
    const delta = e.touches[0].clientY - dragStartYRef.current;
    if (Math.abs(delta) < 8 && dragOffsetPx === 0) return;
    setDragOffsetPx(Math.max(-140, Math.min(180, delta)));
  };

  const handleSheetTouchEnd = () => {
    if (dragStartYRef.current === null) return;
    const delta = dragOffsetPx;
    dragStartYRef.current = null;
    setDragOffsetPx(0);

    if (delta < -130 && mobileSheetState === 'peek') {
      onChangeMobileSheetState('full');
    } else if (delta < -36) {
      onChangeMobileSheetState(mobileSheetState === 'peek' ? 'half' : 'full');
    } else if (delta > 130 && mobileSheetState === 'full') {
      onChangeMobileSheetState('peek');
    } else if (delta > 36) {
      onChangeMobileSheetState(mobileSheetState === 'full' ? 'half' : 'peek');
    }
  };

  const handleGrabClick = () => {
    if (mobileSheetState === 'peek') onChangeMobileSheetState('half');
    else if (mobileSheetState === 'half') onChangeMobileSheetState('full');
    else onChangeMobileSheetState('half');
  };

  const displayFacilities = useMemo(() => {
    if (userLocation) {
      return nearestList.slice(0, 80);
    }
    // Surface flagship global & U.S. campuses and multi-source facilities first
    const sorted = [...visibleFacilities].sort((a, b) => {
      const isLandA = a.properties.id.startsWith('landmark-') ? 1000 : 0;
      const isLandB = b.properties.id.startsWith('landmark-') ? 1000 : 0;
      const scoreA =
        isLandA +
        (a.properties.mw ? Math.min(400, a.properties.mw * 0.2) : 0) +
        a.properties.srcN * 25 +
        Math.min(80, a.properties.nAct * 8);
      const scoreB =
        isLandB +
        (b.properties.mw ? Math.min(400, b.properties.mw * 0.2) : 0) +
        b.properties.srcN * 25 +
        Math.min(80, b.properties.nAct * 8);
      if (scoreB !== scoreA) return scoreB - scoreA;
      return a.properties.name.localeCompare(b.properties.name);
    });
    return sorted.slice(0, 80).map((feature) => ({ feature, distanceMiles: -1 }));
  }, [userLocation, nearestList, visibleFacilities]);

  const filteredPulse = useMemo(() => {
    return sentimentItems
      .filter((item) => {
        if (pulseFilter !== 'all' && item.source_type !== pulseFilter) return false;
        if (pulseTone !== 'all' && item.sentiment_label !== pulseTone) return false;
        if (filters.country && item.country !== filters.country) return false;
        if (filters.state && item.state !== filters.state) return false;
        return true;
      })
      .slice(0, 80);
  }, [sentimentItems, pulseFilter, pulseTone, filters.country, filters.state]);

  const sortedCountries = useMemo(() => {
    const list = [...countriesSummary];
    if (regionSort === 'resistant') {
      list.sort((a, b) => a.avg_cri - b.avg_cri);
    } else if (regionSort === 'welcoming') {
      list.sort((a, b) => b.avg_cri - a.avg_cri);
    } else {
      list.sort((a, b) => b.facility_count - a.facility_count);
    }
    return list;
  }, [countriesSummary, regionSort]);

  const sortedStates = useMemo(() => {
    const list = [...statesSummary];
    if (regionSort === 'resistant') {
      list.sort((a, b) => a.avg_cri - b.avg_cri);
    } else if (regionSort === 'welcoming') {
      list.sort((a, b) => b.avg_cri - a.avg_cri);
    } else {
      list.sort((a, b) => b.facility_count - a.facility_count);
    }
    return list;
  }, [statesSummary, regionSort]);

  const activeFilterBadge = filters.state
    ? `${filters.state}, US`
    : filters.country
      ? countriesSummary.find((c) => c.country === filters.country)?.country_name || filters.country
      : '';

  return (
    <>
      {collapsed && (
        <button
          id="btn-reopen-sidebar"
          type="button"
          className="sidebar-reopen-btn"
          onClick={onToggleCollapse}
        >
          <Search size={15} />
          <span>DataCentersInfo</span>
        </button>
      )}

      <aside
        className={`sidebar-rail ${collapsed ? 'collapsed' : ''} ${dragOffsetPx !== 0 ? 'dragging' : ''}`}
        data-sheet={mobileSheetState}
        data-tab={activeTab}
        style={dragOffsetPx !== 0 ? { transform: `translateY(${dragOffsetPx * 0.4}px)` } : undefined}
        aria-label="Global data center explorer"
      >
        <button
          id="btn-mobile-sheet-grab"
          type="button"
          className="sheet-grab-bar"
          onClick={handleGrabClick}
          onTouchStart={handleSheetTouchStart}
          onTouchMove={handleSheetTouchMove}
          onTouchEnd={handleSheetTouchEnd}
          aria-label={
            mobileSheetState === 'peek'
              ? 'Expand data center explorer'
              : mobileSheetState === 'half'
                ? 'Expand explorer to full screen'
                : 'Return explorer to half screen'
          }
        >
          <span className="sheet-grab-pill" />
        </button>

        <header
          className="brand-header"
          onTouchStart={handleSheetTouchStart}
          onTouchMove={handleSheetTouchMove}
          onTouchEnd={handleSheetTouchEnd}
        >
          <div className="brand-header-top">
            <h1>DataCentersInfo</h1>
            <div className="brand-actions">
              <button
                id="btn-open-submit-signal"
                type="button"
                className="icon-btn"
                onClick={onOpenSubmitSignal}
                title="Submit a missing site, hearing, or complaint"
                aria-label="Submit a community signal"
              >
                <MessageSquarePlus size={15} />
              </button>
              <button
                id="btn-open-methodology"
                type="button"
                className="icon-btn"
                onClick={onOpenMethodology}
                title="CRI Methodology & Data Sources"
                aria-label="CRI Methodology and Data Sources"
              >
                <Info size={15} />
              </button>
              <button
                id="btn-collapse-sidebar"
                type="button"
                className="icon-btn desktop-collapse-btn"
                onClick={onToggleCollapse}
                title="Hide sidebar"
                aria-label="Hide sidebar"
              >
                <ChevronLeft size={16} />
              </button>
              {mobileSheetState !== 'full' && (
                <button
                  id="btn-mobile-sheet-expand"
                  type="button"
                  className="icon-btn mobile-sheet-toggle-btn"
                  onClick={() =>
                    onChangeMobileSheetState(mobileSheetState === 'peek' ? 'half' : 'full')
                  }
                  title={mobileSheetState === 'peek' ? 'Expand explorer' : 'Expand to full screen'}
                  aria-label={mobileSheetState === 'peek' ? 'Expand explorer' : 'Expand to full screen'}
                >
                  <ChevronUp size={16} />
                </button>
              )}
              {mobileSheetState !== 'peek' && (
                <button
                  id="btn-mobile-sheet-toggle"
                  type="button"
                  className="icon-btn mobile-sheet-toggle-btn"
                  onClick={() =>
                    onChangeMobileSheetState(mobileSheetState === 'full' ? 'half' : 'peek')
                  }
                  title={mobileSheetState === 'full' ? 'Return to split view' : 'Minimize to map view'}
                  aria-label={mobileSheetState === 'full' ? 'Return to split view' : 'Minimize to map view'}
                >
                  <ChevronDown size={16} />
                </button>
              )}
            </div>
          </div>
          <span className="brand-domain">
            {metadata
              ? `datacentersinfo.com · ${metadata.counts.facilities.toLocaleString()} Sites · ${metadata.counts.countries_covered} Countries`
              : 'datacentersinfo.com · Global Atlas'}
          </span>
        </header>

        {/* Global Address-to-Nearest Distance Search */}
        <section className="address-section" aria-label="Global address distance lookup">
          <form className="address-form" onSubmit={handleSubmit}>
            <div className="address-input-wrap">
              <MapPin size={15} className="address-input-icon" />
              <input
                id="input-address-search"
                type="text"
                className="address-input"
                placeholder="Address, city, or ZIP…"
                value={addressText}
                onChange={(e) => onChangeAddressText(e.target.value)}
                onFocus={() => {
                  if (typeof window !== 'undefined' && window.innerWidth <= 860 && mobileSheetState === 'peek') {
                    selectTab('facilities');
                    onChangeMobileSheetState('half');
                  }
                }}
              />
              {addressText && (
                <button
                  type="button"
                  className="address-clear-btn"
                  onClick={() => {
                    onChangeAddressText('');
                    onClearLocation();
                  }}
                  aria-label="Clear address"
                >
                  <X size={13} />
                </button>
              )}
            </div>
            <button
              id="btn-geocode-submit"
              type="submit"
              className="primary-btn"
              disabled={geocoding}
            >
              {geocoding ? 'Finding…' : 'Find'}
            </button>
            <button
              id="btn-use-my-location"
              type="button"
              className="geo-locate-btn"
              onClick={() => {
                if (typeof window !== 'undefined' && window.innerWidth <= 860) {
                  selectTab('facilities');
                  if (mobileSheetState === 'peek') {
                    onChangeMobileSheetState('half');
                  }
                }
                onUseBrowserLocation();
              }}
              title="Use my current location"
              aria-label="Use my current location"
            >
              <LocateFixed size={16} />
            </button>
          </form>

          {geocodeError && <div className="address-error">{geocodeError}</div>}

          {userLocation ? (
            <div className="active-origin-bar">
              <div className="active-origin-label">
                <MapPin size={13} style={{ flexShrink: 0 }} />
                <span title={userLocation.label}>{userLocation.label}</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexShrink: 0 }}>
                <select
                  id="select-radius"
                  className="radius-select"
                  value={filters.radiusMiles}
                  onChange={(e) => onChangeFilters({ radiusMiles: Number(e.target.value) })}
                  aria-label="Search radius"
                >
                  <option value={10}>10 mi</option>
                  <option value={25}>25 mi</option>
                  <option value={50}>50 mi</option>
                  <option value={100}>100 mi</option>
                  <option value={250}>250 mi</option>
                  <option value={0}>Worldwide</option>
                </select>
                <button
                  type="button"
                  className="icon-btn"
                  style={{ width: 24, height: 24 }}
                  onClick={() => {
                    onChangeAddressText('');
                    onClearLocation();
                  }}
                  title="Clear address pin"
                  aria-label="Clear address pin"
                >
                  <X size={12} />
                </button>
              </div>
            </div>
          ) : (
            <div className="preset-row" aria-label="Quick global data center hubs">
              {PRESET_HUBS.map((hub) => (
                <button
                  key={hub.short}
                  type="button"
                  className="preset-chip"
                  onClick={() => {
                    onChangeAddressText(hub.short);
                    onSelectPreset({ lat: hub.lat, lng: hub.lng, label: hub.label });
                  }}
                >
                  {hub.short}
                </button>
              ))}
            </div>
          )}
        </section>

        {/* Tabs */}
        <nav
          className="sidebar-tabs"
          aria-label="Explorer sections"
          onTouchStart={handleSheetTouchStart}
          onTouchMove={handleSheetTouchMove}
          onTouchEnd={handleSheetTouchEnd}
        >
          <button
            id="tab-facilities"
            type="button"
            className={`sidebar-tab ${activeTab === 'facilities' ? 'active' : ''}`}
            onClick={() => selectTab('facilities')}
          >
            <MapPin size={13} />
            <span>{userLocation ? 'Closest' : 'Facilities'}</span>
          </button>
          <button
            id="tab-pulse"
            type="button"
            className={`sidebar-tab ${activeTab === 'pulse' ? 'active' : ''}`}
            onClick={() => selectTab('pulse')}
          >
            <MessageSquare size={13} />
            <span>Pulse</span>
          </button>
          <button
            id="tab-regions"
            type="button"
            className={`sidebar-tab ${activeTab === 'regions' ? 'active' : ''}`}
            onClick={() => selectTab('regions')}
          >
            <Globe2 size={13} />
            <span>Regions</span>
          </button>
        </nav>

        <div className="tab-scroll-pane" ref={tabPaneRef}>
        {/* TAB 1: FACILITIES / NEAREST */}
        {activeTab === 'facilities' && (
          <>
            {showFilters && (
              <div className="filter-strip">
                <input
                  id="input-filter-query"
                  type="text"
                  className="compact-input filter-search-full"
                  placeholder="Filter name, operator, city, or country…"
                  value={filters.query}
                  onChange={(e) => onChangeFilters({ query: e.target.value })}
                />
                <select
                  id="select-filter-country"
                  className="compact-select"
                  value={filters.country}
                  onChange={(e) => {
                    const nextCountry = e.target.value;
                    onChangeFilters({
                      country: nextCountry,
                      state: nextCountry === 'US' ? filters.state : '',
                    });
                  }}
                  aria-label="Filter by country"
                >
                  <option value="">All Countries ({countriesSummary.length})</option>
                  {[...countriesSummary]
                    .sort((a, b) => a.country_name.localeCompare(b.country_name))
                    .map((c) => (
                      <option key={c.country} value={c.country}>
                        {c.country_name} ({c.facility_count})
                      </option>
                    ))}
                </select>
                <select
                  id="select-filter-status"
                  className="compact-select"
                  value={filters.status}
                  onChange={(e) => onChangeFilters({ status: e.target.value })}
                  aria-label="Filter by status"
                >
                  <option value="">All Statuses</option>
                  <option value="operating">Operating</option>
                  <option value="under_construction">Under Construction</option>
                  <option value="proposed">Proposed</option>
                  <option value="cancelled">Cancelled / Blocked</option>
                </select>
                {filters.country === 'US' && (
                  <select
                    id="select-filter-state"
                    className="compact-select filter-search-full"
                    value={filters.state}
                    onChange={(e) => onChangeFilters({ state: e.target.value })}
                    aria-label="Filter by U.S. state"
                  >
                    <option value="">All U.S. States (50 + DC)</option>
                    {[...statesSummary]
                      .sort((a, b) => a.state_name.localeCompare(b.state_name))
                      .map((s) => (
                        <option key={s.state} value={s.state}>
                          {s.state_name} ({s.facility_count})
                        </option>
                      ))}
                  </select>
                )}
                <select
                  id="select-filter-tier"
                  className="compact-select filter-search-full"
                  value={filters.tier}
                  onChange={(e) => onChangeFilters({ tier: e.target.value })}
                  aria-label="Filter by reception tier"
                >
                  <option value="">All Reception Tiers (Resistant ↔ Welcoming)</option>
                  <option value="resistant">All Resistant (CRI &lt; 44)</option>
                  <option value="strongly_resistant">Strongly Resistant (0–29)</option>
                  <option value="leaning_resistant">Leaning Resistant (30–43)</option>
                  <option value="mixed">Mixed / Contested (44–56)</option>
                  <option value="welcoming">All Welcoming (CRI &gt; 56)</option>
                  <option value="leaning_welcoming">Leaning Welcoming (57–69)</option>
                  <option value="strongly_welcoming">Strongly Welcoming (70–100)</option>
                </select>
              </div>
            )}

            <div className="results-meta">
              <span>
                {userLocation ? (
                  <>
                    <strong>{nearestList.length.toLocaleString()}</strong>{' '}
                    {filters.radiusMiles > 0
                      ? `within ${filters.radiusMiles} mi`
                      : 'ranked by distance'}
                  </>
                ) : (
                  <>
                    <strong>{visibleFacilities.length.toLocaleString()}</strong> facilities matched
                  </>
                )}
              </span>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                {userLocation && (
                  <button
                    type="button"
                    className="unit-toggle"
                    onClick={onToggleUnit}
                    title="Switch distance units"
                  >
                    {distanceUnit}
                  </button>
                )}
                <button
                  id="btn-toggle-filters"
                  type="button"
                  className={`unit-toggle filter-toggle-btn ${showFilters || activeFilterCount > 0 ? 'active' : ''}`}
                  onClick={() => {
                    const next = !showFilters;
                    setShowFilters(next);
                    if (
                      next &&
                      typeof window !== 'undefined' &&
                      window.innerWidth <= 860 &&
                      mobileSheetState === 'half'
                    ) {
                      onChangeMobileSheetState('full');
                    }
                  }}
                  title="Toggle filters"
                  aria-expanded={showFilters}
                >
                  <SlidersHorizontal size={11} />
                  <span>Filters</span>
                  {activeFilterCount > 0 && (
                    <span className="filter-count-dot">{activeFilterCount}</span>
                  )}
                </button>
              </div>
            </div>

            <div className="sidebar-scroll">
              {displayFacilities.length === 0 ? (
                <div className="empty-state">
                  No data centers match the current filters or radius. Try expanding your radius or clearing filters.
                </div>
              ) : (
                displayFacilities.map(({ feature, distanceMiles }) => {
                  const p = feature.properties;
                  const criColor = getCriColor(p.cri);
                  const locText =
                    p.cc === 'US'
                      ? [p.city || p.cnty, p.state].filter(Boolean).join(', ')
                      : [p.city || p.state, p.cname]
                          .filter((v, idx, arr) => Boolean(v) && arr.indexOf(v) === idx)
                          .join(', ');

                  return (
                    <button
                      key={p.id}
                      type="button"
                      className={`facility-row ${selectedFacilityId === p.id ? 'selected' : ''}`}
                      onClick={() => onSelectFacility(feature)}
                    >
                      <div className="facility-row-top">
                        <span className="facility-row-name">{p.name}</span>
                        {distanceMiles >= 0 && (
                          <span className="distance-badge">
                            {formatDistance(distanceMiles, distanceUnit)}
                          </span>
                        )}
                      </div>
                      <div className="facility-row-sub">
                        <span>{p.op}</span>
                        {locText && <span>· {locText}</span>}
                        {p.mw && (
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px' }}>
                            · {p.mw.toLocaleString()} MW
                          </span>
                        )}
                      </div>
                      <div className="facility-row-bottom">
                        <span className={`status-tag ${p.st}`}>
                          {STATUS_LABELS[p.st] || p.st}
                        </span>
                        <span
                          className="cri-pill"
                          style={{
                            color: criColor,
                            background: `${criColor}18`,
                          }}
                        >
                          <span className="cri-dot" style={{ background: criColor }} />
                          CRI {p.cri.toFixed(0)} · {CRI_LABELS[p.tier].replace('Strongly ', '').replace('Leaning ', '')}
                        </span>
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </>
        )}

        {/* TAB 2: COMMUNITY PULSE (GLOBAL REDDIT, COMPLAINTS & LOCAL NEWS) */}
        {activeTab === 'pulse' && (
          <>
            <div className="filter-strip">
              <select
                className="compact-select"
                value={pulseFilter}
                onChange={(e) => setPulseFilter(e.target.value as 'all' | 'reddit' | 'news')}
                aria-label="Filter source type"
              >
                <option value="all">All Sources ({sentimentItems.length})</option>
                <option value="reddit">Reddit &amp; Resident Posts</option>
                <option value="news">Local &amp; Global News</option>
              </select>
              <select
                className="compact-select"
                value={pulseTone}
                onChange={(e) => setPulseTone(e.target.value as 'all' | 'resistant' | 'welcoming')}
                aria-label="Filter sentiment tone"
              >
                <option value="all">All Sentiment</option>
                <option value="resistant">Resistant / Complaints</option>
                <option value="welcoming">Welcoming / Approvals</option>
              </select>
            </div>
            <div className="results-meta">
              <span>
                <strong>{filteredPulse.length}</strong> recent discussions &amp; reports
                {activeFilterBadge ? ` in ${activeFilterBadge}` : ''}
              </span>
              {activeFilterBadge && (
                <button
                  type="button"
                  className="unit-toggle"
                  onClick={() => onChangeFilters({ country: '', state: '' })}
                >
                  Clear {activeFilterBadge}
                </button>
              )}
            </div>
            <div className="sidebar-scroll">
              {filteredPulse.length === 0 ? (
                <div className="empty-state">No community posts matched this filter.</div>
              ) : (
                filteredPulse.map((item) => {
                  const toneColor =
                    item.sentiment_label === 'resistant'
                      ? 'var(--res-strong)'
                      : item.sentiment_label === 'welcoming'
                        ? 'var(--wel-strong)'
                        : 'var(--mid-neutral)';
                  const locBadge =
                    item.country === 'US'
                      ? item.state && item.state !== 'US'
                        ? `${item.state}, US`
                        : 'US'
                      : item.country;
                  const itemUrl = safeExternalUrl(item.url);
                  const cardInner = (
                    <>
                      <div className="evidence-top">
                        <span className={`pulse-source-badge ${item.source_type}`}>
                          {item.source_name}
                        </span>
                        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10.5px', color: toneColor, fontWeight: 600 }}>
                          {item.sentiment_label.toUpperCase()}
                          {locBadge ? ` · ${locBadge}` : ''}
                        </span>
                      </div>
                      <div className="evidence-title">
                        {item.title}{' '}
                        {itemUrl && <ExternalLink size={11} style={{ display: 'inline', opacity: 0.55 }} />}
                      </div>
                      {item.snippet && (
                        <p className="evidence-summary">
                          {item.snippet.slice(0, 150)}
                          {item.snippet.length > 150 ? '…' : ''}
                        </p>
                      )}
                      <div className="tag-cloud">
                        {item.topics.slice(0, 3).map((t) => (
                          <span key={t} className="issue-tag">
                            {formatIssueLabel(t)}
                          </span>
                        ))}
                        {item.published_at && (
                          <span style={{ marginLeft: 'auto', fontSize: '10.5px', color: 'var(--ink-muted)', fontFamily: 'var(--font-mono)' }}>
                            {item.published_at}
                          </span>
                        )}
                      </div>
                    </>
                  );
                  return itemUrl ? (
                    <a
                      key={item.id}
                      href={itemUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="pulse-card"
                    >
                      {cardInner}
                    </a>
                  ) : (
                    <div key={item.id} className="pulse-card">
                      {cardInner}
                    </div>
                  );
                })
              )}
            </div>
          </>
        )}

        {/* TAB 3: GLOBAL COUNTRIES & U.S. STATES LEADERBOARD */}
        {activeTab === 'regions' && (
          <>
            <div className="filter-strip">
              <div className="regions-subtoggle" role="group" aria-label="Leaderboard scope">
                <button
                  id="btn-regions-countries"
                  type="button"
                  className={`regions-subtoggle-btn ${regionView === 'countries' ? 'active' : ''}`}
                  onClick={() => setRegionView('countries')}
                >
                  Countries ({countriesSummary.length})
                </button>
                <button
                  id="btn-regions-states"
                  type="button"
                  className={`regions-subtoggle-btn ${regionView === 'states' ? 'active' : ''}`}
                  onClick={() => setRegionView('states')}
                >
                  U.S. States (50+DC)
                </button>
              </div>
              <select
                className="compact-select filter-search-full"
                value={regionSort}
                onChange={(e) => setRegionSort(e.target.value as RegionSort)}
                aria-label="Sort regions"
              >
                <option value="count">Sort: Most Data Centers</option>
                <option value="resistant">Sort: Most Resistant (Lowest CRI)</option>
                <option value="welcoming">Sort: Most Welcoming (Highest CRI)</option>
              </select>
            </div>
            <div className="results-meta">
              <span>
                Click any {regionView === 'countries' ? 'country' : 'state'} to zoom &amp; filter
              </span>
              <strong>
                {regionView === 'countries' ? `${countriesSummary.length} Countries` : '50 States + DC'}
              </strong>
            </div>
            <div className="sidebar-scroll">
              {regionView === 'countries'
                ? sortedCountries.map((c) => {
                    const color = getCriColor(c.avg_cri);
                    const total = Math.max(1, c.facility_count);
                    const rPct = (c.resistant_count / total) * 100;
                    const mPct = (c.mixed_count / total) * 100;
                    const wPct = (c.welcoming_count / total) * 100;
                    return (
                      <button
                        key={c.country}
                        type="button"
                        className="state-row"
                        onClick={() => {
                          onSelectCountry(c);
                          selectTab('facilities');
                        }}
                      >
                        <div className="state-row-head">
                          <span className="state-row-title">
                            {c.country_name}{' '}
                            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11.5px', color: 'var(--ink-muted)', fontWeight: 500 }}>
                              {c.country}
                            </span>
                          </span>
                          <span className="cri-pill" style={{ color, background: `${color}18` }}>
                            CRI {c.avg_cri.toFixed(1)}
                          </span>
                        </div>
                        <div className="state-row-sub">
                          <span>
                            {c.facility_count.toLocaleString()} sites
                            {c.actions_count > 0 ? ` · ${c.actions_count.toLocaleString()} actions` : ''}
                            {c.moratoriums_count > 0 ? ` (${c.moratoriums_count} moratoriums)` : ''}
                          </span>
                          <span style={{ whiteSpace: 'nowrap' }}>{c.region}</span>
                        </div>
                        <div className="mini-split-bar" title="Resistant / Mixed / Welcoming site split">
                          <div style={{ width: `${rPct}%`, background: 'var(--res-strong)' }} />
                          <div style={{ width: `${mPct}%`, background: 'var(--mid-neutral)' }} />
                          <div style={{ width: `${wPct}%`, background: 'var(--wel-strong)' }} />
                        </div>
                      </button>
                    );
                  })
                : sortedStates.map((st) => {
                    const color = getCriColor(st.avg_cri);
                    const total = Math.max(1, st.facility_count);
                    const rPct = (st.resistant_count / total) * 100;
                    const mPct = (st.mixed_count / total) * 100;
                    const wPct = (st.welcoming_count / total) * 100;
                    return (
                      <button
                        key={st.state}
                        type="button"
                        className="state-row"
                        onClick={() => {
                          onSelectState(st);
                          selectTab('facilities');
                        }}
                      >
                        <div className="state-row-head">
                          <span className="state-row-title">
                            {st.state_name}{' '}
                            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11.5px', color: 'var(--ink-muted)', fontWeight: 500 }}>
                              {st.state}
                            </span>
                          </span>
                          <span className="cri-pill" style={{ color, background: `${color}18` }}>
                            CRI {st.avg_cri.toFixed(1)}
                          </span>
                        </div>
                        <div className="state-row-sub">
                          <span>
                            {st.facility_count} sites · {st.actions_count} civic actions
                            {st.moratoriums_count > 0 ? ` (${st.moratoriums_count} moratoriums)` : ''}
                          </span>
                          <span>
                            {st.sales_tax_exemption
                              ? st.incentive_status === 'paused_or_repealed'
                                ? 'Tax Break Paused'
                                : st.incentive_status === 'none_or_moratorium'
                                  ? 'Moratorium Active'
                                  : 'Tax Exempt'
                              : 'No Tax Break'}
                          </span>
                        </div>
                        <div className="mini-split-bar" title="Resistant / Mixed / Welcoming site split">
                          <div style={{ width: `${rPct}%`, background: 'var(--res-strong)' }} />
                          <div style={{ width: `${mPct}%`, background: 'var(--mid-neutral)' }} />
                          <div style={{ width: `${wPct}%`, background: 'var(--wel-strong)' }} />
                        </div>
                      </button>
                    );
                  })}
            </div>
            <div className="directory-link-row">
              <span style={{ color: 'var(--ink-muted)' }}>Browse indexable regional reports</span>
              <a href="/regions/" className="evidence-link">
                <span>Regional Directory</span>
                <ExternalLink size={11} />
              </a>
            </div>
          </>
        )}
        </div>

        <footer className="sidebar-credit-footer">
          <span>
            Built by{' '}
            <a
              href="https://github.com/JohnBendfeldt"
              target="_blank"
              rel="noopener noreferrer"
            >
              John Bendfeldt
            </a>{' '}
            <span className="credit-extra">with Antigravity</span>
          </span>
          <span className="sidebar-footer-links">
            <a href="/regions/">Regions</a>
            <span aria-hidden="true">·</span>
            <a href="/about/">About</a>
            <span aria-hidden="true">·</span>
            <a
              href="https://github.com/JohnBendfeldt/datacentersinfo"
              target="_blank"
              rel="noopener noreferrer"
            >
              Code
            </a>
          </span>
        </footer>
      </aside>
    </>
  );
}
