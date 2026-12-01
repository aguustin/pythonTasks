'use client'

import { AlertTriangle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { addDaysIso, diffDays, taskSpan, timelineRange } from '@/lib/calendar'
import { colorVars } from '@/lib/palette'
import type { Column, Task } from '@/lib/tasks'

const ROW = 36
const ZOOM = { dias: 32, semanas: 12 } as const
type Zoom = keyof typeof ZOOM

const monthLabel = (day: string) => {
  const [y, m] = day.split('-').map(Number)
  return new Intl.DateTimeFormat('es-AR', { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, 1)))
}
const weekday = (day: string) => { const [y, m, d] = day.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d)).getUTCDay() }

/**
 * Cronograma (Gantt) del proyecto: una barra por tarea del inicio al vencimiento, con las
 * dependencias como flechas (en rojo si la tarea empieza antes de que termine la que la bloquea).
 * Arrastrar una barra la corre de fecha (con "Deshacer"); un clic abre la tarea. Con teclado,
 * las fechas se cambian desde el panel.
 */
export function TimelineView({ rows, byId, columns, today, color, onOpen, selectedId, onMove }: {
  rows: { task: Task; column: Column }[]
  byId: Map<number, Task>
  columns: Column[]
  today: string
  color: string
  onOpen: (id: number) => void
  selectedId: number | null
  /** Correr una tarea `delta` días (null si no se puede editar). */
  onMove: ((task: Task, delta: number) => void) | null
}) {
  const [zoom, setZoom] = useState<Zoom>('dias')
  const [drag, setDrag] = useState<{ id: number; startX: number; delta: number } | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const w = ZOOM[zoom]
  const doneColumns = new Set(columns.filter((c) => c.is_done).map((c) => c.id))

  const dated = rows
    .map((r) => ({ ...r, span: taskSpan(r.task) }))
    .filter((r): r is typeof r & { span: { from: string; to: string } } => r.span !== null)
    .sort((a, b) => a.span.from.localeCompare(b.span.from) || a.span.to.localeCompare(b.span.to) || a.task.id - b.task.id)
  const undated = rows.filter((r) => !taskSpan(r.task))
  const { start, days } = timelineRange(dated.map((r) => r.span), today)
  const x = (day: string) => diffDays(start, day) * w
  const rowOf = new Map(dated.map((r, i) => [r.task.id, i]))
  const allDays = Array.from({ length: days }, (_, i) => addDaysIso(start, i))
  const months = allDays.reduce<{ day: string; count: number }[]>((acc, d) => {
    if (acc.length && acc[acc.length - 1].day.slice(0, 7) === d.slice(0, 7)) acc[acc.length - 1].count++
    else acc.push({ day: d, count: 1 })
    return acc
  }, [])

  // Hoy queda a un tercio del área de días visible (en el celular la columna de títulos es angosta).
  const todayLeft = () => {
    const el = scroller.current
    if (!el) return 0
    const titles = el.querySelector<HTMLElement>('[data-timeline-titles]')?.offsetWidth ?? 240
    return Math.max(0, x(today) - Math.min(240, (el.clientWidth - titles) / 3))
  }
  const scrollToToday = () => scroller.current?.scrollTo({ left: todayLeft(), behavior: 'smooth' })
  useEffect(() => { scroller.current?.scrollTo({ left: todayLeft() }) }, [zoom]) // eslint-disable-line react-hooks/exhaustive-deps

  // Flechas de dependencia: del final de la que bloquea al inicio de la bloqueada.
  const arrows = dated.flatMap(({ task, span }) => (task.blocked_by ?? []).flatMap((blockerId) => {
    const blocker = byId.get(blockerId)
    const from = blocker && taskSpan(blocker)
    const fromRow = rowOf.get(blockerId)
    if (!blocker || !from || fromRow === undefined) return []
    const conflict = span.from <= from.to
    return [{ key: `${blockerId}-${task.id}`, x1: x(from.to) + w, y1: fromRow * ROW + ROW / 2, x2: x(span.from), y2: (rowOf.get(task.id) ?? 0) * ROW + ROW / 2, conflict }]
  }))

  const endDrag = (task: Task) => {
    if (!drag || drag.id !== task.id) return
    const { delta } = drag
    setDrag(null)
    if (delta !== 0) onMove?.(task, delta)
    else onOpen(task.id)
  }

  if (rows.length === 0) {
    return <p className="rounded-[var(--radius-md)] border border-dashed border-border bg-surface px-4 py-8 text-center text-[13px] text-subtle">No hay tareas para mostrar.</p>
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="mr-auto text-[12px] text-subtle">
          {onMove ? 'Arrastrá una barra para correr sus fechas; un clic abre la tarea.' : 'Un clic en una barra abre la tarea.'}
        </p>
        <div role="group" aria-label="Escala" className="flex rounded-[var(--radius-sm)] border border-border bg-surface-2 p-0.5">
          {(['dias', 'semanas'] as Zoom[]).map((z) => (
            <button key={z} type="button" aria-pressed={zoom === z} onClick={() => setZoom(z)}
              className={`h-7 rounded-[5px] px-2.5 text-[12.5px] font-medium ${zoom === z ? 'bg-surface text-text shadow-sm' : 'text-muted hover:text-text'}`}>
              {z === 'dias' ? 'Días' : 'Semanas'}
            </button>
          ))}
        </div>
        <button type="button" onClick={scrollToToday} className="h-8 rounded-[var(--radius-sm)] border border-border bg-surface px-2.5 text-[13px] hover:border-border-strong">Hoy</button>
      </div>

      {dated.length > 0 && (
        <div ref={scroller} className="relative overflow-x-auto rounded-[var(--radius-md)] border border-border bg-surface" role="region" aria-label="Cronograma del proyecto">
          <div className="flex w-max">
            {/* Títulos (fijos al hacer scroll horizontal) */}
            <div data-timeline-titles className="sticky left-0 z-20 w-32 shrink-0 border-r border-border bg-surface sm:w-60">
              <div className="h-12 border-b border-border px-3 pt-6 text-[11px] text-subtle">Tarea</div>
              <ol>
                {dated.map(({ task, column }) => (
                  <li key={task.id} style={{ height: ROW }} className={`flex items-center border-b border-border/60 px-3 ${selectedId === task.id ? 'bg-accent-subtle/50' : ''}`}>
                    <button type="button" onClick={() => onOpen(task.id)}
                      className={`min-w-0 flex-1 truncate text-left text-[13px] hover:underline ${column.is_done ? 'text-muted line-through' : 'text-text'}`}>
                      {task.title}
                    </button>
                  </li>
                ))}
              </ol>
            </div>

            {/* Grilla de días */}
            <div className="relative" style={{ width: days * w }}>
              <div className="sticky top-0 h-12 border-b border-border">
                <div className="flex h-6">
                  {months.map((m) => (
                    <div key={m.day} style={{ width: m.count * w }} className="truncate border-r border-border/60 px-1.5 pt-1 text-[11px] font-semibold capitalize text-muted">{monthLabel(m.day)}</div>
                  ))}
                </div>
                <div className="flex h-6">
                  {allDays.map((d) => {
                    const show = zoom === 'dias' || weekday(d) === 1
                    return (
                      <div key={d} style={{ width: w }} className={`shrink-0 text-center font-mono text-[10px] leading-6 ${d === today ? 'font-semibold text-accent-text' : 'text-subtle'}`}>
                        {show ? Number(d.slice(8)) : ''}
                      </div>
                    )
                  })}
                </div>
              </div>
              <div className="relative" style={{ height: dated.length * ROW }}>
                {/* Fines de semana y hoy */}
                {allDays.map((d) => (weekday(d) === 0 || weekday(d) === 6) && (
                  <div key={d} aria-hidden className="absolute inset-y-0 bg-surface-2/60" style={{ left: x(d), width: w }} />
                ))}
                <div aria-hidden className="absolute inset-y-0 z-10 w-0.5 bg-accent" style={{ left: x(today) + w / 2 }} />
                {dated.map((_, i) => <div key={i} aria-hidden className="absolute inset-x-0 border-b border-border/60" style={{ top: (i + 1) * ROW - 1 }} />)}

                <svg aria-hidden className="pointer-events-none absolute inset-0 z-10 overflow-visible" width={days * w} height={dated.length * ROW}>
                  <defs>
                    <marker id="tl-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
                      <path d="M0,0 L8,4 L0,8 z" fill="var(--color-subtle, #8a94a6)" />
                    </marker>
                    <marker id="tl-arrow-bad" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
                      <path d="M0,0 L8,4 L0,8 z" fill="var(--danger)" />
                    </marker>
                  </defs>
                  {arrows.map((a) => {
                    const midX = Math.max(a.x1 + 8, Math.min(a.x2 - 8, a.x1 + 8))
                    const d = a.x2 - 10 > a.x1
                      ? `M${a.x1},${a.y1} H${midX} V${a.y2} H${a.x2 - 2}`
                      : `M${a.x1},${a.y1} H${a.x1 + 8} V${(a.y1 + a.y2) / 2} H${a.x2 - 10} V${a.y2} H${a.x2 - 2}`
                    return <path key={a.key} d={d} fill="none" strokeWidth={1.5} stroke={a.conflict ? 'var(--danger)' : 'var(--color-subtle, #8a94a6)'}
                      strokeDasharray={a.conflict ? '4 3' : undefined} markerEnd={`url(#${a.conflict ? 'tl-arrow-bad' : 'tl-arrow'})`} />
                  })}
                </svg>

                {dated.map(({ task, column, span }, i) => {
                  const shift = drag?.id === task.id ? drag.delta : 0
                  const left = x(addDaysIso(span.from, shift))
                  const width = (diffDays(span.from, span.to) + 1) * w
                  const done = doneColumns.has(column.id)
                  const blockers = (task.blocked_by ?? []).map((id) => byId.get(id)).filter((b): b is Task => Boolean(b))
                  const conflict = blockers.some((b) => { const s = taskSpan(b); return s && span.from <= s.to })
                  const label = `${task.title}: ${span.from === span.to ? span.from : `${span.from} a ${span.to}`}${conflict ? '. Empieza antes de que termine una tarea que la bloquea' : ''}`
                  return (
                    <button key={task.id} type="button" title={label} aria-label={label}
                      onPointerDown={(e) => {
                        if (!onMove || e.button !== 0) return
                        e.currentTarget.setPointerCapture(e.pointerId)
                        setDrag({ id: task.id, startX: e.clientX, delta: 0 })
                      }}
                      onPointerMove={(e) => { if (drag?.id === task.id) setDrag({ ...drag, delta: Math.round((e.clientX - drag.startX) / w) }) }}
                      onPointerUp={() => endDrag(task)}
                      onPointerCancel={() => setDrag(null)}
                      onClick={(e) => { if (!onMove || e.detail === 0) onOpen(task.id) }}
                      style={{ ...colorVars(color), left, width: Math.max(width, w), top: i * ROW + 7, height: ROW - 14 }}
                      className={`absolute z-[15] flex items-center gap-1 overflow-visible rounded-[5px] px-1.5 text-left text-[11.5px] font-medium shadow-sm ${
                        // Contraste AA: texto blanco sobre el color claro del proyecto; texto oscuro sobre su par
                        // del tema oscuro. Terminadas: contorno del color y texto atenuado (no un fondo desteñido).
                        done
                          ? 'border-2 border-[var(--pc)] bg-surface text-muted line-through dark:border-[var(--pc-dark)]'
                          : 'bg-[var(--pc)] text-white dark:bg-[var(--pc-dark)] dark:text-bg'
                      } ${onMove ? 'cursor-grab touch-none active:cursor-grabbing' : ''} ${selectedId === task.id ? 'ring-2 ring-focus ring-offset-1' : ''} ${shift ? 'opacity-80' : ''}`}>
                      {conflict && <AlertTriangle aria-hidden size={12} className="shrink-0" />}
                      <span className={`whitespace-nowrap ${width < 120 ? 'absolute left-full ml-1.5 text-text' : 'truncate'}`}>{task.title}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          </div>
        </div>
      )}

      {undated.length > 0 && (
        <section aria-label="Tareas sin fechas">
          <h2 className="eyebrow mb-2">Sin fechas <span className="font-mono">{undated.length}</span></h2>
          <ul className="flex flex-wrap gap-1.5">
            {undated.map(({ task }) => (
              <li key={task.id}>
                <button type="button" onClick={() => onOpen(task.id)}
                  className="rounded-[var(--radius-sm)] border border-border bg-surface px-2 py-1 text-[12px] hover:border-border-strong">{task.title}</button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
