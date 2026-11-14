import type { OrderStatus } from '../../types'

export const STATUS_META: Record<OrderStatus, { label: string; tone: string }> = {
  new: { label: 'Новая', tone: 'new' },
  accepted: { label: 'Принята', tone: 'accepted' },
  printing: { label: 'Печатается', tone: 'printing' },
  done: { label: 'Готова', tone: 'done' },
  rejected: { label: 'Отклонена', tone: 'rejected' },
  cancelled: { label: 'Отменена', tone: 'cancelled' },
}

export function statusLabel(status: string): string {
  return STATUS_META[status as OrderStatus]?.label ?? status
}

export function StatusBadge({ status, small = false }: { status: string; small?: boolean }) {
  const meta = STATUS_META[status as OrderStatus] ?? { label: status, tone: 'cancelled' }
  return <span className={`badge badge-${meta.tone}${small ? ' badge-sm' : ''}`}>{meta.label}</span>
}

export function BillingBadge({ billing }: { billing: string }) {
  const map: Record<string, { label: string; tone: string }> = {
    credits: { label: 'Кредиты', tone: 'credits' },
    spool: { label: 'Своя катушка', tone: 'spool' },
    manual: { label: 'По согласованию', tone: 'manual' },
  }
  const meta = map[billing] ?? map.manual
  return <span className={`badge badge-${meta.tone}`}>{meta.label}</span>
}
