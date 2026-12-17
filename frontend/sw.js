const CACHE_NAME = "ai-opportunity-radar-v18";
const STATIC_ASSETS = [
  "./",
  "./index.html",
  "./buyer.html",
  "./css/index.css",
  "./css/buyer.css",
  "./js/api.js",
  "./js/app.js",
  "./js/buyer.js",
  "./data/beachhead_patrol.json",
  "./data/buyer_preview.json",
  "./data/omnichannel_packages.json",
  "./data/acquisition_kit.json",
  "./manifest.webmanifest",
  "./icons/icon-192.png",
  "./icons/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  // Network-first for API and JSON report data so user always gets freshest report when online,
  // with safe cache fallback (never resolving undefined) for offline reading on mobile!
  if (url.pathname.includes("/api/") || url.pathname.endsWith(".json")) {
    event.respondWith(
      fetch(request)
        .then(async (resp) => {
          if (resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
            return resp;
          }
          const cached = await caches.match(request);
          return cached || resp;
        })
        .catch(async () => {
          const cached = await caches.match(request);
          return (
            cached ||
            new Response("{}", {
              status: 503,
              headers: { "Content-Type": "application/json" },
            })
          );
        })
    );
    return;
  }

  // Stale-while-revalidate for static assets
  event.respondWith(
    caches.match(request).then((cached) => {
      const fetched = fetch(request)
        .then((resp) => {
          if (resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          }
          return resp;
        })
        .catch(() => cached);
      return cached || fetched;
    })
  );
});
