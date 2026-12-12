const staticCache = 'smartration-static-v1'
const offlinePage = '/offline.html'
const assetLimit = 80

self.addEventListener('install', event => {
  event.waitUntil(caches.open(staticCache).then(cache => cache.add(offlinePage)))
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys()
    await Promise.all(names.filter(name => name.startsWith('smartration-static-') && name !== staticCache)
      .map(name => caches.delete(name)))
    await self.clients.claim()
  })())
})

async function staticAsset(request) {
  try {
    const cache = await caches.open(staticCache)
    const saved = await cache.match(request)
    if (saved) return saved
    const response = await fetch(request)
    if (response.ok && response.type === 'basic' && !response.redirected) {
      try {
        await cache.put(request, response.clone())
        const keys = (await cache.keys()).filter(key => new URL(key.url).pathname !== offlinePage)
        await Promise.all(keys.slice(0, Math.max(0, keys.length - assetLimit)).map(key => cache.delete(key)))
      } catch { /* Public asset remains usable when cache storage is unavailable. */ }
    }
    return response
  } catch {
    return fetch(request)
  }
}

self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(async () => (await caches.match(offlinePage)) || Response.error()))
  } else if (!url.search && /^\/assets\/[\w.-]+-[\w-]{8,}\.(js|css|woff2?)$/.test(url.pathname)) {
    event.respondWith(staticAsset(request))
  }
})

self.addEventListener('push', event => {
  let message
  try {
    message = event.data?.json()
  } catch {
    return
  }
  if (!message || message.title !== 'SmartRation' || typeof message.body !== 'string') return
  event.waitUntil(self.registration.showNotification(message.title, {
    body: message.body, tag: 'smartration-restock',
    icon: '/smart-ration-192.png',
  }))
})

self.addEventListener('notificationclick', event => {
  if (event.notification.tag !== 'smartration-restock') return
  event.notification.close()
  const destination = new URL('/portal/customer/notifications', self.location.origin).href
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const inbox = windows.find(client => client.url === destination)
    if (inbox) await inbox.focus()
    else await self.clients.openWindow(destination)
  })())
})
