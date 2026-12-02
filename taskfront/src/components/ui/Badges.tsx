import { Crown, Handshake, ShieldCheck, UserRound } from 'lucide-react'

import { initials, ROLE_LABELS, type OrgRole } from '@/lib/labels'

const ROLE_ICONS = { owner: Crown, admin: ShieldCheck, member: UserRound, guest: Handshake }

/** Rol con ícono + texto, en neutro: en Projects el azul no comunica estados ni jerarquías. */
export function RoleBadge({ role }: { role: OrgRole }) {
  const Icon = ROLE_ICONS[role]
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-border px-2.5 py-0.5 text-xs font-medium text-muted">
      <Icon aria-hidden size={13} strokeWidth={1.75} />
      {ROLE_LABELS[role]}
    </span>
  )
}

/**
 * Tonos de avatar: suaves, con texto 4,5:1 en ambos temas, sin el azul de producto (identidad §6,
 * actualizado: cada persona tiene siempre el mismo color, para distinguirla de un vistazo).
 */
const AVATAR_TONES = [
  'bg-red-100 text-red-800 dark:bg-red-400/20 dark:text-red-200',
  'bg-orange-100 text-orange-800 dark:bg-orange-400/20 dark:text-orange-200',
  'bg-amber-100 text-amber-900 dark:bg-amber-400/20 dark:text-amber-200',
  'bg-green-100 text-green-800 dark:bg-green-400/20 dark:text-green-200',
  'bg-teal-100 text-teal-800 dark:bg-teal-400/20 dark:text-teal-200',
  'bg-purple-100 text-purple-800 dark:bg-purple-400/20 dark:text-purple-200',
  'bg-pink-100 text-pink-800 dark:bg-pink-400/20 dark:text-pink-200',
  'bg-lime-100 text-lime-900 dark:bg-lime-400/20 dark:text-lime-200',
]

/** Mismo nombre → mismo tono, en toda la app y en cada visita. */
export function avatarTone(name: string) {
  let h = 0
  for (const ch of name.trim().toLowerCase()) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return AVATAR_TONES[h % AVATAR_TONES.length]
}

/** Avatar con iniciales y un color fijo por persona (neutro si no se sabe quién es). */
export function Avatar({ name, size = 30 }: { name: string; size?: number }) {
  const unknown = !name.trim() || name === '?'
  return (
    <span aria-hidden style={{ width: size, height: size }}
      className={`grid shrink-0 place-items-center rounded-full text-[11px] font-semibold ring-1 ring-black/5 dark:ring-white/10 ${
        unknown ? 'bg-surface-2 text-text' : avatarTone(name)
      }`}>
      {initials(name)}
    </span>
  )
}
