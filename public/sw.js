// SebSathi service worker: lets the installed app open with no signal.
// Pages and files: network first (so updates show at once), the saved copy when offline or slow.
// API answers are POST requests, which this cache cannot hold; app.js keeps the last ones instead.
const CACHE = "sebsathi-v1";
const SHELL = [
  "/", "index.html", "style.css", "app.js", "i18n.js", "manifest.json", "track_record.json",
  "icon.svg", "icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png",
];
const TIMEOUT_MS = 4000; // on a weak signal, fall back to the saved copy after this long

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  if (url.pathname.endsWith(".csv")) return; // the full price download is only for online use
  e.respondWith(networkFirst(req));
});

async function networkFirst(req) {
  const cache = await caches.open(CACHE);
  const network = fetch(req).then((res) => {
    if (res.ok) cache.put(req, res.clone());
    return res;
  });
  network.catch(() => {}); // a late failure after the timeout already answered is not an error
  const timeout = new Promise((resolve) => setTimeout(resolve, TIMEOUT_MS));
  try {
    const res = await Promise.race([network, timeout]);
    if (res) return res;
  } catch (_) { /* offline: use the saved copy */ }
  const saved = await cache.match(req, { ignoreSearch: true })
    || (req.mode === "navigate" ? await cache.match("index.html") : undefined);
  return saved || network; // nothing saved: wait for the network after all
}
