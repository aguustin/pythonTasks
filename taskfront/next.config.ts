import type { NextConfig } from 'next'

const isProd = process.env.NODE_ENV === 'production'

// Encabezados de seguridad comunes. La CSP con nonce se arma por solicitud en src/proxy.ts.
const securityHeaders = [
  { key: 'X-Frame-Options', value: 'DENY' },
  { key: 'X-Content-Type-Options', value: 'nosniff' },
  { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
  { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=(), payment=()' },
  ...(isProd ? [{ key: 'Strict-Transport-Security', value: 'max-age=63072000; includeSubDomains' }] : []),
]

const nextConfig: NextConfig = {
  output: 'standalone',
  poweredByHeader: false,
  reactStrictMode: true,
  // Solo desarrollo: permite usar la app por un túnel de ngrok (p. ej. para volver del checkout de
  // Mercado Pago). Sin esto, Next bloquea sus archivos de desarrollo y la página no responde.
  // También la red local (probar desde el celular u otra PC por la IP).
  allowedDevOrigins: ['*.ngrok-free.app', '*.ngrok-free.dev', '*.ngrok.app', '*.ngrok.io', '192.168.*.*', '10.*.*.*'],
  async headers() {
    return [
      { source: '/:path*', headers: securityHeaders },
      // El service worker se revisa en cada carga, para que una versión nueva llegue enseguida.
      { source: '/sw.js', headers: [{ key: 'Cache-Control', value: 'no-cache' }, { key: 'Content-Type', value: 'application/javascript; charset=utf-8' }] },
      // El token de recuperación viaja en la URL: que no se filtre por Referer.
      { source: '/restablecer-contrasena/:token*', headers: [{ key: 'Referrer-Policy', value: 'no-referrer' }] },
    ]
  },
}

export default nextConfig
