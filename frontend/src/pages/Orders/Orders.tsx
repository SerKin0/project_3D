import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { formatApiError, ordersApi } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { formatDate, formatRub, formatWeight, plural } from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import type { OrderSummary } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner } from '../../components/ui/Feedback'
import { StatusBadge } from '../../components/ui/StatusBadge'
import { ListIcon, PlusIcon, RotateIcon } from '../../components/ui/icons'

type Filter = 'all' | 'active' | 'done' | 'rejected'

const FILTERS: { code: Filter; label: string }[] = [
  { code: 'all', label: 'Все' },
  { code: 'active', label: 'В работе' },
  { code: 'done', label: 'Готовые' },
  { code: 'rejected', label: 'Отменённые' },
]

function matchesFilter(order: OrderSummary, filter: Filter): boolean {
  if (filter === 'all') return true
  if (filter === 'active') return ['new', 'accepted', 'printing'].includes(order.status)
  if (filter === 'done') return order.status === 'done'
  return ['rejected', 'cancelled'].includes(order.status)
}

function materialLabel(code: string): string {
  return FALLBACK_CATALOG.materials.find((material) => material.code === code)?.label ?? code
}

export function Orders() {
  const { me } = useAuth()
  const [orders, setOrders] = useState<OrderSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [scope, setScope] = useState<'mine' | 'all'>('mine')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setOrders(await ordersApi.list(scope))
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setLoading(false)
    }
  }, [scope])

  useEffect(() => {
    void load()
  }, [load])

  const filtered = useMemo(
    () => orders.filter((order) => matchesFilter(order, filter)),
    [orders, filter],
  )

  const counts = useMemo(
    () => ({
      all: orders.length,
      active: orders.filter((order) => matchesFilter(order, 'active')).length,
      done: orders.filter((order) => matchesFilter(order, 'done')).length,
      rejected: orders.filter((order) => matchesFilter(order, 'rejected')).length,
    }),
    [orders],
  )

  return (
    <div className="page">
      <PageHeader
        eyebrow="Заявки"
        title={scope === 'all' ? 'Все заявки' : 'Мои заявки'}
        subtitle="Статус, расчёт и файлы — в одном месте. Обновляется без перезагрузки страницы."
        actions={
          <>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()} disabled={loading}>
              <RotateIcon size={16} />
              Обновить
            </button>
            <Link to="/order/new" className="btn btn-primary">
              <PlusIcon size={17} />
              Новая заявка
            </Link>
          </>
        }
      />

      <div className="orders-toolbar">
        <div className="filter-chips">
          {FILTERS.map((item) => (
            <button
              key={item.code}
              type="button"
              className={`filter-chip${filter === item.code ? ' is-active' : ''}`}
              onClick={() => setFilter(item.code)}
            >
              {item.label}
              <span>{counts[item.code]}</span>
            </button>
          ))}
        </div>

        {me?.user.role === 'admin' ? (
          <label className="switch">
            <input
              type="checkbox"
              checked={scope === 'all'}
              onChange={(event) => setScope(event.target.checked ? 'all' : 'mine')}
            />
            <span className="switch-track">
              <span className="switch-thumb" />
            </span>
            Все заявки кафедры
          </label>
        ) : null}
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void load()} /> : null}

      {loading ? (
        <div className="orders-grid">
          {[0, 1, 2].map((index) => (
            <div className="order-card skeleton-card" key={index}>
              <span className="skeleton skeleton-line w40" />
              <span className="skeleton skeleton-line w70" />
              <span className="skeleton skeleton-line w55" />
            </div>
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<ListIcon size={22} />}
          title={filter === 'all' ? 'Заявок пока нет' : 'В этой группе пусто'}
          text={
            filter === 'all'
              ? 'Загрузите модель — расчёт и оформление займут меньше минуты.'
              : 'Переключите фильтр или создайте новую заявку.'
          }
          action={
            <Link to="/order/new" className="btn btn-primary">
              <PlusIcon size={17} /> Создать заявку
            </Link>
          }
        />
      ) : (
        <div className="orders-grid">
          {filtered.map((order) => (
            <Link to={`/orders/${order.id}`} className="order-card" key={order.id}>
              <div className="order-card-top">
                <span className="order-number">{order.number}</span>
                <StatusBadge status={order.status} small />
              </div>
              <h3>{order.title}</h3>
              <div className="order-card-tags">
                <span>{materialLabel(order.material)}</span>
                <span>{order.quality === 'fine' ? 'точный' : order.quality === 'draft' ? 'черновой' : 'стандарт'}</span>
                {order.quantity > 1 ? <span>{order.quantity} шт</span> : null}
              </div>
              <div className="order-card-meta">
                <span>{formatWeight(order.weight_g)}</span>
                <span>{order.files.length} {plural(order.files.length, 'файл', 'файла', 'файлов')}</span>
                <span>{formatDate(order.created_at)}</span>
              </div>
              <div className="order-card-foot">
                <span className={`order-billing billing-${order.billing}`}>
                  {order.billing === 'spool'
                    ? 'своя катушка'
                    : order.billing === 'credits'
                      ? `${formatRub(order.price_rub)} · ${order.price_credits} кр.`
                      : 'по согласованию'}
                </span>
                {scope === 'all' ? <span className="order-owner">{order.user.full_name}</span> : null}
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
