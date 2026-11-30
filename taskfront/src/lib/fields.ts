/** Campos personalizados del proyecto (Etapa 3): tipos, cómo se muestran y cómo se filtran. */

export type FieldKind = 'text' | 'number' | 'date' | 'select' | 'checkbox'
export type FieldOption = { id: string; label: string }
export type CustomField = { id: number; name: string; kind: FieldKind; options: FieldOption[]; position: number }
export type CustomValues = Record<string, string | number | boolean>

export const MAX_FIELDS = 10

export const FIELD_KIND_LABELS: Record<FieldKind, string> = {
  text: 'Texto',
  number: 'Número',
  date: 'Fecha',
  select: 'Lista',
  checkbox: 'Casilla',
}

/** El valor como texto para leer ('' si no tiene). */
export function fieldText(field: CustomField, value: unknown): string {
  if (value === undefined || value === null || value === '' || value === false) return ''
  switch (field.kind) {
    case 'number':
      return typeof value === 'number' ? new Intl.NumberFormat('es-AR', { maximumFractionDigits: 4 }).format(value) : ''
    case 'date': {
      if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return ''
      const [y, m, d] = value.split('-').map(Number)
      return new Intl.DateTimeFormat('es-AR', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, d)))
    }
    case 'select': return field.options.find((o) => o.id === value)?.label ?? ''
    case 'checkbox': return value === true ? 'Sí' : ''
    default: return typeof value === 'string' ? value : ''
  }
}

/** Campos que se pueden usar como filtro del tablero (valores cerrados). */
export const filterableFields = (fields: CustomField[]) => fields.filter((f) => f.kind === 'select' || f.kind === 'checkbox')

/**
 * Filtro "<id del campo>:<valor>": valor = id de la opción, 'si' (casilla tildada) o 'vacio'.
 * Un filtro de un campo que ya no existe no filtra nada.
 */
export function matchesFieldFilter(custom: CustomValues | undefined, filter: string, fields: CustomField[]): boolean {
  if (!filter) return true
  const [id, wanted] = filter.split(':')
  if (!fields.some((f) => String(f.id) === id)) return true
  const value = custom?.[id]
  if (wanted === 'vacio') return value === undefined || value === null || value === '' || value === false
  if (wanted === 'si') return value === true
  return value === wanted
}
