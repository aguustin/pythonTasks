'use client'

import { Check, ListTree, Plus } from 'lucide-react'
import { useRef, useState } from 'react'

import { Avatar } from '@/components/ui/Badges'
import type { ActionResult } from '@/lib/forms'
import type { Column, Task } from '@/lib/tasks'

import { DueTag } from './TaskCard'

/**
 * Subtareas de una tarea (un solo nivel). Cada una es una tarea con su responsable, fecha y
 * estado: se abre en el mismo panel. Tildarla la pasa a la primera columna de terminadas;
 * destildarla, a la primera sin terminar.
 */
export function Subtasks({ subtasks, columns, today, canEdit, canToggle, onToggle, onOpen, onCreate }: {
  subtasks: Task[]
  columns: Column[]
  today: string
  canEdit: boolean
  canToggle: (task: Task) => boolean
  onToggle: (task: Task, done: boolean) => void
  onOpen: (id: number) => void
  onCreate: (title: string) => Promise<ActionResult<Task>>
}) {
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const doneColumns = new Set(columns.filter((c) => c.is_done).map((c) => c.id))
  const isDone = (t: Task) => doneColumns.has(t.column)
  const done = subtasks.filter(isDone).length

  const add = async () => {
    const clean = title.trim()
    if (!clean || busy) return
    setBusy(true)
    setError(null)
    const res = await onCreate(clean)
    setBusy(false)
    if (res.ok) setTitle('')
    else setError(res.error)
    input.current?.focus() // listo para la siguiente
  }

  if (subtasks.length === 0 && !canEdit) return null

  return (
    <section aria-labelledby="subtasks-title">
      <div className="flex items-center gap-2">
        <h3 id="subtasks-title" className="eyebrow inline-flex items-center gap-1.5"><ListTree aria-hidden size={13} /> Subtareas</h3>
        {subtasks.length > 0 && (
          <span className={`font-mono text-[11px] ${done === subtasks.length ? 'text-success' : 'text-subtle'}`}>{done}/{subtasks.length}</span>
        )}
      </div>
      {subtasks.length > 0 && (
        <ul className="mt-2 divide-y divide-border rounded-[var(--radius-md)] border border-border">
          {subtasks.map((s) => {
            const finished = isDone(s)
            const toggle = canToggle(s)
            return (
              <li key={s.id} data-subtask={s.id} className="flex items-center gap-2.5 px-2.5 py-1.5">
                <button type="button" disabled={!toggle} onClick={() => onToggle(s, !finished)} aria-pressed={finished}
                  aria-label={finished ? `Reabrir ${s.title}` : `Marcar ${s.title} como hecha`}
                  className={`grid size-[18px] shrink-0 place-items-center rounded-full border transition-colors disabled:cursor-not-allowed ${
                    finished ? 'border-success bg-success text-on-accent' : 'border-border-strong text-transparent enabled:hover:border-success enabled:hover:text-success'
                  }`}>
                  <Check aria-hidden size={12} strokeWidth={3} />
                </button>
                <button type="button" onClick={() => onOpen(s.id)} title="Abrir la subtarea"
                  className={`min-w-0 flex-1 truncate text-left text-[13px] hover:underline ${finished ? 'text-muted line-through' : 'text-text'}`}>
                  {s.title}
                </button>
                <DueTag due={s.due_date} done={finished} today={today} />
                {s.assignees.length > 0 && (
                  <span className="flex -space-x-1.5" title={s.assignees.map((a) => a.full_name).join(', ')}>
                    {s.assignees.slice(0, 2).map((a) => <Avatar key={a.id} name={a.full_name} size={20} />)}
                    <span className="sr-only">Responsables: {s.assignees.map((a) => a.full_name).join(', ')}</span>
                  </span>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {canEdit && (
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); void add() }}>
          <input ref={input} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} disabled={busy}
            aria-label="Nueva subtarea" placeholder="Agregar subtarea…"
            onKeyDown={(e) => { if (e.key === 'Escape' && title) { e.preventDefault(); e.stopPropagation(); setTitle('') } }}
            className="h-8 min-w-0 flex-1 rounded-[var(--radius-sm)] border border-input-border bg-field px-2.5 text-[13px] outline-none placeholder:text-subtle focus-visible:border-focus" />
          <button type="submit" disabled={busy || !title.trim()} aria-label="Agregar subtarea"
            className="grid size-8 place-items-center rounded-[var(--radius-sm)] border border-border text-muted hover:bg-surface-2 hover:text-text disabled:opacity-50">
            <Plus aria-hidden size={15} />
          </button>
        </form>
      )}
      {error && <p role="alert" className="mt-1.5 text-[12px] text-danger">{error}</p>}
    </section>
  )
}
