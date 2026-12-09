import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { formatApiError, workshopApi } from '../../api/client'
import { formatDate, formatDuration, formatRub, formatWeight, plural } from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import type { OrderStatus, OrderSummary, Spool } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { StatusBadge } from '../../components/ui/StatusBadge'
import { useToast } from '../../components/ui/Toast'
import {
  CoinsIcon,
  DownloadIcon,
  ListIcon,
  PaintIcon,
  PrinterIcon,
  RotateIcon,
  SearchIcon,
  WeightIcon,
} from '../../components/ui/icons'

type Tab = 'queue' | 'spools'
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
  const { push } = useToast()
  const [tab, setTab] = useState<Tab>('queue')
  const [filter, setFilter] = useState<Filter>('queue')
  const [query, setQuery] = useState('')
  const [orders, setOrders] = useState<OrderSummary[]>([])
  const [spools, setSpools] = useState<Spool[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState<number | null>(null)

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

  const loadSpools = useCallback(async () => {
    try {
      setSpools(await workshopApi.spools('offered'))
    } catch (failure) {
      setError(formatApiError(failure))
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadOrders()
    }, 250)
    return () => window.clearTimeout(timer)
  }, [loadOrders])

  useEffect(() => {
    void loadSpools()
  }, [loadSpools])

  const acceptSpool = async (spool: Spool) => {
    setBusyId(spool.id)
    try {
      await workshopApi.acceptSpool(spool.id)
      push(
        spool.mode === 'exchange'
          ? `Катушка принята: ${formatRub(spool.value_rub)} к выплате напрямую`
          : 'Катушка принята для печати',
        'success',
      )
      await loadSpools()
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setBusyId(null)
    }
  }

  const declineSpool = async (spool: Spool) => {
    const reason = window.prompt('Почему катушка не принята?', 'Не подходит материал или состояние')
    if (!reason) return
    setBusyId(spool.id)
    try {
      await workshopApi.declineSpool(spool.id, reason)
      push('Катушка отклонена', 'info')
      await loadSpools()
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setBusyId(null)
    }
  }

  const activeCount = orders.filter((order) =>
    ['new', 'accepted', 'printing'].includes(order.status),
  ).length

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

      <div className="admin-tabs">
        <button
          type="button"
          className={`admin-tab${tab === 'queue' ? ' is-active' : ''}`}
          onClick={() => setTab('queue')}
        >
          Очередь
          {activeCount ? <span className="tab-count">{activeCount}</span> : null}
        </button>
        <button
          type="button"
          className={`admin-tab${tab === 'spools' ? ' is-active' : ''}`}
          onClick={() => setTab('spools')}
        >
          Катушки
          {spools.length ? <span className="tab-count">{spools.length}</span> : null}
        </button>
        <Link to="/workshop/materials" className="admin-tab admin-tab-link">
          <PaintIcon size={15} /> Мои пластики
        </Link>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void loadOrders()} /> : null}

      {tab === 'queue' ? (
        <>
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
                <article className="card workshop-card" key={order.id}>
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
                      >
                        <DownloadIcon size={15} /> ZIP
                      </a>
                      <Link to={`/orders/${order.id}`} className="btn btn-soft btn-xs">
                        <PrinterIcon size={15} /> Открыть
                      </Link>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      ) : null}

      {tab === 'spools' ? (
        <section className="card">
          <div className="section-head">
            <div>
              <h2>Предложенные катушки</h2>
              <p>
                Приём катушки в режиме «сдать мастерской» фиксирует её стоимость к выплате; в режиме
                «для заказов» граммы остаются за заказчиком. Расчёт идёт напрямую с мастерской.
              </p>
            </div>
          </div>

          {spools.length === 0 ? (
            <EmptyState
              icon={<WeightIcon size={22} />}
              title="Нет новых предложений"
              text="Заказчик может передать катушку со страницы профиля."
            />
          ) : (
            <div className="spool-admin-list">
              {spools.map((spool) => (
                <article className="spool-admin-row" key={spool.id}>
                  <div className="spool-admin-main">
                    <span className="spool-material">{materialLabel(spool.material)}</span>
                    <div>
                      <strong>
                        {spool.weight_g} г · {spool.user.full_name}
                      </strong>
                      <span>
                        {spool.mode === 'exchange'
                          ? `сдать мастерской за ${formatRub(spool.value_rub)}`
                          : `для своих заказов · ${formatRub(spool.value_rub)}`}
                      </span>
                    </div>
                  </div>
                  {spool.note ? <p className="hint">{spool.note}</p> : null}
                  <div className="row-actions">
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={busyId === spool.id}
                      onClick={() => void acceptSpool(spool)}
                    >
                      <CoinsIcon size={15} /> Принять
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      disabled={busyId === spool.id}
                      onClick={() => void declineSpool(spool)}
                    >
                      Отклонить
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      ) : null}
    </div>
  )
}
