'use client'

import { useState } from 'react'

import { updateEmailPrefs, type EmailPrefs as Prefs } from '@/app/(workspace)/actions'
import { useToast } from '@/components/ui/Toast'

const OPTIONS: { key: keyof Prefs; label: string; hint: string }[] = [
  { key: 'email_notify', label: 'Cuando me asignan o me mencionan', hint: 'Un correo en el momento, con el enlace a la tarea.' },
  { key: 'email_digest', label: 'Resumen diario', hint: 'Una vez por día: tus tareas vencidas, las que vencen hoy y los avisos sin leer. Si no hay nada, no llega.' },
]

/** Preferencias de avisos por email (se guardan al tocar cada casilla). */
export function EmailPrefs({ initial }: { initial: Prefs }) {
  const [prefs, setPrefs] = useState(initial)
  const [busy, setBusy] = useState<keyof Prefs | null>(null)
  const toast = useToast()

  async function toggle(key: keyof Prefs, value: boolean) {
    setBusy(key)
    setPrefs((p) => ({ ...p, [key]: value }))
    const saved = await updateEmailPrefs({ [key]: value })
    setBusy(null)
    if (!saved) {
      setPrefs((p) => ({ ...p, [key]: !value }))
      toast({ tone: 'error', message: 'No pudimos guardar el cambio. Probá de nuevo.' })
      return
    }
    setPrefs(saved)
    toast({ tone: 'success', message: 'Guardamos tus avisos por email.' })
  }

  return (
    <div className="grid gap-3">
      {OPTIONS.map((o) => (
        <label key={o.key} className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-[var(--color-accent)]"
            checked={prefs[o.key]}
            disabled={busy !== null}
            onChange={(e) => void toggle(o.key, e.target.checked)}
          />
          <span className="grid gap-0.5">
            <span className="font-medium">{o.label}</span>
            <span className="text-muted">{o.hint}</span>
          </span>
        </label>
      ))}
    </div>
  )
}
