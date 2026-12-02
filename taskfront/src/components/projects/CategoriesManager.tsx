'use client'

import { Plus, Trash2 } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { useState } from 'react'

import { createCategory, deleteCategory, updateCategory } from '@/app/(workspace)/proyectos/actions'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { SelectBox } from '@/components/ui/Select'
import { useToast } from '@/components/ui/Toast'
import { CATEGORY_TINT, LABEL_COLOR_KEYS, LABEL_COLORS, type Category, type LabelColor } from '@/lib/tasks'

const NETWORK = 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.'
const MAX = 12

/** Vista previa: cómo se ve una tarjeta con esa categoría (franja, fondo suave y nombre). */
function Preview({ category }: { category: Pick<Category, 'name' | 'color'> }) {
  return (
    <span className={`relative inline-flex h-8 w-36 shrink-0 items-center overflow-hidden rounded-[var(--radius-sm)] border border-border pl-3 pr-2 ${CATEGORY_TINT[category.color]}`}>
      <span aria-hidden className={`absolute inset-y-0 left-0 w-1 ${LABEL_COLORS[category.color].dot}`} />
      <span className={`truncate rounded px-1.5 text-[11px] font-semibold ${LABEL_COLORS[category.color].chip}`}>{category.name || 'Categoría'}</span>
    </span>
  )
}

/**
 * Categorías del proyecto (líder). Opcionales: agrupan tareas con un color que tiñe la tarjeta.
 * Renombrar y cambiar el color se guarda al momento; borrar pide confirmación (las tareas quedan sin categoría).
 */
export function CategoriesManager({ projectId, categories, disabled }: { projectId: number; categories: Category[]; disabled: boolean }) {
  const router = useRouter()
  const toast = useToast()
  const used = new Set(categories.map((c) => c.color))
  const [name, setName] = useState('')
  const [color, setColor] = useState<LabelColor>(LABEL_COLOR_KEYS.find((c) => !used.has(c)) ?? 'blue')
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState<Category | null>(null)

  const save = async (c: Category, changes: { name?: string; color?: LabelColor }) => {
    if (changes.name !== undefined && changes.name.trim() === c.name) return
    const res = await updateCategory(projectId, c.id, changes).catch(() => ({ ok: false as const, error: NETWORK }))
    if (!res.ok) toast({ tone: 'error', message: `No se guardó el cambio. ${res.error}` })
    router.refresh()
  }

  const add = async () => {
    if (!name.trim() || busy) return
    setBusy(true)
    const res = await createCategory(projectId, name, color).catch(() => ({ ok: false as const, error: NETWORK }))
    setBusy(false)
    if (!res.ok) return toast({ tone: 'error', message: res.error })
    setName('')
    setColor(LABEL_COLOR_KEYS.find((c) => c !== color && !used.has(c)) ?? 'blue')
    router.refresh()
  }

  return (
    <div className="space-y-3">
      {categories.length === 0 && (
        <p className="text-[13px] text-subtle">Sin categorías: las tarjetas se ven como siempre. Sirven para separar tipos de tareas (por ejemplo «Lácteos», «Limpieza», «Caja»).</p>
      )}
      <ul className="divide-y divide-border rounded-[var(--radius-md)] border border-border empty:hidden">
        {categories.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-2 px-3 py-2">
            <Preview category={c} />
            <input key={c.name} defaultValue={c.name} maxLength={30} disabled={disabled} aria-label={`Nombre de la categoría ${c.name}`}
              onBlur={(e) => void save(c, { name: e.target.value })}
              onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() } }}
              className="h-8 min-w-32 flex-1 rounded-[var(--radius-sm)] border border-input-border bg-field px-2 text-[13px] outline-none focus-visible:border-focus" />
            <label>
              <span className="sr-only">Color de {c.name}</span>
              <SelectBox size="sm" value={c.color} disabled={disabled} onChange={(e) => void save(c, { color: e.target.value as LabelColor })}>
                {LABEL_COLOR_KEYS.map((k) => <option key={k} value={k}>{LABEL_COLORS[k].name}</option>)}
              </SelectBox>
            </label>
            <button type="button" disabled={disabled} onClick={() => setRemoving(c)} aria-label={`Eliminar la categoría ${c.name}`}
              className="grid size-8 place-items-center rounded-[var(--radius-sm)] text-muted hover:bg-danger-bg hover:text-danger disabled:opacity-50">
              <Trash2 aria-hidden size={15} />
            </button>
          </li>
        ))}
      </ul>
      {!disabled && categories.length < MAX && (
        <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); void add() }}>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={30} aria-label="Nombre de la categoría nueva"
            placeholder="Nueva categoría (ej.: Lácteos)"
            className="h-9 min-w-40 flex-1 rounded-[var(--radius-field)] border border-input-border bg-field px-3 text-[13px] outline-none focus-visible:border-focus" />
          <label>
            <span className="sr-only">Color de la categoría nueva</span>
            <SelectBox value={color} onChange={(e) => setColor(e.target.value as LabelColor)}>
              {LABEL_COLOR_KEYS.map((k) => <option key={k} value={k}>{LABEL_COLORS[k].name}</option>)}
            </SelectBox>
          </label>
          <Preview category={{ name: name.trim(), color }} />
          <Button type="submit" variant="secondary" disabled={busy || !name.trim()}><Plus aria-hidden size={15} /> Agregar</Button>
        </form>
      )}
      {categories.length >= MAX && <p className="text-[12px] text-subtle">Llegaste al máximo de {MAX} categorías por proyecto.</p>}
      <ConfirmDialog open={removing !== null} onClose={() => setRemoving(null)} title={`¿Eliminar la categoría «${removing?.name ?? ''}»?`}
        confirmLabel="Eliminar" pendingLabel="Eliminando…"
        onConfirm={async () => {
          if (!removing) return
          const res = await deleteCategory(projectId, removing.id).catch(() => ({ ok: false as const, error: NETWORK }))
          if (!res.ok) return res.error
          toast({ tone: 'success', message: 'Categoría eliminada.' })
          router.refresh()
        }}>
        <p className="text-muted">Las tareas que la tenían quedan sin categoría. No se puede deshacer.</p>
      </ConfirmDialog>
    </div>
  )
}
