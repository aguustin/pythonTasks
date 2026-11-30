'use server'

import { revalidatePath } from 'next/cache'

import { failure, type ActionResult } from '@/lib/forms'
import { WEBHOOK_EVENTS, type WebhookEvent } from '@/lib/integrations'
import { apiAction } from '@/lib/server/dal'
import { requireActiveOrganization } from '@/lib/server/organization'

// ── Calendario personal (iCal) ──────────────────────────────────────────────

/** Mi enlace de calendario (se crea la primera vez). */
export async function getCalendarUrl(): Promise<ActionResult<string>> {
  const res = await apiAction<{ url: string }>('/me/calendar/', 'GET')
  if (!res.ok) return failure(res)
  return { ok: true, data: res.data.url }
}

/** Nuevo enlace: el anterior deja de funcionar en todos los calendarios donde se usó. */
export async function regenerateCalendarUrl(): Promise<ActionResult<string>> {
  const res = await apiAction<{ url: string }>('/me/calendar/', 'POST')
  if (!res.ok) return failure(res)
  return { ok: true, data: res.data.url }
}

export async function disableCalendarUrl(): Promise<ActionResult> {
  const res = await apiAction('/me/calendar/', 'DELETE')
  if (!res.ok) return failure(res)
  return { ok: true, data: undefined }
}

// ── Webhooks de la organización (propietarios y administradores) ────────────


export type Webhook = {
  id: number
  url: string
  events: WebhookEvent[]
  board: number | null
  board_title: string | null
  enabled: boolean
  created_at: string
  last_delivery_at: string | null
  last_status: number | null
  last_error: string
  failures: number
}

function validId(n: number) {
  return Number.isInteger(n) && n > 0
}

export async function createWebhook(input: { url: string; events: WebhookEvent[]; board: number | null }): Promise<ActionResult<{ secret: string }>> {
  const url = input.url.trim()
  if (!/^https?:\/\//i.test(url)) return { ok: false, error: 'La dirección tiene que empezar con https://.' }
  const events = input.events.filter((e) => (WEBHOOK_EVENTS as readonly string[]).includes(e))
  if (events.length === 0) return { ok: false, error: 'Elegí al menos un evento.' }
  const org = await requireActiveOrganization()
  const res = await apiAction<Webhook & { secret: string }>(`/organizations/${org.id}/webhooks/`, 'POST', {
    url: url.slice(0, 500), events, board: input.board && validId(input.board) ? input.board : null,
  })
  if (!res.ok) return failure(res)
  revalidatePath('/configuracion')
  return { ok: true, data: { secret: res.data.secret } }
}

export async function setWebhookEnabled(id: number, enabled: boolean): Promise<ActionResult> {
  if (!validId(id)) return { ok: false, error: 'Webhook inválido.' }
  const org = await requireActiveOrganization()
  const res = await apiAction(`/organizations/${org.id}/webhooks/${id}/`, 'PATCH', { enabled: Boolean(enabled) })
  if (!res.ok) return failure(res)
  revalidatePath('/configuracion')
  return { ok: true, data: undefined }
}

export async function deleteWebhook(id: number): Promise<ActionResult> {
  if (!validId(id)) return { ok: false, error: 'Webhook inválido.' }
  const org = await requireActiveOrganization()
  const res = await apiAction(`/organizations/${org.id}/webhooks/${id}/`, 'DELETE')
  if (!res.ok && res.status !== 404) return failure(res)
  revalidatePath('/configuracion')
  return { ok: true, data: undefined }
}

/** Envío de prueba ("ping"). */
export async function testWebhook(id: number): Promise<ActionResult<{ ok: boolean; status: number | null; error: string }>> {
  if (!validId(id)) return { ok: false, error: 'Webhook inválido.' }
  const org = await requireActiveOrganization()
  const res = await apiAction<{ ok: boolean; status: number | null; error: string }>(`/organizations/${org.id}/webhooks/${id}/test/`, 'POST')
  if (!res.ok) return failure(res)
  revalidatePath('/configuracion')
  return { ok: true, data: res.data }
}
