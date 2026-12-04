import { Check, Minus } from 'lucide-react'

import { FEATURE_LABELS, formatBytes, historyLabel, type PlanFeature, type PlanInfo, type PlanSummary, type Usage } from '@/lib/plans'

function Meter({ label, usage, format = String, note }: {
  label: string; usage: Usage; format?: (n: number) => string; note?: string
}) {
  const pct = usage.limit ? Math.min(100, Math.round((usage.used / usage.limit) * 100)) : 0
  const tone = !usage.limit ? 'bg-accent' : pct >= 100 ? 'bg-danger' : pct >= 80 ? 'bg-warning' : 'bg-accent'
  return (
    <div className="grid gap-1.5">
      <div className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="font-medium">{label}</span>
        <span className="font-mono text-xs text-muted">
          {format(usage.used)} {usage.limit === null ? '· sin límite' : `de ${format(usage.limit)}`}
        </span>
      </div>
      {usage.limit !== null && (
        <div className="h-1.5 overflow-hidden rounded-full bg-surface-2" role="meter" aria-label={label}
          aria-valuemin={0} aria-valuemax={usage.limit} aria-valuenow={usage.used}>
          <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
        </div>
      )}
      {note && <p className="text-xs text-subtle">{note}</p>}
    </div>
  )
}

const limit = (n: number | null, unit = '') => (n === null ? 'Sin límite' : `${n}${unit}`)

function PlanColumn({ plan, current }: { plan: PlanInfo; current: boolean }) {
  const rows: [string, string][] = [
    ['Integrantes', limit(plan.members)],
    ['Proyectos activos', limit(plan.active_projects)],
    ['Adjuntos', formatBytes(plan.storage_bytes) + (plan.file_bytes ? ` · hasta ${formatBytes(plan.file_bytes)} por archivo` : '')],
    ['Automatizaciones', plan.automations_per_project === 0 ? 'No incluidas' : plan.automations_per_project === null ? 'Sin límite' : `${plan.automations_per_project} por proyecto`],
    ['Historial', historyLabel(plan.history_days)],
  ]
  return (
    <div className={`grid content-start gap-3 rounded-lg border p-4 ${current ? 'border-accent bg-accent/5' : 'border-border'}`}>
      <div>
        <p className="flex items-center justify-between font-display text-[15px] font-semibold">
          {plan.name}
          {current && <span className="rounded-full bg-accent px-2 py-0.5 text-[11px] font-semibold text-white">Tu plan</span>}
        </p>
        <p className="font-mono text-xs text-muted">{plan.price_usd ? `USD ${plan.price_usd} / mes` : 'Gratis'}</p>
      </div>
      <dl className="grid gap-1.5 text-xs">
        {rows.map(([k, v]) => (
          <div key={k}><dt className="text-subtle">{k}</dt><dd>{v}</dd></div>
        ))}
      </dl>
      <ul className="grid gap-1 text-xs">
        {(Object.keys(FEATURE_LABELS) as PlanFeature[]).map((f) => {
          const on = plan.features.includes(f)
          return (
            <li key={f} className={`flex items-start gap-1.5 ${on ? '' : 'text-subtle'}`}>
              {on ? <Check aria-hidden size={13} className="mt-px shrink-0 text-accent-text" /> : <Minus aria-hidden size={13} className="mt-px shrink-0" />}
              <span><span className="sr-only">{on ? 'Incluye: ' : 'No incluye: '}</span>{FEATURE_LABELS[f]}</span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/** "Plan y uso" en Configuración: consumo actual y comparación de planes. */
export function PlanUsage({ summary }: { summary: PlanSummary }) {
  const { usage, limits } = summary
  const pending = usage.members.pending_invitations
  return (
    <div className="grid gap-5">
      <div className="grid gap-4">
        <Meter label="Integrantes" usage={{ used: usage.members.used + pending, limit: usage.members.limit }}
          note={pending ? `Incluye ${pending} ${pending === 1 ? 'invitación pendiente' : 'invitaciones pendientes'}.` : undefined} />
        <Meter label="Proyectos activos" usage={usage.active_projects} note="Los archivados no cuentan." />
        <Meter label="Espacio para adjuntos" usage={usage.storage} format={formatBytes}
          note={limits.file_bytes ? `Hasta ${formatBytes(limits.file_bytes)} por archivo.` : undefined} />
        <p className="text-xs text-subtle">
          Historial visible: {historyLabel(limits.history_days).toLowerCase()}. Si pasás un límite (por ejemplo, al cambiar de plan), no se borra nada: solo no se puede sumar más hasta volver a entrar.
        </p>
      </div>
      <div className="grid gap-3 border-t border-border pt-4 sm:grid-cols-2 xl:grid-cols-4">
        {summary.plans.map((p) => <PlanColumn key={p.code} plan={p} current={p.code === summary.plan.code} />)}
      </div>
      <p className="text-xs text-subtle">Precios de referencia en dólares; se cobran en pesos con Mercado Pago.</p>
    </div>
  )
}
