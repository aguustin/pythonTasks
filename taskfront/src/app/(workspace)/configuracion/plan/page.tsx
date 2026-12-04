import { CreditCard } from 'lucide-react'
import type { Metadata } from 'next'

import { BillingPanel } from '@/components/plans/BillingPanel'
import { PlanUsage } from '@/components/plans/PlanUsage'
import { EmptyState } from '@/components/ui/EmptyState'
import { Card, PageBar, PageBody } from '@/components/ui/PageHeader'
import { isManager } from '@/lib/permissions'
import { requireUser } from '@/lib/server/dal'
import { getBilling, getPlanSummary, requireActiveOrganization } from '@/lib/server/organization'

export const metadata: Metadata = { title: 'Plan y facturación' }

/** Plan de la organización: uso, comparación de planes y suscripción con Mercado Pago. */
export default async function PlanPage({ searchParams }: { searchParams: Promise<{ pago?: string; preapproval_id?: string }> }) {
  const [org, user, sp] = await Promise.all([requireActiveOrganization(), requireUser(), searchParams])
  const crumbs = [{ label: 'Configuración', href: '/configuracion' }]
  if (!isManager(org.my_role)) {
    return (
      <>
        <PageBar title="Plan y facturación" crumbs={crumbs} meta={org.name} />
        <PageBody>
          <EmptyState icon={CreditCard} title="Solo para propietarios y administradores">
            Tu organización está en el plan {org.plan_name}.
          </EmptyState>
        </PageBody>
      </>
    )
  }
  const [plan, billing] = await Promise.all([getPlanSummary(org.id), getBilling(org.id)])
  if (!plan) throw new Error('No se pudo cargar el plan.')

  return (
    <>
      <PageBar title="Plan y facturación" crumbs={crumbs} meta={`${org.name} · plan ${plan.plan.name}`} />
      <PageBody className="grid max-w-5xl gap-5">
        <Card label="Suscripción" title="Pago">
          {billing ? (
            <BillingPanel billing={billing} account={plan.account} plans={plan.plans} currentPlan={plan.plan.code}
              owner={org.my_role === 'owner'} email={user.email} returning={sp.pago === 'volver' || Boolean(sp.preapproval_id)} />
          ) : <p className="text-[13px] text-muted">No pudimos cargar la suscripción.</p>}
        </Card>
        <Card label="Plan" title={`Plan ${plan.plan.name}`} description="Lo que usa la organización y lo que incluye cada plan.">
          <PlanUsage summary={plan} />
        </Card>
      </PageBody>
    </>
  )
}
