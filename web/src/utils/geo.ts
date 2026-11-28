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
    return km < 10 ? `${km.toFixed(1)} km` : `${Math.round(km)} km`;
  }
  if (miles < 0.2) return `${Math.round(miles * 5280)} ft`;
  return miles < 10 ? `${miles.toFixed(1)} mi` : `${Math.round(miles)} mi`;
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

/** Generate GeoJSON circle polygon for visual distance rings (e.g. 10, 25, 50 miles). */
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
  { label: 'Dallas, TX', short: 'Dallas, TX', lat: 32.7767, lng: -96.797 },
  { label: 'Columbus, OH', short: 'Columbus, OH', lat: 39.9612, lng: -82.9988 },
  { label: 'Atlanta, GA', short: 'Atlanta, GA', lat: 33.749, lng: -84.388 },
  { label: 'Phoenix, AZ', short: 'Phoenix, AZ', lat: 33.4484, lng: -112.074 },
  { label: 'Cheyenne, WY', short: 'Cheyenne, WY', lat: 41.14, lng: -104.8202 },
  { label: 'Memphis, TN', short: 'Memphis, TN', lat: 35.1495, lng: -90.049 },
  { label: 'Council Bluffs, IA', short: 'Council Bluffs, IA', lat: 41.2619, lng: -95.8608 },
];

/** Geocode any U.S. street address, city, or ZIP via Nominatim with Photon fallback. */
export async function geocodeUSAddress(query: string): Promise<UserLocation | null> {
  const trimmed = query.trim();
  if (!trimmed) return null;

  // Allow direct "lat, lng" input
  const coordMatch = trimmed.match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (coordMatch) {
    const lat = parseFloat(coordMatch[1]);
    const lng = parseFloat(coordMatch[2]);
    if (lat >= 18 && lat <= 72 && lng >= -180 && lng <= -65) {
      return { lat, lng, label: `${lat.toFixed(4)}, ${lng.toFixed(4)}` };
    }
  }

  // Check instant local presets first for exact matches
  const lower = trimmed.toLowerCase();
  const preset = PRESET_HUBS.find(
    (p) => p.short.toLowerCase() === lower || p.label.toLowerCase() === lower,
  );
  if (preset) {
    return { lat: preset.lat, lng: preset.lng, label: preset.label };
  }

  // Primary: OpenStreetMap Nominatim (CORS-enabled, supports street addresses + ZIP + cities)
  try {
    const url = `https://nominatim.openstreetmap.org/search?format=json&countrycodes=us&limit=1&addressdetails=1&q=${encodeURIComponent(trimmed)}`;
    const res = await fetch(url, {
      headers: { Accept: 'application/json' },
    });
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data) && data.length > 0) {
        const hit = data[0];
        const parts = (hit.display_name || trimmed).split(',').map((s: string) => s.trim());
        const shortLabel = parts.slice(0, 3).join(', ');
        return {
          lat: parseFloat(hit.lat),
          lng: parseFloat(hit.lon),
          label: shortLabel || trimmed,
        };
      }
    }
  } catch {
    // Fall through to Photon
  }

  // Fallback: Photon geocoder (OSM-based, CORS-enabled)
  try {
    const url = `https://photon.komoot.io/api/?q=${encodeURIComponent(`${trimmed}, USA`)}&limit=3`;
    const res = await fetch(url);
    if (res.ok) {
      const data = await res.json();
      const usHit = (data.features || []).find(
        (f: { properties?: { countrycode?: string } }) =>
          (f.properties?.countrycode || '').toUpperCase() === 'US',
      );
      if (usHit?.geometry?.coordinates) {
        const [lng, lat] = usHit.geometry.coordinates;
        const p = usHit.properties || {};
        const label = [p.name, p.city || p.county, p.state].filter(Boolean).join(', ') || trimmed;
        return { lat, lng, label };
      }
    }
  } catch {
    // Fall through
  }

  return null;
}
