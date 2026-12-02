import { History } from 'lucide-react'
import type { Metadata } from 'next'
import Link from 'next/link'

import { ActivityFilters } from '@/components/activity/ActivityFilters'
import { Avatar } from '@/components/ui/Badges'
import { buttonClass } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/EmptyState'
import { PageBar, PageBody } from '@/components/ui/PageHeader'
import { activityText, dayHeading, groupByDay, timeOf } from '@/lib/activity'
import { todayISO } from '@/lib/projects'
import { getActivityPage } from '@/lib/server/mywork'
import { getMembers, requireActiveOrganization } from '@/lib/server/organization'
import { getProjects } from '@/lib/server/projects'

export const metadata: Metadata = { title: 'Actividad' }

const PAGE_SIZE = 50
type Search = Promise<{ proyecto?: string; persona?: string; pagina?: string }>

/** Toda la actividad de los proyectos que la persona ve en la organización, por día y paginada. */
export default async function ActivityPage({ searchParams }: { searchParams: Search }) {
  const org = await requireActiveOrganization()
  const sp = await searchParams
  const board = /^\d+$/.test(sp.proyecto ?? '') ? Number(sp.proyecto) : null
  const actor = /^\d+$/.test(sp.persona ?? '') ? Number(sp.persona) : null
  const page = Math.max(1, Math.min(1000, Number(sp.pagina) || 1))
  const [activity, projects, members] = await Promise.all([
    getActivityPage(org.id, { page, board, actor, size: PAGE_SIZE }),
    getProjects(org.id),
    org.my_role === 'guest' ? Promise.resolve([]) : getMembers(org.id), // los invitados no ven la lista de personas
  ])
  const today = todayISO()
  const pages = Math.max(1, Math.ceil(activity.count / PAGE_SIZE))
  const pageHref = (n: number) => {
    const p = new URLSearchParams()
    if (board) p.set('proyecto', String(board))
    if (actor) p.set('persona', String(actor))
    if (n > 1) p.set('pagina', String(n))
    return p.size ? `/actividad?${p}` : '/actividad'
  }

  return (
    <>
      <PageBar title="Actividad" crumbs={[{ label: 'Inicio', href: '/inicio' }]} meta={org.name} />
      <PageBody className="max-w-3xl">
        <ActivityFilters projects={projects.map(({ id, title }) => ({ id, title }))}
          people={members.map((m) => ({ id: m.user.id, full_name: m.user.full_name }))} />
        {activity.results.length === 0 ? (
          <EmptyState icon={History} title={board || actor ? 'No hay actividad con estos filtros' : 'Todavía no hay actividad'}>
            Acá vas a ver quién creó, movió o comentó tareas en los proyectos que ves.
          </EmptyState>
        ) : (
          <div className="space-y-6">
            {groupByDay(activity.results).map((group) => (
              <section key={group.day} aria-labelledby={`dia-${group.day}`}>
                <h2 id={`dia-${group.day}`} className="eyebrow mb-2 first-letter:uppercase">{dayHeading(group.day, today)}</h2>
                <ol className="divide-y divide-border rounded-[var(--radius-md)] border border-border bg-surface">
                  {group.items.map((a) => {
                    const content = (
                      <>
                        <Avatar name={a.actor?.full_name ?? '?'} size={26} />
                        <div className="min-w-0 flex-1">
                          <p className="text-[13px] leading-snug"><span className="font-semibold">{a.actor?.full_name ?? 'Alguien'}</span> {activityText(a)}</p>
                          {a.board_title && <p className="mt-0.5 truncate text-[12px] text-subtle">{a.board_title}</p>}
                        </div>
                        <time dateTime={a.created_at} className="shrink-0 font-mono text-[11px] text-subtle">{timeOf(a.created_at)}</time>
                      </>
                    )
                    return (
                      <li key={a.id}>
                        {a.task ? (
                          <Link href={`/proyectos/${a.board}?tarea=${a.task}`} className="flex items-start gap-3 px-4 py-2.5 hover:bg-surface-2">{content}</Link>
                        ) : (
                          <div className="flex items-start gap-3 px-4 py-2.5">{content}</div>
                        )}
                      </li>
                    )
                  })}
                </ol>
              </section>
            ))}
          </div>
        )}
        {pages > 1 && (
          <nav aria-label="Páginas de actividad" className="mt-6 flex items-center justify-between">
            {page > 1 ? <Link className={buttonClass('secondary')} href={pageHref(page - 1)}>Más recientes</Link> : <span />}
            <span className="font-mono text-[11px] text-subtle">Página {page} de {pages}</span>
            {page < pages ? <Link className={buttonClass('secondary')} href={pageHref(page + 1)}>Anteriores</Link> : <span />}
          </nav>
        )}
      </PageBody>
    </>
  )
}
