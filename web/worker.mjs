/**
 * Cloudflare Worker entrypoint for datacentersinfo.com.
 *
 * Enforces canonical HTTPS apex redirects (www -> apex, http -> https),
 * prevents preview *.workers.dev deployments from being indexed, and
 * preserves strict OWASP security headers on asset responses served via
 * the ASSETS binding.
 */

const CANONICAL_HOST = 'datacentersinfo.com';
const REDIRECT_HOSTS = new Set(['www.datacentersinfo.com']);

const SECURITY_HEADERS = {
  'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'camera=(), microphone=(), payment=(), usb=(), geolocation=(self)',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Resource-Policy': 'same-origin',
  'Content-Security-Policy':
    "default-src 'self'; script-src 'self' https://static.cloudflareinsights.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data: blob: https://basemaps.cartocdn.com https://*.basemaps.cartocdn.com; connect-src 'self' https://basemaps.cartocdn.com https://*.basemaps.cartocdn.com https://nominatim.openstreetmap.org https://photon.komoot.io https://cloudflareinsights.com; worker-src 'self' blob:; child-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests",
};

export default {
  /**
   * @param {Request} request
   * @param {{ ASSETS: { fetch: (req: Request) => Promise<Response> } }} env
   * @returns {Promise<Response>}
   */
  async fetch(request, env) {
    const url = new URL(request.url);
    const hostname = url.hostname.toLowerCase();

    if (
      REDIRECT_HOSTS.has(hostname) ||
      (hostname === CANONICAL_HOST && url.protocol === 'http:')
    ) {
      const target = new URL(request.url);
      target.protocol = 'https:';
      target.hostname = CANONICAL_HOST;
      target.port = '';
      target.pathname = target.pathname.replace(/^\/+/, '/');
      return new Response(null, {
        status: 301,
        headers: {
          Location: target.toString(),
          'Cache-Control': 'public, max-age=86400',
          'Strict-Transport-Security': SECURITY_HEADERS['Strict-Transport-Security'],
        },
      });
    }

    const assetResponse = await env.ASSETS.fetch(request);
    const response = new Response(assetResponse.body, assetResponse);

    for (const [key, value] of Object.entries(SECURITY_HEADERS)) {
      response.headers.set(key, value);
    }

    if (url.pathname === '/og-card.png') {
      response.headers.set('Cross-Origin-Resource-Policy', 'cross-origin');
      response.headers.set('Cache-Control', 'public, max-age=86400');
    } else if (url.pathname === '/sitemap.xml') {
      response.headers.set('Content-Type', 'application/xml; charset=utf-8');
      response.headers.set('Cache-Control', 'public, max-age=3600');
    } else if (url.pathname === '/robots.txt' || url.pathname === '/llms.txt') {
      response.headers.set('Content-Type', 'text/plain; charset=utf-8');
      response.headers.set('Cache-Control', 'public, max-age=3600');
    }

    if (hostname.endsWith('.workers.dev')) {
      response.headers.set('X-Robots-Tag', 'noindex, nofollow');
    }

    return response;
  },
};
