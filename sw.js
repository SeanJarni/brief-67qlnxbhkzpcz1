// The Daily Brief offline copy.
// Online: always fetch the newest files and save a copy on the phone.
// Offline or very slow: show the last saved copy.
const CACHE = "daily-brief-v1";
const CORE = [
  "./", "index.html", "data.json", "ledger.json",
  "map/base.json", "map/front.json", "map/dv.json",
  "icons/apple-touch-icon.png", "icons/favicon.png", "icons/icon-512.png",
  "emblems/dolphins.png", "emblems/mets.png", "emblems/hawks.png"
];
const TIMEOUT_MS = 8000;

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// Save under the plain address, ignoring the ?t= cache-buster the page adds.
function keyFor(req) {
  const u = new URL(req.url);
  if (req.mode === "navigate") return new URL("index.html", self.registration.scope).href;
  return u.origin + u.pathname;
}

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== self.location.origin) return;
  const key = keyFor(req);
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const res = await Promise.race([
        fetch(req, { cache: "no-store" }),
        new Promise((_, no) => setTimeout(() => no(new Error("timeout")), TIMEOUT_MS))
      ]);
      if (res && res.ok) { cache.put(key, res.clone()); return res; }
      // Site removed or broken (404, 500...): prefer the last good copy.
      const saved = await cache.match(key);
      return saved || res;
    } catch (err) {
      const saved = await cache.match(key);
      if (saved) return saved;
      throw err;
    }
  })());
});
