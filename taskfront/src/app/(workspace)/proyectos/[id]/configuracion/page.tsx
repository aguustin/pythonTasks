import { ShieldCheck } from 'lucide-react'
import type { Metadata } from 'next'

import { PlanNote } from '@/components/plans/PlanGate'
import { AutomationsManager } from '@/components/projects/AutomationsManager'
import { CategoriesManager } from '@/components/projects/CategoriesManager'
import { FieldsManager } from '@/components/projects/FieldsManager'
import { LabelsManager } from '@/components/projects/LabelsManager'
import { ProjectTeams } from '@/components/projects/ProjectTeams'
import { AccessAndMembers, DangerZone, GeneralForm } from '@/components/projects/ProjectSettings'
import { EmptyState } from '@/components/ui/EmptyState'
import { Card, PageBody } from '@/components/ui/PageHeader'
import { isLeader } from '@/lib/projects'
import { requireUser } from '@/lib/server/dal'
import { hasFeature, isReadOnly } from '@/lib/plans'
import { getMembers, getTeams, requireActiveOrganization } from '@/lib/server/organization'
import { getAutomations, getCategories, getCustomFields, getLabels, getPeople, getProject, getProjectMembers, getProjectTeams } from '@/lib/server/projects'

export const metadata: Metadata = { title: 'Configuración del proyecto' }

/** S7 — Configuración del proyecto (solo líderes; la API lo vuelve a verificar). */
export default async function ProjectSettingsPage({ params }: PageProps<'/proyectos/[id]/configuracion'>) {
  const project = await getProject(Number((await params).id))
  if (!isLeader(project)) {
    return (
      <PageBody>
        <EmptyState icon={ShieldCheck} title="Solo los líderes configuran el proyecto">
          Si necesitás cambiar algo, pedíselo a quien lidera este proyecto o a un administrador de la organización.
        </EmptyState>
      </PageBody>
    )
  }
  const [user, org] = await Promise.all([requireUser(), requireActiveOrganization()])
  const guest = org.my_role === 'guest' // un invitado puede liderar un proyecto, pero no ve integrantes ni equipos
  const [members, orgMembers, labels, teams, teamAccess, fields, automations, people, categories] = await Promise.all([
    getProjectMembers(project.id),
    guest ? Promise.resolve([]) : getMembers(org.id),
    getLabels(project.id),
    guest ? Promise.resolve([]) : getTeams(org.id),
    getProjectTeams(project.id),
    getCustomFields(project.id),
    getAutomations(project.id),
    getPeople(project.id),
    getCategories(project.id),
  ])

  const locked = Boolean(project.archived_at) || isReadOnly(org) // archivado o pago vencido
  return (
    <PageBody className="grid max-w-4xl gap-5">
      <Card label="Proyecto" title="General">
        <GeneralForm project={project} locked={locked} />
      </Card>
      <Card label="Acceso" title="Acceso y miembros" description="Quién ve el proyecto y con qué permiso.">
        <AccessAndMembers project={project} locked={locked} members={members} myUserId={user.id}
          orgPeople={orgMembers.map((m) => ({ id: m.user.id, full_name: m.user.full_name }))} />
        <div className="mt-6 border-t border-border pt-5">
          <ProjectTeams projectId={project.id} access={teamAccess} teams={teams} disabled={locked || guest} />
        </div>
      </Card>
      <Card label="Organización" title="Categorías"
        description="Opcionales. Agrupan tareas con un color: la tarjeta se tiñe suave y muestra el nombre. Cada tarea tiene una sola; se filtran en el tablero y se agrupan en la Lista.">
        <CategoriesManager projectId={project.id} categories={categories} disabled={locked} />
      </Card>
      <Card label="Organización" title="Etiquetas" description="Para clasificar tareas: proveedor, cliente, sector… Se pueden filtrar en el tablero.">
        <LabelsManager projectId={project.id} labels={labels} disabled={locked} />
      </Card>
      <Card label="Organización" title="Campos personalizados"
        description="Datos propios del proyecto (cliente, monto, zona…). Se completan en cada tarea, se ven en la Lista y los de lista o casilla se filtran en el tablero.">
        {hasFeature(org, 'custom_fields') ? (
          <FieldsManager projectId={project.id} fields={fields} disabled={locked} />
        ) : <PlanNote feature="custom_fields" />}
      </Card>
      <Card label="Organización" title="Automatizaciones"
        description="Reglas que trabajan solas: «cuando pasa esto, hacer aquello». Lo que hacen queda en la actividad, a nombre de quien la disparó.">
        {org.plan === 'free' && automations.length === 0 ? <PlanNote from="Comercio" /> : (
          <AutomationsManager projectId={project.id} automations={automations} labels={labels} disabled={locked}
            columns={[...(project.columns ?? [])].sort((a, b) => a.position - b.position)}
            people={people.map(({ id, full_name, email }) => ({ id, full_name, email }))} />
        )}
      </Card>
      <Card label="Zona peligrosa" title="Archivar o eliminar" className="border-danger/40"
        description="Archivar se puede revertir; eliminar, no.">
        <DangerZone project={project} />
      </Card>
    </PageBody>
  )
}
