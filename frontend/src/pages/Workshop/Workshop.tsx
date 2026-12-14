import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { formatApiError, workshopApi } from '../../api/client'
import { formatDate, formatDuration, formatRub, formatWeight, plural } from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import type { OrderStatus, OrderSummary } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { StatusBadge } from '../../components/ui/StatusBadge'
import {
  DownloadIcon,
  ListIcon,
  PrinterIcon,
  RotateIcon,
  SearchIcon,
} from '../../components/ui/icons'

type Filter = 'queue' | OrderStatus | 'all'

const FILTERS: { code: Filter; label: string }[] = [
  { code: 'queue', label: 'Активные' },
  { code: 'new', label: 'Новые' },
  { code: 'accepted', label: 'Принятые' },
  { code: 'printing', label: 'Печатаются' },
  { code: 'done', label: 'Готовые' },
  { code: 'all', label: 'Все' },
]

function materialLabel(code: string): string {
  return FALLBACK_CATALOG.materials.find((material) => material.code === code)?.label ?? code
}

export function Workshop() {
  const navigate = useNavigate()
  const [filter, setFilter] = useState<Filter>('queue')
  const [query, setQuery] = useState('')
  const [orders, setOrders] = useState<OrderSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadOrders = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setOrders(await workshopApi.orders(filter, query))
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setLoading(false)
    }
  }, [filter, query])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadOrders()
    }, 250)
    return () => window.clearTimeout(timer)
  }, [loadOrders])

  return (
    <div className="page">
      <PageHeader
        title="Очередь печатника"
        subtitle="Принимайте заказы, ведите этапы и отказывайтесь с понятной причиной. Модели можно скачать архивом."
        actions={
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => void loadOrders()}>
            <RotateIcon size={16} /> Обновить
          </button>
        }
      />

      {error ? <ErrorBanner message={error} onRetry={() => void loadOrders()} /> : null}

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
            </button>
          ))}
        </div>
        <div className="search-box">
          <SearchIcon size={17} />
          <input
            className="input"
            placeholder="Номер, название, клиент, материал"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
      </div>

      {loading ? (
        <Spinner label="Загружаем очередь…" />
      ) : orders.length === 0 ? (
        <EmptyState
          icon={<ListIcon size={22} />}
          title="В очереди пусто"
          text="Новые заказы появятся здесь сразу после оформления."
        />
      ) : (
        <div className="workshop-grid">
          {orders.map((order) => (
            <article
              className="card workshop-card is-clickable"
              key={order.id}
              role="link"
              tabIndex={0}
              onClick={() => navigate(`/orders/${order.id}`)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  navigate(`/orders/${order.id}`)
                }
              }}
            >
              <div className="workshop-card-top">
                <span className="order-number">{order.number}</span>
                <StatusBadge status={order.status} small />
                <span className="workshop-price">{formatRub(order.price_rub)}</span>
              </div>
              <h3>{order.title}</h3>
              <p className="workshop-customer">{order.user.full_name}</p>
              <div className="workshop-tags">
                <span>{materialLabel(order.material)}</span>
                <span>{formatWeight(order.weight_g)}</span>
                <span>{formatDuration(order.print_minutes)}</span>
                <span>
                  {order.files.length} {plural(order.files.length, 'файл', 'файла', 'файлов')}
                </span>
                {order.billing === 'spool' ? <span className="tag-accent">своя катушка</span> : null}
              </div>
              <div className="workshop-foot">
                <span className="hint">
                  {order.deadline ? `к ${formatDate(order.deadline)}` : formatDate(order.created_at)}
                </span>
                <div className="row-actions">
                  <a
                    className="btn btn-ghost btn-xs"
                    href={`/api/orders/${order.id}/archive`}
                    title="Скачать архив моделей"
                    onClick={(event) => event.stopPropagation()}
                  >
                    <DownloadIcon size={15} /> ZIP
                  </a>
                  <Link
                    to={`/orders/${order.id}`}
                    className="btn btn-soft btn-xs"
                    onClick={(event) => event.stopPropagation()}
                  >
                    <PrinterIcon size={15} /> Открыть
                  </Link>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
