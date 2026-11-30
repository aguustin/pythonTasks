'use client'

import { useState } from 'react'

import { setRetention } from '@/app/(workspace)/configuracion/actions'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { Select } from '@/components/ui/Select'
import { useToast } from '@/components/ui/Toast'
import { RETENTION_OPTIONS, retentionLabel } from '@/lib/audit'

/**
 * Retención de datos (propietarios). Acortarla borra para siempre lo más viejo, así que pide
 * confirmación y no tiene "Deshacer"; alargarla o quitar el límite se guarda directo.
 */
export function RetentionSetting({ value }: { value: number | null }) {
  const toast = useToast()
  const [pending, setPending] = useState<number | null | undefined>(undefined)
  const [busy, setBusy] = useState(false)

  const save = async (days: number | null) => {
    setBusy(true)
    const res = await setRetention(days).catch(() => ({ ok: false as const, error: 'No se pudo conectar. Revisá tu conexión e intentá de nuevo.' }))
    setBusy(false)
    if (!res.ok) return res.error
    toast({ tone: 'success', message: `Retención: ${retentionLabel(days).toLowerCase()}.` })
  }

  return (
    <>
      <Select label="Guardar actividad, auditoría y avisos" name="retention" value={value ?? ''} disabled={busy} className="max-w-sm"
        hint="Lo más viejo que este plazo se borra automáticamente."
        onChange={(e) => {
          const days = e.target.value ? Number(e.target.value) : null
          const shorter = days !== null && (value === null || days < value)
          if (shorter) setPending(days)
          else void save(days).then((err) => { if (err) toast({ tone: 'error', message: err }) })
        }}>
        <option value="">Sin límite</option>
        {RETENTION_OPTIONS.map((d) => <option key={d} value={d}>{retentionLabel(d)}</option>)}
      </Select>
      <ConfirmDialog open={pending !== undefined} onClose={() => setPending(undefined)}
        title={`¿Guardar solo ${retentionLabel(pending ?? null).toLowerCase()}?`} confirmLabel="Aplicar y borrar lo anterior" pendingLabel="Aplicando…"
        onConfirm={async () => { if (pending !== undefined) return save(pending) }}>
        <p className="text-muted">
          Se borran ahora, para siempre, la actividad de los proyectos, los eventos de auditoría y los avisos con más de {retentionLabel(pending ?? null).toLowerCase()}. No se puede deshacer.
        </p>
      </ConfirmDialog>
    </>
  )
}
