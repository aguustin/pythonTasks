/** Tipos y reglas de tareas y columnas compartidos entre servidor y cliente. */
import { matchesFieldFilter, type CustomField } from './fields.ts'
import type { BoardRole } from './projects.ts'

export type Priority = 'low' | 'medium' | 'high' | 'urgent'

export type Column = { id: number; name: string; color: string; position: number; is_done: boolean }

export type Person = { id: number; email: string; full_name: string }

export type Task = {
  id: number
  board: number
  column: number
  title: string
  description: string
  priority: Priority
  start_date?: string | null
  due_date: string | null
  assignees: Person[]
  position: number
  completed_at: string | null
  comments_count: number
  repeat?: Repeat
  labels?: Label[]
  checklist_total?: number
  checklist_done?: number
  /** Tarea madre (si es una subtarea: no es una tarjeta del tablero). */
  parent?: number | null
  subtasks_total?: number
  subtasks_done?: number
  /** Valores de los campos personalizados del proyecto ({id del campo: valor}). */
  custom?: Record<string, string | number | boolean>
  /** Tareas que la bloquean (cronograma). */
  blocked_by?: number[]
  /** Categoría del proyecto (opcional). */
  category?: number | null
  attachments_count?: number
  created_by?: Person | null
  created_at?: string
  updated_at?: string
}

export type PersonWithRole = Person & { role: BoardRole }

export type LabelColor = 'gray' | 'red' | 'orange' | 'yellow' | 'green' | 'teal' | 'blue' | 'purple'
export type Label = { id: number; name: string; color: LabelColor }
export type ChecklistItem = { id: number; task: number; text: string; done: boolean; position: number }

/** Colores de etiqueta: texto 4,5:1 sobre su fondo en ambos temas. */
export const LABEL_COLORS: Record<LabelColor, { name: string; chip: string; dot: string }> = {
  gray: { name: 'Gris', chip: 'bg-slate-100 text-slate-700 dark:bg-slate-400/15 dark:text-slate-300', dot: 'bg-slate-400' },
  red: { name: 'Rojo', chip: 'bg-red-100 text-red-800 dark:bg-red-400/15 dark:text-red-300', dot: 'bg-red-500' },
  orange: { name: 'Naranja', chip: 'bg-orange-100 text-orange-800 dark:bg-orange-400/15 dark:text-orange-300', dot: 'bg-orange-500' },
  yellow: { name: 'Amarillo', chip: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-400/15 dark:text-yellow-200', dot: 'bg-yellow-400' },
  green: { name: 'Verde', chip: 'bg-green-100 text-green-800 dark:bg-green-400/15 dark:text-green-300', dot: 'bg-green-500' },
  teal: { name: 'Turquesa', chip: 'bg-teal-100 text-teal-800 dark:bg-teal-400/15 dark:text-teal-300', dot: 'bg-teal-500' },
  blue: { name: 'Azul', chip: 'bg-blue-100 text-blue-800 dark:bg-blue-400/15 dark:text-blue-300', dot: 'bg-blue-500' },
  purple: { name: 'Violeta', chip: 'bg-purple-100 text-purple-800 dark:bg-purple-400/15 dark:text-purple-300', dot: 'bg-purple-500' },
}
export const LABEL_COLOR_KEYS = Object.keys(LABEL_COLORS) as LabelColor[]

/** Archivo adjunto a una tarea (privado: se ve en /adjuntos/<id>). */
export type Attachment = {
  id: number
  task: number
  name: string
  size: number
  kind: 'image' | 'pdf' | 'document' | 'text'
  content_type: string
  uploaded_by: { id: number; full_name: string } | null
  created_at: string
}

/** Categoría del proyecto: agrupa tareas con un color (una por tarea, opcional). */
export type Category = { id: number; name: string; color: LabelColor; position: number }

/** Fondo muy suave de la tarjeta según su categoría (el texto sigue siendo el normal: contraste AA). */
export const CATEGORY_TINT: Record<LabelColor, string> = {
  gray: 'bg-slate-50 dark:bg-slate-400/[0.07]',
  red: 'bg-red-50 dark:bg-red-400/[0.08]',
  orange: 'bg-orange-50 dark:bg-orange-400/[0.08]',
  yellow: 'bg-yellow-50 dark:bg-yellow-400/[0.07]',
  green: 'bg-green-50 dark:bg-green-400/[0.08]',
  teal: 'bg-teal-50 dark:bg-teal-400/[0.08]',
  blue: 'bg-blue-50 dark:bg-blue-400/[0.08]',
  purple: 'bg-purple-50 dark:bg-purple-400/[0.08]',
}

export type Repeat = 'none' | 'daily' | 'weekdays' | 'weekly' | 'monthly'
export const REPEAT_LABELS: Record<Repeat, string> = {
  none: 'No se repite',
  daily: 'Todos los días',
  weekdays: 'Días hábiles (lun. a vie.)',
  weekly: 'Todas las semanas',
  monthly: 'Todos los meses',
}

export type Comment = { id: number; task: number; author: Person | null; text: string; mentions?: Person[]; created_at: string; updated_at: string }

/** Comentarios: cualquiera con acceso comenta; cada uno edita lo suyo; borra el autor o el líder. */
export const canEditComment = (c: Pick<Comment, 'author'>, userId: number, archived: boolean) => !archived && c.author?.id === userId
export const canDeleteComment = (c: Pick<Comment, 'author'>, userId: number, role: BoardRole, archived: boolean) =>
  !archived && (c.author?.id === userId || role === 'admin')

export const PRIORITY_LABELS: Record<Priority, string> = {
  low: 'Baja',
  medium: 'Media',
  high: 'Alta',
  urgent: 'Urgente',
}

export type DueState = 'late' | 'today' | 'soon' | 'later'

/** Días entre dos fechas AAAA-MM-DD (b − a), sin zonas horarias. */
export function daysBetween(a: string, b: string) {
  const [ya, ma, da] = a.split('-').map(Number)
  const [yb, mb, db] = b.split('-').map(Number)
  return Math.round((Date.UTC(yb, mb - 1, db) - Date.UTC(ya, ma - 1, da)) / 86_400_000)
}

/**
 * Estado del vencimiento. En una columna terminada no hay alarma (null).
 * vencida = fecha pasada; hoy; pronto = dentro de 3 días; más adelante.
 */
export function dueState(due: string | null, done: boolean, today: string): DueState | null {
  if (!due || done) return null
  const diff = daysBetween(today, due)
  if (diff < 0) return 'late'
  if (diff === 0) return 'today'
  if (diff <= 3) return 'soon'
  return 'later'
}

export function dueLabel(due: string, today: string): string {
  const diff = daysBetween(today, due)
  if (diff === 0) return 'Hoy'
  if (diff === 1) return 'Mañana'
  if (diff === -1) return 'Ayer'
  const [y, m, d] = due.split('-').map(Number)
  const sameYear = y === Number(today.slice(0, 4))
  return new Intl.DateTimeFormat('es-AR', { day: 'numeric', month: 'short', ...(sameYear ? {} : { year: 'numeric' }), timeZone: 'UTC' })
    .format(new Date(Date.UTC(y, m - 1, d)))
}

/** Quién puede mover una tarea: editor o más; un lector, solo las que tiene asignadas. */
export function canMoveTask(role: BoardRole, task: Pick<Task, 'assignees'>, userId: number, archived: boolean) {
  if (archived) return false
  if (role === 'admin' || role === 'editor') return true
  return task.assignees.some((a) => a.id === userId)
}

export const canEditTasks = (role: BoardRole, archived: boolean) => !archived && (role === 'admin' || role === 'editor')

/** Agrupa las tareas por columna respetando la posición guardada. */
export function groupByColumn(columns: Column[], tasks: Task[]): Record<number, number[]> {
  const groups: Record<number, number[]> = Object.fromEntries(columns.map((c) => [c.id, [] as number[]]))
  for (const t of [...tasks].sort((a, b) => a.position - b.position || a.id - b.id)) {
    if (t.parent) continue // las subtareas se ven dentro de su madre, no como tarjetas
    ;(groups[t.column] ??= []).push(t.id)
  }
  return groups
}

/** Columna e índice de una tarea dentro del agrupamiento. */
export function locate(groups: Record<number, number[]>, taskId: number): { column: number; index: number } | null {
  for (const [col, ids] of Object.entries(groups)) {
    const index = ids.indexOf(taskId)
    if (index >= 0) return { column: Number(col), index }
  }
  return null
}

/** Mueve una tarea a `column` en `index` (inmutable). */
export function moveInGroups(groups: Record<number, number[]>, taskId: number, column: number, index: number) {
  const next: Record<number, number[]> = {}
  for (const [col, ids] of Object.entries(groups)) next[Number(col)] = ids.filter((id) => id !== taskId)
  const target = next[column] ?? []
  const at = Math.max(0, Math.min(index, target.length))
  next[column] = [...target.slice(0, at), taskId, ...target.slice(at)]
  return next
}

// ── Filtros del tablero ──────────────────────────────────────────────────────

export type DueFilter = 'overdue' | 'today' | 'week' | 'none'
export type BoardFilters = {
  q: string
  /** id de la persona, 'none' (sin responsable) o '' (todas). */
  assignee: string
  priority: Priority | ''
  due: DueFilter | ''
  /** id de etiqueta o '' (todas). */
  label: string
  mine: boolean
  /** Campo personalizado: '<id>:<opción|si|vacio>' o ''. */
  field: string
  /** id de categoría, 'none' (sin categoría) o ''. */
  category: string
}

export const EMPTY_FILTERS: BoardFilters = { q: '', assignee: '', priority: '', due: '', label: '', field: '', category: '', mine: false }

export const DUE_FILTER_LABELS: Record<DueFilter, string> = {
  overdue: 'Vencidas',
  today: 'Vencen hoy',
  week: 'Próximos 7 días',
  none: 'Sin fecha',
}

const PRIORITIES: Priority[] = ['low', 'medium', 'high', 'urgent']
const DUES: DueFilter[] = ['overdue', 'today', 'week', 'none']

/** Lee los filtros de la URL (?q=&responsable=&prioridad=&vence=&mias=1); ignora valores inválidos. */
export function parseFilters(params: { get(name: string): string | null }): BoardFilters {
  const assignee = params.get('responsable') ?? ''
  const priority = params.get('prioridad') ?? ''
  const due = params.get('vence') ?? ''
  const label = params.get('etiqueta') ?? ''
  return {
    q: (params.get('q') ?? '').slice(0, 100),
    assignee: assignee === 'none' || /^\d+$/.test(assignee) ? assignee : '',
    priority: PRIORITIES.includes(priority as Priority) ? (priority as Priority) : '',
    due: DUES.includes(due as DueFilter) ? (due as DueFilter) : '',
    label: /^\d+$/.test(label) ? label : '',
    field: /^\d+:[\w-]{1,20}$/.test(params.get('campo') ?? '') ? params.get('campo')! : '',
    category: /^(\d+|none)$/.test(params.get('categoria') ?? '') ? params.get('categoria')! : '',
    mine: params.get('mias') === '1',
  }
}

/** Escribe los filtros en los parámetros, conservando los demás (p. ej. ?tarea=). */
export function writeFilters(current: URLSearchParams, f: BoardFilters): URLSearchParams {
  const next = new URLSearchParams(current)
  const set = (key: string, value: string) => (value ? next.set(key, value) : next.delete(key))
  set('q', f.q.trim() ? f.q : '')
  set('responsable', f.assignee)
  set('prioridad', f.priority)
  set('vence', f.due)
  set('etiqueta', f.label)
  set('campo', f.field)
  set('categoria', f.category)
  set('mias', f.mine ? '1' : '')
  return next
}

export const activeFilters = (f: BoardFilters) =>
  [f.q.trim(), f.assignee, f.priority, f.due, f.label, f.field, f.category, f.mine ? '1' : ''].filter(Boolean).length

const fold = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

/**
 * Misma semántica que los filtros de la API: "vencidas" no cuenta las terminadas y
 * "próximos 7 días" incluye hoy. El texto busca en título y descripción, sin acentos.
 */
export function matchesFilters(task: Task, f: BoardFilters, ctx: { userId: number; today: string; done: boolean; fields?: CustomField[] }) {
  if (f.field && !matchesFieldFilter(task.custom, f.field, ctx.fields ?? [])) return false
  if (f.category === 'none' && task.category) return false
  if (f.category && f.category !== 'none' && String(task.category ?? '') !== f.category) return false
  if (f.mine && !task.assignees.some((a) => a.id === ctx.userId)) return false
  if (f.assignee === 'none' && task.assignees.length > 0) return false
  if (f.assignee && f.assignee !== 'none' && !task.assignees.some((a) => String(a.id) === f.assignee)) return false
  if (f.priority && task.priority !== f.priority) return false
  if (f.label && !(task.labels ?? []).some((l) => String(l.id) === f.label)) return false
  if (f.due) {
    const due = task.due_date
    if (f.due === 'none' && due) return false
    if (f.due !== 'none') {
      if (!due) return false
      const diff = daysBetween(ctx.today, due)
      if (f.due === 'overdue' && !(diff < 0 && !ctx.done)) return false
      if (f.due === 'today' && diff !== 0) return false
      if (f.due === 'week' && !(diff >= 0 && diff <= 7)) return false
    }
  }
  const q = fold(f.q.trim())
  if (q && !fold(`${task.title} ${task.description}`).includes(q)) return false
  return true
}
