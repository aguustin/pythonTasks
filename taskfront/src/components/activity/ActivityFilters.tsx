'use client'

import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { useTransition } from 'react'

import { SelectBox } from '@/components/ui/Select'

/** Filtros de la actividad de la organización (en la URL: ?proyecto=&persona=). */
export function ActivityFilters({ projects, people }: { projects: { id: number; title: string }[]; people: { id: number; full_name: string }[] }) {
  const router = useRouter()
  const pathname = usePathname()
  const params = useSearchParams()
  const [pending, startTransition] = useTransition()
  const go = (key: string, value: string) => {
    const next = new URLSearchParams(params.toString())
    next.delete('pagina')
    if (value) next.set(key, value)
    else next.delete(key)
    startTransition(() => router.replace(next.size ? `${pathname}?${next}` : pathname, { scroll: false }))
  }
  return (
    <div role="search" aria-label="Filtrar la actividad" aria-busy={pending} className="mb-5 flex flex-wrap gap-2">
      <label>
        <span className="sr-only">Proyecto</span>
        <SelectBox value={params.get('proyecto') ?? ''} onChange={(e) => go('proyecto', e.target.value)} className="max-w-64">
          <option value="">Todos los proyectos</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
        </SelectBox>
      </label>
      {people.length > 0 && (
        <label>
          <span className="sr-only">Persona</span>
          <SelectBox value={params.get('persona') ?? ''} onChange={(e) => go('persona', e.target.value)} className="max-w-56">
            <option value="">Cualquier persona</option>
            {people.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
          </SelectBox>
        </label>
      )}
    </div>
  )
}
