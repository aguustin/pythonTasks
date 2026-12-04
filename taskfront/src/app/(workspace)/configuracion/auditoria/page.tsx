import { ShieldCheck } from 'lucide-react'
import type { Metadata } from 'next'
import Link from 'next/link'

import { AuditControls } from '@/components/audit/AuditControls'
import { PlanGate } from '@/components/plans/PlanGate'
import { Avatar } from '@/components/ui/Badges'
import { EmptyState } from '@/components/ui/EmptyState'
import { PageBar, PageBody } from '@/components/ui/PageHeader'
import { AUDIT_CATEGORIES, auditText, retentionLabel } from '@/lib/audit'
import { isManager } from '@/lib/permissions'
import { hasFeature } from '@/lib/plans'
import { AUDIT_PAGE_SIZE, getAudit } from '@/lib/server/audit'
import { getMembers, requireActiveOrganization } from '@/lib/server/organization'

export const metadata: Metadata = { title: 'Auditoría' }

const when = (iso: string) => new Intl.DateTimeFormat('es-AR', {
  day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'America/Argentina/Buenos_Aires',
}).format(new Date(iso))

type Search = Promise<{ categoria?: string; persona?: string; q?: string; pagina?: string }>

/**
 * Auditoría de la organización (propietarios y administradores): quién hizo qué con las personas,
 * el acceso y los proyectos. A diferencia de la actividad de un proyecto, sobrevive si se lo borra.
 */
export default async function AuditPage({ searchParams }: { searchParams: Search }) {
  const org = await requireActiveOrganization()
  const crumbs = [{ label: 'Configuración', href: '/configuracion' }]
  if (!isManager(org.my_role)) {
    return (
      <>
        <PageBar title="Auditoría" crumbs={crumbs} meta={org.name} />
        <PageBody>
          <EmptyState icon={ShieldCheck} title="Solo para propietarios y administradores">
            La auditoría registra los cambios de personas, acceso y proyectos de la organización.
          </EmptyState>
        </PageBody>
      </>
    )
  }
  if (!hasFeature(org, 'audit')) {
    return (
      <>
        <PageBar title="Auditoría" crumbs={crumbs} meta={org.name} />
        <PageBody><PlanGate feature="audit" planName={org.plan_name} manager /></PageBody>
      </>
    )
  }
  const sp = await searchParams
  const filters = {
    category: sp.categoria && sp.categoria in AUDIT_CATEGORIES ? sp.categoria : '',
    actor: /^\d+$/.test(sp.persona ?? '') ? sp.persona! : '',
    q: (sp.q ?? '').slice(0, 100),
  }
  const page = Math.max(1, Number(sp.pagina) || 1)
  const [data, members] = await Promise.all([getAudit(org.id, filters, page), getMembers(org.id)])
  const pages = Math.max(1, Math.ceil(data.count / AUDIT_PAGE_SIZE))
  const pageHref = (n: number) => {
    const p = new URLSearchParams(Object.entries(sp).filter(([k, v]) => k !== 'pagina' && typeof v === 'string' && v) as [string, string][])
    if (n > 1) p.set('pagina', String(n))
    return p.size ? `/configuracion/auditoria?${p}` : '/configuracion/auditoria'
  }

  return (
    <>
      <PageBar title="Auditoría" crumbs={crumbs} meta={`${org.name} · ${data.count} ${data.count === 1 ? 'evento' : 'eventos'}`} />
      <PageBody className="max-w-5xl">
        <AuditControls people={members.map((m) => ({ id: m.user.id, full_name: m.user.full_name }))} />
        {data.results.length === 0 ? (
          <EmptyState icon={ShieldCheck} title={filters.category || filters.actor || filters.q ? 'Ningún evento coincide con los filtros' : 'Todavía no hay eventos'}>
            Se registran los cambios de integrantes, invitaciones, equipos, configuración y proyectos.
          </EmptyState>
        ) : (
          <ol className="divide-y divide-border rounded-[var(--radius-md)] border border-border bg-surface">
            {data.results.map((e) => {
              const name = e.actor?.full_name || e.actor_name || 'Sistema'
              return (
                <li key={e.id} className="flex items-start gap-3 px-4 py-2.5">
                  <Avatar name={name} size={24} />
                  <div className="min-w-0 flex-1">
                    <p className="text-[13px] leading-snug"><span className="font-semibold">{name}</span> {auditText(e)}</p>
                    <p className="mt-0.5 text-[11.5px] text-subtle">
                      <time dateTime={e.created_at}>{when(e.created_at)}</time>
                      {e.ip && <> · <span className="font-mono">{e.ip}</span></>}
                    </p>
                  </div>
                </li>
              )
            })}
          </ol>
        )}
        {pages > 1 && (
          <nav aria-label="Páginas" className="mt-4 flex items-center justify-between text-[13px]">
            {page > 1 ? <Link href={pageHref(page - 1)} className="font-semibold text-accent-text hover:underline">← Más nuevos</Link> : <span />}
            <span className="text-subtle">Página {page} de {pages}</span>
            {page < pages ? <Link href={pageHref(page + 1)} className="font-semibold text-accent-text hover:underline">Más viejos →</Link> : <span />}
          </nav>
        )}
        <p className="mt-6 text-[12px] text-subtle">
          Retención: {retentionLabel(org.retention_days).toLowerCase()}. {org.retention_days ? 'Los eventos más viejos se borran solos.' : 'Se guarda todo.'}{' '}
          <Link href="/configuracion" className="underline underline-offset-2 hover:no-underline">Cambiar</Link>
        </p>
      </PageBody>
    </>
  )
}
