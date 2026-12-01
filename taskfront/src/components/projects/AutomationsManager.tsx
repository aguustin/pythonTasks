'use client'

import { Plus, Trash2, Zap } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { useState } from 'react'

import { createAutomation, deleteAutomation, setAutomationEnabled, type Automation, type AutomationInput } from '@/app/(workspace)/proyectos/actions'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { SelectBox } from '@/components/ui/Select'
import { useToast } from '@/components/ui/Toast'
import { PRIORITY_LABELS, type Column, type Label, type Person, type Priority } from '@/lib/tasks'

const NETWORK = 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.'
const control = 'h-9 rounded-[var(--radius-sm)] border border-input-border bg-field px-2 text-[13px] outline-none focus-visible:border-focus'
const MAX = 20

type Action = AutomationInput['action']
const ACTIONS: { value: Action; label: string }[] = [
  { value: 'notify', label: 'avisar a' },
  { value: 'assign', label: 'asignar a' },
  { value: 'set_priority', label: 'poner prioridad' },
  { value: 'add_label', label: 'agregar la etiqueta' },
  { value: 'set_due', label: 'poner vencimiento en' },
]

/** La regla en palabras, completa (la API manda un resumen corto; acá se arma con los nombres actuales). */
function sentence(a: Automation, columns: Column[], people: Person[], labels: Label[]) {
  const col = columns.find((c) => c.id === a.column)?.name
  const when = a.trigger === 'task_moved' ? `Cuando una tarea pasa a «${col ?? '?'}»` : 'Cuando se crea una tarea'
  const who = (id: number | null) => people.find((p) => p.id === id)?.full_name ?? 'alguien sin acceso'
  const then = {
    notify: `avisar a ${a.audience === 'assignees' ? 'sus responsables' : a.audience === 'leaders' ? 'los líderes del proyecto' : who(a.user)}`,
    assign: `asignarla a ${who(a.user)}`,
    set_priority: `ponerle prioridad ${PRIORITY_LABELS[a.priority as Priority]?.toLowerCase() ?? ''}`,
    add_label: `agregarle la etiqueta «${labels.find((l) => l.id === a.label)?.name ?? '?'}»`,
    set_due: `si no tiene fecha, que venza ${a.days === 0 ? 'ese mismo día' : `en ${a.days} ${a.days === 1 ? 'día' : 'días'}`}`,
  }[a.action]
  return `${when}, ${then}.`
}

/**
 * Automatizaciones del proyecto (líder): "cuando pasa X, hacer Y". Pausar o activar se guarda al
 * momento; borrar pide confirmación. Lo que hace una regla queda en la actividad como automático.
 */
export function AutomationsManager({ projectId, automations, columns, people, labels, disabled }: {
  projectId: number
  automations: Automation[]
  columns: Column[]
  people: Person[]
  labels: Label[]
  disabled: boolean
}) {
  const router = useRouter()
  const toast = useToast()
  const doneColumn = columns.find((c) => c.is_done)
  const [form, setForm] = useState<AutomationInput>({ trigger: 'task_moved', column: doneColumn?.id ?? columns[0]?.id ?? null, action: 'notify', audience: 'leaders', user: null, label: null, priority: 'high', days: 1 })
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState<Automation | null>(null)
  const set = <K extends keyof AutomationInput>(k: K, v: AutomationInput[K]) => setForm((f) => ({ ...f, [k]: v }))

  const add = async () => {
    setBusy(true)
    const res = await createAutomation(projectId, form).catch(() => ({ ok: false as const, error: NETWORK }))
    setBusy(false)
    if (!res.ok) return toast({ tone: 'error', message: res.error })
    toast({ tone: 'success', message: 'Automatización creada.' })
    router.refresh()
  }

  const toggle = async (a: Automation) => {
    const res = await setAutomationEnabled(projectId, a.id, !a.enabled).catch(() => ({ ok: false as const, error: NETWORK }))
    if (!res.ok) toast({ tone: 'error', message: res.error })
    router.refresh()
  }

  const needsUser = form.action === 'assign' || (form.action === 'notify' && form.audience === 'user')

  return (
    <div className="space-y-4">
      {automations.length === 0
        ? <p className="text-[13px] text-subtle">Todavía no hay automatizaciones. Por ejemplo: «Cuando una tarea pasa a Hecho, avisar a los líderes».</p>
        : (
          <ul className="divide-y divide-border rounded-[var(--radius-md)] border border-border">
            {automations.map((a) => (
              <li key={a.id} className="flex items-center gap-3 px-3 py-2.5">
                <Zap aria-hidden size={15} className={a.enabled ? 'shrink-0 text-accent-text' : 'shrink-0 text-subtle'} />
                <p className={`min-w-0 flex-1 text-[13px] ${a.enabled ? '' : 'text-subtle line-through'}`}>{sentence(a, columns, people, labels)}</p>
                <label className="inline-flex shrink-0 items-center gap-1.5 text-[12px] text-muted">
                  <input type="checkbox" checked={a.enabled} disabled={disabled} onChange={() => void toggle(a)} className="accent-[var(--color-accent)]" />
                  {a.enabled ? 'Activa' : 'Pausada'}
                </label>
                <button type="button" disabled={disabled} onClick={() => setRemoving(a)} aria-label="Eliminar la automatización"
                  className="grid size-8 shrink-0 place-items-center rounded-[var(--radius-sm)] text-muted hover:bg-danger-bg hover:text-danger disabled:opacity-50">
                  <Trash2 aria-hidden size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}

      {!disabled && automations.length < MAX && (
        <form className="space-y-2 rounded-[var(--radius-md)] border border-dashed border-border p-3" onSubmit={(e) => { e.preventDefault(); void add() }}>
          <p className="text-[12px] font-semibold text-muted">Nueva automatización</p>
          <div className="flex flex-wrap items-center gap-2 text-[13px]">
            <span>Cuando</span>
            <label>
              <span className="sr-only">Disparador</span>
              <SelectBox value={form.trigger} onChange={(e) => set('trigger', e.target.value as AutomationInput['trigger'])}>
                <option value="task_moved">una tarea pasa a</option>
                <option value="task_created">se crea una tarea</option>
              </SelectBox>
            </label>
            {form.trigger === 'task_moved' && (
              <label>
                <span className="sr-only">Columna</span>
                <SelectBox value={form.column ?? ''} onChange={(e) => set('column', Number(e.target.value))}>
                  {columns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </SelectBox>
              </label>
            )}
            <span>,</span>
            <label>
              <span className="sr-only">Acción</span>
              <SelectBox value={form.action} onChange={(e) => set('action', e.target.value as Action)}>
                {ACTIONS.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
              </SelectBox>
            </label>
            {form.action === 'notify' && (
              <label>
                <span className="sr-only">A quién avisar</span>
                <SelectBox value={form.audience} onChange={(e) => set('audience', e.target.value as AutomationInput['audience'])}>
                  <option value="leaders">los líderes</option>
                  <option value="assignees">sus responsables</option>
                  <option value="user">una persona…</option>
                </SelectBox>
              </label>
            )}
            {needsUser && (
              <label>
                <span className="sr-only">Persona</span>
                <SelectBox value={form.user ?? ''} onChange={(e) => set('user', Number(e.target.value) || null)}>
                  <option value="">Elegí…</option>
                  {people.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
                </SelectBox>
              </label>
            )}
            {form.action === 'set_priority' && (
              <label>
                <span className="sr-only">Prioridad</span>
                <SelectBox value={form.priority} onChange={(e) => set('priority', e.target.value as Priority)}>
                  {(['urgent', 'high', 'medium', 'low'] as Priority[]).map((p) => <option key={p} value={p}>{PRIORITY_LABELS[p]}</option>)}
                </SelectBox>
              </label>
            )}
            {form.action === 'add_label' && (labels.length === 0
              ? <span className="text-[12px] text-subtle">Primero creá una etiqueta.</span>
              : (
                <label>
                  <span className="sr-only">Etiqueta</span>
                  <SelectBox value={form.label ?? ''} onChange={(e) => set('label', Number(e.target.value) || null)}>
                    <option value="">Elegí…</option>
                    {labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                  </SelectBox>
                </label>
              ))}
            {form.action === 'set_due' && (
              <label className="inline-flex items-center gap-1.5">
                <span className="sr-only">Días</span>
                <input type="number" min={0} max={365} value={form.days} onChange={(e) => set('days', Math.max(0, Math.min(365, Number(e.target.value) || 0)))}
                  className={`${control} w-20`} />
                <span>días</span>
              </label>
            )}
          </div>
          <Button type="submit" variant="secondary" disabled={busy}><Plus aria-hidden size={15} /> Crear automatización</Button>
        </form>
      )}
      {automations.length >= MAX && <p className="text-[12px] text-subtle">Llegaste al máximo de {MAX} automatizaciones por proyecto.</p>}

      <ConfirmDialog open={removing !== null} onClose={() => setRemoving(null)} title="¿Eliminar la automatización?"
        confirmLabel="Eliminar" pendingLabel="Eliminando…"
        onConfirm={async () => {
          if (!removing) return
          const res = await deleteAutomation(projectId, removing.id).catch(() => ({ ok: false as const, error: NETWORK }))
          if (!res.ok) return res.error
          toast({ tone: 'success', message: 'Automatización eliminada.' })
          router.refresh()
        }}>
        <p className="text-muted">Deja de aplicarse desde ahora. Lo que ya hizo no cambia. Si solo querés frenarla un tiempo, podés pausarla.</p>
      </ConfirmDialog>
    </div>
  )
}
