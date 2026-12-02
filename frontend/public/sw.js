// Lets RebootDesk open with no signal. Pages come from the network when it answers within 4 seconds,
// otherwise from the last copy kept here. The backend's data is kept by the page itself (keep() in lib/utils.js).
const CACHE = 'rebootdesk-v1'

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()))

function store(req, res) {
  if (res.ok) {
    const copy = res.clone()
    caches.open(CACHE).then(c => c.put(req, copy))
  }
  return res
}

self.addEventListener('fetch', e => {
  const req = e.request
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return
  // built files never change under the same name, so the kept copy is always right
  // shortcut: old built files stay in the cache after each deploy; clear them if the cache ever grows large
  if (req.url.includes('/_next/static/')) {
    e.respondWith(caches.match(req).then(hit => hit || fetch(req).then(res => store(req, res))))
    return
  }
  const network = fetch(req).then(res => store(req, res))
  const slow = new Promise((resolve, reject) => setTimeout(reject, 4000))
  e.respondWith(
    Promise.race([network, slow])
      .catch(() => caches.match(req, { ignoreSearch: req.mode === 'navigate' }))
      .then(hit => hit || network)
      .catch(() => caches.match('/'))
  )
})
