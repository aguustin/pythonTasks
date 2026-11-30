import 'server-only'

import type { Page } from '../activity.ts'
import type { AuditEvent } from '../audit.ts'
import { apiRead } from './dal.ts'

export const AUDIT_PAGE_SIZE = 50

export type AuditFilters = { category: string; actor: string; q: string }

export const auditQuery = (f: AuditFilters, page: number, size = AUDIT_PAGE_SIZE) => {
  const p = new URLSearchParams({ page: String(page), page_size: String(size) })
  if (f.category) p.set('category', f.category)
  if (f.actor) p.set('actor', f.actor)
  if (f.q) p.set('q', f.q)
  return p.toString()
}

/** Eventos de auditoría (solo propietarios y administradores; la API aplica la retención antes). */
export async function getAudit(orgId: number, f: AuditFilters, page: number): Promise<Page<AuditEvent>> {
  const res = await apiRead<Page<AuditEvent>>(`/organizations/${orgId}/audit/?${auditQuery(f, page)}`)
  if (res.ok) return res.data
  if (res.status === 404) return { count: 0, next: null, previous: null, results: [] } // página fuera de rango
  throw new Error('No se pudo cargar la auditoría.')
}
