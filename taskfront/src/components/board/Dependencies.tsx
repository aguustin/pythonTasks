'use client'

import { AlertTriangle, Check, Link2Off, Lock } from 'lucide-react'
import { SelectBox } from '@/components/ui/Select'

import { taskSpan } from '@/lib/calendar'
import { dueLabel, type Task } from '@/lib/tasks'

/**
 * Dependencias de la tarea (cronograma): "Bloqueada por" (editable) y "Bloquea a" (solo lectura).
 * Avisa si una que la bloquea sigue abierta o si esta empieza antes de que aquella termine.
 */
export function Dependencies({ task, tasks, isDone, today, canEdit, onAdd, onRemove, onOpen }: {
  task: Task
  /** Tarjetas del proyecto (sin subtareas). */
  tasks: Task[]
  isDone: (t: Task) => boolean
  today: string
  canEdit: boolean
  onAdd: (blockerId: number) => void
  onRemove: (blockerId: number) => void
  onOpen: (id: number) => void
}) {
  const byId = new Map(tasks.map((t) => [t.id, t]))
  const blockers = (task.blocked_by ?? []).map((id) => byId.get(id)).filter((t): t is Task => Boolean(t))
  const blocks = tasks.filter((t) => t.blocked_by?.includes(task.id))
  // No ofrecer las que ya dependen de esta (directa o indirectamente): armarían un ciclo.
  const dependents = new Set<number>()
  const pending = [task.id]
  while (pending.length) {
    const id = pending.pop()!
    for (const t of tasks) if (t.blocked_by?.includes(id) && !dependents.has(t.id)) { dependents.add(t.id); pending.push(t.id) }
  }
  const candidates = tasks
    .filter((t) => t.id !== task.id && !task.blocked_by?.includes(t.id) && !dependents.has(t.id))
    .sort((a, b) => a.title.localeCompare(b.title, 'es'))
  const mine = taskSpan(task)

  if (!canEdit && blockers.length === 0 && blocks.length === 0) return null

  const row = (t: Task, removable: boolean) => {
    const done = isDone(t)
    const span = taskSpan(t)
    const late = !done && mine && span && removable && mine.from <= span.to
    return (
      <li key={t.id} className="flex items-center gap-2 px-2.5 py-1.5 text-[13px]">
        {done
          ? <Check aria-label="Terminada" size={14} className="shrink-0 text-success" />
          : <Lock aria-label="Sin terminar" size={13} className="shrink-0 text-warning" />}
        <button type="button" onClick={() => onOpen(t.id)} className={`min-w-0 flex-1 truncate text-left hover:underline ${done ? 'text-muted line-through' : ''}`}>{t.title}</button>
        {t.due_date && <span className="shrink-0 font-mono text-[11px] text-subtle">{dueLabel(t.due_date, today)}</span>}
        {late && <AlertTriangle aria-label="Esta tarea empieza antes de que termine" size={13} className="shrink-0 text-danger" />}
        {removable && canEdit && (
          <button type="button" onClick={() => onRemove(t.id)} aria-label={`Quitar la dependencia de ${t.title}`} title="Quitar dependencia"
            className="grid size-6 shrink-0 place-items-center rounded-[var(--radius-sm)] text-subtle hover:bg-surface-2 hover:text-danger">
            <Link2Off aria-hidden size={13} />
          </button>
        )}
      </li>
    )
  }

  const conflict = blockers.some((b) => { const s = taskSpan(b); return !isDone(b) && mine && s && mine.from <= s.to })

  return (
    <section aria-labelledby="deps-title" className="space-y-2">
      <h3 id="deps-title" className="eyebrow">Dependencias</h3>
      <div>
        <p className="mb-1 text-[12px] text-muted">Bloqueada por</p>
        {blockers.length > 0
          ? <ul className="divide-y divide-border rounded-[var(--radius-md)] border border-border">{blockers.map((b) => row(b, true))}</ul>
          : <p className="text-[12px] text-subtle">Ninguna tarea.</p>}
        {conflict && (
          <p role="note" className="mt-1.5 flex items-start gap-1.5 text-[12px] text-danger">
            <AlertTriangle aria-hidden size={13} className="mt-px shrink-0" /> Empieza antes de que termine una tarea que la bloquea. Revisá las fechas.
          </p>
        )}
        {canEdit && candidates.length > 0 && (
          <label className="mt-2 block">
            <span className="sr-only">Agregar una tarea que bloquea a esta</span>
            <SelectBox value="" onChange={(e) => { if (e.target.value) onAdd(Number(e.target.value)) }}
              size="sm" className="w-full" selectClassName="text-muted">
              <option value="">+ Bloqueada por…</option>
              {candidates.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </SelectBox>
          </label>
        )}
      </div>
      {blocks.length > 0 && (
        <div>
          <p className="mb-1 text-[12px] text-muted">Bloquea a</p>
          <ul className="divide-y divide-border rounded-[var(--radius-md)] border border-border">{blocks.map((b) => row(b, false))}</ul>
        </div>
      )}
    </section>
  )
}
