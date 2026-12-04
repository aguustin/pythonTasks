/** Auditoría de la organización: tipos y textos ("quién hizo qué"). */
import { ROLE_LABELS, type OrgRole } from './labels.ts'
import { BOARD_ROLE_LABELS, type BoardRole } from './projects.ts'

export type AuditEvent = {
  id: number
  verb: string
  verb_display: string
  actor: { id: number; full_name: string; email: string } | null
  actor_name: string
  target: string
  data: Record<string, unknown>
  ip: string | null
  created_at: string
}

export const AUDIT_CATEGORIES = {
  member: 'Integrantes',
  invitation: 'Invitaciones',
  team: 'Equipos',
  project: 'Proyectos',
  org: 'Configuración',
} as const
export type AuditCategory = keyof typeof AUDIT_CATEGORIES

export const RETENTION_OPTIONS = [90, 180, 365, 730] as const
export const retentionLabel = (days: number | null) =>
  days === null ? 'Sin límite' : days >= 365 ? `${days / 365} ${days === 365 ? 'año' : 'años'}` : `${days} días`

const q = (v: unknown) => `«${String(v ?? '')}»`
const orgRole = (r: unknown) => (ROLE_LABELS[r as OrgRole] ?? String(r ?? '')).toLowerCase()
const boardRole = (r: unknown) => (BOARD_ROLE_LABELS[r as BoardRole] ?? String(r ?? '')).toLowerCase()
const change = (v: unknown) => (v && typeof v === 'object' ? (v as { from?: unknown; to?: unknown }) : {})
const VISIBILITY: Record<string, string> = { private: 'solo miembros', organization: 'toda la organización' }

/** Qué hizo (sin el nombre de quien lo hizo, que se muestra aparte). */
export function auditText(e: Pick<AuditEvent, 'verb' | 'target' | 'data'>): string {
  const d = e.data ?? {}
  const t = e.target
  switch (e.verb) {
    case 'org_created': return `creó la organización ${q(t)}`
    case 'org_updated': {
      const c = (d.changes ?? {}) as Record<string, { from: unknown; to: unknown }>
      const parts: string[] = []
      if (c.name) parts.push(`cambió el nombre de ${q(c.name.from)} a ${q(c.name.to)}`)
      if (c.project_creation) parts.push(c.project_creation.to === 'managers' ? 'limitó la creación de proyectos a administradores' : 'permitió que los integrantes creen proyectos')
      if (c.retention_days) parts.push(`cambió la retención de datos a ${retentionLabel(c.retention_days.to as number | null).toLowerCase()}`)
      return parts.join(' y ') || 'cambió la configuración'
    }
    case 'org_webhook_created': return `creó un webhook hacia ${t}`
    case 'org_webhook_deleted': return `eliminó el webhook hacia ${t}`
    case 'org_plan_changed': return `cambió el plan a ${q(t)}`
    case 'org_subscription_cancelled': return `canceló la suscripción del plan ${q(t)}`
    case 'member_joined': return `se sumó a la organización como ${orgRole(d.role)}`
    case 'member_role_changed': return `cambió el rol de ${t}: de ${orgRole(d.from)} a ${orgRole(d.to)}`
    case 'member_removed': return `quitó a ${t} de la organización`
    case 'member_left': return 'salió de la organización'
    case 'invitation_created': return t === 'link abierto' ? `creó un link de invitación (${orgRole(d.role)})` : `invitó a ${t} como ${orgRole(d.role)}`
    case 'invitation_revoked': return t === 'link abierto' ? 'revocó un link de invitación' : `revocó la invitación de ${t}`
    case 'team_created': return `creó el equipo ${q(t)}`
    case 'team_renamed': return `renombró el equipo ${q(d.from)} a ${q(t)}`
    case 'team_deleted': return `eliminó el equipo ${q(t)}`
    case 'team_member_added': return `sumó a ${String(d.person ?? '')} al equipo ${q(t)}`
    case 'team_member_removed': return `sacó a ${String(d.person ?? '')} del equipo ${q(t)}`
    case 'project_created': return d.duplicated_from ? `creó el proyecto ${q(t)} (copia de ${q(d.duplicated_from)})` : `creó el proyecto ${q(t)}`
    case 'project_deleted': return `eliminó el proyecto ${q(t)}${typeof d.tasks === 'number' ? ` (${d.tasks} ${d.tasks === 1 ? 'tarea' : 'tareas'})` : ''}`
    case 'project_archived': return `archivó el proyecto ${q(t)}`
    case 'project_restored': return `restauró el proyecto ${q(t)}`
    case 'project_access_changed': {
      const v = change(d.visibility)
      const r = change(d.organization_role)
      if (v.from !== v.to) return `cambió el acceso de ${q(t)} a ${VISIBILITY[String(v.to)] ?? String(v.to)}`
      return `cambió el permiso de la organización en ${q(t)} a ${boardRole(r.to)}`
    }
    case 'project_member_added': return `sumó a ${String(d.person ?? '')} a ${q(t)} como ${boardRole(d.role)}`
    case 'project_member_updated': return `cambió el permiso de ${String(d.person ?? '')} en ${q(t)} a ${boardRole(d.role)}`
    case 'project_member_removed': return `quitó a ${String(d.person ?? '')} de ${q(t)}`
    default: return e.target ? `${e.verb} · ${t}` : e.verb
  }
}
