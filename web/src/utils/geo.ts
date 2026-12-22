import type { FacilityFeature, FacilityWithDistance, UserLocation } from '../types';

const EARTH_RADIUS_MILES = 3958.7613;

export function haversineMiles(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * EARTH_RADIUS_MILES * Math.asin(Math.min(1, Math.sqrt(a)));
}

export function formatDistance(miles: number, unit: 'mi' | 'km' = 'mi'): string {
  if (unit === 'km') {
    const km = miles * 1.60934;
    if (km < 0.3) return `${Math.round(km * 1000)} m`;
    return km < 10 ? `${km.toFixed(1)} km` : `${Math.round(km).toLocaleString()} km`;
  }
  if (miles < 0.2) return `${Math.round(miles * 5280)} ft`;
  return miles < 10 ? `${miles.toFixed(1)} mi` : `${Math.round(miles).toLocaleString()} mi`;
}

export function rankNearestFacilities(
  features: FacilityFeature[],
  origin: UserLocation,
  maxRadiusMiles?: number,
): FacilityWithDistance[] {
  const scored: FacilityWithDistance[] = [];
  for (const feature of features) {
    const [lng, lat] = feature.geometry.coordinates;
    const distanceMiles = haversineMiles(origin.lat, origin.lng, lat, lng);
    if (maxRadiusMiles && maxRadiusMiles > 0 && distanceMiles > maxRadiusMiles) {
      continue;
    }
    scored.push({ feature, distanceMiles });
  }
  scored.sort((a, b) => a.distanceMiles - b.distanceMiles);
  return scored;
}

/** Generate GeoJSON circle rings for visual distance context (e.g. 10, 25, 50 miles). */
export function buildDistanceRingsGeoJSON(origin: UserLocation, radiiMiles: number[]) {
  const features = radiiMiles.map((miles) => {
    const coords: [number, number][] = [];
    const steps = 72;
    const latRad = (origin.lat * Math.PI) / 180;
    const dLat = miles / 69.0;
    const dLng = miles / (69.0 * Math.max(0.15, Math.cos(latRad)));
    for (let i = 0; i <= steps; i++) {
      const theta = (i / steps) * 2 * Math.PI;
      coords.push([origin.lng + dLng * Math.cos(theta), origin.lat + dLat * Math.sin(theta)]);
    }
    return {
      type: 'Feature' as const,
      properties: { radius: miles, label: `${miles} mi` },
      geometry: { type: 'LineString' as const, coordinates: coords },
    };
  });
  return { type: 'FeatureCollection' as const, features };
}

export function buildConnectorLinesGeoJSON(
  origin: UserLocation,
  nearest: FacilityWithDistance[],
  maxLines = 5,
) {
  return {
    type: 'FeatureCollection' as const,
    features: nearest.slice(0, maxLines).map((item, idx) => ({
      type: 'Feature' as const,
      properties: {
        rank: idx + 1,
        cri: item.feature.properties.cri,
        distance: formatDistance(item.distanceMiles),
      },
      geometry: {
        type: 'LineString' as const,
        coordinates: [
          [origin.lng, origin.lat],
          item.feature.geometry.coordinates,
        ],
      },
    })),
  };
}

export interface PresetHub {
  label: string;
  short: string;
  lat: number;
  lng: number;
}

export const PRESET_HUBS: PresetHub[] = [
  { label: 'Ashburn, VA (Data Center Alley)', short: 'Ashburn, VA', lat: 39.0438, lng: -77.4874 },
  { label: 'Dublin, Ireland', short: 'Dublin, IE', lat: 53.3498, lng: -6.2603 },
  { label: 'Frankfurt, Germany', short: 'Frankfurt, DE', lat: 50.1109, lng: 8.6821 },
  { label: 'London, United Kingdom', short: 'London, UK', lat: 51.5074, lng: -0.1278 },
  { label: 'Singapore', short: 'Singapore', lat: 1.3521, lng: 103.8198 },
  { label: 'Tokyo, Japan', short: 'Tokyo, JP', lat: 35.6762, lng: 139.6503 },
  { label: 'Dallas, TX', short: 'Dallas, TX', lat: 32.7767, lng: -96.797 },
  { label: 'São Paulo, Brazil', short: 'São Paulo, BR', lat: -23.5505, lng: -46.6333 },
  { label: 'Sydney, Australia', short: 'Sydney, AU', lat: -33.8688, lng: 151.2093 },
  { label: 'Abu Dhabi, UAE', short: 'Abu Dhabi, AE', lat: 24.4539, lng: 54.3773 },
];

export interface RegionCamera {
  id: string;
  label: string;
  lng: number;
  lat: number;
  zoom: number;
  mobileLng?: number;
  mobileLat?: number;
  mobileZoom?: number;
}

export const REGION_CAMERAS: RegionCamera[] = [
  { id: 'world', label: 'World', lng: -46, lat: 20, zoom: 1.32, mobileLng: -25, mobileLat: 26, mobileZoom: 0.72 },
  { id: 'na', label: 'N. America', lng: -108.0, lat: 43.0, zoom: 3.05, mobileLng: -96.0, mobileLat: 42.5, mobileZoom: 1.95 },
  { id: 'europe', label: 'Europe', lng: 4.0, lat: 50.2, zoom: 3.8, mobileLng: 8.5, mobileLat: 50.0, mobileZoom: 2.7 },
  { id: 'apac', label: 'APAC', lng: 108.0, lat: 12.0, zoom: 2.6, mobileLng: 114.0, mobileLat: 14.0, mobileZoom: 1.65 },
  { id: 'latam', label: 'LATAM', lng: -72.0, lat: -14.0, zoom: 2.5, mobileLng: -62.0, mobileLat: -14.0, mobileZoom: 1.65 },
  { id: 'mea', label: 'MEA', lng: 16.0, lat: 8.0, zoom: 2.3, mobileLng: 26.0, mobileLat: 4.0, mobileZoom: 1.55 },
];

function isValidLatLng(lat: number, lon: number): boolean {
  return Number.isFinite(lat) && Number.isFinite(lon) && lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180;
}

/** Geocode any worldwide street address, city, or postal code via Nominatim with Photon fallback. */
export async function geocodeAddress(query: string): Promise<UserLocation | null> {
  const trimmed = query.trim();
  if (!trimmed) return null;

  // Direct "lat, lng" coordinate input
  const coordMatch = trimmed.match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (coordMatch) {
    const lat = parseFloat(coordMatch[1]);
    const lng = parseFloat(coordMatch[2]);
    if (isValidLatLng(lat, lng)) {
      return { lat, lng, label: `${lat.toFixed(4)}, ${lng.toFixed(4)}` };
    }
  }

  // Instant match for preset global hubs
  const lower = trimmed.toLowerCase();
  const preset = PRESET_HUBS.find(
    (p) => p.short.toLowerCase() === lower || p.label.toLowerCase() === lower,
  );
  if (preset) {
    return { lat: preset.lat, lng: preset.lng, label: preset.label };
  }

  // Primary: OpenStreetMap Nominatim (global, CORS-enabled)
  try {
    const url = `https://nominatim.openstreetmap.org/search?format=json&limit=1&addressdetails=1&q=${encodeURIComponent(trimmed)}`;
    const res = await fetch(url, { headers: { Accept: 'application/json' } });
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data) && data.length > 0) {
        const hit = data[0];
        const lat = Number(hit?.lat);
        const lon = Number(hit?.lon);
        if (isValidLatLng(lat, lon)) {
          const parts = String(hit.display_name || trimmed).split(',').map((s: string) => s.trim());
          const shortLabel =
            parts.length > 3 ? `${parts[0]}, ${parts[1]}, ${parts[parts.length - 1]}` : parts.join(', ');
          return {
            lat,
            lng: lon,
            label: shortLabel || trimmed,
          };
        }
      }
    }
  } catch {
    // Fall through to Photon
  }

  // Fallback: Photon global geocoder
  try {
    const url = `https://photon.komoot.io/api/?q=${encodeURIComponent(trimmed)}&limit=1`;
    const res = await fetch(url);
    if (res.ok) {
      const data = await res.json();
      const hit = (data.features || [])[0];
      if (Array.isArray(hit?.geometry?.coordinates) && hit.geometry.coordinates.length >= 2) {
        const lon = Number(hit.geometry.coordinates[0]);
        const lat = Number(hit.geometry.coordinates[1]);
        if (isValidLatLng(lat, lon)) {
          const p = hit.properties || {};
          const label = [p.name, p.city || p.state, p.country].filter(Boolean).join(', ') || trimmed;
          return { lat, lng: lon, label };
        }
      }
    }
  } catch {
    // Fall through
  }

  return null;
}
