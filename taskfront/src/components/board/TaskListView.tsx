'use client'

import { ArrowDown, ArrowUp, ListChecks } from 'lucide-react'
import { Fragment, useState } from 'react'

import { Avatar } from '@/components/ui/Badges'
import { fieldText, type CustomField } from '@/lib/fields'
import { dueLabel, LABEL_COLORS, PRIORITY_LABELS, type Category, type Column, type Priority, type Task } from '@/lib/tasks'

import { LabelChip } from './Labels'
import { DueTag, PriorityTag } from './TaskCard'

type SortKey = 'title' | 'column' | 'priority' | 'start' | 'due' | 'category'
const RANK: Record<Priority, number> = { urgent: 0, high: 1, medium: 2, low: 3 }

/**
 * Vista Lista del proyecto: las mismas tareas y filtros que el tablero, en una tabla ordenable.
 * Clic en una fila (o Enter sobre su título) abre el panel de la tarea.
 */
export function TaskListView({ tasks, columns, today, onOpen, selectedId, fields = [], categories = [] }: {
  tasks: { task: Task; column: Column }[]
  /** Campos personalizados: una columna por campo, después de las fijas. */
  fields?: CustomField[]
  /** Categorías del proyecto: columna propia y opción de agrupar. */
  categories?: Category[]
  columns: Column[]
  today: string
  onOpen: (taskId: number) => void
  selectedId: number | null
}) {
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'column', dir: 1 })
  const [grouped, setGrouped] = useState(false)
  const catIndex = new Map(categories.map((c, i) => [c.id, i]))
  const catOf = (t: Task) => (t.category ? categories.find((c) => c.id === t.category) ?? null : null)
  const colIndex = new Map(columns.map((c, i) => [c.id, i]))

  const value = ({ task, column }: { task: Task; column: Column }): string | number => {
    switch (sort.key) {
      case 'title': return task.title.toLowerCase()
      case 'column': return colIndex.get(column.id) ?? 0
      case 'priority': return RANK[task.priority]
      case 'start': return task.start_date ?? '9999'
      case 'due': return task.due_date ?? '9999'
      case 'category': return task.category ? catIndex.get(task.category) ?? 999 : 999
    }
  }
  const rows = [...tasks].sort((a, b) => {
    if (grouped) { // primero por categoría (en su orden; sin categoría al final), después el orden elegido
      const ga = a.task.category ? catIndex.get(a.task.category) ?? 999 : 999
      const gb = b.task.category ? catIndex.get(b.task.category) ?? 999 : 999
      if (ga !== gb) return ga - gb
    }
    const va = value(a)
    const vb = value(b)
    return (va < vb ? -1 : va > vb ? 1 : a.task.position - b.task.position) * sort.dir
  })
  const groupSize = (cat: number | null) => rows.filter((r) => (r.task.category ?? null) === cat).length

  const header = (key: SortKey, label: string, className = '') => {
    const active = sort.key === key
    return (
      <th scope="col" aria-sort={active ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'} className={`px-3 py-2 text-left font-normal ${className}`}>
        <button type="button" onClick={() => setSort({ key, dir: active ? (sort.dir === 1 ? -1 : 1) : 1 })}
          className="eyebrow inline-flex items-center gap-1 hover:text-text">
          {label}
          {active && (sort.dir === 1 ? <ArrowUp aria-hidden size={12} /> : <ArrowDown aria-hidden size={12} />)}
        </button>
      </th>
    )
  }

  if (rows.length === 0) {
    return <p className="rounded-[var(--radius-md)] border border-dashed border-border bg-surface px-4 py-8 text-center text-[13px] text-subtle">No hay tareas para mostrar.</p>
  }

  return (
    <div className="space-y-2">
    {categories.length > 0 && (
      <label className="inline-flex items-center gap-2 text-[13px]">
        <input type="checkbox" checked={grouped} onChange={(e) => setGrouped(e.target.checked)} className="accent-[var(--color-accent)]" />
        Agrupar por categoría
      </label>
    )}
    <div className="overflow-x-auto rounded-[var(--radius-md)] border border-border bg-surface">
      <table className="w-full min-w-[760px] text-[13px]">
        <thead className="border-b border-border">
          <tr>
            {header('title', 'Tarea', 'w-[34%]')}
            {header('column', 'Columna')}
            <th scope="col" className="eyebrow px-3 py-2 text-left font-normal">Responsables</th>
            {header('priority', 'Prioridad')}
            {header('start', 'Inicio')}
            {header('due', 'Vence')}
            {categories.length > 0 && header('category', 'Categoría')}
            {fields.map((f) => <th key={f.id} scope="col" className="eyebrow max-w-40 truncate px-3 py-2 text-left font-normal">{f.name}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map(({ task, column }, i) => (
            <Fragment key={task.id}>
            {grouped && (i === 0 || (rows[i - 1].task.category ?? null) !== (task.category ?? null)) && (
              <tr className="bg-surface-2/60">
                <th scope="colgroup" colSpan={7 + fields.length} className="px-3 py-1.5 text-left">
                  {catOf(task)
                    ? <span className={`rounded px-1.5 py-px text-[11px] font-semibold ${LABEL_COLORS[catOf(task)!.color].chip}`}>{catOf(task)!.name}</span>
                    : <span className="text-[12px] font-semibold text-muted">Sin categoría</span>}
                  <span className="ml-2 font-mono text-[11px] font-normal text-subtle">{groupSize(task.category ?? null)}</span>
                </th>
              </tr>
            )}
            <tr data-task-id={task.id} onClick={() => onOpen(task.id)}
              className={`cursor-pointer hover:bg-surface-2 ${selectedId === task.id ? 'bg-accent-subtle/50' : ''}`}>
              <td className="px-3 py-2">
                <button type="button" onClick={(e) => { e.stopPropagation(); onOpen(task.id) }}
                  className={`text-left hover:underline ${column.is_done ? 'text-muted line-through' : 'text-text'}`}>
                  {task.title}
                </button>
                {((task.labels?.length ?? 0) > 0 || (task.checklist_total ?? 0) > 0) && (
                  <div className="mt-1 flex flex-wrap items-center gap-1">
                    {task.labels?.map((l) => <LabelChip key={l.id} label={l} />)}
                    {(task.checklist_total ?? 0) > 0 && (
                      <span className="inline-flex items-center gap-1 font-mono text-[11px] text-subtle">
                        <ListChecks aria-hidden size={12} /> {task.checklist_done}/{task.checklist_total}
                      </span>
                    )}
                  </div>
                )}
              </td>
              <td className="px-3 py-2 text-muted">{column.name}</td>
              <td className="px-3 py-2">
                {task.assignees.length === 0 ? <span className="text-subtle">—</span> : (
                  <span className="flex" aria-label={task.assignees.map((a) => a.full_name).join(', ')}>
                    {task.assignees.slice(0, 3).map((a, i) => (
                      <span key={a.id} title={a.full_name} className={`rounded-full ${i ? 'ml-0.5' : ''}`}><Avatar name={a.full_name} size={22} /></span>
                    ))}
                  </span>
                )}
              </td>
              <td className="px-3 py-2">{task.priority === 'medium' ? <span className="text-muted">{PRIORITY_LABELS.medium}</span> : <PriorityTag priority={task.priority} />}</td>
              <td className="px-3 py-2 font-mono text-[12px] text-muted">{task.start_date ? dueLabel(task.start_date, today) : '—'}</td>
              <td className="px-3 py-2">{task.due_date ? <DueTag due={task.due_date} done={column.is_done} today={today} /> : <span className="text-subtle">—</span>}</td>
              {categories.length > 0 && (
                <td className="px-3 py-2">
                  {catOf(task) ? <span className={`whitespace-nowrap rounded px-1.5 py-px text-[11px] font-semibold ${LABEL_COLORS[catOf(task)!.color].chip}`}>{catOf(task)!.name}</span> : <span className="text-subtle">—</span>}
                </td>
              )}
              {fields.map((f) => {
                const text = fieldText(f, task.custom?.[String(f.id)])
                return <td key={f.id} className={`max-w-48 truncate px-3 py-2 ${f.kind === 'number' ? 'text-right font-mono text-[12px]' : ''} ${text ? '' : 'text-subtle'}`}>{text || '—'}</td>
              })}
            </tr>
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
    </div>
  )
}
