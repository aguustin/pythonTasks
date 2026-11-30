'use client'

import { CalendarPlus, RefreshCw } from 'lucide-react'
import { useState } from 'react'

import { disableCalendarUrl, getCalendarUrl, regenerateCalendarUrl } from '@/app/(workspace)/integraciones-actions'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { CopyField } from '@/components/ui/CopyField'
import { useToast } from '@/components/ui/Toast'

const NETWORK = 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.'

/**
 * Calendario suscribible (iCal): mis tareas abiertas con vencimiento, en Google Calendar, Outlook
 * o Apple Calendar. El enlace es secreto (no pide sesión); regenerarlo invalida el anterior.
 */
export function CalendarFeed() {
  const toast = useToast()
  const [url, setUrl] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState<'rotate' | 'disable' | null>(null)

  const show = async () => {
    setBusy(true)
    const res = await getCalendarUrl().catch(() => ({ ok: false as const, error: NETWORK }))
    setBusy(false)
    if (res.ok) setUrl(res.data)
    else toast({ tone: 'error', message: res.error })
  }

  if (!url) {
    return (
      <Button type="button" variant="secondary" onClick={() => void show()} disabled={busy}>
        <CalendarPlus aria-hidden size={15} /> {busy ? 'Cargando…' : 'Mostrar mi enlace de calendario'}
      </Button>
    )
  }

  return (
    <div className="space-y-3">
      <CopyField label="Enlace del calendario" value={url} />
      <ol className="list-decimal space-y-1 pl-5 text-[13px] text-muted">
        <li><strong className="text-text">Google Calendar:</strong> Otros calendarios › «+» › Desde URL, y pegá el enlace.</li>
        <li><strong className="text-text">Outlook:</strong> Agregar calendario › Suscribirse desde la web.</li>
        <li><strong className="text-text">Apple Calendar:</strong> Archivo › Nueva suscripción a calendario.</li>
      </ol>
      <p className="text-[12px] text-subtle">
        Muestra tus tareas abiertas con vencimiento, de todas tus organizaciones. Los calendarios lo actualizan cada algunas horas.
        Quien tenga el enlace puede ver esas tareas: no lo compartas.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" onClick={() => setConfirm('rotate')}><RefreshCw aria-hidden size={15} /> Generar un enlace nuevo</Button>
        <Button type="button" variant="ghost" onClick={() => setConfirm('disable')}>Desactivar</Button>
      </div>
      <ConfirmDialog open={confirm !== null} onClose={() => setConfirm(null)}
        title={confirm === 'rotate' ? '¿Generar un enlace nuevo?' : '¿Desactivar el calendario?'}
        confirmLabel={confirm === 'rotate' ? 'Generar enlace nuevo' : 'Desactivar'} pendingLabel="Aplicando…"
        onConfirm={async () => {
          const res = await (confirm === 'rotate' ? regenerateCalendarUrl() : disableCalendarUrl()).catch(() => ({ ok: false as const, error: NETWORK }))
          if (!res.ok) return res.error
          setUrl(confirm === 'rotate' && typeof res.data === 'string' ? res.data : null)
          toast({ tone: 'success', message: confirm === 'rotate' ? 'Listo: usá el enlace nuevo.' : 'Calendario desactivado.' })
        }}>
        <p className="text-muted">
          El enlace actual deja de funcionar en todos los calendarios donde lo agregaste
          {confirm === 'rotate' ? ': vas a tener que suscribirte con el nuevo.' : '.'}
        </p>
      </ConfirmDialog>
    </div>
  )
}
