import type { Metadata } from 'next'

import { getProject } from '@/lib/server/projects'

import { ProjectView } from '../project-view'

type Props = {
  params: Promise<{ id: string }>
  searchParams: Promise<Record<string, string | string[] | undefined>>
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const project = await getProject(Number((await params).id))
  return { title: `Cronograma · ${project.title}` }
}

/** Vista Cronograma (Gantt) del proyecto: mismas tareas, filtros y panel que el tablero, con dependencias. */
export default function ProjectCronogramaPage({ params, searchParams }: Props) {
  return <ProjectView params={params} searchParams={searchParams} view="timeline" />
}
