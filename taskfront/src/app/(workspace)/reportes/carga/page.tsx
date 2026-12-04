import { Users } from 'lucide-react'
import type { Metadata } from 'next'

import { PlanGate } from '@/components/plans/PlanGate'
import { WorkloadControls, WorkloadTable } from '@/components/reports/Workload'
import { EmptyState } from '@/components/ui/EmptyState'
import { Card, PageBar, PageBody } from '@/components/ui/PageHeader'
import { formatDate } from '@/lib/format'
import { isManager } from '@/lib/permissions'
import { hasFeature } from '@/lib/plans'
import { requireActiveOrganization } from '@/lib/server/organization'
import { getWorkload } from '@/lib/server/workload'

import { REPORT_TABS } from '../tabs'

export const metadata: Metadata = { title: 'Carga del equipo' }

const id = (v: string | undefined) => {
  const n = Number(v)
  return Number.isInteger(n) && n > 0 ? n : null
}

/**
 * Carga del equipo: tareas abiertas de cada persona por vencimiento, para repartir mejor el
 * trabajo. Cuenta solo los proyectos activos que la persona ve.
 */
export default async function WorkloadPage({ searchParams }: { searchParams: Promise<{ proyecto?: string; equipo?: string }> }) {
  const org = await requireActiveOrganization()
  if (!hasFeature(org, 'workload')) {
    return (
      <>
        <PageBar title="Reportes" tabs={REPORT_TABS} activeTab="carga" meta={org.name} />
        <PageBody><PlanGate feature="workload" planName={org.plan_name} manager={isManager(org.my_role)} /></PageBody>
      </>
    )
  }
  const q = await searchParams
  let board = id(q.proyecto)
  let team = id(q.equipo)
  let data = await getWorkload(org.id, board, team)
  if (!data) {
    board = null
    team = null
    data = (await getWorkload(org.id, null, null))!
  }
  const u = data.unassigned
  const people = [...data.people, ...(u.total && !team ? [{ id: 0, full_name: 'Sin responsable', ...u }] : [])]
  const busiest = data.people.reduce<(typeof data.people)[number] | null>((a, p) => (!a || p.total > a.total ? p : a), null)

  return (
    <>
      <PageBar title="Reportes" tabs={REPORT_TABS} activeTab="carga" meta={org.name}
        actions={<WorkloadControls board={board} team={team} boards={data.boards} teams={data.teams} />} />
      <PageBody className="max-w-6xl space-y-5">
        {data.people.length === 0 && !u.total ? (
          <EmptyState icon={Users} title="Todavía no hay tareas abiertas">
            Cuando haya tareas con responsables en los proyectos que ves, acá vas a ver cuánto tiene cada persona.
          </EmptyState>
        ) : (
          <Card title="Tareas abiertas por persona" flush
            description={`Por vencimiento: esta semana es hasta el domingo ${formatDate(`${data.this_week_end}T12:00:00Z`)}. Una tarea con varios responsables cuenta para cada uno. Tocá una persona para ver sus tareas.`}>
            {(busiest?.total || (u.total > 0 && !team)) ? (
              <p className="border-b border-border px-5 py-2.5 text-[13px] text-muted">
                {busiest && busiest.total > 0 && <>Más cargada: <span className="font-medium text-text">{busiest.full_name}</span> ({busiest.total} abiertas)</>}
                {busiest && busiest.total > 0 && u.total > 0 && !team && ' · '}
                {u.total > 0 && !team && <>{u.total} {u.total === 1 ? 'tarea sin responsable' : 'tareas sin responsable'}</>}
              </p>
            ) : null}
            <WorkloadTable people={people} today={data.today} board={board} team={team} />
          </Card>
        )}
      </PageBody>
    </>
  )
}
