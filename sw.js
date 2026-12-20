const SHELL_CACHE = 'antirecetario-shell-v11';
const IMAGE_CACHE = 'antirecetario-images-v1';

// Recursos esenciales SOLO de la aplicación PWA (/app), sin incluir la landing page
const PRECACHE_ASSETS = [
  '/app',
  '/manifest.webmanifest',
  '/favicon.svg',
  '/apple-touch-icon.png',
  '/css/main.css',
  '/css/components.css',
  '/css/glassmorphism.css',
  '/js/app.js',
  '/js/components/auth.js',
  '/js/components/panel.js',
  '/js/components/assembler.js',
  '/js/components/library.js',
  '/js/components/planner.js',
  '/js/services/storage.js',
  '/js/services/matcher.js',
  '/js/services/gemini.js',
  '/js/data/seed.js',
  '/js/data/plates-catalog.json',
  '/img/icons/icon-192.png',
  '/img/icons/icon-512.png'
];

// Rutas exclusivas de la landing page que NO se cachean dentro de la PWA instalada
const LANDING_EXCLUDED_PATHS = new Set([
  '/',
  '/index.html',
  '/css/landing.css',
  '/js/landing.js',
  '/privacidad',
  '/privacidad.html'
]);

// 1. Instalación: Pre-cachear únicamente el App Shell de /app
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => {
      return cache.addAll(PRECACHE_ASSETS);
    }).then(() => self.skipWaiting())
  );
});

// 2. Activación: Limpiar cachés antiguas y tomar control inmediato
self.addEventListener('activate', (event) => {
  const currentCaches = [SHELL_CACHE, IMAGE_CACHE];
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cacheName) => {
          if (!currentCaches.includes(cacheName)) {
            return caches.delete(cacheName);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

// 3. Interceptación de peticiones (Fetch)
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // Dejar pasar peticiones cross-origin (ej. Google Identity Services / avatares)
  if (url.origin !== self.location.origin) {
    return;
  }

  // A. Peticiones de API (/api/...) y Landing page: Network Only
  if (url.pathname.startsWith('/api/') || LANDING_EXCLUDED_PATHS.has(url.pathname)) {
    return;
  }

  // B. Fotos del catálogo (img/platos/), generadas con IA e íconos: Cache First con almacenamiento en tiempo de ejecución
  if (url.pathname.includes('/img/platos/') || url.pathname.includes('/img/icons/') || url.pathname.startsWith('/generated-images/')) {
    event.respondWith(
      caches.open(IMAGE_CACHE).then(async (cache) => {
        const cached = await cache.match(event.request);
        if (cached) return cached;

        try {
          const networkResponse = await fetch(event.request);
          if (networkResponse && networkResponse.status === 200) {
            cache.put(event.request, networkResponse.clone());
          }
          return networkResponse;
        } catch (_) {
          return cached || new Response('', { status: 408, statusText: 'Offline Image' });
        }
      })
    );
    return;
  }

  // C. App Shell (/app, CSS, JS): Network First con fallback a Cache
  // Garantiza recibir actualizaciones al instante con red, manteniendo soporte offline
  event.respondWith(
    caches.open(SHELL_CACHE).then(async (cache) => {
      try {
        const networkResponse = await fetch(event.request);
        if (networkResponse && networkResponse.status === 200 && event.request.method === 'GET') {
          cache.put(event.request, networkResponse.clone());
        }
        return networkResponse;
      } catch (_) {
        const cachedResponse = await cache.match(event.request);
        if (cachedResponse) return cachedResponse;
        if (event.request.mode === 'navigate') {
          return cache.match('/app');
        }
        return new Response('', { status: 503, statusText: 'Offline' });
      }
    })
  );
});
