'use client'

import { Plus, Trash2, X } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { useState } from 'react'

import { createField, deleteField, updateField } from '@/app/(workspace)/proyectos/actions'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { SelectBox } from '@/components/ui/Select'
import { useToast } from '@/components/ui/Toast'
import { FIELD_KIND_LABELS, MAX_FIELDS, type CustomField, type FieldKind, type FieldOption } from '@/lib/fields'

const NETWORK = 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.'
const control = 'h-8 rounded-[var(--radius-sm)] border border-input-border bg-field px-2 text-[13px] outline-none focus-visible:border-focus'

type Removing = { kind: 'field'; field: CustomField } | { kind: 'option'; field: CustomField; option: FieldOption }

/**
 * Campos personalizados del proyecto (líder). Renombrar y agregar opciones se guarda al momento;
 * borrar un campo o una opción pide confirmación: los valores cargados se pierden (no hay "Deshacer").
 */
export function FieldsManager({ projectId, fields, disabled }: { projectId: number; fields: CustomField[]; disabled: boolean }) {
  const router = useRouter()
  const toast = useToast()
  const [name, setName] = useState('')
  const [kind, setKind] = useState<FieldKind>('select')
  const [options, setOptions] = useState('')
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState<Removing | null>(null)

  const save = async (field: CustomField, changes: { name?: string; options?: FieldOption[] | { label: string }[] }) => {
    if (changes.name !== undefined && changes.name.trim() === field.name) return
    const res = await updateField(projectId, field.id, changes).catch(() => ({ ok: false as const, error: NETWORK }))
    if (!res.ok) toast({ tone: 'error', message: `No se guardó el cambio. ${res.error}` })
    router.refresh()
  }

  const add = async () => {
    if (!name.trim() || busy) return
    const opts = options.split(',').map((o) => o.trim()).filter(Boolean)
    if (kind === 'select' && opts.length === 0) return toast({ tone: 'error', message: 'Escribí al menos una opción, separadas por coma.' })
    setBusy(true)
    const res = await createField(projectId, { name, kind, options: opts.map((label) => ({ label })) }).catch(() => ({ ok: false as const, error: NETWORK }))
    setBusy(false)
    if (!res.ok) return toast({ tone: 'error', message: res.error })
    setName('')
    setOptions('')
    router.refresh()
  }

  return (
    <div className="space-y-3">
      {fields.length === 0 && <p className="text-[13px] text-subtle">Todavía no hay campos. Sirven para datos propios de este proyecto: cliente, monto, zona, n.º de pedido…</p>}
      <ul className="divide-y divide-border rounded-[var(--radius-md)] border border-border empty:hidden">
        {fields.map((f) => (
          <li key={f.id} className="space-y-2 px-3 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <input key={f.name} defaultValue={f.name} maxLength={40} disabled={disabled} aria-label={`Nombre del campo ${f.name}`}
                onBlur={(e) => void save(f, { name: e.target.value })}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() } }}
                className={`${control} min-w-32 flex-1`} />
              <span className="rounded border border-border px-1.5 py-0.5 text-[11px] text-muted">{FIELD_KIND_LABELS[f.kind]}</span>
              <button type="button" disabled={disabled} onClick={() => setRemoving({ kind: 'field', field: f })} aria-label={`Eliminar el campo ${f.name}`}
                className="grid size-8 place-items-center rounded-[var(--radius-sm)] text-muted hover:bg-danger-bg hover:text-danger disabled:opacity-50">
                <Trash2 aria-hidden size={15} />
              </button>
            </div>
            {f.kind === 'select' && (
              <div className="flex flex-wrap items-center gap-1.5">
                {f.options.map((o) => (
                  <span key={o.id} className="inline-flex items-center gap-1 rounded-full border border-border py-0.5 pl-2 pr-1 text-[12px]">
                    {o.label}
                    {!disabled && f.options.length > 1 && (
                      <button type="button" onClick={() => setRemoving({ kind: 'option', field: f, option: o })} aria-label={`Quitar la opción ${o.label} de ${f.name}`}
                        className="grid size-4 place-items-center rounded-full text-subtle hover:text-danger"><X aria-hidden size={11} /></button>
                    )}
                  </span>
                ))}
                {!disabled && f.options.length < 20 && (
                  <input placeholder="+ Opción" maxLength={40} aria-label={`Nueva opción para ${f.name}`}
                    onKeyDown={(e) => {
                      if (e.key !== 'Enter') return
                      e.preventDefault()
                      const label = e.currentTarget.value.trim()
                      if (!label) return
                      e.currentTarget.value = ''
                      void save(f, { options: [...f.options, { label }] })
                    }}
                    className={`${control} h-7 w-28 text-[12px]`} />
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
      {!disabled && fields.length < MAX_FIELDS && (
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void add() }}>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} aria-label="Nombre del campo nuevo"
            placeholder="Nuevo campo (ej.: Cliente)" className={`${control} h-9 min-w-40 flex-1`} />
          <label>
            <span className="sr-only">Tipo del campo nuevo</span>
            <SelectBox value={kind} onChange={(e) => setKind(e.target.value as FieldKind)}>
              {(Object.keys(FIELD_KIND_LABELS) as FieldKind[]).map((k) => <option key={k} value={k}>{FIELD_KIND_LABELS[k]}</option>)}
            </SelectBox>
          </label>
          {kind === 'select' && (
            <input value={options} onChange={(e) => setOptions(e.target.value)} aria-label="Opciones, separadas por coma"
              placeholder="Opciones: Norte, Sur, Centro" className={`${control} h-9 min-w-48 flex-1`} />
          )}
          <Button type="submit" variant="secondary" disabled={busy || !name.trim()}><Plus aria-hidden size={15} /> Agregar</Button>
        </form>
      )}
      {fields.length >= MAX_FIELDS && <p className="text-[12px] text-subtle">Llegaste al máximo de {MAX_FIELDS} campos por proyecto.</p>}
      <ConfirmDialog open={removing !== null} onClose={() => setRemoving(null)}
        title={removing?.kind === 'option' ? `¿Quitar la opción «${removing.option.label}»?` : `¿Eliminar el campo «${removing?.field.name ?? ''}»?`}
        confirmLabel={removing?.kind === 'option' ? 'Quitar opción' : 'Eliminar campo'} pendingLabel="Aplicando…"
        onConfirm={async () => {
          if (!removing) return
          const res = await (removing.kind === 'field'
            ? deleteField(projectId, removing.field.id)
            : updateField(projectId, removing.field.id, { options: removing.field.options.filter((o) => o.id !== removing.option.id) })
          ).catch(() => ({ ok: false as const, error: NETWORK }))
          if (!res.ok) return res.error
          toast({ tone: 'success', message: removing.kind === 'field' ? 'Campo eliminado.' : 'Opción quitada.' })
          router.refresh()
        }}>
        <p className="text-muted">
          {removing?.kind === 'option'
            ? 'Las tareas que la tenían quedan sin valor en este campo. No se puede deshacer.'
            : 'Se borra el valor de este campo en todas las tareas del proyecto. No se puede deshacer.'}
        </p>
      </ConfirmDialog>
    </div>
  )
}
