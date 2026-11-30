'use client'

import { fieldText, type CustomField, type CustomValues } from '@/lib/fields'
import { SelectBox } from '@/components/ui/Select'

const control = 'h-8 w-full rounded-[var(--radius-sm)] border border-input-border bg-field px-2 text-[13px] text-text outline-none hover:border-muted focus-visible:border-focus'

/**
 * Filas de campos personalizados dentro de la grilla de datos del panel (dt/dd).
 * Cada valor se guarda solo: al salir del campo (texto, número) o al elegir (fecha, lista, casilla).
 */
export function CustomFieldsEditor({ fields, values, canEdit, onChange }: {
  fields: CustomField[]
  values: CustomValues
  canEdit: boolean
  onChange: (fieldId: number, value: string | number | boolean | null) => void
}) {
  return fields.map((f) => {
    const value = values[String(f.id)]
    const id = `field-${f.id}`
    const set = (v: string | number | boolean | null) => {
      const empty = v === null || v === '' || v === false
      if (empty ? value === undefined : v === value) return
      onChange(f.id, empty ? null : v)
    }
    let input: React.ReactNode
    if (!canEdit) {
      input = <span className={fieldText(f, value) ? 'text-text' : 'text-subtle'}>{fieldText(f, value) || '—'}</span>
    } else if (f.kind === 'select') {
      input = (
        <SelectBox id={id} value={typeof value === 'string' ? value : ''} onChange={(e) => set(e.target.value || null)} size="sm" className="w-full">
          <option value="">—</option>
          {f.options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </SelectBox>
      )
    } else if (f.kind === 'checkbox') {
      input = <input id={id} type="checkbox" checked={value === true} onChange={(e) => set(e.target.checked)} className="size-4 accent-[var(--color-accent)]" />
    } else if (f.kind === 'date') {
      input = <input id={id} type="date" value={typeof value === 'string' ? value : ''} onChange={(e) => set(e.target.value || null)} className={control} />
    } else {
      const shown = value === undefined ? '' : f.kind === 'number' ? String(value).replace('.', ',') : String(value)
      input = (
        <input id={id} key={shown} defaultValue={shown} inputMode={f.kind === 'number' ? 'decimal' : undefined} maxLength={f.kind === 'text' ? 500 : 20}
          placeholder={f.kind === 'number' ? '0' : 'Agregar…'}
          onBlur={(e) => { const v = e.target.value.trim(); if (v !== shown) set(v || null) }}
          onKeyDown={(e) => {
            if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() }
            if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); e.currentTarget.value = shown; e.currentTarget.blur() }
          }}
          className={`${control} placeholder:text-subtle`} />
      )
    }
    return (
      <div key={f.id} className="contents">
        <dt className="truncate text-muted">{canEdit ? <label htmlFor={id}>{f.name}</label> : f.name}</dt>
        <dd className="min-w-0">{input}</dd>
      </div>
    )
  })
}
