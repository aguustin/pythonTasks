import { AccessBadge, ProgressBar } from '@/components/projects/ProjectBits'
import { DuplicateProject } from '@/components/projects/DuplicateProject'
import { ImportTasks } from '@/components/projects/ImportTasks'
import { ArchivedBanner } from '@/components/projects/ProjectSettings'
import { PageBar } from '@/components/ui/PageHeader'
import { canCreateProjects } from '@/lib/permissions'
import { isLeader } from '@/lib/projects'
import { hasFeature, isReadOnly } from '@/lib/plans'
import { requireActiveOrganization } from '@/lib/server/organization'
import { getProject } from '@/lib/server/projects'

/** Marco de un proyecto: barra con migas, avance, acceso y pestañas de vista. */
export default async function ProjectLayout({ children, params }: LayoutProps<'/proyectos/[id]'>) {
  const [project, org] = await Promise.all([getProject(Number((await params).id)), requireActiveOrganization()])
  const base = `/proyectos/${project.id}`
  return (
    <>
      <PageBar
        title={project.title}
        crumbs={[{ label: 'Proyectos', href: '/proyectos' }]}
        tabs={[
          { key: 'tablero', label: 'Tablero', href: base },
          { key: 'lista', label: 'Lista', href: `${base}/lista` },
          { key: 'calendario', label: 'Calendario', href: `${base}/calendario` },
          ...(hasFeature(org, 'custom_fields') ? [{ key: 'cronograma', label: 'Cronograma', href: `${base}/cronograma` }] : []),
          { key: 'actividad', label: 'Actividad', href: `${base}/actividad` },
          ...(isLeader(project) ? [{ key: 'configuracion', label: 'Configuración', href: `${base}/configuracion` }] : []),
        ]}
        actions={
          <>
            <span className="hidden items-center gap-3 md:flex">
              <ProgressBar project={project} width="w-20" showCount />
              <AccessBadge project={project} />
            </span>
            {!project.archived_at && !isReadOnly(org) && project.my_role !== 'viewer' && hasFeature(org, 'import') && <ImportTasks projectId={project.id} />}
            {canCreateProjects(org) && !isReadOnly(org) && <DuplicateProject projectId={project.id} title={project.title} isLeader={isLeader(project)} />}
          </>
        }
      />
      {project.archived_at && <ArchivedBanner projectId={project.id} canRestore={isLeader(project)} />}
      {children}
    </>
  )
}
