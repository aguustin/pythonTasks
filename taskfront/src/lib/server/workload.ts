import 'server-only'

import { apiRead } from './dal.ts'

export type WorkloadCounts = { overdue: number; this_week: number; next_week: number; later: number; no_date: number; total: number; high: number }

export type Workload = {
  today: string
  this_week_end: string
  next_week_end: string
  people: ({ id: number; full_name: string } & WorkloadCounts)[]
  unassigned: WorkloadCounts
  boards: { id: number; title: string }[]
  teams: { id: number; name: string }[]
}

export const workloadQuery = (board: number | null, team: number | null) =>
  [board ? `board=${board}` : '', team ? `team=${team}` : ''].filter(Boolean).join('&')

/** Carga del equipo (tareas abiertas de los proyectos que la persona ve). null: filtro inválido. */
export async function getWorkload(orgId: number, board: number | null, team: number | null): Promise<Workload | null> {
  const res = await apiRead<Workload>(`/organizations/${orgId}/workload/?${workloadQuery(board, team)}`)
  if (res.ok) return res.data
  if (res.status === 400) return null
  throw new Error('No se pudo cargar la carga del equipo.')
}
