/** Integraciones: eventos de los webhooks y sus nombres. */

export const WEBHOOK_EVENTS = ['task_created', 'task_updated', 'task_moved', 'task_completed', 'task_deleted', 'comment_added'] as const
export type WebhookEvent = (typeof WEBHOOK_EVENTS)[number]

export const WEBHOOK_EVENT_LABELS: Record<WebhookEvent, string> = {
  task_created: 'Tarea creada',
  task_updated: 'Tarea editada',
  task_moved: 'Tarea movida de columna',
  task_completed: 'Tarea terminada',
  task_deleted: 'Tarea eliminada',
  comment_added: 'Comentario nuevo',
}
