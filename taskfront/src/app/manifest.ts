import type { MetadataRoute } from 'next'

import { PRODUCT } from '@/lib/labels'

/** Manifiesto de la app instalable (/manifest.webmanifest). */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: '/inicio',
    name: `${PRODUCT.family} · ${PRODUCT.edition}`,
    short_name: PRODUCT.edition,
    description: PRODUCT.descriptor,
    lang: 'es',
    start_url: '/inicio',
    scope: '/',
    display: 'standalone',
    orientation: 'any',
    background_color: '#0A0B0D',
    theme_color: '#0A0B0D',
    categories: ['productivity', 'business'],
    icons: [
      { src: '/pwa/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
      { src: '/pwa/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
      { src: '/pwa/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
    shortcuts: [
      { name: 'Mis tareas', url: '/mis-tareas', icons: [{ src: '/pwa/icon-192.png', sizes: '192x192' }] },
      { name: 'Proyectos', url: '/proyectos', icons: [{ src: '/pwa/icon-192.png', sizes: '192x192' }] },
    ],
  }
}
