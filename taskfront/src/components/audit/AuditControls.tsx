'use client'

import { Download, Search } from 'lucide-react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { useState, useTransition } from 'react'

import { exportAuditCsv } from '@/app/(workspace)/configuracion/actions'
import { Button } from '@/components/ui/Button'
import { SelectBox } from '@/components/ui/Select'
import { useToast } from '@/components/ui/Toast'
import { AUDIT_CATEGORIES, type AuditCategory } from '@/lib/audit'

const control = 'h-9 rounded-[var(--radius-field)] border border-input-border bg-field px-2.5 text-[13px] outline-none focus-visible:border-focus'

/** Filtros de la auditoría (en la URL: ?categoria=&persona=&q=) y exportación a CSV. */
export function AuditControls({ people }: { people: { id: number; full_name: string }[] }) {
  const router = useRouter()
  const pathname = usePathname()
  const params = useSearchParams()
  const toast = useToast()
  const [loading, startLoading] = useTransition()
  const [exporting, startExport] = useTransition()
  const [q, setQ] = useState(params.get('q') ?? '')
  const category = params.get('categoria') ?? ''
  const actor = params.get('persona') ?? ''

  const go = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params.toString())
    next.delete('pagina') // al filtrar se vuelve a la primera página
    for (const [k, v] of Object.entries(changes)) if (v) next.set(k, v); else next.delete(k)
    startLoading(() => router.replace(next.size ? `${pathname}?${next}` : pathname, { scroll: false }))
  }

  const download = () => startExport(async () => {
    const res = await exportAuditCsv({ category, actor, q: params.get('q') ?? '' })
      .catch(() => ({ ok: false as const, error: 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.' }))
    if (!res.ok) return toast({ tone: 'error', message: res.error })
    if (res.data.count === 0) return toast({ tone: 'info', message: 'No hay eventos para exportar con estos filtros.' })
    const url = URL.createObjectURL(new Blob([res.data.csv], { type: 'text/csv;charset=utf-8' }))
    Object.assign(document.createElement('a'), { href: url, download: `auditoria-${new Date().toISOString().slice(0, 10)}.csv` }).click()
    URL.revokeObjectURL(url)
  })

  return (
    <div role="search" aria-label="Filtrar la auditoría" aria-busy={loading} className="mb-4 flex flex-wrap items-center gap-2">
      <form onSubmit={(e) => { e.preventDefault(); go({ q: q.trim() }) }} className="relative w-full sm:w-auto">
        <Search aria-hidden size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-subtle" />
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} onBlur={() => { if (q.trim() !== (params.get('q') ?? '')) go({ q: q.trim() }) }}
          placeholder="Buscar persona, proyecto, equipo…" aria-label="Buscar en la auditoría" maxLength={100}
          className={`${control} w-full pl-8 sm:w-64`} />
      </form>
      <label>
        <span className="sr-only">Tipo de evento</span>
        <SelectBox value={category} onChange={(e) => go({ categoria: e.target.value })}>
          <option value="">Todos los eventos</option>
          {(Object.keys(AUDIT_CATEGORIES) as AuditCategory[]).map((c) => <option key={c} value={c}>{AUDIT_CATEGORIES[c]}</option>)}
        </SelectBox>
      </label>
      <label>
        <span className="sr-only">Quién</span>
        <SelectBox value={actor} onChange={(e) => go({ persona: e.target.value })} className="max-w-56">
          <option value="">Cualquier persona</option>
          {people.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
        </SelectBox>
      </label>
      <Button type="button" variant="secondary" onClick={download} disabled={exporting} className="ml-auto">
        <Download aria-hidden size={15} /> {exporting ? 'Preparando…' : 'Exportar CSV'}
      </Button>
    </div>
  )
}
