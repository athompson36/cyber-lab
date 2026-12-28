const CACHE = "lab-v9";
const PRECACHE = [
  "/",
  "/static/css/style.css",
  "/static/css/partials/base.css",
  "/static/css/partials/controls.css",
  "/static/css/partials/phone.css",
  "/static/css/partials/rooms.css",
  "/static/fonts/inter-latin.woff2",
  "/static/vendor/three/three.min.js",
  "/static/vendor/three/OrbitControls.js",
  "/static/js/app.js",
  "/static/js/modules/add_board.js",
  "/static/js/modules/ask.js",
  "/static/js/modules/backups.js",
  "/static/js/modules/bench.js",
  "/static/js/modules/boards.js",
  "/static/js/modules/build.js",
  "/static/js/modules/case3d.js",
  "/static/js/modules/classroom.js",
  "/static/js/modules/icons.js",
  "/static/js/modules/install.js",
  "/static/js/modules/parts.js",
  "/static/js/modules/projects.js",
  "/static/js/modules/region.js",
  "/static/js/modules/settings.js",
  "/static/js/modules/state.js",
  "/static/js/modules/ui.js",
  "/static/js/modules/utils.js",
  "/static/js/modules/watch.js",
  "/static/js/modules/words.js",
  "/static/js/modules/work.js",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(PRECACHE)));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  const url = new URL(e.request.url);
  if (url.pathname.startsWith("/api/")) return;
  e.respondWith(
    fetch(e.request)
      .then((r) => {
        if (r.ok) {
          const clone = r.clone();
          caches.open(CACHE).then((c) => c.put(e.request, clone));
        }
        return r;
      })
      .catch(() => caches.match(e.request))
  );
});
