'use client'

import { CircleAlert, CircleCheck, Plus, Send, Trash2, Webhook as WebhookIcon } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { useState } from 'react'

import { createWebhook, deleteWebhook, setWebhookEnabled, testWebhook, type Webhook } from '@/app/(workspace)/integraciones-actions'
import { Alert } from '@/components/ui/Alert'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { CopyField } from '@/components/ui/CopyField'
import { SelectBox } from '@/components/ui/Select'
import { useToast } from '@/components/ui/Toast'
import { formatDate } from '@/lib/format'
import { WEBHOOK_EVENT_LABELS, WEBHOOK_EVENTS, type WebhookEvent } from '@/lib/integrations'

const NETWORK = 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.'
const control = 'h-9 rounded-[var(--radius-field)] border border-input-border bg-field px-3 text-[13px] outline-none focus-visible:border-focus'
const MAX = 5

/**
 * Webhooks salientes (propietarios y administradores): cada evento elegido se envía por POST
 * firmado con HMAC. El secreto se muestra una sola vez, al crearlo.
 */
export function WebhooksManager({ webhooks, projects }: { webhooks: Webhook[]; projects: { id: number; title: string }[] }) {
  const router = useRouter()
  const toast = useToast()
  const [url, setUrl] = useState('')
  const [events, setEvents] = useState<WebhookEvent[]>(['task_created', 'task_completed'])
  const [board, setBoard] = useState('')
  const [busy, setBusy] = useState(false)
  const [secret, setSecret] = useState<string | null>(null)
  const [removing, setRemoving] = useState<Webhook | null>(null)
  const [testing, setTesting] = useState<number | null>(null)

  const add = async () => {
    setBusy(true)
    const res = await createWebhook({ url, events, board: Number(board) || null }).catch(() => ({ ok: false as const, error: NETWORK }))
    setBusy(false)
    if (!res.ok) return toast({ tone: 'error', message: res.error })
    setSecret(res.data.secret)
    setUrl('')
    router.refresh()
  }

  const test = async (w: Webhook) => {
    setTesting(w.id)
    const res = await testWebhook(w.id).catch(() => ({ ok: false as const, error: NETWORK }))
    setTesting(null)
    if (!res.ok) return toast({ tone: 'error', message: res.error })
    toast(res.data.ok
      ? { tone: 'success', message: `Prueba enviada: respondió ${res.data.status}.` }
      : { tone: 'error', message: `La prueba falló. ${res.data.error || `Respondió ${res.data.status}.`}` })
    router.refresh()
  }

  const toggle = async (w: Webhook) => {
    const res = await setWebhookEnabled(w.id, !w.enabled).catch(() => ({ ok: false as const, error: NETWORK }))
    if (!res.ok) toast({ tone: 'error', message: res.error })
    router.refresh()
  }

  return (
    <div className="space-y-4">
      {secret && (
        <Alert tone="success">
          <p className="mb-2 font-semibold">Webhook creado. Guardá el secreto ahora: no se vuelve a mostrar.</p>
          <CopyField label="Secreto para verificar la firma (X-Velatrix-Signature)" value={secret} />
          <button type="button" onClick={() => setSecret(null)} className="mt-2 text-[12px] font-semibold underline underline-offset-2">Ya lo guardé</button>
        </Alert>
      )}

      {webhooks.length === 0
        ? <p className="text-[13px] text-subtle">Todavía no hay webhooks. Sirven para avisarle a otro sistema (Zapier, Make, Slack, un ERP propio…) cuando pasa algo en las tareas.</p>
        : (
          <ul className="divide-y divide-border rounded-[var(--radius-md)] border border-border">
            {webhooks.map((w) => {
              const ok = w.last_status !== null && w.last_status >= 200 && w.last_status < 300
              return (
                <li key={w.id} className="space-y-1.5 px-3 py-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <WebhookIcon aria-hidden size={15} className={w.enabled ? 'shrink-0 text-accent-text' : 'shrink-0 text-subtle'} />
                    <code className={`min-w-0 flex-1 truncate font-mono text-[12.5px] ${w.enabled ? '' : 'text-subtle line-through'}`}>{w.url}</code>
                    <label className="inline-flex items-center gap-1.5 text-[12px] text-muted">
                      <input type="checkbox" checked={w.enabled} onChange={() => void toggle(w)} className="accent-[var(--color-accent)]" />
                      {w.enabled ? 'Activo' : 'Pausado'}
                    </label>
                    <Button type="button" variant="ghost" onClick={() => void test(w)} disabled={testing !== null}>
                      <Send aria-hidden size={14} /> {testing === w.id ? 'Probando…' : 'Probar'}
                    </Button>
                    <button type="button" onClick={() => setRemoving(w)} aria-label={`Eliminar el webhook ${w.url}`}
                      className="grid size-8 place-items-center rounded-[var(--radius-sm)] text-muted hover:bg-danger-bg hover:text-danger">
                      <Trash2 aria-hidden size={15} />
                    </button>
                  </div>
                  <p className="text-[12px] text-subtle">
                    {w.events.map((e) => WEBHOOK_EVENT_LABELS[e] ?? e).join(' · ')}
                    {w.board_title ? ` · solo «${w.board_title}»` : ' · todos los proyectos'}
                  </p>
                  {w.last_delivery_at && (
                    <p className={`flex items-center gap-1.5 text-[12px] ${ok ? 'text-success' : 'text-danger'}`}>
                      {ok ? <CircleCheck aria-hidden size={13} /> : <CircleAlert aria-hidden size={13} />}
                      Último envío {formatDate(w.last_delivery_at)}: {ok ? `respondió ${w.last_status}` : (w.last_error || `respondió ${w.last_status}`)}
                      {!w.enabled && w.failures >= 10 && ' · se pausó solo después de 10 fallas seguidas'}
                    </p>
                  )}
                </li>
              )
            })}
          </ul>
        )}

      {webhooks.length < MAX ? (
        <form className="space-y-3 rounded-[var(--radius-md)] border border-dashed border-border p-3" onSubmit={(e) => { e.preventDefault(); void add() }}>
          <p className="text-[12px] font-semibold text-muted">Nuevo webhook</p>
          <div className="flex flex-wrap gap-2">
            <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} required placeholder="https://…" aria-label="Dirección (URL) del webhook"
              maxLength={500} className={`${control} min-w-64 flex-1 font-mono`} />
            <label>
              <span className="sr-only">Proyecto</span>
              <SelectBox value={board} onChange={(e) => setBoard(e.target.value)} className="max-w-56">
                <option value="">Todos los proyectos</option>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
              </SelectBox>
            </label>
          </div>
          <fieldset className="flex flex-wrap gap-x-4 gap-y-1.5">
            <legend className="sr-only">Eventos</legend>
            {WEBHOOK_EVENTS.map((e) => (
              <label key={e} className="inline-flex items-center gap-1.5 text-[13px]">
                <input type="checkbox" checked={events.includes(e)} className="accent-[var(--color-accent)]"
                  onChange={(ev) => setEvents((all) => (ev.target.checked ? [...all, e] : all.filter((x) => x !== e)))} />
                {WEBHOOK_EVENT_LABELS[e]}
              </label>
            ))}
          </fieldset>
          <Button type="submit" variant="secondary" disabled={busy || !url.trim() || events.length === 0}><Plus aria-hidden size={15} /> Crear webhook</Button>
        </form>
      ) : <p className="text-[12px] text-subtle">Llegaste al máximo de {MAX} webhooks.</p>}

      <details className="text-[12px] text-muted">
        <summary className="cursor-pointer font-semibold">Cómo verificar los envíos</summary>
        <p className="mt-1.5">
          Cada envío es un POST con JSON y los encabezados <code>X-Velatrix-Event</code>, <code>X-Velatrix-Delivery</code> y{' '}
          <code>X-Velatrix-Signature: sha256=…</code> (HMAC-SHA256 del cuerpo con el secreto). Respondé con un código 2xx en menos de 5 segundos.
          Solo se aceptan direcciones públicas con https; las redirecciones no se siguen.
        </p>
      </details>

      <ConfirmDialog open={removing !== null} onClose={() => setRemoving(null)} title="¿Eliminar el webhook?"
        confirmLabel="Eliminar" pendingLabel="Eliminando…"
        onConfirm={async () => {
          if (!removing) return
          const res = await deleteWebhook(removing.id).catch(() => ({ ok: false as const, error: NETWORK }))
          if (!res.ok) return res.error
          toast({ tone: 'success', message: 'Webhook eliminado.' })
          router.refresh()
        }}>
        <p className="text-muted">Deja de recibir eventos desde ahora. Si solo querés frenarlo un tiempo, podés pausarlo.</p>
      </ConfirmDialog>
    </div>
  )
}
