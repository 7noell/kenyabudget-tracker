// service-worker.js
// A minimal service worker. Its main job here is simply to EXIST with a
// 'fetch' handler, which is one of the technical requirements browsers
// check before they consider a site "installable" as an app.
// As a bonus, it caches static assets (CSS/JS/icons) so they load instantly
// on repeat visits, and won't hard-fail if the network briefly drops.

const CACHE_NAME = "kenyabudget-static-v1";
const STATIC_ASSETS = [
    "/static/css/style.css",
    "/static/js/theme.js",
    "/static/icons/icon-192.png",
    "/static/icons/icon-512.png",
];

// On install: pre-cache the core static files.
self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS))
    );
    self.skipWaiting();
});

// On activate: clean up any old cache versions.
self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((keys) =>
            Promise.all(
                keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
            )
        )
    );
    self.clients.claim();
});

// On fetch: for static assets, serve from cache first (fast, works offline).
// For everything else (your actual pages/data), always go to the network —
// this is a budget app, you want live numbers, not a stale cached dashboard.
self.addEventListener("fetch", (event) => {
    const url = new URL(event.request.url);

    if (url.pathname.startsWith("/static/")) {
        event.respondWith(
            caches.match(event.request).then((cached) => cached || fetch(event.request))
        );
    }
    // Non-static requests (pages, form submits) fall through to normal
    // network behavior untouched.
});
