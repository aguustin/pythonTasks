'use client'

import { useEffect } from 'react'

import { setupPwa } from '@/lib/pwa'

/** Registra el service worker y captura el aviso de instalación. No dibuja nada. */
export function PwaSetup() {
  useEffect(() => { setupPwa() }, [])
  return null
}
