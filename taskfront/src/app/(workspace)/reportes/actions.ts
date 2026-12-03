'use server'

import { failure, type ActionResult } from '@/lib/forms'
import { apiAction } from '@/lib/server/dal'
import { requireActiveOrganization } from '@/lib/server/organization'
import { reportQuery, WEEK_OPTIONS } from '@/lib/server/reports'
import { PRIORITY_LABELS, type Priority } from '@/lib/tasks'

type Row = {
  id: number
  title: string
  project: string
  priority: Priority
  assignees: string[]
  created_at: string
  completed_at: string
  due_date: string | null
}

const TIME_ZONE = 'America/Argentina/Buenos_Aires'
const day = (iso: string) => new Intl.DateTimeFormat('en-CA', { timeZone: TIME_ZONE }).format(new Date(iso)) // AAAA-MM-DD

/** Celda CSV: comillas siempre; y sin fórmulas (un título "=…" no se ejecuta al abrirlo en Excel). */
function cell(value: string | number) {
  let s = String(value)
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`
  return `"${s.replace(/"/g, '""')}"`
}

/** Tareas completadas del período, en CSV (separador ";" para Excel en español). */
export async function exportCompletedCsv(weeks: number, board: number | null): Promise<ActionResult<{ csv: string; count: number }>> {
  if (!(WEEK_OPTIONS as readonly number[]).includes(weeks)) return { ok: false, error: 'Período inválido.' }
  if (board !== null && !(Number.isInteger(board) && board > 0)) return { ok: false, error: 'Proyecto inválido.' }
  const org = await requireActiveOrganization()
  const res = await apiAction<Row[]>(`/organizations/${org.id}/reports/completed/?${reportQuery(weeks, board)}`, 'GET')
  if (!res.ok) return failure(res)
  const header = ['Proyecto', 'Tarea', 'Responsables', 'Prioridad', 'Creada', 'Completada', 'Vencimiento', 'Días de resolución', 'A tiempo']
  const resolution = (t: Row) => (Math.max(0, Date.parse(t.completed_at) - Date.parse(t.created_at)) / 86_400_000).toFixed(1).replace('.', ',')
  const lines = res.data.map((t) => [
    t.project, t.title, t.assignees.join(', '), PRIORITY_LABELS[t.priority] ?? t.priority,
    day(t.created_at), day(t.completed_at), t.due_date ?? '',
    resolution(t), t.due_date ? (day(t.completed_at) <= t.due_date ? 'Sí' : 'No') : '',
  ].map(cell).join(';'))
  return { ok: true, data: { csv: `﻿${[header.map(cell).join(';'), ...lines].join('\r\n')}\r\n`, count: res.data.length } }
}

export type WorkloadTask = {
  id: number
  title: string
  due_date: string | null
  priority: Priority
  column: string
  board: { id: number; title: string; color: string }
  bucket: 'overdue' | 'this_week' | 'next_week' | 'later' | 'no_date'
}

/** Tareas abiertas de una persona (0 = sin responsable), con los filtros de la carga. */
export async function getWorkloadTasks(person: number, board: number | null, team: number | null): Promise<ActionResult<WorkloadTask[]>> {
  const ok = (n: number | null) => n === null || (Number.isInteger(n) && n > 0)
  if (!Number.isInteger(person) || person < 0 || !ok(board) || !ok(team)) return { ok: false, error: 'Filtro inválido.' }
  const org = await requireActiveOrganization()
  const q = [`person=${person}`, board ? `board=${board}` : '', team ? `team=${team}` : ''].filter(Boolean).join('&')
  const res = await apiAction<{ tasks: WorkloadTask[] }>(`/organizations/${org.id}/workload/?${q}`, 'GET')
  if (!res.ok) return failure(res)
  return { ok: true, data: res.data.tasks }
}
