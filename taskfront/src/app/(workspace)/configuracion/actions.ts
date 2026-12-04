'use server'

import { revalidatePath } from 'next/cache'
import { redirect } from 'next/navigation'

import type { Page } from '@/lib/activity'
import { AUDIT_CATEGORIES, auditText, RETENTION_OPTIONS, type AuditEvent } from '@/lib/audit'
import { errorsFrom, failure, text, type ActionResult, type FormState } from '@/lib/forms'
import { apiAction } from '@/lib/server/dal'
import { auditQuery, type AuditFilters } from '@/lib/server/audit'
import { requireActiveOrganization } from '@/lib/server/organization'

export async function renameOrganization(_prev: FormState, form: FormData): Promise<FormState> {
  const name = text(form, 'name')
  if (!name) return { errors: { fields: { name: 'El nombre es obligatorio.' } }, values: { name } }
  const org = await requireActiveOrganization()
  const res = await apiAction<{ name: string }>(`/organizations/${org.id}/`, 'PATCH', { name })
  if (!res.ok) return { errors: errorsFrom(res), values: { name } }
  revalidatePath('/', 'layout')
  return { success: 'Guardamos el nombre de la organización.', values: { name: res.data.name } }
}

/** D4: quién puede crear proyectos (propietarios y administradores). */
export async function setProjectCreation(value: 'members' | 'managers'): Promise<ActionResult> {
  if (value !== 'members' && value !== 'managers') return { ok: false, error: 'Opción inválida.' }
  const org = await requireActiveOrganization()
  const res = await apiAction(`/organizations/${org.id}/`, 'PATCH', { project_creation: value })
  if (!res.ok) return failure(res)
  revalidatePath('/', 'layout')
  return { ok: true, data: undefined }
}

/** Eliminar la organización activa. Se exige el nombre exacto también en el servidor. */
export async function deleteOrganization(confirmName: string): Promise<ActionResult> {
  const org = await requireActiveOrganization()
  if (confirmName.trim() !== org.name) return { ok: false, error: 'El nombre no coincide.' }
  const res = await apiAction(`/organizations/${org.id}/`, 'DELETE')
  if (!res.ok) return failure(res)
  revalidatePath('/', 'layout')
  redirect('/inicio')
}

/** Retención de datos (solo propietarios): días que se guardan actividad, auditoría y avisos; null = sin límite. */
export async function setRetention(days: number | null): Promise<ActionResult> {
  if (days !== null && !(RETENTION_OPTIONS as readonly number[]).includes(days)) return { ok: false, error: 'Opción inválida.' }
  const org = await requireActiveOrganization()
  const res = await apiAction(`/organizations/${org.id}/`, 'PATCH', { retention_days: days })
  if (!res.ok) return failure(res)
  revalidatePath('/', 'layout')
  return { ok: true, data: undefined }
}

/** Auditoría filtrada, en CSV (hasta 5000 eventos). */
export async function exportAuditCsv(f: AuditFilters): Promise<ActionResult<{ csv: string; count: number }>> {
  const org = await requireActiveOrganization()
  const clean: AuditFilters = {
    category: f.category in AUDIT_CATEGORIES ? f.category : '',
    actor: /^\d+$/.test(f.actor) ? f.actor : '',
    q: String(f.q ?? '').slice(0, 100),
  }
  const rows: AuditEvent[] = []
  for (let page = 1; page <= 25; page++) {
    const res = await apiAction<Page<AuditEvent>>(`/organizations/${org.id}/audit/?${auditQuery(clean, page, 200)}`, 'GET')
    if (!res.ok) return failure(res)
    rows.push(...res.data.results)
    if (!res.data.next) break
  }
  const cell = (v: string) => {
    const s = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v
    return `"${s.replace(/"/g, '""')}"`
  }
  const when = (iso: string) => new Intl.DateTimeFormat('sv-SE', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Argentina/Buenos_Aires' }).format(new Date(iso))
  const lines = rows.map((e) => [when(e.created_at), e.actor?.full_name || e.actor_name || 'Sistema', e.verb_display, auditText(e), e.ip ?? ''].map(cell).join(';'))
  const header = ['Fecha', 'Persona', 'Tipo', 'Detalle', 'IP'].map(cell).join(';')
  return { ok: true, data: { csv: `﻿${[header, ...lines].join('\r\n')}\r\n`, count: rows.length } }
}

// ── Plan y cobro (Mercado Pago) ──────────────────────────────────────────────

/** Inicia el pago: devuelve el checkout de Mercado Pago (solo propietarios). */
export async function startCheckout(plan: string, cycle: string, payerEmail: string): Promise<ActionResult<string>> {
  if (!['shop', 'team', 'enterprise'].includes(plan) || !['monthly', 'annual'].includes(cycle)) return { ok: false, error: 'Opción inválida.' }
  const org = await requireActiveOrganization()
  const body: Record<string, string> = { plan, cycle }
  if (payerEmail.trim()) body.payer_email = payerEmail.trim()
  const res = await apiAction<{ init_point: string; simulated?: boolean }>(`/organizations/${org.id}/billing/`, 'POST', body)
  if (!res.ok) return failure(res)
  if (res.data.simulated) { // desarrollo sin Mercado Pago: el plan ya quedó activo
    revalidatePath('/', 'layout')
    return { ok: true, data: '/configuracion/plan?pago=simulado' }
  }
  const url = res.data.init_point
  // Solo el checkout de Mercado Pago (evita redirigir a cualquier lado).
  if (!/^https:\/\/([a-z0-9-]+\.)*mercadopago\.com(\.[a-z]{2})?\//i.test(url)) return { ok: false, error: 'Mercado Pago no devolvió el enlace de pago.' }
  return { ok: true, data: url }
}

/** Al volver del checkout: trae el estado desde Mercado Pago. */
export async function syncBilling(): Promise<ActionResult> {
  const org = await requireActiveOrganization()
  const res = await apiAction(`/organizations/${org.id}/billing/sync/`, 'POST')
  if (!res.ok) return failure(res)
  revalidatePath('/', 'layout')
  return { ok: true, data: undefined }
}

export async function cancelSubscription(): Promise<ActionResult> {
  const org = await requireActiveOrganization()
  const res = await apiAction(`/organizations/${org.id}/billing/cancel/`, 'POST')
  if (!res.ok) return failure(res)
  revalidatePath('/', 'layout')
  return { ok: true, data: undefined }
}
