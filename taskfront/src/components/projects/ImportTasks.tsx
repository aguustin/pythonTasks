'use client'

import { FileSpreadsheet, LoaderCircle, Upload } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { useRef, useState } from 'react'

import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { SelectBox } from '@/components/ui/Select'
import { useToast } from '@/components/ui/Toast'
import { formatDate } from '@/lib/format'
import { PRIORITY_LABELS, type Priority } from '@/lib/tasks'

type Field = 'title' | 'description' | 'column' | 'assignees' | 'start_date' | 'due_date' | 'priority' | 'labels' | 'category'
type Row = { row: number; title: string; column: string; assignees: string[]; start_date: string | null; due_date: string | null; priority: Priority; labels: string[]; category: string | null }
type Preview = {
  headers: string[]
  mapping: Partial<Record<Field, number>>
  total: number
  valid: number
  preview: Row[]
  skipped: { row: number; reason: string }[]
  skipped_count: number
  warnings: { row: number; message: string }[]
  warnings_count: number
}

const FIELDS: { key: Field; label: string }[] = [
  { key: 'title', label: 'Título *' },
  { key: 'description', label: 'Descripción' },
  { key: 'column', label: 'Columna' },
  { key: 'assignees', label: 'Responsables' },
  { key: 'start_date', label: 'Inicio' },
  { key: 'due_date', label: 'Vencimiento' },
  { key: 'priority', label: 'Prioridad' },
  { key: 'labels', label: 'Etiquetas' },
  { key: 'category', label: 'Categoría' },
]

const EXAMPLE = '﻿Tarea;Descripción;Columna;Responsables;Vencimiento;Prioridad;Etiquetas;Categoría\n'
  + 'Contar stock de la góndola 3;;Pendiente;persona@empresa.com;15/12/2026;Alta;;\n'
  + 'Pedir leche al proveedor;Cajas de 1 litro;;Lucía;20/12/2026;Media;;\n'

const NETWORK = 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.'
const short = (iso: string | null) => (iso ? formatDate(`${iso}T12:00:00Z`) : '—')

/** "Importar" del proyecto: Excel o CSV → vista previa con correspondencia de columnas → crear. */
export function ImportTasks({ projectId }: { projectId: number }) {
  const router = useRouter()
  const toast = useToast()
  const input = useRef<HTMLInputElement>(null)
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [data, setData] = useState<Preview | null>(null)
  const [busy, setBusy] = useState<'preview' | 'import' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const send = async (f: File, mapping: Preview['mapping'] | null, commit: boolean) => {
    const body = new FormData()
    body.append('file', f)
    if (mapping) body.append('mapping', JSON.stringify(mapping))
    if (commit) body.append('commit', '1')
    const res = await fetch(`/proyectos/${projectId}/importar`, { method: 'POST', body }).catch(() => null)
    if (!res) return { error: NETWORK }
    const json = await res.json().catch(() => null)
    return res.ok ? { data: json } : { error: (json && typeof json.error === 'string' && json.error) || 'No se pudo leer el archivo.' }
  }

  const preview = async (f: File, mapping: Preview['mapping'] | null) => {
    setBusy('preview'); setError(null)
    const res = await send(f, mapping, false)
    setBusy(null)
    if ('error' in res) { setError(res.error); return }
    setData(res.data as Preview)
  }

  const choose = (f: File | undefined) => {
    if (!f) return
    setFile(f); setData(null)
    void preview(f, null)
  }

  const remap = (field: Field, value: string) => {
    if (!data || !file) return
    const next = { ...data.mapping }
    if (value === '') delete next[field]
    else {
      const index = Number(value)
      for (const k of Object.keys(next) as Field[]) if (next[k] === index) delete next[k] // una columna, un campo
      next[field] = index
    }
    setData({ ...data, mapping: next })
    if (next.title !== undefined) void preview(file, next)
  }

  const commit = async () => {
    if (!file || !data) return
    setBusy('import'); setError(null)
    const res = await send(file, data.mapping, true)
    setBusy(null)
    if ('error' in res) { setError(res.error); return }
    const created = (res.data as { created: number }).created
    toast({ tone: 'success', message: `Importamos ${created} ${created === 1 ? 'tarea' : 'tareas'}.` })
    close()
    router.refresh()
  }

  const close = () => { setOpen(false); setFile(null); setData(null); setError(null) }

  const example = () => {
    const url = URL.createObjectURL(new Blob([EXAMPLE], { type: 'text/csv;charset=utf-8' }))
    const a = Object.assign(document.createElement('a'), { href: url, download: 'planilla-de-tareas.csv' })
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <>
      <Button type="button" variant="secondary" className="h-8" onClick={() => setOpen(true)}>
        <Upload aria-hidden size={15} /> <span className="hidden sm:inline">Importar</span><span className="sr-only sm:hidden">Importar tareas</span>
      </Button>
      <Dialog open={open} onClose={() => !busy && close()} title="Importar tareas" dismissible={!busy}
        description="Desde una planilla de Excel (.xlsx) o CSV: la primera fila con los títulos de las columnas y después una tarea por fila. Hasta 1000 tareas."
        footer={
          <>
            <Button type="button" variant="secondary" onClick={close} disabled={!!busy}>Cancelar</Button>
            {data && (
              <Button type="button" onClick={() => void commit()} disabled={!!busy || data.valid === 0 || data.mapping.title === undefined}>
                {busy === 'import' && <LoaderCircle aria-hidden size={16} className="animate-spin" />}
                {busy === 'import' ? 'Importando…' : `Importar ${data.valid} ${data.valid === 1 ? 'tarea' : 'tareas'}`}
              </Button>
            )}
          </>
        }>
        <div className="space-y-4">
          <input ref={input} type="file" accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            className="sr-only" tabIndex={-1} onChange={(e) => { choose(e.target.files?.[0]); e.target.value = '' }} />
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="secondary" onClick={() => input.current?.click()} disabled={!!busy}>
              <FileSpreadsheet aria-hidden size={16} /> {file ? 'Elegir otro archivo' : 'Elegir archivo'}
            </Button>
            {file && <span className="truncate text-[13px] text-muted">{file.name}</span>}
            {!file && <button type="button" onClick={example} className="text-[13px] text-accent-text underline-offset-2 hover:underline">Descargar planilla de ejemplo</button>}
          </div>

          {busy === 'preview' && <p className="text-[13px] text-muted">Leyendo el archivo…</p>}
          {error && <Alert tone="error">{error}</Alert>}

          {data && (
            <>
              <fieldset>
                <legend className="mb-2 text-[13px] font-semibold">¿Qué columna del archivo va en cada dato?</legend>
                <div className="grid gap-x-4 gap-y-2 sm:grid-cols-2">
                  {FIELDS.map((f) => (
                    <label key={f.key} className="flex items-center justify-between gap-2 text-[13px]">
                      <span className="shrink-0">{f.label}</span>
                      <SelectBox value={data.mapping[f.key] ?? ''} onChange={(e) => remap(f.key, e.target.value)} className="w-44" disabled={!!busy}>
                        <option value="">{f.key === 'title' ? 'Elegí una columna' : 'No importar'}</option>
                        {data.headers.map((h, i) => <option key={i} value={i}>{h}</option>)}
                      </SelectBox>
                    </label>
                  ))}
                </div>
              </fieldset>

              <p className="text-[13px]">
                <span className="font-semibold">{data.valid}</span> de {data.total} filas se van a importar
                {data.skipped_count > 0 && <> · <span className="text-warning">{data.skipped_count} sin título se saltean</span></>}.
              </p>

              {data.preview.length > 0 && (
                <div className="overflow-x-auto rounded-[var(--radius-md)] border border-border">
                  <table className="w-full min-w-[560px] text-[12px]">
                    <thead>
                      <tr className="border-b border-border text-left text-subtle">
                        <th scope="col" className="px-3 py-1.5 font-medium">Tarea</th>
                        <th scope="col" className="px-2 py-1.5 font-medium">Columna</th>
                        <th scope="col" className="px-2 py-1.5 font-medium">Responsables</th>
                        <th scope="col" className="px-2 py-1.5 font-medium">Vence</th>
                        <th scope="col" className="px-3 py-1.5 font-medium">Prioridad</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {data.preview.map((r) => (
                        <tr key={r.row}>
                          <td className="max-w-56 truncate px-3 py-1.5 font-medium">{r.title}</td>
                          <td className="px-2 py-1.5">{r.column}</td>
                          <td className="max-w-40 truncate px-2 py-1.5">{r.assignees.join(', ') || '—'}</td>
                          <td className="whitespace-nowrap px-2 py-1.5">{short(r.due_date)}</td>
                          <td className="px-3 py-1.5">{PRIORITY_LABELS[r.priority]}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {data.valid > data.preview.length && (
                    <p className="border-t border-border px-3 py-1.5 text-[12px] text-subtle">y {data.valid - data.preview.length} más…</p>
                  )}
                </div>
              )}

              {data.warnings_count > 0 && (
                <details className="text-[13px]">
                  <summary className="cursor-pointer text-warning">
                    {data.warnings_count} {data.warnings_count === 1 ? 'aviso' : 'avisos'}: se importan igual, revisalos
                  </summary>
                  <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto text-[12px] text-muted">
                    {data.warnings.map((w, i) => <li key={i}>Fila {w.row}: {w.message}</li>)}
                    {data.warnings_count > data.warnings.length && <li>…y {data.warnings_count - data.warnings.length} más.</li>}
                  </ul>
                </details>
              )}
              <p className="text-[12px] text-subtle">
                Responsables por email o nombre (solo personas con acceso al proyecto). Fechas como día/mes/año.
                Las columnas, etiquetas y categorías tienen que existir en el proyecto. No se envían avisos ni corren automatizaciones.
              </p>
            </>
          )}
        </div>
      </Dialog>
    </>
  )
}
