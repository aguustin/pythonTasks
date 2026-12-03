/* Velatrix One · Projects — service worker.
 *
 * A propósito, mínimo: NO guarda en caché páginas ni datos (son privados; en un equipo compartido
 * otra sesión podría verlos). Solo guarda la página "Sin conexión" y los íconos, y la muestra
 * cuando una navegación falla por falta de red. Los recursos /_next/static (con hash, públicos e
 * inmutables) se sirven primero de la caché para que la app abra más rápido.
 */
const VERSION = 'v2'
const SHELL = `vx-shell-${VERSION}`
const STATIC = `vx-static-${VERSION}`
const OFFLINE_URL = '/offline.html'
const PRECACHE = [OFFLINE_URL, '/pwa/icon-192.png']
const MAX_STATIC = 120

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== STATIC).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

async function trim(cache) {
  const keys = await cache.keys()
  for (let i = 0; i < keys.length - MAX_STATIC; i++) await cache.delete(keys[i])
}

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return

  // Navegación: siempre a la red; sin red, la página "Sin conexión".
  if (req.mode === 'navigate') {
    event.respondWith(fetch(req).catch(() => caches.match(OFFLINE_URL)))
    return
  }

  // Recursos estáticos con hash: caché primero.
  if (url.pathname.startsWith('/_next/static/')) {
    event.respondWith(
      caches.open(STATIC).then(async (cache) => {
        const hit = await cache.match(req)
        if (hit) return hit
        const res = await fetch(req)
        if (res.ok) { cache.put(req, res.clone()); trim(cache) }
        return res
      }),
    )
  }
  // Todo lo demás (datos, adjuntos, acciones): directo a la red, sin caché.
})

// ── Avisos push ───────────────────────────────────────────────────────────────
self.addEventListener('push', (event) => {
  let data = {}
  try { data = event.data ? event.data.json() : {} } catch { data = {} }
  const title = data.title || 'Projects'
  event.waitUntil(self.registration.showNotification(title, {
    body: data.body || '',
    icon: '/pwa/icon-192.png',
    badge: '/pwa/icon-192.png',
    tag: data.tag,
    lang: 'es',
    data: { url: typeof data.url === 'string' && data.url.startsWith('/') && !data.url.startsWith('//') ? data.url : '/notificaciones' },
  }))
})

// Al tocar el aviso: si la app ya está abierta, se usa esa ventana; si no, se abre una.
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = new URL(event.notification.data?.url || '/notificaciones', self.location.origin).href
  event.waitUntil((async () => {
    const wins = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    for (const w of wins) {
      if (new URL(w.url).origin === self.location.origin && 'focus' in w) {
        await w.focus()
        return 'navigate' in w ? w.navigate(url) : undefined
      }
    }
    return self.clients.openWindow(url)
  })())
})
