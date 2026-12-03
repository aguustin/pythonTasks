'use client'

import { useSyncExternalStore } from 'react'

/**
 * App instalable. El navegador avisa una sola vez (beforeinstallprompt) que se puede instalar,
 * a veces antes de que exista el menú: se guarda acá y el menú lo lee cuando se abre.
 */
type InstallPrompt = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }

export type InstallState = 'available' | 'ios' | 'installed' | 'unavailable'

let deferred: InstallPrompt | null = null
let installed = false
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((l) => l())

function standalone() {
  return window.matchMedia('(display-mode: standalone)').matches
    || (navigator as Navigator & { standalone?: boolean }).standalone === true
}

function isIosSafari() {
  const ua = navigator.userAgent
  const ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
  return ios && /Safari/.test(ua) && !/CriOS|FxiOS|EdgiOS/.test(ua)
}

let started = false
/** Registra el service worker y escucha los avisos de instalación (una vez por carga). */
export function setupPwa() {
  if (started || typeof window === 'undefined') return
  started = true
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault() // se ofrece desde el menú de la cuenta, no con el cartel del navegador
    deferred = e as InstallPrompt
    emit()
  })
  window.addEventListener('appinstalled', () => { deferred = null; installed = true; emit() })
  if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register('/sw.js', { scope: '/', updateViaCache: 'none' }).catch(() => {})
  }
}

function snapshot(): InstallState {
  if (installed || standalone()) return 'installed'
  if (deferred) return 'available'
  if (isIosSafari()) return 'ios'
  return 'unavailable'
}

export function useInstallState(): InstallState {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l) },
    snapshot,
    () => 'unavailable',
  )
}

/** Abre el diálogo de instalación del navegador. Devuelve true si la persona aceptó. */
export async function promptInstall(): Promise<boolean> {
  if (!deferred) return false
  const event = deferred
  deferred = null
  emit()
  await event.prompt()
  const { outcome } = await event.userChoice
  return outcome === 'accepted'
}

// ── Avisos push ──────────────────────────────────────────────────────────────

export type PushState = 'unsupported' | 'ios-install' | 'denied' | 'off' | 'on'

export function pushSupported() {
  return typeof window !== 'undefined' && window.isSecureContext && 'serviceWorker' in navigator
    && 'PushManager' in window && 'Notification' in window
}

async function registration() {
  return (await navigator.serviceWorker.getRegistration('/')) ?? navigator.serviceWorker.register('/sw.js', { scope: '/', updateViaCache: 'none' })
}

/** Estado en este dispositivo. `isMine` consulta a la API si la suscripción del navegador es de esta persona. */
export async function currentPushState(isMine: (endpoint: string) => Promise<boolean>): Promise<PushState> {
  if (!pushSupported()) return isIosSafari() && !standalone() ? 'ios-install' : 'unsupported'
  if (Notification.permission === 'denied') return 'denied'
  const sub = await (await registration()).pushManager.getSubscription()
  return sub && await isMine(sub.endpoint) ? 'on' : 'off'
}

/** Endpoint de la suscripción del navegador, si hay. */
export async function browserEndpoint(): Promise<string | null> {
  if (!pushSupported()) return null
  const reg = await navigator.serviceWorker.getRegistration('/')
  return (await reg?.pushManager.getSubscription())?.endpoint ?? null
}

function keyBytes(base64url: string) {
  const b64 = (base64url + '='.repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))
}

/** Pide permiso y suscribe el dispositivo. Devuelve la suscripción (para guardarla en la API) o un error. */
export async function subscribePush(publicKey: string): Promise<{ sub: PushSubscriptionJSON } | { error: string }> {
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') return { error: 'denied' }
  const reg = await registration()
  await navigator.serviceWorker.ready
  // Siempre una suscripción nueva: la anterior pudo ser de otra persona o de otras claves.
  await (await reg.pushManager.getSubscription())?.unsubscribe().catch(() => false)
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(publicKey) })
  return { sub: sub.toJSON() }
}

/** Da de baja el dispositivo en el navegador. Devuelve el endpoint (para borrarlo en la API). */
export async function unsubscribePush(): Promise<string | null> {
  if (!pushSupported()) return null
  const reg = await navigator.serviceWorker.getRegistration('/')
  const sub = await reg?.pushManager.getSubscription()
  if (!sub) return null
  const endpoint = sub.endpoint
  await sub.unsubscribe().catch(() => {})
  return endpoint
}
