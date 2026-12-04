import { Sparkles } from 'lucide-react'
import Link from 'next/link'

import { EmptyState } from '@/components/ui/EmptyState'
import { FEATURE_FROM, FEATURE_LABELS, type PlanFeature } from '@/lib/plans'

/** Aviso en lugar de una pantalla cuya función no incluye el plan de la organización. */
export function PlanGate({ feature, planName, manager }: { feature: PlanFeature; planName: string; manager: boolean }) {
  return (
    <EmptyState icon={Sparkles} title={`${FEATURE_LABELS[feature]}: disponible desde el plan ${FEATURE_FROM[feature]}`}
      action={manager ? (
        <Link href="/configuracion/plan" className="text-[13px] font-semibold text-accent-text hover:underline">Ver planes y uso</Link>
      ) : undefined}>
      Tu organización está en el plan {planName}.{manager ? '' : ' Pedile a un propietario o administrador que cambie de plan.'}
    </EmptyState>
  )
}

/** Versión en línea (dentro de una tarjeta). */
export function PlanNote({ feature, from }: { feature?: PlanFeature; from?: string }) {
  return (
    <p className="flex items-start gap-1.5 text-[13px] text-muted">
      <Sparkles aria-hidden size={14} className="mt-0.5 shrink-0 text-accent-text" />
      <span>Disponible desde el plan {from ?? (feature ? FEATURE_FROM[feature] : '')}. <Link href="/configuracion/plan" className="font-semibold text-accent-text hover:underline">Ver planes</Link></span>
    </p>
  )
}
