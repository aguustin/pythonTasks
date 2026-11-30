import { ChevronDown } from 'lucide-react'
import type { ComponentProps } from 'react'

const BOX_SIZES = {
  md: { select: 'h-9 rounded-[var(--radius-field)] pl-3 pr-9 text-[13px]', icon: 'right-3', size: 16 },
  sm: { select: 'h-8 rounded-[var(--radius-sm)] pl-2.5 pr-8 text-[13px]', icon: 'right-2.5', size: 14 },
  xs: { select: 'h-7 rounded-[var(--radius-sm)] pl-2 pr-7 text-xs', icon: 'right-2', size: 13 },
} as const

/**
 * Select sin etiqueta visible (filtros, filas, menús compactos) con el mismo aspecto que `Select`:
 * flecha del sistema, borde, foco y deshabilitado. `className` va al contenedor (ancho, flex);
 * `selectClassName`, al select (p. ej. color del texto).
 */
export function SelectBox({ size = 'md', className = '', selectClassName = '', children, ...props }:
  Omit<ComponentProps<'select'>, 'size'> & { size?: keyof typeof BOX_SIZES; selectClassName?: string }) {
  const s = BOX_SIZES[size]
  return (
    <span className={`relative inline-flex min-w-0 ${className}`}>
      <select
        className={`${s.select} w-full min-w-0 appearance-none border border-input-border bg-field text-text outline-none transition-[border-color,box-shadow] hover:border-muted focus-visible:border-focus focus-visible:shadow-[0_0_0_3px_var(--accent-soft)] disabled:cursor-not-allowed disabled:opacity-60 ${selectClassName}`}
        {...props}
      >
        {children}
      </select>
      <ChevronDown aria-hidden size={s.size} className={`pointer-events-none absolute top-1/2 -translate-y-1/2 text-subtle ${s.icon}`} />
    </span>
  )
}

/** Select nativo con la flecha del sistema Velatrix One (chevron a 12 px del borde). */
export function Select({ label, name, hint, error, children, className = '', ...props }: ComponentProps<'select'> & {
  label: string
  name: string
  hint?: string
  error?: string
}) {
  const id = props.id ?? `select-${name}`
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-[13px] font-semibold">{label}</label>
      <div className="relative">
        <select
          id={id}
          name={name}
          aria-invalid={error ? true : undefined}
          aria-describedby={hint ? `${id}-hint` : undefined}
          className={`h-9 w-full appearance-none rounded-[var(--radius-field)] border bg-field pl-3 pr-9 text-sm text-text outline-none transition-[border-color,box-shadow] hover:border-muted focus-visible:border-focus focus-visible:shadow-[0_0_0_3px_var(--accent-soft)] focus-visible:outline-none ${
            error ? 'border-danger' : 'border-input-border'
          }`}
          {...props}
        >
          {children}
        </select>
        <ChevronDown aria-hidden size={16} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-subtle" />
      </div>
      {error && <p className="mt-1.5 text-[13px] text-danger">{error}</p>}
      {hint && !error && <p id={`${id}-hint`} className="mt-1.5 text-[13px] text-subtle">{hint}</p>}
    </div>
  )
}
