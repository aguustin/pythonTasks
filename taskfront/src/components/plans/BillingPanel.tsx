'use client'

import { CreditCard, ExternalLink } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { useEffect, useRef, useState, useTransition } from 'react'

import { cancelSubscription, startCheckout, syncBilling } from '@/app/(workspace)/configuracion/actions'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { useToast } from '@/components/ui/Toast'
import { formatDate } from '@/lib/format'
import { formatArs, type Account, type BillingSummary, type Cycle, type PlanCode, type PlanInfo } from '@/lib/plans'

const CYCLE: Record<Cycle, string> = { monthly: 'Mensual', annual: 'Anual' }
const input = 'h-9 rounded-md border border-border bg-surface px-3 text-sm'

/** Suscripción con Mercado Pago: estado, cambio de plan y cancelación. */
export function BillingPanel({ billing, account, plans, currentPlan, owner, email, returning }: {
  billing: BillingSummary
  account: Account
  plans: PlanInfo[]
  currentPlan: PlanCode
  owner: boolean
  email: string
  returning: boolean
}) {
  const router = useRouter()
  const toast = useToast()
  const [cycle, setCycle] = useState<Cycle>(billing.subscription?.cycle ?? 'monthly')
  const [payer, setPayer] = useState(email)
  const [busy, startTransition] = useTransition()
  const [confirmCancel, setConfirmCancel] = useState(false)
  const synced = useRef(false)
  const sub = billing.subscription
  const overdue = account.state === 'grace' || account.state === 'read_only'

  // Al volver del checkout, Mercado Pago puede tardar en avisar: preguntamos el estado.
  useEffect(() => {
    if (!returning || synced.current) return
    synced.current = true
    void syncBilling().then((res) => {
      if (!res.ok) toast({ tone: 'error', message: res.error })
      router.replace('/configuracion/plan')
      router.refresh()
    })
  }, [returning, router, toast])

  function choose(plan: PlanCode) {
    startTransition(async () => {
      const res = await startCheckout(plan, cycle, payer)
      if (!res.ok) { toast({ tone: 'error', message: res.error }); return }
      if (res.data.startsWith('/')) { // modo simulado: ya quedó activo
        toast({ tone: 'success', message: 'Plan activado (simulado, sin cobro).' })
        router.refresh()
        return
      }
      window.location.assign(res.data)
    })
  }

  if (!billing.enabled) {
    return <p className="text-[13px] text-muted">El pago desde la app todavía no está habilitado. Para cambiar de plan, escribinos.</p>
  }

  const paid = plans.filter((p) => p.code !== 'free')
  return (
    <div className="grid gap-4">
      {billing.simulated && (
        <p className="rounded-md border border-warning/30 bg-warning/10 px-3 py-2 text-[13px]">
          <strong>Modo simulado (desarrollo):</strong> no hay credenciales de Mercado Pago, así que elegir un plan lo activa al instante y no se cobra nada. Los precios usan una cotización de ejemplo.
        </p>
      )}
      {account.state === 'trial' && account.trial_ends_at && (
        <p className="text-[13px]">Estás probando el plan {account.subscribed_plan} hasta el {formatDate(account.trial_ends_at)}. Si no elegís un plan, después pasás a Gratis (no se borra nada).</p>
      )}
      {overdue && (
        <p role="alert" className="rounded-md border border-danger/30 bg-danger/10 px-3 py-2 text-[13px] text-danger">
          {account.state === 'read_only'
            ? 'La organización está en solo lectura porque venció el pago. Pagá el plan para volver a editar, o pasá a Gratis.'
            : `Venció el pago. Todo funciona hasta el ${formatDate(account.grace_until)}; después queda en solo lectura.`}
        </p>
      )}
      {account.cancel_at_period_end && account.paid_until && account.state === 'active' && (
        <p className="text-[13px] text-muted">Suscripción cancelada: el plan {account.subscribed_plan} sigue hasta el {formatDate(account.paid_until)} y después pasás a Gratis.</p>
      )}
      {sub ? (
        <dl className="grid gap-2 text-[13px] sm:grid-cols-[10rem_1fr]">
          <dt className="text-subtle">Suscripción</dt>
          <dd className="font-medium">{sub.plan_name} · {CYCLE[sub.cycle].toLowerCase()} · {formatArs(sub.amount_ars)}</dd>
          {sub.new_amount_ars && sub.new_amount_from && (
            <><dt className="text-subtle">Nuevo precio</dt><dd>{formatArs(sub.new_amount_ars)} desde el {formatDate(sub.new_amount_from)}</dd></>
          )}
          {sub.next_payment_date && (<><dt className="text-subtle">Próximo cobro</dt><dd className="font-mono text-xs">{formatDate(sub.next_payment_date)}</dd></>)}
          <dt className="text-subtle">Cuenta de Mercado Pago</dt>
          <dd>{sub.payer_email}</dd>
        </dl>
      ) : (
        <p className="text-[13px] text-muted">No hay una suscripción activa{currentPlan === 'free' ? '.' : ' (el plan se asignó a mano).'}</p>
      )}

      {billing.pending?.init_point && (
        <p className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-surface-2 px-3 py-2 text-[13px]">
          Tenés un pago pendiente del plan {billing.pending.plan_name}.
          {owner && <a href={billing.pending.init_point} className="inline-flex items-center gap-1 font-semibold text-accent-text hover:underline">Continuar en Mercado Pago <ExternalLink aria-hidden size={13} /></a>}
        </p>
      )}

      {owner ? (
        <div className="grid gap-3 border-t border-border pt-4">
          <div className="flex flex-wrap items-end gap-3">
            <fieldset className="flex gap-1 rounded-md border border-border p-0.5" aria-label="Frecuencia de pago">
              {(['monthly', 'annual'] as Cycle[]).map((c) => (
                <label key={c} className={`cursor-pointer rounded px-3 py-1.5 text-[13px] font-medium ${cycle === c ? 'bg-accent text-white' : 'text-muted'}`}>
                  <input type="radio" name="cycle" value={c} checked={cycle === c} onChange={() => setCycle(c)} className="sr-only" />
                  {CYCLE[c]}{c === 'annual' && ` (pagás ${billing.annual_months} meses)`}
                </label>
              ))}
            </fieldset>
            <label className="grid gap-1 text-xs text-subtle">
              Email de tu cuenta de Mercado Pago
              <input type="email" value={payer} onChange={(e) => setPayer(e.target.value)} className={`${input} w-64`} />
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            {paid.map((p) => {
              const price = billing.prices_ars[p.code]?.[cycle]
              const isCurrent = sub?.plan === p.code && sub.cycle === cycle && !overdue
              return (
                <Button key={p.code} type="button" variant={isCurrent ? 'secondary' : 'primary'} disabled={busy || isCurrent || !price}
                  onClick={() => choose(p.code)}>
                  <CreditCard aria-hidden size={15} />
                  {isCurrent ? `${p.name} (actual)` : `${p.name} · ${price ? formatArs(price) : '—'}${cycle === 'annual' ? '/año' : '/mes'}`}
                </Button>
              )
            })}
          </div>
          <p className="text-xs text-subtle">
            Te llevamos a Mercado Pago para autorizar el débito automático. Si cambiás de plan, la suscripción anterior se cancela cuando se active la nueva.
          </p>
          {(sub || overdue) && !account.cancel_at_period_end && (
            <div>
              <Button type="button" variant="danger" onClick={() => setConfirmCancel(true)}>
                {overdue ? 'Pasar al plan Gratis' : 'Cancelar suscripción'}
              </Button>
            </div>
          )}
        </div>
      ) : (
        <p className="text-xs text-subtle">El plan lo cambia un propietario de la organización.</p>
      )}

      <ConfirmDialog open={confirmCancel} onClose={() => setConfirmCancel(false)}
        title={overdue ? '¿Pasar al plan Gratis?' : '¿Cancelar la suscripción?'}
        confirmLabel={overdue ? 'Pasar a Gratis' : 'Cancelar suscripción'} pendingLabel="Guardando…"
        onConfirm={async () => {
          const res = await cancelSubscription()
          if (!res.ok) return res.error
          setConfirmCancel(false)
          toast({ tone: 'success', message: overdue ? 'La organización pasó al plan Gratis.' : 'Cancelamos la suscripción. No se van a hacer más cobros.' })
          router.refresh()
        }}>
        {overdue
          ? 'Se aplican los límites del plan Gratis y se puede volver a editar. No se borra nada.'
          : `No se cobra más. El plan sigue hasta el fin del período pagado${account.paid_until ? ` (${formatDate(account.paid_until)})` : ''} y después pasa a Gratis. No se borra nada.`}
      </ConfirmDialog>
    </div>
  )
}
