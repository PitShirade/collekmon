const VERSION = 'v6';
const SHELL = 'collekmon-shell-' + VERSION;
const IMGS = 'collekmon-img-' + VERSION;
const RUNTIME = 'collekmon-runtime';
const CORE = ['./', './index.html', './manifest.webmanifest', './data/catalog.json', './data/pokedex.json', './icons/icon-192.png', './icons/icon-512.png', './icons/icon-180.png'];

self.addEventListener('install', e => {
  e.waitUntil((async () => {
    await (await caches.open(SHELL)).addAll(CORE);
    // Immagini: scaricate tutte, in blocchi; un'immagine mancante non blocca l'installazione
    try {
      const list = await (await fetch('./data/images.json')).json();
      const c = await caches.open(IMGS);
      for (let i = 0; i < list.length; i += 40) {
        await Promise.all(list.slice(i, i + 40).map(u => c.add(u).catch(() => {})));
      }
    } catch {}
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== SHELL && k !== IMGS && k !== RUNTIME) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin === location.origin) {
    // immagini incluse nell'app: dalla cache
    if (url.pathname.includes('/img/')) {
      e.respondWith(caches.match(req).then(hit => hit || fetch(req)));
      return;
    }
    // resto dell'app: rete se c'è (aggiornamenti), altrimenti cache
    e.respondWith(
      fetch(req).then(res => {
        if (res.ok) { const copy = res.clone(); caches.open(SHELL).then(c => c.put(req, copy)); }
        return res;
      }).catch(() => caches.match(req, { ignoreSearch: true }).then(r => r || caches.match('./index.html')))
    );
    return;
  }

  // immagini grandi da TCGdex: se le hai già viste restano disponibili offline
  if (url.hostname.endsWith('tcgdex.net')) {
    e.respondWith(
      caches.open(RUNTIME).then(cache => cache.match(req).then(hit => hit ||
        fetch(req).then(res => { if (res.ok) cache.put(req, res.clone()); return res; })))
    );
  }
});
