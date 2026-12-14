import type { Role } from '../types'

export const ROLE_LABELS: Record<Role, string> = {
  guest: 'Гость',
  student: 'Студент',
  staff: 'Сотрудник',
  modeler: '3D-моделист',
  printer: 'Печатник',
  admin: 'Администратор',
}

export const BILLING_LABELS: Record<string, string> = {
  spool: 'Своя катушка',
  manual: 'Оплата печатнику',
}

export const SPOOL_MODE_LABELS: Record<string, string> = {
  exchange: 'Сдать мастерской',
  print: 'Оставить для своих заказов',
}

export const SPOOL_STATUS_LABELS: Record<string, string> = {
  offered: 'Ждёт приёма',
  accepted: 'Принята',
  declined: 'Отклонена',
  cancelled: 'Отменена',
}

const rubFormatter = new Intl.NumberFormat('ru-RU', {
  style: 'currency',
  currency: 'RUB',
  maximumFractionDigits: 0,
})

const numberFormatter = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 })

export function formatDate(value: string | null | undefined, withTime = false): string {
  if (!value) return 'н/д'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'н/д'
  return date.toLocaleString('ru-RU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  })
}

export function formatWeight(grams: number | null | undefined): string {
  if (grams === null || grams === undefined) return 'н/д'
  if (grams < 10) return `${grams.toFixed(1)} г`
  return `${Math.round(grams)} г`
}

export function formatDuration(minutes: number | null | undefined): string {
  if (!minutes) return 'н/д'
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} мин`
  return `${hours} ч ${rest ? `${rest} мин` : ''}`.trim()
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} КБ`
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`
}

export function formatDimensions(bbox: number[] | null | undefined): string {
  if (!bbox || bbox.length !== 3) return 'н/д'
  return `${bbox.map((value) => Math.round(value * 10) / 10).join(' × ')} мм`
}

export function formatRub(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'н/д'
  return rubFormatter.format(value)
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'н/д'
  return numberFormatter.format(value)
}

export function roleLabel(role: string): string {
  return ROLE_LABELS[role as Role] ?? role
}

export function rolesLabel(roles: string[] | undefined, fallback: string): string {
  if (!roles?.length) return roleLabel(fallback)
  const priority: Role[] = ['admin', 'staff', 'printer', 'modeler', 'student', 'guest']
  const ordered = priority.filter((role) => roles.includes(role))
  return ordered.map(roleLabel).join(' · ')
}

export function plural(count: number, one: string, few: string, many: string): string {
  const mod10 = count % 10
  const mod100 = count % 100
  if (mod10 === 1 && mod100 !== 11) return one
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return few
  return many
}
