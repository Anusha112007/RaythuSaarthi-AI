/* RythuSaaradhi AI — Minimal Static-Asset-Only Service Worker
 * Strictly bypasses all API, WebSocket, auth, upload, private-doc, audio, and non-GET requests.
 * Never caches sensitive user data or interferes with live auctions/conferences.
 */
const CACHE_NAME = 'rythusaaradhi-static-v1';
const PRECACHE_URLS = [
  '/manifest.webmanifest',
  '/favicon.svg',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/icon-maskable-512.png',
  '/icons/apple-touch-icon.png',
];

const BYPASS_PREFIXES = ['/api/', '/ws/', '/uploads/', '/private_uploads/', '/health', '/docs', '/openapi.json'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  // Only handle same-origin requests; never intercept LiveKit, Gemini, Sarvam, or CDN APIs.
  if (url.origin !== self.location.origin) return;

  // Never cache dynamic backend endpoints, auth data, private documents, or audio range streams.
  if (BYPASS_PREFIXES.some((p) => url.pathname.startsWith(p))) return;
  if (req.headers.has('authorization') || req.headers.has('range')) return;

  // Only handle same-origin static assets & icons; never intercept API, auth, WS, or SPA navigations.
  if (req.mode === 'navigate') return;

  const isStaticAsset =
    url.pathname.startsWith('/assets/') ||
    url.pathname.startsWith('/icons/') ||
    url.pathname === '/favicon.svg' ||
    url.pathname === '/manifest.webmanifest';

  if (!isStaticAsset) return;

  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.status === 200 && res.type === 'basic') {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
        }
        return res;
      })
      .catch(() => caches.match(req))
  );
});
