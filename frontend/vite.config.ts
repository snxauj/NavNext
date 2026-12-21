import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'
import { readFileSync } from 'node:fs'

const APP_BASE = '/navnext/'
const APP_BASE_NO_SLASH = '/navnext'

// Canonical version lives in the root VERSION file (single source of truth).
// Inject it so the frontend can display it via import.meta.env.NAVNEXT_VERSION.
const APP_VERSION = readFileSync(
  fileURLToPath(new URL('../VERSION', import.meta.url)),
  'utf-8',
).trim()

/** Only serve the app under /navnext/; redirect root and bare prefix, drop other paths silently. */
function baseGuard(): Plugin {
  return {
    name: 'navnext-base-guard',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const rawUrl = req.url || '/'
        const pathname = rawUrl.split('?')[0]
        if (pathname === '/') {
          res.statusCode = 302
          res.setHeader('Location', APP_BASE)
          res.end()
          return
        }
        if (pathname === '/favicon.ico') {
          res.statusCode = 302
          res.setHeader('Location', `${APP_BASE}favicon.ico`)
          res.end()
          return
        }
        if (pathname === APP_BASE_NO_SLASH) {
          res.statusCode = 302
          res.setHeader('Location', `${APP_BASE}${rawUrl.slice(pathname.length)}`)
          res.end()
          return
        }
        if (!pathname.startsWith(APP_BASE)) {
          req.socket.destroy()
          return
        }
        next()
      })
    },
    configurePreviewServer(server) {
      server.middlewares.use((req, res, next) => {
        const rawUrl = req.url || '/'
        const pathname = rawUrl.split('?')[0]
        if (pathname === '/') {
          res.statusCode = 302
          res.setHeader('Location', APP_BASE)
          res.end()
          return
        }
        if (pathname === '/favicon.ico') {
          res.statusCode = 302
          res.setHeader('Location', `${APP_BASE}favicon.ico`)
          res.end()
          return
        }
        if (pathname === APP_BASE_NO_SLASH) {
          res.statusCode = 302
          res.setHeader('Location', `${APP_BASE}${rawUrl.slice(pathname.length)}`)
          res.end()
          return
        }
        if (!pathname.startsWith(APP_BASE)) {
          req.socket.destroy()
          return
        }
        next()
      })
    },
  }
}

export default defineConfig({
  base: APP_BASE,
  define: {
    'import.meta.env.NAVNEXT_VERSION': JSON.stringify(APP_VERSION),
  },
  plugins: [vue(), baseGuard()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/navnext/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/navnext/, ''),
      },
      '/navnext/data': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/navnext/, ''),
      },
    },
  },
})
