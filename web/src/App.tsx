import { useCallback, useEffect, useMemo, useState } from 'react';
import { FacilityDrawer } from './components/FacilityDrawer';
import { MapCanvas } from './components/MapCanvas';
import { MapControls } from './components/MapControls';
import { MethodologyModal } from './components/MethodologyModal';
import { Sidebar } from './components/Sidebar';
import type {
  ActionGeoJSON,
  AtlasMetadata,
  BasemapTheme,
  CivicActionDetail,
  FacilityFeature,
  FacilityGeoJSON,
  FilterState,
  MapMode,
  PollsPayload,
  SentimentPayload,
  StateSummary,
  UserLocation,
} from './types';
import { geocodeUSAddress, rankNearestFacilities } from './utils/geo';

export default function App() {
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [facilitiesGeo, setFacilitiesGeo] = useState<FacilityGeoJSON>({
    type: 'FeatureCollection',
    features: [],
  });
  const [actionsGeo, setActionsGeo] = useState<ActionGeoJSON | null>(null);
  const [actionsIndex, setActionsIndex] = useState<Record<string, CivicActionDetail>>({});
  const [pollsData, setPollsData] = useState<PollsPayload>({ list: [], by_id: {} });
  const [sentimentData, setSentimentData] = useState<SentimentPayload>({ items: [], by_id: {} });
  const [statesSummary, setStatesSummary] = useState<StateSummary[]>([]);
  const [metadata, setMetadata] = useState<AtlasMetadata | null>(null);

  const [mapMode, setMapMode] = useState<MapMode>('markers');
  const [basemap, setBasemap] = useState<BasemapTheme>('light');
  const [showActions, setShowActions] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [showMethodology, setShowMethodology] = useState(false);

  const [userLocation, setUserLocation] = useState<UserLocation | null>(null);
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

  const [filters, setFilters] = useState<FilterState>({
    query: '',
    state: '',
    status: '',
    tier: '',
    radiusMiles: 50,
  });

  // Sync UI theme attribute with basemap theme
  useEffect(() => {
    document.documentElement.setAttribute(
      'data-theme',
      basemap === 'dark' ? 'dark' : 'light',
    );
  }, [basemap]);

  // Load centralized exported data artifacts
  useEffect(() => {
    let cancelled = false;
    async function loadAll() {
      try {
        const base = import.meta.env.BASE_URL || '/';
        const [facRes, actRes, actIdxRes, pollRes, sentRes, stRes, metaRes] = await Promise.all([
          fetch(`${base}data/facilities.geojson`),
          fetch(`${base}data/actions.geojson`),
          fetch(`${base}data/actions_index.json`),
          fetch(`${base}data/polls.json`),
          fetch(`${base}data/sentiment_feed.json`),
          fetch(`${base}data/states_summary.json`),
          fetch(`${base}data/metadata.json`),
        ]);
        if (!facRes.ok) throw new Error(`Failed to load facilities.geojson (${facRes.status})`);

        const [facJson, actJson, actIdxJson, pollJson, sentJson, stJson, metaJson] =
          await Promise.all([
            facRes.json(),
            actRes.json(),
            actIdxRes.json(),
            pollRes.json(),
            sentRes.json(),
            stRes.json(),
            metaRes.json(),
          ]);

        if (cancelled) return;
        setFacilitiesGeo(facJson);
        setActionsGeo(actJson);
        setActionsIndex(actIdxJson);
        setPollsData(pollJson);
        setSentimentData(sentJson);
        setStatesSummary(stJson);
        setMetadata(metaJson);
        setLoading(false);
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

  const flyTo = useCallback((lng: number, lat: number, zoom: number) => {
    setFlyTarget((prev) => ({ lng, lat, zoom, seq: (prev?.seq ?? 0) + 1 }));
  }, []);

  // Filtered facilities based on query, state, status, and CRI tier
  const filteredFeatures = useMemo(() => {
    const q = filters.query.trim().toLowerCase();
    return facilitiesGeo.features.filter((f) => {
      const p = f.properties;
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
        const hay = `${p.name} ${p.op} ${p.city || ''} ${p.cnty || ''} ${p.state} ${p.addr || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [facilitiesGeo, filters.query, filters.state, filters.status, filters.tier]);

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

  const handleSearchAddress = useCallback(
    async (query: string) => {
      setGeocoding(true);
      setGeocodeError(null);
      const loc = await geocodeUSAddress(query);
      setGeocoding(false);
      if (!loc) {
        setGeocodeError('Could not locate that U.S. address. Try adding a city & state or ZIP.');
        return;
      }
      setUserLocation(loc);
      setFilters((prev) => ({ ...prev, state: '' }));
      flyTo(loc.lng, loc.lat, 9.2);
    },
    [flyTo],
  );

  const handleSelectPreset = useCallback(
    (loc: UserLocation) => {
      setGeocodeError(null);
      setUserLocation(loc);
      setFilters((prev) => ({ ...prev, state: '' }));
      flyTo(loc.lng, loc.lat, 9.2);
    },
    [flyTo],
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
        setFilters((prev) => ({ ...prev, state: '' }));
        flyTo(loc.lng, loc.lat, 9.2);
      },
      () => {
        setGeocoding(false);
        setGeocodeError('Location permission denied. Enter an address or ZIP code instead.');
      },
      { timeout: 10000 },
    );
  }, [flyTo]);

  const handleSelectFacility = useCallback(
    (feature: FacilityFeature) => {
      setSelectedFacility(feature);
      const [lng, lat] = feature.geometry.coordinates;
      flyTo(lng, lat, 11.2);
    },
    [flyTo],
  );

  const handleSelectState = useCallback(
    (st: StateSummary) => {
      setUserLocation(null);
      setFilters((prev) => ({ ...prev, state: st.state }));
      flyTo(st.lng, st.lat, 6.4);
    },
    [flyTo],
  );

  return (
    <main className="atlas-shell">
      {loading && (
        <div className="loading-overlay">
          <div className="loading-title">DataCentersInfo</div>
          <div className="loading-sub">Loading centralized U.S. data center atlas &amp; CRI index…</div>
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
        mapMode={mapMode}
        basemap={basemap}
        showActions={showActions}
        userLocation={userLocation}
        nearestList={nearestList}
        selectedFacility={selectedFacility}
        distanceUnit={distanceUnit}
        flyTarget={flyTarget}
        onSelectFacility={handleSelectFacility}
      />

      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        onOpenMethodology={() => setShowMethodology(true)}
        userLocation={userLocation}
        geocoding={geocoding}
        geocodeError={geocodeError}
        onSearchAddress={handleSearchAddress}
        onSelectPreset={handleSelectPreset}
        onUseBrowserLocation={handleUseBrowserLocation}
        onClearLocation={() => {
          setUserLocation(null);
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
        basemap={basemap}
        onChangeBasemap={setBasemap}
        onResetView={() => {
          setSelectedFacility(null);
          setUserLocation(null);
          setGeocodeError(null);
          setFilters((prev) => ({ ...prev, state: '', query: '', status: '', tier: '' }));
          flyTo(-103.5, 39.2, 3.65);
        }}
        visibleCount={stats.count}
        avgCri={stats.avgCri}
        resistantCount={stats.resistant}
        welcomingCount={stats.welcoming}
        drawerOpen={Boolean(selectedFacility)}
      />

      {selectedFacility && (
        <FacilityDrawer
          facility={selectedFacility}
          userLocation={userLocation}
          distanceUnit={distanceUnit}
          actionsIndex={actionsIndex}
          pollsById={pollsData.by_id}
          sentimentById={sentimentData.by_id}
          stateSummary={stateSummaryByCode[selectedFacility.properties.state]}
          onClose={() => setSelectedFacility(null)}
        />
      )}

      {showMethodology && (
        <MethodologyModal
          metadata={metadata}
          onClose={() => setShowMethodology(false)}
        />
      )}
    </main>
  );
}
