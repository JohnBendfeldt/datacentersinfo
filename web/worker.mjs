/**
 * Cloudflare Worker entrypoint for datacentersinfo.com.
 *
 * Enforces canonical HTTPS apex redirects (www -> apex, http -> https),
 * prevents preview *.workers.dev deployments from being indexed,
 * preserves strict OWASP security headers on asset responses served via
 * the ASSETS binding, and optionally injects the Cloudflare Web Analytics
 * beacon on canonical 200 GET HTML responses when CF_WEB_ANALYTICS_TOKEN
 * is configured.
 */

const CANONICAL_HOST = 'datacentersinfo.com';
const REDIRECT_HOSTS = new Set(['www.datacentersinfo.com']);
const ANALYTICS_TOKEN_RE = /^[a-zA-Z0-9_-]{8,128}$/;
const BEACON_SCRIPT_URL = 'https://static.cloudflareinsights.com/beacon.min.js';
const BEACON_MATCH = 'cloudflareinsights.com/beacon.min.js';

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

/**
 * @param {{ CF_WEB_ANALYTICS_TOKEN?: string }} env
 * @returns {string}
 */
function getAnalyticsToken(env) {
  const raw = env?.CF_WEB_ANALYTICS_TOKEN;
  if (typeof raw !== 'string') return '';
  const trimmed = raw.trim();
  return ANALYTICS_TOKEN_RE.test(trimmed) ? trimmed : '';
}

/**
 * @param {string} token
 * @returns {string}
 */
function buildBeaconScript(token) {
  return `<script defer src="${BEACON_SCRIPT_URL}" data-cf-beacon='${JSON.stringify({ token })}'></script>`;
}

/**
 * @param {Request} request
 * @param {Response} response
 * @param {string} hostname
 * @param {string} token
 * @returns {boolean}
 */
function shouldInjectAnalytics(request, response, hostname, token) {
  if (!token) return false;
  if (hostname !== CANONICAL_HOST) return false;
  if (request.method !== 'GET') return false;
  if (response.status !== 200) return false;
  return /^text\/html\b/i.test(response.headers.get('Content-Type') || '');
}

/**
 * @param {Response} response
 * @param {string} token
 * @returns {Promise<Response>}
 */
async function injectAnalyticsBeacon(response, token) {
  const snippet = buildBeaconScript(token);

  if (typeof globalThis.HTMLRewriter === 'function') {
    let alreadyPresent = false;
    let injected = false;
    return new globalThis.HTMLRewriter()
      .on('script[src]', {
        element(el) {
          const src = el.getAttribute('src') || '';
          if (src.includes(BEACON_MATCH)) {
            alreadyPresent = true;
          }
        },
      })
      .on('body', {
        element(el) {
          if (typeof el.onEndTag === 'function') {
            el.onEndTag((endTag) => {
              if (!injected && !alreadyPresent) {
                injected = true;
                endTag.before(snippet, { html: true });
              }
            });
          } else if (!injected && !alreadyPresent) {
            injected = true;
            el.append(snippet, { html: true });
          }
        },
      })
      .transform(response);
  }

  const body = await response.text();
  if (body.includes(BEACON_MATCH)) {
    return new Response(body, {
      status: response.status,
      statusText: response.statusText,
      headers: new Headers(response.headers),
    });
  }

  const closingBodyRe = /<\/body>(?![\s\S]*<\/body>)/i;
  const updated = closingBodyRe.test(body)
    ? body.replace(closingBodyRe, `${snippet}</body>`)
    : `${body}${snippet}`;

  const headers = new Headers(response.headers);
  headers.delete('content-length');
  headers.delete('content-encoding');
  return new Response(updated, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

export default {
  /**
   * @param {Request} request
   * @param {{ ASSETS: { fetch: (req: Request) => Promise<Response> }, CF_WEB_ANALYTICS_TOKEN?: string }} env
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

    const analyticsToken = getAnalyticsToken(env);
    if (shouldInjectAnalytics(request, response, hostname, analyticsToken)) {
      return injectAnalyticsBeacon(response, analyticsToken);
    }

    return response;
  },
};
