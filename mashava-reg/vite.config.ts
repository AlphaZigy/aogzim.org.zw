import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'

// The portal is its own origin in production (events.aogzim.org.zw calling
// api.aogzim.org.zw), so it always talks to an absolute API URL from
// VITE_API_URL. In development that would mean configuring CORS for every
// developer's machine, so the dev server proxies /api instead and the app
// calls a same-origin path.
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // 'prompt', not 'autoUpdate'. An organiser part-way through entering a
      // family's details must not have the page reload underneath them; the
      // banner in UpdatePrompt.tsx lets them finish first.
      registerType: 'prompt',
      includeAssets: ['favicon.ico', 'favicon.svg', 'apple-touch-icon.png'],
      manifest: {
        // The home-screen label sits under the MU icon, so it says what the
        // icon says; the full name keeps the church in it for install prompts
        // and app lists.
        name: 'Mashava Ultra — Assemblies of God Zimbabwe',
        short_name: 'Mashava Ultra',
        description:
          'Register for Assemblies of God Zimbabwe conventions, camps and gatherings — and manage them.',
        id: '/',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        orientation: 'any',
        background_color: '#233E4D',
        theme_color: '#233E4D',
        lang: 'en',
        categories: ['productivity', 'utilities'],
        icons: [
          { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
          {
            src: '/icon-maskable-512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
        // Long-pressing the icon. Both member-facing: an organiser opening the
        // app is already going to the dashboard, whereas "has my registration
        // gone through?" is the question worth a shortcut.
        shortcuts: [
          { name: 'Browse events', url: '/' },
          { name: 'Check your registration', url: '/status' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,ico,png,svg,woff2}'],
        // A deep link like /events/nyc-2026 has to serve the shell, but an API
        // path must reach the network — without this denylist the service
        // worker answers /api/... with index.html and every call fails to parse.
        navigateFallback: '/index.html',
        // /admin is the system console on the API host; the server redirects
        // it (public/.htaccess), so the service worker must not answer it.
        navigateFallbackDenylist: [/^\/api\//, /^\/admin(\/|$)/],
        runtimeCaching: [
          {
            /*
              Only the public event endpoints are cached, and this is a
              security decision rather than a performance one.

              The portal is used on shared registration-desk machines. A cached
              response from an authenticated endpoint sits in the browser's
              cache under a URL, with no memory of whose token fetched it — so
              the next organiser to open the tab could be served the previous
              one's data. Public event listings carry nothing private, and are
              the pages worth having when the venue's signal drops.
            */
            // Matched on the path, not the origin: in production the API is
            // a different host (api.aogzim.org.zw), and the response is
            // cacheable because CORS allows this origin — an opaque response
            // could not be stored.
            urlPattern: ({ url }) => url.pathname.includes('/events/public'),
            handler: 'NetworkFirst',
            options: {
              cacheName: 'public-events',
              networkTimeoutSeconds: 4,
              expiration: { maxEntries: 60, maxAgeSeconds: 60 * 60 * 24 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            urlPattern: ({ url }) => url.pathname.startsWith('/media/'),
            handler: 'StaleWhileRevalidate',
            options: {
              cacheName: 'event-images',
              expiration: { maxEntries: 60, maxAgeSeconds: 60 * 60 * 24 * 30 },
            },
          },
          {
            // Inter and Saira come from Google, so without this the app falls
            // back to a system font the moment the signal drops — and the
            // church's typography is half of what ties it to the website.
            urlPattern: ({ url }) =>
              url.origin === 'https://fonts.googleapis.com' ||
              url.origin === 'https://fonts.gstatic.com',
            handler: 'CacheFirst',
            options: {
              cacheName: 'google-fonts',
              expiration: { maxEntries: 20, maxAgeSeconds: 60 * 60 * 24 * 365 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
        ],
      },
      devOptions: {
        // Off by default: a service worker in development caches the very
        // modules Vite is hot-reloading, and the resulting staleness looks
        // like a bug in the code. Turn it on to test the PWA itself.
        enabled: false,
      },
    }),
  ],
  server: {
    port: 5174,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  // The same proxy for `vite preview`, so the production build can be tested
  // against a real API locally — including the service worker, which only
  // exists in a build and is the half most likely to be got wrong.
  preview: {
    port: 4174,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
