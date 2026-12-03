'use client'

import { ChevronRight } from 'lucide-react'
import Link from 'next/link'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { Fragment, useState, useTransition } from 'react'

import { getWorkloadTasks, type WorkloadTask } from '@/app/(workspace)/reportes/actions'
import { PriorityTag } from '@/components/board/TaskCard'
import { Avatar } from '@/components/ui/Badges'
import { SelectBox } from '@/components/ui/Select'
import { colorVars } from '@/lib/palette'
import { dueLabel } from '@/lib/tasks'

type Counts = { overdue: number; this_week: number; next_week: number; later: number; no_date: number; total: number; high: number }
type Person = { id: number; full_name: string } & Counts

const BUCKETS = [
  { key: 'overdue', label: 'Vencidas' },
  { key: 'this_week', label: 'Esta semana' },
  { key: 'next_week', label: 'Próxima semana' },
  { key: 'later', label: 'Más adelante' },
  { key: 'no_date', label: 'Sin fecha' },
] as const

/** Filtros de la carga en la URL (?proyecto=&equipo=). */
export function WorkloadControls({ board, team, boards, teams }: {
  board: number | null
  team: number | null
  boards: { id: number; title: string }[]
  teams: { id: number; name: string }[]
}) {
  const router = useRouter()
  const pathname = usePathname()
  const params = useSearchParams()
  const [loading, start] = useTransition()
  const go = (key: string, value: string) => {
    const next = new URLSearchParams(params.toString())
    if (value) next.set(key, value)
    else next.delete(key)
    start(() => router.replace(`${pathname}${next.size ? `?${next}` : ''}`, { scroll: false }))
  }
  return (
    <div className="flex flex-wrap items-center gap-2" aria-busy={loading}>
      {teams.length > 0 && (
        <label>
          <span className="sr-only">Equipo</span>
          <SelectBox value={team ?? ''} onChange={(e) => go('equipo', e.target.value)} className="max-w-52">
            <option value="">Todas las personas</option>
            {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </SelectBox>
        </label>
      )}
      <label>
        <span className="sr-only">Proyecto</span>
        <SelectBox value={board ?? ''} onChange={(e) => go('proyecto', e.target.value)} className="max-w-60">
          <option value="">Todos los proyectos</option>
          {boards.map((b) => <option key={b.id} value={b.id}>{b.title}</option>)}
        </SelectBox>
      </label>
    </div>
  )
}

/** Celda con intensidad según la cantidad (las vencidas, en rojo). */
function Cell({ n, max, danger }: { n: number; max: number; danger?: boolean }) {
  if (!n) return <td className="px-2 py-2 text-center font-mono text-subtle">·</td>
  const strength = Math.round(12 + (n / Math.max(1, max)) * 38)
  const color = danger ? 'var(--color-danger)' : 'var(--color-accent-indicator)'
  return (
    <td className="px-1.5 py-1.5 text-center">
      <span className={`inline-grid h-7 min-w-9 place-items-center rounded-[var(--radius-sm)] px-1.5 font-mono text-[13px] font-semibold ${danger ? 'text-danger' : 'text-text'}`}
        style={{ background: `color-mix(in srgb, ${color} ${strength}%, transparent)` }}>
        {n}
      </span>
    </td>
  )
}

export function WorkloadTable({ people, today, board, team }: { people: Person[]; today: string; board: number | null; team: number | null }) {
  const [open, setOpen] = useState<number | null>(null)
  const [tasks, setTasks] = useState<Record<number, WorkloadTask[] | 'error'>>({})
  const [, start] = useTransition()
  const max = Object.fromEntries(BUCKETS.map((b) => [b.key, Math.max(1, ...people.map((p) => p[b.key]))])) as Record<string, number>
  const maxTotal = Math.max(1, ...people.map((p) => p.total))

  const toggle = (id: number) => {
    const next = open === id ? null : id
    setOpen(next)
    if (next !== null && !tasks[next]) {
      start(async () => {
        const res = await getWorkloadTasks(next, board, team).catch(() => null)
        setTasks((all) => ({ ...all, [next]: res?.ok ? res.data : 'error' }))
      })
    }
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-[13px]">
        <thead>
          <tr className="border-b border-border text-left text-[12px] text-subtle">
            <th scope="col" className="px-5 py-2 font-medium">Persona</th>
            {BUCKETS.map((b) => <th key={b.key} scope="col" className="px-2 py-2 text-center font-medium">{b.label}</th>)}
            <th scope="col" className="w-1/5 px-3 py-2 font-medium">Abiertas</th>
            <th scope="col" className="px-5 py-2 text-right font-medium" title="Prioridad alta o urgente">Alta</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {people.map((p) => {
            const expanded = open === p.id
            const list = tasks[p.id]
            return (
              <Fragment key={p.id}>
                <tr className={p.total ? '' : 'text-muted'}>
                  <th scope="row" className="px-3 py-1.5 text-left font-medium">
                    <button type="button" onClick={() => toggle(p.id)} disabled={!p.total} aria-expanded={p.total ? expanded : undefined}
                      className="flex w-full min-w-0 items-center gap-2 rounded-[var(--radius-sm)] px-2 py-1 text-left enabled:hover:bg-surface-2 disabled:cursor-default">
                      <ChevronRight aria-hidden size={14} className={`shrink-0 text-subtle transition-transform ${expanded ? 'rotate-90' : ''} ${p.total ? '' : 'invisible'}`} />
                      {p.id ? <Avatar name={p.full_name} size={22} /> : <span aria-hidden className="size-[22px] shrink-0 rounded-full border border-dashed border-border-strong" />}
                      <span className={`truncate ${p.id ? '' : 'text-muted'}`}>{p.full_name}</span>
                      {!p.total && <span className="shrink-0 text-[11px] font-normal text-subtle">· sin tareas abiertas</span>}
                    </button>
                  </th>
                  {BUCKETS.map((b) => <Cell key={b.key} n={p[b.key]} max={max[b.key]} danger={b.key === 'overdue'} />)}
                  <td className="px-3 py-2">
                    <span className="flex items-center gap-2">
                      <span aria-hidden className="h-2 flex-1 overflow-hidden rounded-full bg-surface-2">
                        <span className="block h-full rounded-full bg-accent-indicator" style={{ width: `${(p.total / maxTotal) * 100}%` }} />
                      </span>
                      <span className="w-7 text-right font-mono">{p.total}</span>
                    </span>
                  </td>
                  <td className={`px-5 py-2 text-right font-mono ${p.high ? 'text-warning' : 'text-subtle'}`}>{p.high}</td>
                </tr>
                {expanded && (
                  <tr>
                    <td colSpan={BUCKETS.length + 3} className="bg-surface-2/50 px-5 py-3">
                      {list === undefined ? (
                        <p className="text-[13px] text-muted">Cargando tareas…</p>
                      ) : list === 'error' ? (
                        <p role="alert" className="text-[13px] text-danger">No se pudieron cargar las tareas.</p>
                      ) : (
                        <ul className="grid gap-1">
                          {list.map((t) => (
                            <li key={t.id}>
                              <Link href={`/proyectos/${t.board.id}?tarea=${t.id}`}
                                className="flex flex-wrap items-center gap-x-3 gap-y-0.5 rounded-[var(--radius-sm)] px-2 py-1.5 hover:bg-surface">
                                <span className={`w-24 shrink-0 font-mono text-[12px] ${t.bucket === 'overdue' ? 'text-danger' : 'text-muted'}`}>
                                  {t.due_date ? dueLabel(t.due_date, today) : 'Sin fecha'}
                                </span>
                                <span className="min-w-0 flex-1 truncate font-medium">{t.title}</span>
                                <PriorityTag priority={t.priority} />
                                <span className="flex items-center gap-1.5 text-[12px] text-muted">
                                  <span aria-hidden style={colorVars(t.board.color)} className="size-2 rounded-[2px] bg-[var(--pc)] dark:bg-[var(--pc-dark)]" />
                                  {t.board.title} · {t.column}
                                </span>
                              </Link>
                            </li>
                          ))}
                          {list.length >= 200 && <li className="px-2 text-[12px] text-subtle">Se muestran las primeras 200.</li>}
                        </ul>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
