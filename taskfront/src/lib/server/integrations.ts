import 'server-only'

import type { Webhook } from '@/app/(workspace)/integraciones-actions'

import { apiRead } from './dal.ts'

/** Webhooks de la organización (solo propietarios y administradores). */
export async function getWebhooks(orgId: number): Promise<Webhook[]> {
  const res = await apiRead<Webhook[]>(`/organizations/${orgId}/webhooks/`)
  if (!res.ok) throw new Error('No se pudieron cargar los webhooks.')
  return res.data
}
