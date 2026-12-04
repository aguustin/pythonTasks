import { CreditCard, ShieldCheck } from 'lucide-react'
import type { Metadata } from 'next'
import Link from 'next/link'

import { RetentionSetting } from '@/components/audit/RetentionSetting'
import { WebhooksManager } from '@/components/integrations/WebhooksManager'
import { PlanNote } from '@/components/plans/PlanGate'
import { RoleBadge } from '@/components/ui/Badges'
import { Card, PageBar, PageBody } from '@/components/ui/PageHeader'
import { DeleteOrganization, PROJECT_CREATION_LABELS, ProjectCreationSetting, RenameOrganizationForm } from '@/components/workspace/OrganizationSettings'
import { retentionLabel } from '@/lib/audit'
import { formatDate, plural } from '@/lib/format'
import { isManager } from '@/lib/permissions'
import { hasFeature, isReadOnly } from '@/lib/plans'
import { getWebhooks } from '@/lib/server/integrations'
import { getPlanSummary, requireActiveOrganization } from '@/lib/server/organization'
import { getProjects } from '@/lib/server/projects'

export const metadata: Metadata = { title: 'Configuración' }

/** S10 — Configuración de la organización activa. */
export default async function SettingsPage() {
  const org = await requireActiveOrganization()
  const manager = isManager(org.my_role)
  const [webhooks, projects, plan] = manager
    ? await Promise.all([getWebhooks(org.id), getProjects(org.id), getPlanSummary(org.id)])
    : [[], [], null]

  return (
    <>
      <PageBar title="Configuración" meta={org.name} />
      <PageBody className="grid max-w-3xl gap-5">
        <Card label="Organización" title="Datos generales"
          description={manager ? 'El nombre se muestra a todas las personas de la organización.' : 'Solo propietarios y administradores pueden cambiar estos datos.'}>
          {manager ? (
            <RenameOrganizationForm name={org.name} />
          ) : (
            <dl className="grid gap-3 text-[13px] sm:grid-cols-[9rem_1fr]">
              <dt className="text-subtle">Nombre</dt>
              <dd className="font-medium">{org.name}</dd>
            </dl>
          )}
          <dl className="mt-5 grid gap-3 border-t border-border pt-4 text-[13px] sm:grid-cols-[9rem_1fr]">
            <dt className="text-subtle">Tu rol</dt>
            <dd><RoleBadge role={org.my_role} /></dd>
            <dt className="text-subtle">Integrantes</dt>
            <dd className="font-mono text-xs">{plural(org.members_count, 'persona', 'personas')}</dd>
            <dt className="text-subtle">Creada</dt>
            <dd className="font-mono text-xs">{formatDate(org.created_at)}</dd>
          </dl>
        </Card>

        {plan && (
          <Card label="Suscripción" title={`Plan ${plan.plan.name}`}>
            <Link href="/configuracion/plan" className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-accent-text hover:underline">
              <CreditCard aria-hidden size={15} /> Ver plan, uso y facturación
            </Link>
          </Card>
        )}

        <Card label="Proyectos" title="Creación de proyectos"
          description={manager ? 'Quien crea un proyecto queda como su líder.' : 'Solo propietarios y administradores pueden cambiarlo.'}>
          {manager ? (
            <ProjectCreationSetting value={org.project_creation} />
          ) : (
            <dl className="grid gap-3 text-[13px] sm:grid-cols-[9rem_1fr]">
              <dt className="text-subtle">Pueden crear</dt>
              <dd className="font-medium">{PROJECT_CREATION_LABELS[org.project_creation]}</dd>
            </dl>
          )}
        </Card>

        {manager && (
          <Card label="Seguridad" title="Auditoría y retención"
            description="La auditoría registra quién hizo qué con las personas, el acceso y los proyectos (también si después se borran).">
            {hasFeature(org, 'audit') ? (
              <Link href="/configuracion/auditoria" className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-accent-text hover:underline">
                <ShieldCheck aria-hidden size={15} /> Ver la auditoría
              </Link>
            ) : <PlanNote feature="audit" />}
            <div className="mt-5 border-t border-border pt-4">
              {org.my_role === 'owner' && hasFeature(org, 'retention') ? <RetentionSetting value={org.retention_days} /> : (
                <dl className="grid gap-3 text-[13px] sm:grid-cols-[9rem_1fr]">
                  <dt className="text-subtle">Retención</dt>
                  <dd className="font-medium">{retentionLabel(org.retention_days)} <span className="font-normal text-subtle">· {hasFeature(org, 'retention') ? 'la cambia un propietario' : 'configurable en el plan Empresa'}</span></dd>
                </dl>
              )}
            </div>
          </Card>
        )}

        {manager && (
          <Card label="Integraciones" title="Webhooks"
            description="Avisan a otros sistemas (Zapier, Make, Slack, un ERP propio…) cuando pasa algo en las tareas de la organización.">
            {hasFeature(org, 'webhooks') && !isReadOnly(org) ? (
              <WebhooksManager webhooks={webhooks} projects={projects.map(({ id, title }) => ({ id, title }))} />
            ) : (
              <div className="grid gap-3">
                {isReadOnly(org) ? (
                  <p className="text-[13px] text-muted">No se pueden cambiar mientras la organización está en solo lectura.</p>
                ) : (
                  <>
                    {webhooks.length > 0 && <p className="text-[13px] text-muted">Tenés {webhooks.length} {webhooks.length === 1 ? 'webhook guardado' : 'webhooks guardados'}, pausados porque tu plan no incluye webhooks.</p>}
                    <PlanNote feature="webhooks" />
                  </>
                )}
              </div>
            )}
          </Card>
        )}

        {org.my_role === 'owner' && (
          <Card label="Zona peligrosa" title="Eliminar la organización" className="border-danger/40"
            description="Borra todo su contenido para siempre. Solo lo puede hacer un propietario.">
            <DeleteOrganization name={org.name} />
          </Card>
        )}
      </PageBody>
    </>
  )
}
