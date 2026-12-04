import { AlertTriangle, Clock, Lock } from 'lucide-react'
import Link from 'next/link'

import { formatDate } from '@/lib/format'
import { isManager } from '@/lib/permissions'
import type { Organization } from '@/lib/server/dal'

const daysLeft = (iso: string) => Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000))

/** Aviso arriba de todo: prueba (últimos 7 días), pago vencido o solo lectura. */
export function AccountBanner({ org }: { org: Organization }) {
  const a = org.account
  const manager = isManager(org.my_role)
  const action = (label: string) => manager
    ? <Link href="/configuracion/plan" className="font-semibold underline-offset-2 hover:underline">{label}</Link>
    : null

  if (a.state === 'read_only') {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-2 border-b border-danger/30 bg-danger/10 px-5 py-2.5 text-[13px] text-danger">
        <Lock aria-hidden size={15} />
        <span><strong>Solo lectura:</strong> venció el pago del plan {a.subscribed_plan}. Se puede ver todo, pero no crear ni editar.</span>
        {action('Pagar o cambiar de plan')}
        {!manager && <span>Avisale a un propietario.</span>}
      </div>
    )
  }
  if (a.state === 'grace' && manager && a.grace_until) {
    return (
      <div role="status" className="flex flex-wrap items-center gap-2 border-b border-warning/30 bg-warning/10 px-5 py-2.5 text-[13px]">
        <AlertTriangle aria-hidden size={15} className="text-warning" />
        <span>No pudimos cobrar el plan {a.subscribed_plan}. Todo sigue funcionando hasta el {formatDate(a.grace_until)}; después la organización queda en solo lectura.</span>
        {action('Revisar el pago')}
      </div>
    )
  }
  if (a.state === 'trial' && manager && a.trial_ends_at && daysLeft(a.trial_ends_at) <= 7) {
    const d = daysLeft(a.trial_ends_at)
    return (
      <div role="status" className="flex flex-wrap items-center gap-2 border-b border-border bg-surface-2 px-5 py-2.5 text-[13px]">
        <Clock aria-hidden size={15} className="text-accent-text" />
        <span>Tu prueba del plan {a.subscribed_plan} termina {d === 0 ? 'hoy' : d === 1 ? 'mañana' : `en ${d} días`}. Después pasás al plan Gratis (no se borra nada).</span>
        {action('Elegir un plan')}
      </div>
    )
  }
  return null
}
