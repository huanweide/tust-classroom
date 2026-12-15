const CACHE = "tust-v4";
const ASSETS = ["./", "./index.html", "./manifest.json"];

// Install: cache shell assets
self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ASSETS)));
});

// Activate: clean old caches, take over immediately
self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// Network-first with cache fallback: online users always get fresh page/data,
// offline users still get the last cached copy.
async function networkFirst(request) {
  const cache = await caches.open(CACHE);
  try {
    const resp = await fetch(request);
    if (resp && resp.ok) cache.put(request, resp.clone());
    return resp;
  } catch (e) {
    const cached = await cache.match(request);
    if (cached) return cached;
    throw e;
  }
}

// Cache-first for static assets (manifest/icons/etc.)
async function cacheFirst(request) {
  const cache = await caches.open(CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;
  const resp = await fetch(request);
  if (resp && resp.ok) cache.put(request, resp.clone());
  return resp;
}

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin) return;

  // HTML: always try network first so a new deploy shows up immediately.
  if (e.request.destination === "document" || url.pathname.endsWith(".html")) {
    e.respondWith(networkFirst(e.request));
    return;
  }

  // Data JSON: network-first, fallback to cache when offline.
  if (url.pathname.includes("/data/")) {
    e.respondWith(networkFirst(e.request));
    return;
  }

  // Everything else same-origin: cache-first.
  e.respondWith(cacheFirst(e.request));
});
