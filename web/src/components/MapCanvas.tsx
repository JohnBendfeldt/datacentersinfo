import { useEffect, useRef } from 'react';
import * as maplibregl from 'maplibre-gl';
import type { GeoJSONSource, Map as MLMap, MapLayerMouseEvent, Popup } from 'maplibre-gl';
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import type { FeatureCollection, Point } from 'geojson';
import 'maplibre-gl/dist/maplibre-gl.css';

maplibregl.setWorkerUrl(maplibreWorkerUrl);
import type {
  ActionGeoJSON,
  BasemapTheme,
  FacilityFeature,
  FacilityGeoJSON,
  FacilityWithDistance,
  ImpactLayersGeoJSON,
  MapMode,
  MobileSheetState,
  UserLocation,
} from '../types';
import { getCriColor, CRI_LABELS, STATUS_LABELS } from '../utils/cri';
import {
  buildConnectorLinesGeoJSON,
  buildDistanceRingsGeoJSON,
  formatDistance,
  haversineMiles,
} from '../utils/geo';

interface MapCanvasProps {
  facilities: FacilityGeoJSON;
  actions: ActionGeoJSON | null;
  impactLayers: ImpactLayersGeoJSON | null;
  mapMode: MapMode;
  basemap: BasemapTheme;
  showActions: boolean;
  showWaterStress: boolean;
  showGridCorridors: boolean;
  userLocation: UserLocation | null;
  nearestList: FacilityWithDistance[];
  selectedFacility: FacilityFeature | null;
  distanceUnit: 'mi' | 'km';
  flyTarget: { lng: number; lat: number; zoom: number; seq: number } | null;
  zoomCommand: { dir: 'in' | 'out'; seq: number } | null;
  mobileSheetState: MobileSheetState;
  onSelectFacility: (feature: FacilityFeature) => void;
}

const BASEMAP_URLS: Record<BasemapTheme, string> = {
  light: 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json',
  dark: 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
  voyager: 'https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json',
};

const EMPTY_FC: FeatureCollection = { type: 'FeatureCollection', features: [] };

const CRI_COLOR_EXPR: maplibregl.ExpressionSpecification = [
  'interpolate',
  ['linear'],
  ['get', 'cri'],
  18, '#B91C1C',
  36, '#D95F36',
  50, '#9A8A76',
  64, '#238275',
  80, '#0F6B5D',
];

const CLUSTER_CRI_COLOR_EXPR: maplibregl.ExpressionSpecification = [
  'interpolate',
  ['linear'],
  ['/', ['get', 'criSum'], ['get', 'point_count']],
  24, '#B91C1C',
  38, '#D95F36',
  50, '#9A8A76',
  62, '#238275',
  76, '#0F6B5D',
];

function createStyledEl<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  styleText: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  if (styleText) el.style.cssText = styleText;
  if (text !== undefined) el.textContent = text;
  return el;
}

export function MapCanvas({
  facilities,
  actions,
  impactLayers,
  mapMode,
  basemap,
  showActions,
  showWaterStress,
  showGridCorridors,
  userLocation,
  nearestList,
  selectedFacility,
  distanceUnit,
  flyTarget,
  zoomCommand,
  mobileSheetState,
  onSelectFacility,
}: MapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MLMap | null>(null);
  const popupRef = useRef<Popup | null>(null);
  const originMarkerRef = useRef<maplibregl.Marker | null>(null);
  const loadedStyleRef = useRef<BasemapTheme>(basemap);
  const styleReadyRef = useRef<boolean>(false);

  // Keep latest props available to event handlers without re-binding listeners
  const latestRef = useRef({
    facilities,
    actions,
    impactLayers,
    mapMode,
    basemap,
    showActions,
    showWaterStress,
    showGridCorridors,
    userLocation,
    nearestList,
    selectedFacility,
    distanceUnit,
    mobileSheetState,
    onSelectFacility,
  });
  useEffect(() => {
    latestRef.current = {
      facilities,
      actions,
      impactLayers,
      mapMode,
      basemap,
      showActions,
      showWaterStress,
      showGridCorridors,
      userLocation,
      nearestList,
      selectedFacility,
      distanceUnit,
      mobileSheetState,
      onSelectFacility,
    };
  });

  const getResponsivePadding = (sheetState: MobileSheetState) => {
    if (typeof window === 'undefined' || window.innerWidth > 860) {
      return { top: 0, bottom: 0, left: 0, right: 0 };
    }
    const vh = window.innerHeight || 740;
    const bottom =
      sheetState === 'peek'
        ? Math.min(132, Math.round(vh * 0.22))
        : Math.min(Math.round(vh * 0.48), vh - 220);
    return {
      top: 90,
      bottom: Math.max(80, bottom),
      left: 10,
      right: 10,
    };
  };

  // Lookup map by facility id for click resolution
  const facilityByIdRef = useRef<Map<string, FacilityFeature>>(new Map());
  useEffect(() => {
    const m = new Map<string, FacilityFeature>();
    for (const f of facilities.features) {
      m.set(f.properties.id, f);
    }
    facilityByIdRef.current = m;
  }, [facilities]);

  const installSourcesAndLayers = (map: MLMap) => {
    const state = latestRef.current;
    const isDark = state.basemap === 'dark';
    const strokeClr = isDark ? '#0D1218' : '#FFFFFF';
    const ringClr = isDark ? 'rgba(241, 244, 248, 0.32)' : 'rgba(20, 24, 31, 0.28)';

    // 0. Physical impact context overlays (Water Stress Basins & Grid Corridors)
    if (!map.getSource('impact-layers')) {
      map.addSource('impact-layers', {
        type: 'geojson',
        data: (state.impactLayers || EMPTY_FC) as unknown as FeatureCollection,
      });
    }

    if (!map.getLayer('impact-water-fill')) {
      map.addLayer({
        id: 'impact-water-fill',
        type: 'fill',
        source: 'impact-layers',
        filter: ['==', ['get', 'layer'], 'water_stress'],
        paint: {
          'fill-color': [
            'match',
            ['get', 'severity'],
            'extremely_high', '#0284C7',
            'high', '#0EA5E9',
            '#38BDF8',
          ],
          'fill-opacity': isDark ? 0.22 : 0.16,
        },
      });
    }
    if (!map.getLayer('impact-water-outline')) {
      map.addLayer({
        id: 'impact-water-outline',
        type: 'line',
        source: 'impact-layers',
        filter: ['==', ['get', 'layer'], 'water_stress'],
        paint: {
          'line-color': isDark ? '#38BDF8' : '#0369A1',
          'line-width': 1.4,
          'line-opacity': 0.72,
        },
      });
    }

    if (!map.getLayer('impact-grid-fill')) {
      map.addLayer({
        id: 'impact-grid-fill',
        type: 'fill',
        source: 'impact-layers',
        filter: ['==', ['get', 'layer'], 'grid_corridor'],
        paint: {
          'fill-color': '#D97706',
          'fill-opacity': isDark ? 0.16 : 0.11,
        },
      });
    }
    if (!map.getLayer('impact-grid-outline')) {
      map.addLayer({
        id: 'impact-grid-outline',
        type: 'line',
        source: 'impact-layers',
        filter: ['==', ['get', 'layer'], 'grid_corridor'],
        paint: {
          'line-color': isDark ? '#F59E0B' : '#B45309',
          'line-width': 1.8,
          'line-dasharray': [4, 2.5],
          'line-opacity': 0.85,
        },
      });
    }

    // 1. Clustered facility source (for Markers mode)
    if (!map.getSource('facilities-clustered')) {
      map.addSource('facilities-clustered', {
        type: 'geojson',
        data: state.facilities as unknown as FeatureCollection,
        cluster: true,
        clusterMaxZoom: 9,
        clusterRadius: 42,
        clusterProperties: {
          criSum: ['+', ['get', 'cri']],
        },
      });
    }

    // 2. Unclustered facility source (for Heat Maps + selected halo)
    if (!map.getSource('facilities-raw')) {
      map.addSource('facilities-raw', {
        type: 'geojson',
        data: state.facilities as unknown as FeatureCollection,
      });
    }

    // 3. Civic actions overlay source
    if (!map.getSource('civic-actions')) {
      map.addSource('civic-actions', {
        type: 'geojson',
        data: (state.actions || EMPTY_FC) as unknown as FeatureCollection,
      });
    }

    // 4. User distance rings & top-5 connectors
    if (!map.getSource('distance-rings')) {
      map.addSource('distance-rings', { type: 'geojson', data: EMPTY_FC });
    }
    if (!map.getSource('nearest-connectors')) {
      map.addSource('nearest-connectors', { type: 'geojson', data: EMPTY_FC });
    }

    // ---- HEAT MAP LAYERS (Resistance vs. Welcoming) ----
    if (!map.getLayer('heat-welcoming')) {
      map.addLayer({
        id: 'heat-welcoming',
        type: 'heatmap',
        source: 'facilities-raw',
        paint: {
          'heatmap-weight': ['interpolate', ['linear'], ['get', 'wWel'], 0, 0, 1, 1.35],
          'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 1.2, 0.72, 4, 1.15, 9, 2.2],
          'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 1.2, 16, 4, 28, 7, 38, 10, 48],
          'heatmap-opacity': 0.80,
          'heatmap-color': [
            'interpolate',
            ['linear'],
            ['heatmap-density'],
            0, 'rgba(15, 107, 93, 0)',
            0.16, 'rgba(56, 178, 160, 0.34)',
            0.40, 'rgba(35, 130, 117, 0.65)',
            0.70, 'rgba(15, 107, 93, 0.86)',
            1.0, 'rgba(6, 78, 66, 0.95)',
          ],
        },
      });
    }

    if (!map.getLayer('heat-resistance')) {
      map.addLayer({
        id: 'heat-resistance',
        type: 'heatmap',
        source: 'facilities-raw',
        paint: {
          'heatmap-weight': ['interpolate', ['linear'], ['get', 'wRes'], 0, 0, 1, 1.45],
          'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 1.2, 0.75, 4, 1.15, 9, 2.3],
          'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 1.2, 16, 4, 28, 7, 38, 10, 48],
          'heatmap-opacity': 0.82,
          'heatmap-color': [
            'interpolate',
            ['linear'],
            ['heatmap-density'],
            0, 'rgba(185, 28, 28, 0)',
            0.16, 'rgba(244, 152, 92, 0.36)',
            0.40, 'rgba(217, 95, 54, 0.66)',
            0.72, 'rgba(185, 28, 28, 0.88)',
            1.0, 'rgba(127, 29, 29, 0.96)',
          ],
        },
      });
    }

    if (!map.getLayer('heat-density')) {
      map.addLayer({
        id: 'heat-density',
        type: 'heatmap',
        source: 'facilities-raw',
        paint: {
          'heatmap-weight': 1,
          'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 1.2, 0.65, 4, 1.0, 9, 2.0],
          'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 1.2, 14, 4, 24, 7, 34, 10, 44],
          'heatmap-opacity': 0.82,
          'heatmap-color': [
            'interpolate',
            ['linear'],
            ['heatmap-density'],
            0, 'rgba(20, 24, 31, 0)',
            0.2, 'rgba(71, 85, 105, 0.35)',
            0.48, 'rgba(35, 130, 117, 0.65)',
            0.75, 'rgba(217, 95, 54, 0.85)',
            1.0, 'rgba(185, 28, 28, 0.95)',
          ],
        },
      });
    }

    // Subtle clickable facility points visible in heatmap mode when zoomed in
    if (!map.getLayer('heat-click-points')) {
      map.addLayer({
        id: 'heat-click-points',
        type: 'circle',
        source: 'facilities-raw',
        minzoom: 5.5,
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 5.5, 3, 10, 6],
          'circle-color': CRI_COLOR_EXPR,
          'circle-opacity': ['interpolate', ['linear'], ['zoom'], 5.5, 0.35, 8.5, 0.88],
          'circle-stroke-width': 1,
          'circle-stroke-color': strokeClr,
        },
      });
    }

    // ---- DISTANCE RINGS & CONNECTORS ----
    if (!map.getLayer('distance-rings-line')) {
      map.addLayer({
        id: 'distance-rings-line',
        type: 'line',
        source: 'distance-rings',
        paint: {
          'line-color': ringClr,
          'line-width': 1.25,
          'line-dasharray': [4, 4],
        },
      });
    }

    if (!map.getLayer('nearest-connectors-line')) {
      map.addLayer({
        id: 'nearest-connectors-line',
        type: 'line',
        source: 'nearest-connectors',
        paint: {
          'line-color': isDark ? 'rgba(241, 244, 248, 0.55)' : 'rgba(20, 24, 31, 0.45)',
          'line-width': 1.5,
          'line-dasharray': [2, 2],
        },
      });
    }

    // ---- CIVIC ACTIONS & MORATORIUMS OVERLAY ----
    if (!map.getLayer('civic-actions-layer')) {
      map.addLayer({
        id: 'civic-actions-layer',
        type: 'circle',
        source: 'civic-actions',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3.2, 8, 6.2, 12, 8.5],
          'circle-color': [
            'match',
            ['get', 'outcome'],
            'win', '#B91C1C',
            'loss', '#0F6B5D',
            'mixed', '#D97706',
            '#D95F36',
          ],
          'circle-opacity': 0.25,
          'circle-stroke-width': 1.6,
          'circle-stroke-color': [
            'match',
            ['get', 'outcome'],
            'win', '#B91C1C',
            'loss', '#0F6B5D',
            'mixed', '#D97706',
            '#D95F36',
          ],
        },
      });
    }

    // ---- CLUSTERED MARKER LAYERS ----
    if (!map.getLayer('facility-clusters')) {
      map.addLayer({
        id: 'facility-clusters',
        type: 'circle',
        source: 'facilities-clustered',
        filter: ['has', 'point_count'],
        paint: {
          'circle-color': CLUSTER_CRI_COLOR_EXPR,
          'circle-radius': ['step', ['get', 'point_count'], 15, 15, 20, 50, 25, 150, 31],
          'circle-opacity': 0.9,
          'circle-stroke-width': 2,
          'circle-stroke-color': strokeClr,
        },
      });
    }

    if (!map.getLayer('facility-cluster-count')) {
      map.addLayer({
        id: 'facility-cluster-count',
        type: 'symbol',
        source: 'facilities-clustered',
        filter: ['has', 'point_count'],
        layout: {
          'text-field': ['get', 'point_count_abbreviated'],
          'text-font': ['Open Sans Bold', 'Arial Unicode MS Bold'],
          'text-size': 11.5,
        },
        paint: {
          'text-color': '#FFFFFF',
        },
      });
    }

    if (!map.getLayer('facility-points')) {
      map.addLayer({
        id: 'facility-points',
        type: 'circle',
        source: 'facilities-clustered',
        filter: ['!', ['has', 'point_count']],
        paint: {
          'circle-radius': [
            'interpolate',
            ['linear'],
            ['zoom'],
            3, ['case', ['==', ['get', 'tp'], 'hyperscale'], 5.2, 3.8],
            8, ['case', ['==', ['get', 'tp'], 'hyperscale'], 8.5, 6.0],
            13, ['case', ['==', ['get', 'tp'], 'hyperscale'], 11.5, 8.2],
          ],
          'circle-color': CRI_COLOR_EXPR,
          'circle-stroke-width': 1.6,
          'circle-stroke-color': strokeClr,
          'circle-opacity': 0.95,
        },
      });
    }

    // Selected facility highlight halo
    if (!map.getLayer('facility-selected-halo')) {
      map.addLayer({
        id: 'facility-selected-halo',
        type: 'circle',
        source: 'facilities-raw',
        filter: ['==', ['get', 'id'], state.selectedFacility?.properties.id || '__none__'],
        paint: {
          'circle-radius': 16,
          'circle-color': 'transparent',
          'circle-stroke-width': 3,
          'circle-stroke-color': isDark ? '#F1F4F8' : '#14181F',
          'circle-opacity': 1,
        },
      });
    }

    syncLayerVisibility(
      map,
      state.mapMode,
      state.showActions,
      state.showWaterStress,
      state.showGridCorridors,
    );
    syncUserOverlays(map, state.userLocation, state.nearestList);
  };

  const syncLayerVisibility = (
    map: MLMap,
    mode: MapMode,
    actionsVisible: boolean,
    waterVisible: boolean,
    gridVisible: boolean,
  ) => {
    const setVis = (id: string, visible: boolean) => {
      if (map.getLayer(id)) {
        map.setLayoutProperty(id, 'visibility', visible ? 'visible' : 'none');
      }
    };
    const isMarkers = mode === 'markers';
    setVis('facility-clusters', isMarkers);
    setVis('facility-cluster-count', isMarkers);
    setVis('facility-points', isMarkers);

    setVis('heat-resistance', mode === 'heatmap_diverging' || mode === 'heatmap_resistance');
    setVis('heat-welcoming', mode === 'heatmap_diverging' || mode === 'heatmap_welcoming');
    setVis('heat-density', mode === 'heatmap_density');
    setVis('heat-click-points', !isMarkers);

    setVis('civic-actions-layer', actionsVisible);
    setVis('impact-water-fill', waterVisible);
    setVis('impact-water-outline', waterVisible);
    setVis('impact-grid-fill', gridVisible);
    setVis('impact-grid-outline', gridVisible);
  };

  const syncUserOverlays = (
    map: MLMap,
    origin: UserLocation | null,
    nearest: FacilityWithDistance[],
  ) => {
    const ringsSrc = map.getSource('distance-rings') as GeoJSONSource | undefined;
    const connSrc = map.getSource('nearest-connectors') as GeoJSONSource | undefined;

    if (origin) {
      ringsSrc?.setData(buildDistanceRingsGeoJSON(origin, [10, 25, 50]) as unknown as FeatureCollection);
      connSrc?.setData(buildConnectorLinesGeoJSON(origin, nearest, 5) as unknown as FeatureCollection);

      if (!originMarkerRef.current) {
        const el = document.createElement('div');
        el.style.width = '18px';
        el.style.height = '18px';
        el.style.borderRadius = '50%';
        el.style.background = '#14181F';
        el.style.border = '3px solid #FFFFFF';
        el.style.boxShadow = '0 2px 10px rgba(0,0,0,0.45)';
        originMarkerRef.current = new maplibregl.Marker({ element: el })
          .setLngLat([origin.lng, origin.lat])
          .addTo(map);
      } else {
        originMarkerRef.current.setLngLat([origin.lng, origin.lat]);
      }
    } else {
      ringsSrc?.setData(EMPTY_FC);
      connSrc?.setData(EMPTY_FC);
      if (originMarkerRef.current) {
        originMarkerRef.current.remove();
        originMarkerRef.current = null;
      }
    }
  };

  // Mount MapLibre instance once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const isMobileViewport = typeof window !== 'undefined' && window.innerWidth <= 860;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASEMAP_URLS[loadedStyleRef.current],
      center: isMobileViewport ? [-25, 26] : [-46, 20],
      zoom: isMobileViewport ? 0.72 : 1.32,
      minZoom: 0.55,
      maxZoom: 17,
      attributionControl: { compact: true },
    });

    if (isMobileViewport) {
      map.setPadding(getResponsivePadding(latestRef.current.mobileSheetState));
    }

    const popup = new maplibregl.Popup({
      closeButton: false,
      closeOnClick: false,
      offset: 12,
      maxWidth: '280px',
    });
    popupRef.current = popup;

    map.on('style.load', () => {
      styleReadyRef.current = true;
      installSourcesAndLayers(map);
    });

    // Click cluster -> expand
    map.on('click', 'facility-clusters', async (e: MapLayerMouseEvent) => {
      const features = map.queryRenderedFeatures(e.point, { layers: ['facility-clusters'] });
      const first = features[0];
      if (!first) return;
      const clusterId = first.properties?.cluster_id;
      const src = map.getSource('facilities-clustered') as GeoJSONSource | undefined;
      if (!src || clusterId == null) return;
      try {
        const zoom = await src.getClusterExpansionZoom(clusterId);
        const coords = (first.geometry as Point).coordinates as [number, number];
        map.easeTo({
          center: coords,
          zoom: Math.min(zoom + 0.5, 13),
          padding: getResponsivePadding(latestRef.current.mobileSheetState),
          duration: 480,
        });
      } catch {
        // Ignore transient cluster expansion error
      }
    });

    // Click individual facility (in either markers or heatmap mode)
    const handlePointClick = (e: MapLayerMouseEvent) => {
      const fid = e.features?.[0]?.properties?.id;
      if (!fid) return;
      const found = facilityByIdRef.current.get(String(fid));
      if (found) {
        latestRef.current.onSelectFacility(found);
      }
    };
    map.on('click', 'facility-points', handlePointClick);
    map.on('click', 'heat-click-points', handlePointClick);

    // Hover tooltip on facilities
    const handlePointEnter = (e: MapLayerMouseEvent) => {
      map.getCanvas().style.cursor = 'pointer';
      const feat = e.features?.[0];
      if (!feat) return;
      const props = feat.properties || {};
      const coords = (feat.geometry as Point).coordinates as [number, number];
      const rawCri = Number(props.cri ?? 50);
      const cri = Number.isFinite(rawCri) ? rawCri : 50;
      const tierKey = String(props.tier || 'mixed') as keyof typeof CRI_LABELS;
      const statusKey = String(props.st || 'operating') as keyof typeof STATUS_LABELS;
      const color = getCriColor(cri);

      const locLine =
        props.cc === 'US'
          ? [props.city, props.state].filter(Boolean).join(', ')
          : [props.city, props.cname || props.cc].filter(Boolean).join(', ');

      const root = document.createElement('div');
      root.appendChild(
        createStyledEl(
          'div',
          'font-weight:700;font-size:13px;line-height:1.25;margin-bottom:3px;',
          String(props.name || 'Data Center'),
        ),
      );
      const subText = `${String(props.op || '')}${locLine ? ` · ${locLine}` : ''}`;
      root.appendChild(createStyledEl('div', 'font-size:11.5px;opacity:0.78;margin-bottom:6px;', subText));

      const criRow = createStyledEl('div', 'display:flex;align-items:center;justify-content:space-between;gap:8px;');
      const criBadge = createStyledEl(
        'span',
        'display:inline-flex;align-items:center;gap:5px;font-family:var(--font-mono);font-size:11.5px;font-weight:700;',
      );
      criBadge.style.color = color;
      const dot = createStyledEl('span', 'width:7px;height:7px;border-radius:50%;display:inline-block;');
      dot.style.backgroundColor = color;
      criBadge.appendChild(dot);
      criBadge.appendChild(document.createTextNode(`CRI ${cri.toFixed(0)} · ${CRI_LABELS[tierKey] || ''}`));
      criRow.appendChild(criBadge);
      root.appendChild(criRow);

      const mwValue = props.mw !== undefined && props.mw !== null && props.mw !== '' ? Number(props.mw) : Number.NaN;
      const statusText = `${STATUS_LABELS[statusKey] || 'Operating'}${
        Number.isFinite(mwValue) && mwValue > 0 ? ` · ${mwValue.toLocaleString()} MW` : ''
      }`;
      root.appendChild(createStyledEl('div', 'margin-top:3px;font-size:11px;opacity:0.7;', statusText));

      const loc = latestRef.current.userLocation;
      if (loc) {
        const d = haversineMiles(loc.lat, loc.lng, coords[1], coords[0]);
        root.appendChild(
          createStyledEl(
            'div',
            'margin-top:4px;font-family:var(--font-mono);font-size:11px;opacity:0.85;',
            `${formatDistance(d, latestRef.current.distanceUnit)} from your address`,
          ),
        );
      }

      popup.setLngLat(coords).setDOMContent(root).addTo(map);
    };

    const handlePointLeave = () => {
      map.getCanvas().style.cursor = '';
      popup.remove();
    };

    map.on('mouseenter', 'facility-points', handlePointEnter);
    map.on('mouseleave', 'facility-points', handlePointLeave);
    map.on('mouseenter', 'heat-click-points', handlePointEnter);
    map.on('mouseleave', 'heat-click-points', handlePointLeave);

    map.on('mouseenter', 'facility-clusters', () => {
      map.getCanvas().style.cursor = 'pointer';
    });
    map.on('mouseleave', 'facility-clusters', () => {
      map.getCanvas().style.cursor = '';
    });

    // Hover tooltip on civic actions overlay
    map.on('mouseenter', 'civic-actions-layer', (e: MapLayerMouseEvent) => {
      map.getCanvas().style.cursor = 'pointer';
      const feat = e.features?.[0];
      if (!feat) return;
      const p = feat.properties || {};
      const coords = (feat.geometry as Point).coordinates as [number, number];

      const root = document.createElement('div');
      root.appendChild(
        createStyledEl(
          'div',
          'font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:#B91C1C;margin-bottom:2px;',
          `Civic Action · ${String(p.primary_type || '').replaceAll('_', ' ')}`,
        ),
      );
      root.appendChild(
        createStyledEl(
          'div',
          'font-weight:700;font-size:12.5px;',
          `${String(p.jurisdiction || '')}, ${String(p.state || '')}`,
        ),
      );
      const outcomeRow = createStyledEl('div', 'font-size:11.5px;opacity:0.8;margin-top:3px;');
      outcomeRow.appendChild(document.createTextNode('Outcome: '));
      outcomeRow.appendChild(createStyledEl('strong', '', String(p.outcome || 'pending')));
      if (p.date) {
        outcomeRow.appendChild(document.createTextNode(` · ${String(p.date)}`));
      }
      root.appendChild(outcomeRow);

      popup.setLngLat(coords).setDOMContent(root).addTo(map);
    });
    map.on('mouseleave', 'civic-actions-layer', handlePointLeave);

    // Hover tooltips on Water Stress Basins & Grid Bottleneck Corridors
    const handleImpactHover = (e: MapLayerMouseEvent) => {
      const feat = e.features?.[0];
      if (!feat) return;
      // Don't overwrite tooltip if user is hovering directly over a facility point
      const topPts = map.queryRenderedFeatures(e.point, {
        layers: ['facility-points', 'facility-clusters', 'civic-actions-layer'].filter((id) =>
          Boolean(map.getLayer(id)),
        ),
      });
      if (topPts.length > 0) return;

      const p = feat.properties || {};
      const isWater = p.layer === 'water_stress';
      const accent = isWater ? '#0284C7' : '#B45309';
      const badge = isWater ? 'Water Stress Basin (WRI Aqueduct)' : `Grid Bottleneck · ${String(p.operator || 'ISO/Grid')}`;

      const root = document.createElement('div');
      const badgeEl = createStyledEl(
        'div',
        'font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;margin-bottom:2px;',
        badge,
      );
      badgeEl.style.color = accent;
      root.appendChild(badgeEl);
      root.appendChild(createStyledEl('div', 'font-weight:700;font-size:12.5px;margin-bottom:3px;', String(p.name || '')));
      const sevEl = createStyledEl(
        'div',
        'font-family:var(--font-mono);font-size:11px;font-weight:600;margin-bottom:4px;',
        String(p.severity_label || ''),
      );
      sevEl.style.color = accent;
      root.appendChild(sevEl);
      root.appendChild(createStyledEl('div', 'font-size:11.5px;opacity:0.82;line-height:1.4;', String(p.detail || '')));

      popup.setLngLat(e.lngLat).setDOMContent(root).addTo(map);
    };

    map.on('mousemove', 'impact-water-fill', handleImpactHover);
    map.on('mouseleave', 'impact-water-fill', handlePointLeave);
    map.on('mousemove', 'impact-grid-fill', handleImpactHover);
    map.on('mouseleave', 'impact-grid-fill', handlePointLeave);

    mapRef.current = map;

    return () => {
      styleReadyRef.current = false;
      originMarkerRef.current?.remove();
      originMarkerRef.current = null;
      popup.remove();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Switch basemap style cleanly
  useEffect(() => {
    const map = mapRef.current;
    if (!map || loadedStyleRef.current === basemap) return;
    loadedStyleRef.current = basemap;
    styleReadyRef.current = false;
    map.setStyle(BASEMAP_URLS[basemap]);
  }, [basemap]);

  // Update GeoJSON sources when data loads or filters change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) return;
    (map.getSource('facilities-clustered') as GeoJSONSource | undefined)?.setData(
      facilities as unknown as FeatureCollection,
    );
    (map.getSource('facilities-raw') as GeoJSONSource | undefined)?.setData(
      facilities as unknown as FeatureCollection,
    );
  }, [facilities]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current || !actions) return;
    (map.getSource('civic-actions') as GeoJSONSource | undefined)?.setData(
      actions as unknown as FeatureCollection,
    );
  }, [actions]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current || !impactLayers) return;
    (map.getSource('impact-layers') as GeoJSONSource | undefined)?.setData(
      impactLayers as unknown as FeatureCollection,
    );
  }, [impactLayers]);

  // Update layer visibility when mapMode or overlay toggles change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) return;
    syncLayerVisibility(map, mapMode, showActions, showWaterStress, showGridCorridors);
  }, [mapMode, showActions, showWaterStress, showGridCorridors]);

  // Update user origin rings & connectors
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) return;
    syncUserOverlays(map, userLocation, nearestList);
  }, [userLocation, nearestList]);

  // Update selected facility halo
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current || !map.getLayer('facility-selected-halo')) return;
    map.setFilter('facility-selected-halo', [
      '==',
      ['get', 'id'],
      selectedFacility?.properties.id || '__none__',
    ]);
  }, [selectedFacility]);

  // Smooth flyTo when user searches address, selects state, or clicks facility
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !flyTarget) return;
    map.flyTo({
      center: [flyTarget.lng, flyTarget.lat],
      zoom: flyTarget.zoom,
      padding: getResponsivePadding(latestRef.current.mobileSheetState),
      duration: 900,
      essential: true,
    });
  }, [flyTarget]);

  // Smoothly update mobile map padding when sheet switches between peek and half
  useEffect(() => {
    const map = mapRef.current;
    if (!map || typeof window === 'undefined' || window.innerWidth > 860) return;
    if (mobileSheetState === 'full') return;
    map.easeTo({
      padding: getResponsivePadding(mobileSheetState),
      duration: 240,
    });
  }, [mobileSheetState]);

  // Smooth zoom in / zoom out from editorial navigation dock or keyboard shortcuts
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !zoomCommand) return;
    if (zoomCommand.dir === 'in') {
      map.zoomIn({ duration: 280 });
    } else {
      map.zoomOut({ duration: 280 });
    }
  }, [zoomCommand]);

  return <div ref={containerRef} className="map-viewport" id="atlas-map-canvas" />;
}
