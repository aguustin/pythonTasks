'use client'

import { BellOff, BellRing, Share } from 'lucide-react'
import { useEffect, useRef, useState, type ComponentProps, type FormEvent } from 'react'

import { getPushConfig, removePushSubscription, savePushSubscription } from '@/app/(workspace)/actions'
import { Button } from '@/components/ui/Button'
import { browserEndpoint, currentPushState, subscribePush, unsubscribePush, type PushState } from '@/lib/pwa'

const isMine = async (endpoint: string) => (await getPushConfig(endpoint)).mine

/** Da de baja los avisos de este dispositivo (al cerrar sesión). Nunca falla. */
export async function forgetPushOnThisDevice() {
  try {
    const endpoint = await unsubscribePush()
    if (endpoint) await removePushSubscription(endpoint)
  } catch {
    /* sin red: el navegador ya se dio de baja; la API la borra en el próximo envío */
  }
}

let guarded = false
/**
 * Equipo compartido: si la suscripción del navegador quedó a nombre de otra persona (su sesión
 * venció sin cerrar sesión), se da de baja al entrar. Se revisa una vez por carga.
 */
export function PushGuard() {
  useEffect(() => {
    if (guarded) return
    guarded = true
    void (async () => {
      try {
        const endpoint = await browserEndpoint()
        if (endpoint && !(await isMine(endpoint))) await unsubscribePush()
      } catch { /* nada que hacer */ }
    })()
  }, [])
  return null
}

/** Formulario de cierre de sesión que antes da de baja los avisos push de este dispositivo. */
export function LogoutForm({ action, children, ...props }: Omit<ComponentProps<'form'>, 'action' | 'onSubmit'> & { action: () => Promise<void> }) {
  const ready = useRef(false)
  const onSubmit = async (e: FormEvent<HTMLFormElement>) => {
    if (ready.current) return
    e.preventDefault()
    const form = e.currentTarget
    await forgetPushOnThisDevice()
    ready.current = true
    form.requestSubmit()
  }
  return <form action={action} onSubmit={onSubmit} {...props}>{children}</form>
}

const TEXT: Record<PushState, string> = {
  'unsupported': 'Este navegador no puede recibir avisos. Probá con Chrome, Edge, Firefox o Safari actualizados.',
  'ios-install': 'En iPhone, los avisos funcionan con la app instalada: tocá Compartir en Safari, «Agregar a inicio», y abrila desde ahí.',
  'denied': 'Bloqueaste los avisos para este sitio. Para activarlos, permitilos desde la configuración del navegador (el candado junto a la dirección).',
  'off': 'Recibí en este dispositivo las asignaciones, menciones, comentarios y tareas terminadas, aunque la app esté cerrada.',
  'on': 'Activados en este dispositivo. Al cerrar sesión se desactivan solos.',
}

/** Activar o desactivar los avisos push en este dispositivo (Perfil). */
export function PushToggle() {
  const [state, setState] = useState<PushState | null>(null)
  const [available, setAvailable] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    void (async () => {
      const config = await getPushConfig()
      const s = await currentPushState(isMine).catch((): PushState => 'unsupported')
      if (alive) { setAvailable(config.enabled); setState(s) }
    })()
    return () => { alive = false }
  }, [])

  if (state === null) return <p className="text-sm text-muted">Revisando este dispositivo…</p>
  if (!available) return <p className="text-sm text-muted">Los avisos en el dispositivo todavía no están configurados en el servidor.</p>

  const enable = async () => {
    setBusy(true); setError('')
    try {
      const config = await getPushConfig()
      const res = await subscribePush(config.public_key)
      if ('error' in res) { setState(res.error === 'denied' ? 'denied' : 'off'); return }
      const failed = await savePushSubscription(res.sub as { endpoint: string; keys: { p256dh: string; auth: string } })
      if (failed) { await unsubscribePush(); setError(failed); return }
      setState('on')
    } catch {
      setError('No se pudieron activar los avisos. Intentá de nuevo.')
    } finally {
      setBusy(false)
    }
  }
  const disable = async () => {
    setBusy(true); setError('')
    await forgetPushOnThisDevice()
    setState('off'); setBusy(false)
  }

  return (
    <div className="grid gap-3">
      <p className="text-sm text-muted">
        {state === 'ios-install' && <Share aria-hidden size={14} className="mr-1 inline align-[-2px]" />}
        {TEXT[state]}
      </p>
      {state === 'off' && (
        <div><Button type="button" onClick={enable} disabled={busy}><BellRing aria-hidden size={16} /> {busy ? 'Activando…' : 'Activar avisos'}</Button></div>
      )}
      {state === 'on' && (
        <div><Button type="button" variant="secondary" onClick={disable} disabled={busy}><BellOff aria-hidden size={16} /> {busy ? 'Desactivando…' : 'Desactivar en este dispositivo'}</Button></div>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  )
}
