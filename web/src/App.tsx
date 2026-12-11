import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { FacilityDrawer } from './components/FacilityDrawer';
import { MapCanvas } from './components/MapCanvas';
import { MapControls } from './components/MapControls';
import { MethodologyModal } from './components/MethodologyModal';
import { Sidebar } from './components/Sidebar';
import { SubmitSignalModal } from './components/SubmitSignalModal';
import type {
  ActionGeoJSON,
  AtlasMetadata,
  BasemapTheme,
  CivicActionDetail,
  CountrySummary,
  FacilityFeature,
  FacilityGeoJSON,
  FilterState,
  ImpactLayersGeoJSON,
  MapMode,
  MobileSheetState,
  PollsPayload,
  SentimentPayload,
  StateSummary,
  UserLocation,
} from './types';
import {
  geocodeAddress,
  rankNearestFacilities,
  type RegionCamera,
} from './utils/geo';

const LARGE_COUNTRIES = new Set(['US', 'CA', 'BR', 'AU', 'CN', 'RU', 'IN', 'AR', 'KZ']);
const COMPACT_COUNTRIES = new Set(['SG', 'HK', 'LU', 'AE', 'IE', 'NL', 'BE', 'CH', 'IL', 'QA', 'TW', 'DK', 'AT']);
const VALID_MAP_MODES = new Set<MapMode>([
  'markers',
  'heatmap_diverging',
  'heatmap_resistance',
  'heatmap_welcoming',
  'heatmap_density',
]);

function readInitialUrlParams() {
  if (typeof window === 'undefined') {
    return {
      mode: 'markers' as MapMode,
      country: '',
      state: '',
      status: '',
      tier: '',
      query: '',
      radiusMiles: 50,
      showActions: false,
      showWaterStress: false,
      showGridCorridors: false,
      facilityId: null as string | null,
      userLocation: null as UserLocation | null,
    };
  }
  const sp = new URLSearchParams(window.location.search);
  const rawMode = sp.get('mode') as MapMode | null;
  const mode: MapMode = rawMode && VALID_MAP_MODES.has(rawMode) ? rawMode : 'markers';
  const country = (sp.get('country') || '').trim().toUpperCase().slice(0, 2);
  const state = (sp.get('state') || '').trim().toUpperCase().slice(0, 2);
  const status = (sp.get('status') || '').trim();
  const tier = (sp.get('tier') || '').trim();
  const query = (sp.get('q') || '').trim();
  const rVal = Number(sp.get('r'));
  const radiusMiles = Number.isFinite(rVal) && rVal >= 0 ? rVal : 50;

  const overlays = new Set((sp.get('overlays') || '').split(',').map((s) => s.trim().toLowerCase()));
  const latStr = sp.get('lat');
  const lngStr = sp.get('lng');
  let userLocation: UserLocation | null = null;
  if (latStr !== null && lngStr !== null) {
    const lat = Number(latStr);
    const lng = Number(lngStr);
    if (Number.isFinite(lat) && Number.isFinite(lng) && lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180) {
      userLocation = {
        lat,
        lng,
        label: (sp.get('label') || `${lat.toFixed(4)}, ${lng.toFixed(4)}`).slice(0, 120),
      };
    }
  }

  return {
    mode,
    country,
    state: country === 'US' || !country ? state : '',
    status,
    tier,
    query,
    radiusMiles,
    showActions: overlays.has('actions'),
    showWaterStress: overlays.has('water'),
    showGridCorridors: overlays.has('grid'),
    facilityId: sp.get('facility') || null,
    userLocation,
  };
}

export default function App() {
  const initialParams = useMemo(() => readInitialUrlParams(), []);
  const pendingDeepLinkRef = useRef({
    facilityId: initialParams.facilityId,
    country: initialParams.country,
    state: initialParams.state,
    userLocation: initialParams.userLocation,
    applied: false,
  });

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [facilitiesGeo, setFacilitiesGeo] = useState<FacilityGeoJSON>({
    type: 'FeatureCollection',
    features: [],
  });
  const [actionsGeo, setActionsGeo] = useState<ActionGeoJSON | null>(null);
  const [impactLayersGeo, setImpactLayersGeo] = useState<ImpactLayersGeoJSON | null>(null);
  const [actionsIndex, setActionsIndex] = useState<Record<string, CivicActionDetail>>({});
  const [pollsData, setPollsData] = useState<PollsPayload>({ list: [], by_id: {} });
  const [sentimentData, setSentimentData] = useState<SentimentPayload>({ items: [], by_id: {} });
  const [countriesSummary, setCountriesSummary] = useState<CountrySummary[]>([]);
  const [statesSummary, setStatesSummary] = useState<StateSummary[]>([]);
  const [metadata, setMetadata] = useState<AtlasMetadata | null>(null);

  const [mapMode, setMapMode] = useState<MapMode>(initialParams.mode);
  const [basemap, setBasemap] = useState<BasemapTheme>('light');
  const [showActions, setShowActions] = useState(initialParams.showActions);
  const [showWaterStress, setShowWaterStress] = useState(initialParams.showWaterStress);
  const [showGridCorridors, setShowGridCorridors] = useState(initialParams.showGridCorridors);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSheetState, setMobileSheetState] = useState<MobileSheetState>('half');
  const [showMethodology, setShowMethodology] = useState(false);
  const [submitModalTarget, setSubmitModalTarget] = useState<{
    open: boolean;
    facility: FacilityFeature | null;
  }>({ open: false, facility: null });

  const [userLocation, setUserLocation] = useState<UserLocation | null>(initialParams.userLocation);
  const [addressText, setAddressText] = useState(initialParams.userLocation?.label || '');
  const [geocoding, setGeocoding] = useState(false);
  const [geocodeError, setGeocodeError] = useState<string | null>(null);
  const [distanceUnit, setDistanceUnit] = useState<'mi' | 'km'>('mi');

  const [selectedFacility, setSelectedFacility] = useState<FacilityFeature | null>(null);
  const [flyTarget, setFlyTarget] = useState<{
    lng: number;
    lat: number;
    zoom: number;
    seq: number;
  } | null>(null);
  const [zoomCommand, setZoomCommand] = useState<{
    dir: 'in' | 'out';
    seq: number;
  } | null>(null);

  const [filters, setFilters] = useState<FilterState>({
    query: initialParams.query,
    country: initialParams.state && !initialParams.country ? 'US' : initialParams.country,
    state: initialParams.state,
    status: initialParams.status,
    tier: initialParams.tier,
    radiusMiles: initialParams.radiusMiles,
  });

  // Sync UI theme attribute with basemap theme
  useEffect(() => {
    document.documentElement.setAttribute(
      'data-theme',
      basemap === 'dark' ? 'dark' : 'light',
    );
  }, [basemap]);

  const flyTo = useCallback((lng: number, lat: number, zoom: number) => {
    setFlyTarget((prev) => ({ lng, lat, zoom, seq: (prev?.seq ?? 0) + 1 }));
  }, []);

  // Load centralized exported global data artifacts
  useEffect(() => {
    let cancelled = false;
    async function loadAll() {
      try {
        const base = import.meta.env.BASE_URL || '/';
        const [facRes, actRes, actIdxRes, pollRes, sentRes, ctryRes, stRes, metaRes, impRes] =
          await Promise.all([
            fetch(`${base}data/facilities.geojson`),
            fetch(`${base}data/actions.geojson`),
            fetch(`${base}data/actions_index.json`),
            fetch(`${base}data/polls.json`),
            fetch(`${base}data/sentiment_feed.json`),
            fetch(`${base}data/countries_summary.json`),
            fetch(`${base}data/states_summary.json`),
            fetch(`${base}data/metadata.json`),
            fetch(`${base}data/impact_layers.geojson`),
          ]);
        if (!facRes.ok) throw new Error(`Failed to load facilities.geojson (${facRes.status})`);

        const [facJson, actJson, actIdxJson, pollJson, sentJson, ctryJson, stJson, metaJson, impJson] =
          await Promise.all([
            facRes.json(),
            actRes.json(),
            actIdxRes.json(),
            pollRes.json(),
            sentRes.json(),
            ctryRes.json(),
            stRes.json(),
            metaRes.json(),
            impRes.ok ? impRes.json() : Promise.resolve(null),
          ]);

        if (cancelled) return;
        setFacilitiesGeo(facJson);
        setActionsGeo(actJson);
        setActionsIndex(actIdxJson);
        setPollsData(pollJson);
        setSentimentData(sentJson);
        setCountriesSummary(ctryJson);
        setStatesSummary(stJson);
        setMetadata(metaJson);
        if (impJson) setImpactLayersGeo(impJson);
        setLoading(false);

        // Apply initial URL deep link (facility, state, country, or shared coordinates)
        const dl = pendingDeepLinkRef.current;
        if (!dl.applied) {
          dl.applied = true;
          if (dl.facilityId) {
            const match = (facJson.features as FacilityFeature[]).find(
              (f) => f.properties.id === dl.facilityId,
            );
            if (match) {
              setSelectedFacility(match);
              const [lng, lat] = match.geometry.coordinates;
              setFlyTarget({ lng, lat, zoom: 11.2, seq: 1 });
              return;
            }
          }
          if (dl.userLocation) {
            setFlyTarget({ lng: dl.userLocation.lng, lat: dl.userLocation.lat, zoom: 9.2, seq: 1 });
            return;
          }
          if (dl.state) {
            const stHit = (stJson as StateSummary[]).find((s) => s.state === dl.state);
            if (stHit) {
              setFlyTarget({ lng: stHit.lng, lat: stHit.lat, zoom: 6.4, seq: 1 });
              return;
            }
          }
          if (dl.country) {
            const cHit = (ctryJson as CountrySummary[]).find((c) => c.country === dl.country);
            if (cHit) {
              const zoom = LARGE_COUNTRIES.has(cHit.country)
                ? 3.7
                : COMPACT_COUNTRIES.has(cHit.country)
                  ? 6.6
                  : 5.2;
              setFlyTarget({ lng: cHit.lng, lat: cHit.lat, zoom, seq: 1 });
            }
          }
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Unable to load centralized dataset');
          setLoading(false);
        }
      }
    }
    loadAll();
    return () => {
      cancelled = true;
    };
  }, []);

  // Build shareable URL query string from current app state
  const buildShareUrl = useCallback(
    (overrideFacilityId?: string) => {
      const sp = new URLSearchParams();
      const fid = overrideFacilityId ?? selectedFacility?.properties.id;
      if (fid) sp.set('facility', fid);
      if (!overrideFacilityId) {
        if (mapMode !== 'markers') sp.set('mode', mapMode);
        if (filters.country) sp.set('country', filters.country);
        if (filters.state) sp.set('state', filters.state);
        if (filters.status) sp.set('status', filters.status);
        if (filters.tier) sp.set('tier', filters.tier);
        if (filters.query.trim()) sp.set('q', filters.query.trim());
        const ov: string[] = [];
        if (showActions) ov.push('actions');
        if (showWaterStress) ov.push('water');
        if (showGridCorridors) ov.push('grid');
        if (ov.length > 0) sp.set('overlays', ov.join(','));
        if (userLocation) {
          sp.set('lat', userLocation.lat.toFixed(4));
          sp.set('lng', userLocation.lng.toFixed(4));
          sp.set('label', userLocation.label);
          if (filters.radiusMiles !== 50) sp.set('r', String(filters.radiusMiles));
        }
      }
      const qs = sp.toString();
      return `${window.location.origin}${window.location.pathname}${qs ? `?${qs}` : ''}`;
    },
    [
      selectedFacility,
      mapMode,
      filters.country,
      filters.state,
      filters.status,
      filters.tier,
      filters.query,
      filters.radiusMiles,
      showActions,
      showWaterStress,
      showGridCorridors,
      userLocation,
    ],
  );

  // Sync shareable URL state cleanly with browser address bar after load
  useEffect(() => {
    if (loading) return;
    const nextUrl = buildShareUrl();
    const currentUrl = window.location.href;
    if (nextUrl !== currentUrl) {
      window.history.replaceState(null, '', nextUrl);
    }
  }, [loading, buildShareUrl]);

  const copyUrlToClipboard = useCallback(async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      return true;
    } catch {
      return false;
    }
  }, []);

  const handleCopyShareLink = useCallback(
    () => copyUrlToClipboard(buildShareUrl()),
    [buildShareUrl, copyUrlToClipboard],
  );

  const handleCopyFacilityLink = useCallback(
    (facilityId: string) => copyUrlToClipboard(buildShareUrl(facilityId)),
    [buildShareUrl, copyUrlToClipboard],
  );

  const triggerZoom = useCallback((dir: 'in' | 'out') => {
    setZoomCommand((prev) => ({ dir, seq: (prev?.seq ?? 0) + 1 }));
  }, []);

  // Keyboard +/- zoom shortcuts when not typing in form controls
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        triggerZoom('in');
      } else if (e.key === '-' || e.key === '_') {
        e.preventDefault();
        triggerZoom('out');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [triggerZoom]);

  // Filtered facilities based on query, country, state, status, and CRI tier
  const filteredFeatures = useMemo(() => {
    const q = filters.query.trim().toLowerCase();
    return facilitiesGeo.features.filter((f) => {
      const p = f.properties;
      if (filters.country && p.cc !== filters.country) return false;
      if (filters.state && p.state !== filters.state) return false;
      if (filters.status && p.st !== filters.status) return false;
      if (filters.tier) {
        if (filters.tier === 'resistant' && p.cri >= 44) return false;
        else if (filters.tier === 'welcoming' && p.cri <= 56) return false;
        else if (
          filters.tier !== 'resistant' &&
          filters.tier !== 'welcoming' &&
          p.tier !== filters.tier
        ) {
          return false;
        }
      }
      if (q) {
        const hay =
          `${p.name} ${p.op} ${p.city || ''} ${p.cnty || ''} ${p.state || ''} ${p.cname || ''} ${p.reg || ''} ${p.addr || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [facilitiesGeo, filters.query, filters.country, filters.state, filters.status, filters.tier]);

  // Nearest ranked list whenever user enters an address
  const nearestList = useMemo(() => {
    if (!userLocation) return [];
    return rankNearestFacilities(
      filteredFeatures,
      userLocation,
      filters.radiusMiles > 0 ? filters.radiusMiles : undefined,
    );
  }, [filteredFeatures, userLocation, filters.radiusMiles]);

  const mapGeoJSON = useMemo<FacilityGeoJSON>(
    () => ({ type: 'FeatureCollection', features: filteredFeatures }),
    [filteredFeatures],
  );

  // Live summary numbers for legend
  const stats = useMemo(() => {
    const src = userLocation ? nearestList.map((n) => n.feature) : filteredFeatures;
    const count = src.length;
    if (count === 0) return { count: 0, avgCri: 50, resistant: 0, welcoming: 0 };
    let sum = 0;
    let resistant = 0;
    let welcoming = 0;
    for (const f of src) {
      const cri = f.properties.cri;
      sum += cri;
      if (cri < 44) resistant++;
      else if (cri > 56) welcoming++;
    }
    return { count, avgCri: sum / count, resistant, welcoming };
  }, [userLocation, nearestList, filteredFeatures]);

  const stateSummaryByCode = useMemo(() => {
    const map: Record<string, StateSummary> = {};
    for (const s of statesSummary) map[s.state] = s;
    return map;
  }, [statesSummary]);

  const countrySummaryByCode = useMemo(() => {
    const map: Record<string, CountrySummary> = {};
    for (const c of countriesSummary) map[c.country] = c;
    return map;
  }, [countriesSummary]);

  const revealMapOnMobile = useCallback(() => {
    setMobileSheetState((prev) => (prev === 'full' ? 'half' : prev));
  }, []);

  const handleSearchAddress = useCallback(
    async (query: string) => {
      setGeocoding(true);
      setGeocodeError(null);
      const loc = await geocodeAddress(query);
      setGeocoding(false);
      if (!loc) {
        setGeocodeError('Could not locate that address. Try adding a city, postal code, or country.');
        return;
      }
      setUserLocation(loc);
      setFilters((prev) => ({ ...prev, country: '', state: '' }));
      revealMapOnMobile();
      flyTo(loc.lng, loc.lat, 9.2);
    },
    [flyTo, revealMapOnMobile],
  );

  const handleSelectPreset = useCallback(
    (loc: UserLocation) => {
      setGeocodeError(null);
      setUserLocation(loc);
      setFilters((prev) => ({ ...prev, country: '', state: '' }));
      revealMapOnMobile();
      flyTo(loc.lng, loc.lat, 9.2);
    },
    [flyTo, revealMapOnMobile],
  );

  const handleUseBrowserLocation = useCallback(() => {
    if (!navigator.geolocation) {
      setGeocodeError('Geolocation is not supported in this browser.');
      return;
    }
    setGeocoding(true);
    setGeocodeError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const loc: UserLocation = {
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
          label: 'Your current location',
        };
        setGeocoding(false);
        setUserLocation(loc);
        setFilters((prev) => ({ ...prev, country: '', state: '' }));
        revealMapOnMobile();
        flyTo(loc.lng, loc.lat, 9.2);
      },
      () => {
        setGeocoding(false);
        setGeocodeError('Location permission denied. Enter an address, city, or postal code instead.');
      },
      { timeout: 10000 },
    );
  }, [flyTo, revealMapOnMobile]);

  const handleSelectFacility = useCallback(
    (feature: FacilityFeature) => {
      setSelectedFacility(feature);
      const [lng, lat] = feature.geometry.coordinates;
      flyTo(lng, lat, 11.2);
    },
    [flyTo],
  );

  const handleSelectCountry = useCallback(
    (ctry: CountrySummary) => {
      setUserLocation(null);
      setAddressText('');
      setFilters((prev) => ({ ...prev, country: ctry.country, state: '' }));
      const isMobileViewport = typeof window !== 'undefined' && window.innerWidth <= 860;
      const baseZoom = LARGE_COUNTRIES.has(ctry.country)
        ? 3.7
        : COMPACT_COUNTRIES.has(ctry.country)
          ? 6.6
          : 5.2;
      revealMapOnMobile();
      flyTo(ctry.lng, ctry.lat, isMobileViewport ? Math.max(2.0, baseZoom - 0.8) : baseZoom);
    },
    [flyTo, revealMapOnMobile],
  );

  const handleSelectState = useCallback(
    (st: StateSummary) => {
      setUserLocation(null);
      setAddressText('');
      setFilters((prev) => ({ ...prev, country: 'US', state: st.state }));
      const isMobileViewport = typeof window !== 'undefined' && window.innerWidth <= 860;
      revealMapOnMobile();
      flyTo(st.lng, st.lat, isMobileViewport ? 5.6 : 6.4);
    },
    [flyTo, revealMapOnMobile],
  );

  const handleJumpRegion = useCallback(
    (camera: RegionCamera) => {
      setSelectedFacility(null);
      setUserLocation(null);
      setAddressText('');
      setGeocodeError(null);
      setFilters((prev) => ({
        ...prev,
        country: camera.id === 'us' ? 'US' : '',
        state: '',
      }));
      const isMobileViewport = typeof window !== 'undefined' && window.innerWidth <= 860;
      revealMapOnMobile();
      flyTo(
        isMobileViewport && camera.mobileLng != null ? camera.mobileLng : camera.lng,
        isMobileViewport && camera.mobileLat != null ? camera.mobileLat : camera.lat,
        isMobileViewport && camera.mobileZoom != null ? camera.mobileZoom : camera.zoom,
      );
    },
    [flyTo, revealMapOnMobile],
  );

  return (
    <main className="atlas-shell">
      {loading && (
        <div className="loading-overlay">
          <div className="loading-title">DataCentersInfo</div>
          <div className="loading-sub">Loading centralized global data center atlas &amp; CRI index…</div>
        </div>
      )}

      {loadError && (
        <div className="loading-overlay">
          <div className="loading-title">Unable to load dataset</div>
          <div className="loading-sub">{loadError}</div>
        </div>
      )}

      <MapCanvas
        facilities={mapGeoJSON}
        actions={actionsGeo}
        impactLayers={impactLayersGeo}
        mapMode={mapMode}
        basemap={basemap}
        showActions={showActions}
        showWaterStress={showWaterStress}
        showGridCorridors={showGridCorridors}
        userLocation={userLocation}
        nearestList={nearestList}
        selectedFacility={selectedFacility}
        distanceUnit={distanceUnit}
        flyTarget={flyTarget}
        zoomCommand={zoomCommand}
        mobileSheetState={mobileSheetState}
        onSelectFacility={handleSelectFacility}
      />

      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileSheetState={mobileSheetState}
        onChangeMobileSheetState={setMobileSheetState}
        onOpenMethodology={() => setShowMethodology(true)}
        onOpenSubmitSignal={() => setSubmitModalTarget({ open: true, facility: null })}
        addressText={addressText}
        onChangeAddressText={setAddressText}
        userLocation={userLocation}
        geocoding={geocoding}
        geocodeError={geocodeError}
        onSearchAddress={handleSearchAddress}
        onSelectPreset={handleSelectPreset}
        onUseBrowserLocation={handleUseBrowserLocation}
        onClearLocation={() => {
          setUserLocation(null);
          setAddressText('');
          setGeocodeError(null);
        }}
        filters={filters}
        onChangeFilters={(patch) => setFilters((prev) => ({ ...prev, ...patch }))}
        distanceUnit={distanceUnit}
        onToggleUnit={() => setDistanceUnit((u) => (u === 'mi' ? 'km' : 'mi'))}
        visibleFacilities={filteredFeatures}
        nearestList={nearestList}
        selectedFacilityId={selectedFacility?.properties.id ?? null}
        onSelectFacility={handleSelectFacility}
        countriesSummary={countriesSummary}
        onSelectCountry={handleSelectCountry}
        statesSummary={statesSummary}
        onSelectState={handleSelectState}
        sentimentItems={sentimentData.items}
        metadata={metadata}
      />

      <MapControls
        mapMode={mapMode}
        onChangeMapMode={setMapMode}
        showActions={showActions}
        onToggleActions={() => setShowActions((v) => !v)}
        showWaterStress={showWaterStress}
        onToggleWaterStress={() => setShowWaterStress((v) => !v)}
        showGridCorridors={showGridCorridors}
        onToggleGridCorridors={() => setShowGridCorridors((v) => !v)}
        basemap={basemap}
        onChangeBasemap={setBasemap}
        onZoomIn={() => triggerZoom('in')}
        onZoomOut={() => triggerZoom('out')}
        onResetView={() => {
          setSelectedFacility(null);
          setUserLocation(null);
          setAddressText('');
          setGeocodeError(null);
          setShowActions(false);
          setShowWaterStress(false);
          setShowGridCorridors(false);
          setFilters((prev) => ({ ...prev, country: '', state: '', query: '', status: '', tier: '' }));
          const isMobileViewport = typeof window !== 'undefined' && window.innerWidth <= 860;
          revealMapOnMobile();
          if (isMobileViewport) {
            flyTo(-25, 26, 0.72);
          } else {
            flyTo(-46, 20, 1.32);
          }
        }}
        onJumpRegion={handleJumpRegion}
        onCopyShareLink={handleCopyShareLink}
        visibleCount={stats.count}
        avgCri={stats.avgCri}
        resistantCount={stats.resistant}
        welcomingCount={stats.welcoming}
        drawerOpen={Boolean(selectedFacility)}
        mobileSheetState={mobileSheetState}
      />

      {selectedFacility && (
        <FacilityDrawer
          facility={selectedFacility}
          userLocation={userLocation}
          distanceUnit={distanceUnit}
          actionsIndex={actionsIndex}
          pollsById={pollsData.by_id}
          sentimentById={sentimentData.by_id}
          stateSummary={
            selectedFacility.properties.cc === 'US'
              ? stateSummaryByCode[selectedFacility.properties.state]
              : undefined
          }
          countrySummary={countrySummaryByCode[selectedFacility.properties.cc]}
          onReportSignal={(fac) => setSubmitModalTarget({ open: true, facility: fac })}
          onCopyFacilityLink={handleCopyFacilityLink}
          onClose={() => setSelectedFacility(null)}
        />
      )}

      {showMethodology && (
        <MethodologyModal
          metadata={metadata}
          onClose={() => setShowMethodology(false)}
        />
      )}

      {submitModalTarget.open && (
        <SubmitSignalModal
          facility={submitModalTarget.facility}
          onClose={() => setSubmitModalTarget({ open: false, facility: null })}
        />
      )}
    </main>
  );
}
