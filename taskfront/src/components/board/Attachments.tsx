'use client'

import { FileSpreadsheet, FileText, LoaderCircle, Paperclip, Trash2, Upload } from 'lucide-react'
import { useRef, useState } from 'react'

import { deleteAttachment } from '@/app/(workspace)/proyectos/actions'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { useToast } from '@/components/ui/Toast'
import { stamp } from '@/lib/activity'
import type { Attachment } from '@/lib/tasks'

const NETWORK = 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.'
const ACCEPT = 'image/*,.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.csv'
const MAX = 20

const size = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toLocaleString('es-AR', { maximumFractionDigits: 1 })} MB`

/**
 * Adjuntos de la tarea: fotos, PDF y documentos. Son privados (se ven y descargan pasando por la
 * sesión). Suben editores o responsables; borra quien lo subió o un editor (con confirmación).
 * Se puede arrastrar archivos encima o tocar "Adjuntar" (en el celular ofrece la cámara).
 */
export function Attachments({ taskId, initial, loading, canUpload, canEdit, meId, today, onCount }: {
  taskId: number
  initial: Attachment[]
  loading: boolean
  canUpload: boolean
  canEdit: boolean
  meId: number
  today: string
  onCount: (n: number) => void
}) {
  const toast = useToast()
  const [items, setItems] = useState(initial)
  const [source, setSource] = useState(initial)
  if (initial !== source) { setSource(initial); setItems(initial) }
  const [uploading, setUploading] = useState<string[]>([])
  const [over, setOver] = useState(false)
  const [removing, setRemoving] = useState<Attachment | null>(null)
  const input = useRef<HTMLInputElement>(null)

  const upload = async (files: FileList | File[]) => {
    const list = [...files].slice(0, Math.max(0, MAX - items.length))
    if (files.length > list.length) toast({ tone: 'error', message: `Una tarea puede tener hasta ${MAX} adjuntos.` })
    let current = items
    for (const file of list) {
      setUploading((u) => [...u, file.name])
      const body = new FormData()
      body.append('file', file)
      const res = await fetch(`/tareas/${taskId}/adjuntos`, { method: 'POST', body })
        .then(async (r) => ({ ok: r.ok, data: await r.json().catch(() => null) }))
        .catch(() => ({ ok: false, data: { error: NETWORK } }))
      setUploading((u) => u.filter((n) => n !== file.name))
      if (!res.ok) {
        toast({ tone: 'error', message: `«${file.name}»: ${res.data?.error ?? 'no se pudo adjuntar.'}` })
        continue
      }
      current = [res.data as Attachment, ...current]
      setItems(current)
      onCount(current.length)
    }
  }

  if (loading && items.length === 0) return null
  if (!canUpload && items.length === 0) return null

  return (
    <section aria-labelledby="attachments-title"
      onDragOver={(e) => { if (canUpload && e.dataTransfer.types.includes('Files')) { e.preventDefault(); setOver(true) } }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { if (!canUpload) return; e.preventDefault(); setOver(false); void upload(e.dataTransfer.files) }}
      className={`rounded-[var(--radius-md)] ${over ? 'outline-2 outline-dashed outline-accent' : ''}`}>
      <div className="flex items-center gap-2">
        <h3 id="attachments-title" className="eyebrow inline-flex items-center gap-1.5"><Paperclip aria-hidden size={13} /> Adjuntos</h3>
        {items.length > 0 && <span className="font-mono text-[11px] text-subtle">{items.length}</span>}
        {canUpload && items.length < MAX && (
          <>
            <button type="button" onClick={() => input.current?.click()}
              className="ml-auto inline-flex h-7 items-center gap-1 rounded-[var(--radius-sm)] px-2 text-[12px] font-medium text-accent-text hover:bg-accent-subtle">
              <Upload aria-hidden size={13} /> Adjuntar
            </button>
            <input ref={input} type="file" multiple accept={ACCEPT} className="sr-only" tabIndex={-1} aria-hidden
              onChange={(e) => { if (e.target.files?.length) void upload(e.target.files); e.target.value = '' }} />
          </>
        )}
      </div>

      {items.length === 0 && uploading.length === 0 && canUpload && (
        <button type="button" onClick={() => input.current?.click()}
          className="mt-2 w-full rounded-[var(--radius-md)] border border-dashed border-input-border px-3 py-3 text-left text-[13px] text-subtle hover:border-muted hover:text-muted">
          Arrastrá fotos o documentos acá, o tocá para elegirlos (hasta 10 MB cada uno).
        </button>
      )}

      {(items.length > 0 || uploading.length > 0) && (
        <ul className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
          {uploading.map((name) => (
            <li key={`up-${name}`} className="flex h-28 flex-col items-center justify-center gap-1.5 rounded-[var(--radius-md)] border border-dashed border-border px-2 text-center">
              <LoaderCircle aria-hidden size={18} className="animate-spin text-subtle" />
              <span className="w-full truncate text-[11px] text-muted">Subiendo {name}</span>
            </li>
          ))}
          {items.map((a) => {
            const href = `/adjuntos/${a.id}${a.kind === 'image' || a.kind === 'pdf' ? '?inline=1' : ''}`
            const Icon = a.kind === 'text' || a.name.match(/\.(xlsx?|csv)$/i) ? FileSpreadsheet : FileText
            const removable = canEdit || a.uploaded_by?.id === meId
            return (
              <li key={a.id} className="group relative overflow-hidden rounded-[var(--radius-md)] border border-border bg-surface">
                <a href={href} target="_blank" rel="noopener" className="block focus-visible:outline-2 focus-visible:outline-focus"
                  title={`${a.name} · ${size(a.size)}`}>
                  {a.kind === 'image' ? (
                    // eslint-disable-next-line @next/next/no-img-element -- archivo privado servido por la sesión
                    <img src={`/adjuntos/${a.id}?inline=1`} alt={a.name} loading="lazy" className="h-20 w-full bg-surface-2 object-cover" />
                  ) : (
                    <span className="grid h-20 place-items-center bg-surface-2 text-subtle">
                      <Icon aria-hidden size={26} strokeWidth={1.5} />
                      <span className="sr-only">{a.kind === 'pdf' ? 'PDF' : 'Documento'}</span>
                    </span>
                  )}
                  <span className="block px-2 pt-1 text-[12px] font-medium">
                    <span className="block truncate">{a.name}</span>
                  </span>
                  <span className="block px-2 pb-1.5 font-mono text-[10.5px] text-subtle">
                    {size(a.size)} · {stamp(a.created_at, today)}
                  </span>
                </a>
                {removable && (
                  <button type="button" onClick={() => setRemoving(a)} aria-label={`Quitar el adjunto ${a.name}`}
                    className="absolute right-1 top-1 grid size-7 place-items-center rounded-[var(--radius-sm)] bg-surface/90 text-muted opacity-0 shadow-sm transition-opacity hover:text-danger focus-visible:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100">
                    <Trash2 aria-hidden size={14} />
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}

      <ConfirmDialog open={removing !== null} onClose={() => setRemoving(null)} title={`¿Quitar «${removing?.name ?? ''}»?`}
        confirmLabel="Quitar adjunto" pendingLabel="Quitando…"
        onConfirm={async () => {
          if (!removing) return
          const res = await deleteAttachment(removing.id).catch(() => ({ ok: false as const, error: NETWORK }))
          if (!res.ok) return res.error
          const next = items.filter((x) => x.id !== removing.id)
          setItems(next)
          onCount(next.length)
          toast({ tone: 'success', message: 'Adjunto quitado.' })
        }}>
        <p className="text-muted">Se borra el archivo para siempre. No se puede deshacer.</p>
      </ConfirmDialog>
    </section>
  )
}
