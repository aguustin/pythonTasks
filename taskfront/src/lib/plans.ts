/** Planes de suscripción (espejo de los nombres de workspaces/plans.py; los límites los manda la API). */

export type PlanCode = 'free' | 'shop' | 'team' | 'enterprise'

export type PlanFeature =
  | 'custom_fields' | 'import' | 'webhooks' | 'guests' | 'teams' | 'workload' | 'audit' | 'retention'

export const FEATURE_LABELS: Record<PlanFeature, string> = {
  custom_fields: 'Campos personalizados y cronograma',
  import: 'Importar tareas desde CSV',
  webhooks: 'Webhooks',
  guests: 'Invitados externos',
  teams: 'Equipos',
  workload: 'Reporte de carga de trabajo',
  audit: 'Auditoría de la organización',
  retention: 'Retención de datos configurable',
}

/** Plan más barato que incluye cada función (para el aviso "disponible desde…"). */
export const FEATURE_FROM: Record<PlanFeature, string> = {
  custom_fields: 'Comercio', import: 'Comercio',
  webhooks: 'Equipo', guests: 'Equipo', teams: 'Equipo', workload: 'Equipo', audit: 'Equipo',
  retention: 'Empresa',
}

export type Usage = { used: number; limit: number | null }

export type PlanInfo = {
  code: PlanCode
  name: string
  price_usd: number
  members: number | null
  active_projects: number | null
  storage_bytes: number
  file_bytes: number | null
  automations_per_project: number | null
  history_days: number | null
  features: PlanFeature[]
}

export type AccountState = 'free' | 'trial' | 'active' | 'grace' | 'read_only'

export type Account = {
  state: AccountState
  /** Plan contratado o en prueba (aunque el efectivo sea Gratis). */
  subscribed_plan: string
  trial_ends_at: string | null
  paid_until: string | null
  grace_until: string | null
  cancel_at_period_end: boolean
}

export type PlanSummary = {
  plan: { code: PlanCode; name: string; price_usd: number }
  account: Account
  usage: {
    members: Usage & { pending_invitations: number }
    active_projects: Usage
    storage: Usage & { limit: number }
  }
  limits: { file_bytes: number | null; automations_per_project: number | null; history_days: number | null }
  features: Record<PlanFeature, boolean>
  plans: PlanInfo[]
}

export function formatBytes(n: number): string {
  const GB = 1024 ** 3
  const MB = 1024 ** 2
  if (n >= GB) return `${(n / GB).toFixed(n % GB === 0 ? 0 : 1)} GB`
  if (n >= MB) return `${Math.round(n / MB)} MB`
  return `${Math.max(1, Math.round(n / 1024))} KB`
}

export function historyLabel(days: number | null): string {
  if (days === null) return 'Sin límite'
  if (days >= 365) return days === 365 ? '1 año' : `${Math.round(days / 365)} años`
  return `${days} días`
}

/** Pago vencido: se ve todo, no se puede crear ni editar (la API también lo frena). */
export const isReadOnly = (org: { account: { state: string } }) => org.account.state === 'read_only'

export const hasFeature = (org: { plan_features: PlanFeature[] }, f: PlanFeature) => org.plan_features.includes(f)

export type Cycle = 'monthly' | 'annual'

export type BillingSubscription = {
  id: number
  plan: PlanCode
  plan_name: string
  cycle: Cycle
  status: 'pending' | 'authorized' | 'paused' | 'cancelled'
  amount_ars: string
  payer_email: string
  next_payment_date: string | null
  last_payment_at: string | null
  init_point: string
  /** Cambio de precio programado (aviso previo en los aumentos). */
  new_amount_ars: string | null
  new_amount_from: string | null
}

export type BillingSummary = {
  enabled: boolean
  /** Desarrollo sin Mercado Pago: elegir un plan lo activa sin cobrar. */
  simulated?: boolean
  prices_ars: Partial<Record<PlanCode, Record<Cycle, string>>>
  annual_months: number
  subscription: BillingSubscription | null
  pending: BillingSubscription | null
}

export const formatArs = (amount: string | number) =>
  new Intl.NumberFormat('es-AR', { style: 'currency', currency: 'ARS', maximumFractionDigits: 0 }).format(Number(amount))
