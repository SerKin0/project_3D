import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { adminApi, formatApiError, materialsApi, printersApi, workshopApi } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import {
  formatDuration,
  formatNumber,
  formatRub,
  formatWeight,
  rolesLabel,
} from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import type {
  AdminStats,
  AdminUser,
  Material,
  OrderStatus,
  OrderSummary,
  Printer,
  PrinterInput,
  Role,
  Spool,
} from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { StatusBadge } from '../../components/ui/StatusBadge'
import { useToast } from '../../components/ui/Toast'
import {
  CheckIcon,
  CoinsIcon,
  ListIcon,
  PlusIcon,
  PrinterIcon,
  RotateIcon,
  SearchIcon,
  ShieldIcon,
  TrashIcon,
  UserIcon,
  WeightIcon,
} from '../../components/ui/icons'

type Tab = 'overview' | 'orders' | 'users' | 'printers' | 'materials' | 'spools'

const TABS: { code: Tab; label: string }[] = [
  { code: 'overview', label: 'Сводка' },
  { code: 'orders', label: 'Заявки' },
  { code: 'users', label: 'Пользователи' },
  { code: 'printers', label: 'Принтеры' },
  { code: 'materials', label: 'Материалы' },
  { code: 'spools', label: 'Катушки' },
]

const STATUS_FILTERS: { code: 'all' | OrderStatus; label: string }[] = [
  { code: 'all', label: 'Все' },
  { code: 'new', label: 'Новые' },
  { code: 'accepted', label: 'Принятые' },
  { code: 'printing', label: 'Печатаются' },
  { code: 'done', label: 'Готовые' },
  { code: 'rejected', label: 'Отклонённые' },
]

const ROLE_OPTIONS: { code: Role; label: string }[] = [
  { code: 'student', label: 'Студент' },
  { code: 'staff', label: 'Сотрудник' },
  { code: 'modeler', label: 'Моделист' },
  { code: 'printer', label: 'Печатник' },
  { code: 'admin', label: 'Админ' },
]

function materialLabel(code: string): string {
  return FALLBACK_CATALOG.materials.find((material) => material.code === code)?.label ?? code
}

export function Admin() {
  const { me } = useAuth()
  const { push } = useToast()
  const [tab, setTab] = useState<Tab>('overview')

  const [stats, setStats] = useState<AdminStats | null>(null)
  const [orders, setOrders] = useState<OrderSummary[]>([])
  const [users, setUsers] = useState<AdminUser[]>([])
  const [printers, setPrinters] = useState<Printer[]>([])
  const [materials, setMaterials] = useState<Material[]>([])
  const [spools, setSpools] = useState<Spool[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [orderFilter, setOrderFilter] = useState<'all' | OrderStatus>('all')
  const [userQuery, setUserQuery] = useState('')
  const [printerQuery, setPrinterQuery] = useState('')
  const [editingPrinter, setEditingPrinter] = useState<Printer | null>(null)
  const [creatingPrinter, setCreatingPrinter] = useState(false)
  const [spoolBusy, setSpoolBusy] = useState<number | null>(null)

  const isAdmin = me?.user.role === 'admin' || me?.user.roles?.includes('admin')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [statsData, ordersData, usersData, printersData, materialsData, spoolsData] =
        await Promise.all([
          adminApi.stats(),
          adminApi.orders(),
          adminApi.users(),
          printersApi.list(true),
          materialsApi.get(),
          workshopApi.spools('offered').catch(() => []),
        ])
      setStats(statsData)
      setOrders(ordersData)
      setUsers(usersData.items)
      setPrinters(printersData)
      setMaterials(materialsData.materials)
      setSpools(spoolsData)
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const refreshStats = async () => {
    try {
      setStats(await adminApi.stats())
    } catch {
      /* не критично */
    }
  }

  const quickStatus = async (order: OrderSummary, status: OrderStatus) => {
    try {
      await adminApi.updateOrder(order.id, { status })
      push(`${order.number}: ${statusLabel(status)}`, 'success')
      setOrders((current) =>
        current.map((item) => (item.id === order.id ? { ...item, status } : item)),
      )
      void refreshStats()
    } catch (failure) {
      push(formatApiError(failure), 'error')
    }
  }

  const reloadPrinters = async () => {
    setPrinters(await printersApi.list(true))
  }

  const reloadMaterials = async () => {
    const data = await materialsApi.get()
    setMaterials(data.materials)
  }

  const acceptSpool = async (spool: Spool) => {
    setSpoolBusy(spool.id)
    try {
      await workshopApi.acceptSpool(spool.id)
      push(
        spool.mode === 'credits'
          ? `Принято: начислено ${spool.value_credits} кр., пластик на склад`
          : 'Катушка принята для заказов клиента',
        'success',
      )
      setSpools((current) => current.filter((item) => item.id !== spool.id))
      await reloadMaterials()
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSpoolBusy(null)
    }
  }

  const declineSpool = async (spool: Spool) => {
    const reason = window.prompt('Причина отказа', 'Не подходит материал или состояние катушки')
    if (!reason) return
    setSpoolBusy(spool.id)
    try {
      await workshopApi.declineSpool(spool.id, reason)
      setSpools((current) => current.filter((item) => item.id !== spool.id))
      push('Катушка отклонена', 'info')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSpoolBusy(null)
    }
  }

  if (!isAdmin) {
    return (
      <div className="page">
        <ErrorBanner message="Недостаточно прав" />
      </div>
    )
  }

  const filteredOrders = orders.filter(
    (order) => orderFilter === 'all' || order.status === orderFilter,
  )
  const filteredUsers = users.filter((item) => {
    const query = userQuery.trim().toLowerCase()
    if (!query) return true
    return (
      item.user.full_name.toLowerCase().includes(query) ||
      (item.user.email ?? '').toLowerCase().includes(query)
    )
  })
  const filteredPrinters = printers.filter((printer) => {
    const query = printerQuery.trim().toLowerCase()
    if (!query) return true
    return [printer.name, printer.owner_name, printer.notes, ...printer.materials]
      .join(' ')
      .toLowerCase()
      .includes(query)
  })

  return (
    <div className="page admin-page">
      <PageHeader
        eyebrow="Админка"
        title="Операции и привилегии"
        subtitle="Очередь, роли, склад материалов, катушки и парк принтеров."
        actions={
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()} disabled={loading}>
            <RotateIcon size={16} /> Обновить
          </button>
        }
      />

      <div className="admin-tabs">
        {TABS.map((item) => (
          <button
            key={item.code}
            type="button"
            className={`admin-tab${tab === item.code ? ' is-active' : ''}`}
            onClick={() => setTab(item.code)}
          >
            {item.label}
            {item.code === 'orders' && stats?.new ? <span className="tab-count">{stats.new}</span> : null}
            {item.code === 'spools' && spools.length ? (
              <span className="tab-count">{spools.length}</span>
            ) : null}
          </button>
        ))}
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void load()} /> : null}

      {loading && !stats ? (
        <div className="page-loading">
          <Spinner label="Загружаем админку…" />
        </div>
      ) : null}

      {tab === 'overview' && stats ? (
        <div className="admin-overview">
          <div className="stat-grid">
            <article className="stat-card">
              <span className="stat-icon stat-brand">
                <ListIcon size={20} />
              </span>
              <strong>{stats.total}</strong>
              <span>заявок всего</span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-amber">
                <ShieldIcon size={20} />
              </span>
              <strong>{stats.new}</strong>
              <span>новых ждут проверки</span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-violet">
                <PrinterIcon size={20} />
              </span>
              <strong>{stats.in_progress}</strong>
              <span>в работе</span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-green">
                <CheckIcon size={20} />
              </span>
              <strong>{stats.done}</strong>
              <span>готово</span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-blue">
                <UserIcon size={20} />
              </span>
              <strong>{stats.users}</strong>
              <span>пользователей</span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-teal">
                <WeightIcon size={20} />
              </span>
              <strong>{formatWeight(stats.done_grams_month)}</strong>
              <span>напечатано за месяц</span>
            </article>
            <article className="stat-card">
              <span className="stat-icon stat-brand">
                <CoinsIcon size={20} />
              </span>
              <strong>{stats.credits_balance_total}</strong>
              <span>кредитов у пользователей</span>
            </article>
          </div>

          <section className="card admin-table-card">
            <div className="section-head">
              <div>
                <h2>Последние заявки</h2>
                <p>Свежие обращения — начните с новых.</p>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setTab('orders')}>
                Все заявки
              </button>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Заявка</th>
                    <th>Пользователь</th>
                    <th>Материал</th>
                    <th>Вес</th>
                    <th>Стоимость</th>
                    <th>Статус</th>
                    <th>Действия</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.recent.map((order) => (
                    <tr key={order.id}>
                      <td>
                        <Link to={`/orders/${order.id}`} className="table-link">
                          <strong>{order.number}</strong>
                          <span>{order.title}</span>
                        </Link>
                      </td>
                      <td>{order.user.full_name}</td>
                      <td>{materialLabel(order.material)}</td>
                      <td>{formatWeight(order.weight_g)}</td>
                      <td>{formatRub(order.price_rub)}</td>
                      <td>
                        <StatusBadge status={order.status} small />
                      </td>
                      <td>
                        <Link to={`/orders/${order.id}`} className="table-action">
                          Открыть
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : null}

      {tab === 'orders' ? (
        <section className="card admin-table-card">
          <div className="orders-toolbar admin-toolbar">
            <div className="filter-chips">
              {STATUS_FILTERS.map((item) => (
                <button
                  key={item.code}
                  type="button"
                  className={`filter-chip${orderFilter === item.code ? ' is-active' : ''}`}
                  onClick={() => setOrderFilter(item.code)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="page-loading">
              <Spinner label="Загружаем заявки…" />
            </div>
          ) : filteredOrders.length === 0 ? (
            <EmptyState
              icon={<ListIcon size={22} />}
              title="Заявок нет"
              text="В этой группе пусто. Переключите фильтр."
            />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Заявка</th>
                    <th>Пользователь</th>
                    <th>Параметры</th>
                    <th>Вес / время</th>
                    <th>Оплата</th>
                    <th>Статус</th>
                    <th>Действия</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredOrders.map((order) => (
                    <tr key={order.id}>
                      <td>
                        <Link to={`/orders/${order.id}`} className="table-link">
                          <strong>{order.number}</strong>
                          <span>{order.title}</span>
                        </Link>
                      </td>
                      <td>
                        <div className="table-user">
                          <strong>{order.user.full_name}</strong>
                          <span>{order.user.email ?? 'Telegram'}</span>
                        </div>
                      </td>
                      <td>
                        <div className="table-tags">
                          <span>{materialLabel(order.material)}</span>
                          <span>{order.quality}</span>
                          <span>{order.quantity} шт</span>
                        </div>
                      </td>
                      <td>
                        <div className="table-tags">
                          <span>{formatWeight(order.weight_g)}</span>
                          <span>{formatDuration(order.print_minutes)}</span>
                        </div>
                      </td>
                      <td>
                        <div className="table-tags">
                          <span>
                            {order.billing === 'spool'
                              ? 'своя катушка'
                              : order.billing === 'credits'
                                ? `${formatRub(order.price_rub)} · ${order.price_credits} кр.`
                                : 'по согласованию'}
                          </span>
                        </div>
                      </td>
                      <td>
                        <StatusBadge status={order.status} small />
                      </td>
                      <td>
                        <div className="row-actions">
                          {order.status === 'new' ? (
                            <button
                              type="button"
                              className="btn btn-soft btn-xs"
                              onClick={() => void quickStatus(order, 'accepted')}
                            >
                              Принять
                            </button>
                          ) : null}
                          {order.status === 'accepted' ? (
                            <button
                              type="button"
                              className="btn btn-soft btn-xs"
                              onClick={() => void quickStatus(order, 'printing')}
                            >
                              Печать
                            </button>
                          ) : null}
                          {order.status === 'printing' ? (
                            <button
                              type="button"
                              className="btn btn-soft btn-xs"
                              onClick={() => void quickStatus(order, 'done')}
                            >
                              Готово
                            </button>
                          ) : null}
                          <Link to={`/orders/${order.id}`} className="table-action">
                            Открыть
                          </Link>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {tab === 'users' ? (
        <section className="card admin-table-card">
          <div className="orders-toolbar admin-toolbar">
            <div className="search-box">
              <SearchIcon size={17} />
              <input
                className="input"
                placeholder="Имя или email"
                value={userQuery}
                onChange={(event) => setUserQuery(event.target.value)}
              />
            </div>
            <span className="hint">{filteredUsers.length} пользователей</span>
          </div>

          {loading ? (
            <div className="page-loading">
              <Spinner label="Загружаем пользователей…" />
            </div>
          ) : (
            <div className="user-list">
              {filteredUsers.map((item) => (
                <UserRow
                  key={item.user.id}
                  item={item}
                  creditRate={me?.credit_rub_rate ?? 2}
                  onUpdated={(updated) =>
                    setUsers((current) =>
                      current.map((row) => (row.user.id === updated.user.id ? updated : row)),
                    )
                  }
                  onRefresh={() => void load()}
                />
              ))}
            </div>
          )}
        </section>
      ) : null}

      {tab === 'printers' ? (
        <div className="printers-admin">
          <div className="admin-toolbar">
            <div className="search-box">
              <SearchIcon size={17} />
              <input
                className="input"
                placeholder="Название, владелец, материал"
                value={printerQuery}
                onChange={(event) => setPrinterQuery(event.target.value)}
              />
            </div>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => {
                setCreatingPrinter(true)
                setEditingPrinter(null)
              }}
            >
              <PlusIcon size={16} /> Добавить принтер
            </button>
          </div>

          {creatingPrinter || editingPrinter ? (
            <PrinterEditor
              printer={editingPrinter}
              onCancel={() => {
                setCreatingPrinter(false)
                setEditingPrinter(null)
              }}
              onSaved={() => {
                setCreatingPrinter(false)
                setEditingPrinter(null)
                void reloadPrinters()
                void load()
              }}
            />
          ) : null}

          <div className="printer-grid">
            {filteredPrinters.map((printer) => (
              <article className={`printer-card${printer.is_active ? '' : ' is-off'}`} key={printer.id}>
                <div className="printer-head">
                  <span className="printer-icon">
                    <PrinterIcon size={20} />
                  </span>
                  <div>
                    <strong>{printer.name}</strong>
                    <span>{printer.owner_name || 'владелец не указан'}</span>
                  </div>
                  <span className={`badge ${printer.is_active ? 'badge-done' : 'badge-cancelled'}`}>
                    {printer.is_active ? 'активен' : 'выключен'}
                  </span>
                </div>
                <div className="printer-specs">
                  <div>
                    <span>Стол</span>
                    <strong>
                      {printer.build_x}×{printer.build_y}×{printer.build_z}
                    </strong>
                  </div>
                  <div>
                    <span>Часов в день</span>
                    <strong>{printer.hours_per_day}</strong>
                  </div>
                </div>
                <div className="table-tags">
                  {printer.materials.map((material) => (
                    <span key={material}>{materialLabel(material)}</span>
                  ))}
                </div>
                {printer.notes ? <p className="hint">{printer.notes}</p> : null}
                <div className="printer-actions">
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => {
                      setEditingPrinter(printer)
                      setCreatingPrinter(false)
                    }}
                  >
                    Изменить
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={async () => {
                      if (!window.confirm(`Удалить «${printer.name}»?`)) return
                      try {
                        await adminApi.deletePrinter(printer.id)
                        push('Принтер удалён', 'info')
                        void reloadPrinters()
                      } catch (failure) {
                        push(formatApiError(failure), 'error')
                      }
                    }}
                  >
                    <TrashIcon size={15} />
                  </button>
                </div>
              </article>
            ))}
          </div>
        </div>
      ) : null}

      {tab === 'materials' ? (
        <section className="card">
          <div className="section-head">
            <div>
              <h2>Склад и профили материалов</h2>
              <p>
                Остаток, производитель, цена за килограмм и параметры как в профиле филамента
                OrcaSlicer.
              </p>
            </div>
          </div>
          <div className="material-admin-list">
            {materials.map((material) => (
              <MaterialRow
                key={material.code}
                material={material}
                onSaved={(updated) =>
                  setMaterials((current) =>
                    current.map((item) => (item.code === updated.code ? updated : item)),
                  )
                }
              />
            ))}
          </div>
        </section>
      ) : null}

      {tab === 'spools' ? (
        <section className="card">
          <div className="section-head">
            <div>
              <h2>Катушки на приём</h2>
              <p>
                Режим «кредиты» зачисляет стоимость пластика на баланс и добавляет граммы на склад.
                Режим «для заказов» оставляет катушку за клиентом.
              </p>
            </div>
          </div>
          {spools.length === 0 ? (
            <EmptyState
              icon={<WeightIcon size={22} />}
              title="Нет новых предложений"
              text="Клиент может предложить катушку со страницы профиля."
            />
          ) : (
            <div className="spool-admin-list">
              {spools.map((spool) => (
                <article className="spool-admin-row" key={spool.id}>
                  <div className="spool-admin-main">
                    <span className="spool-material">{materialLabel(spool.material)}</span>
                    <div>
                      <strong>
                        {formatNumber(spool.weight_g)} г · {spool.user.full_name}
                      </strong>
                      <span>
                        {spool.mode === 'credits'
                          ? `обмен на ${spool.value_credits} кр. (${formatRub(spool.value_rub)})`
                          : `для заказов клиента · ${formatRub(spool.value_rub)}`}
                      </span>
                    </div>
                  </div>
                  {spool.note ? <p className="hint">{spool.note}</p> : null}
                  <div className="row-actions">
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={spoolBusy === spool.id}
                      onClick={() => void acceptSpool(spool)}
                    >
                      <CoinsIcon size={15} /> Принять
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      disabled={spoolBusy === spool.id}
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

function statusLabel(status: OrderStatus): string {
  const map: Record<OrderStatus, string> = {
    new: 'новая',
    accepted: 'принята',
    printing: 'печатается',
    done: 'готова',
    rejected: 'отклонена',
    cancelled: 'отменена',
  }
  return map[status]
}

function UserRow({
  item,
  creditRate,
  onUpdated,
  onRefresh,
}: {
  item: AdminUser
  creditRate: number
  onUpdated: (updated: AdminUser) => void
  onRefresh: () => void
}) {
  const { push } = useToast()
  const [panel, setPanel] = useState<'credits' | null>(null)
  const [amount, setAmount] = useState('50')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const toggleRole = async (role: Role) => {
    const current = new Set<Role>([...(item.user.roles as Role[]), item.user.role])
    if (role === 'student') return
    if (current.has(role)) current.delete(role)
    else current.add(role)
    current.add('student')
    setBusy(true)
    try {
      const updated = await adminApi.updateUser(item.user.id, { roles: Array.from(current) })
      onUpdated(updated)
      push(`Роли: ${rolesLabel(updated.user.roles, updated.user.role)}`, 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setBusy(false)
    }
  }

  const toggleActive = async () => {
    setBusy(true)
    try {
      const updated = await adminApi.updateUser(item.user.id, { is_active: !item.user.is_active })
      onUpdated(updated)
      push(updated.user.is_active ? 'Пользователь разблокирован' : 'Пользователь заблокирован', 'info')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setBusy(false)
    }
  }

  const grantCredits = async () => {
    const delta = Number(amount)
    if (!Number.isFinite(delta) || delta === 0) {
      push('Укажите ненулевое количество кредитов', 'error')
      return
    }
    setBusy(true)
    try {
      const result = await adminApi.grantCredits(item.user.id, delta, reason)
      onUpdated({ ...item, balance_credits: result.balance_credits })
      setPanel(null)
      setReason('')
      push(`Начислено ${delta} кр.`, 'success')
      onRefresh()
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setBusy(false)
    }
  }

  const activeRoles = new Set<string>([...(item.user.roles ?? []), item.user.role])

  return (
    <div className={`user-row${item.user.is_active ? '' : ' is-blocked'}`}>
      <div className="user-main">
        <span className="avatar">{item.user.full_name.slice(0, 2).toUpperCase()}</span>
        <div className="user-copy">
          <strong>{item.user.full_name}</strong>
          <span>{item.user.email ?? 'Telegram'}</span>
        </div>
      </div>

      <div className="user-roles">
        {ROLE_OPTIONS.map((role) => (
          <button
            key={role.code}
            type="button"
            className={`role-toggle${activeRoles.has(role.code) ? ' is-active' : ''}`}
            disabled={busy || role.code === 'student'}
            title={role.code === 'student' ? 'Базовая роль есть у всех' : `Выдать роль «${role.label}»`}
            onClick={() => void toggleRole(role.code)}
          >
            {role.label}
          </button>
        ))}
        <button type="button" className="link-btn" disabled={busy} onClick={() => void toggleActive()}>
          {item.user.is_active ? 'заблокировать' : 'разблокировать'}
        </button>
      </div>

      <div className="user-money">
        <div>
          <span>Кредиты</span>
          <strong>{item.balance_credits}</strong>
        </div>
        <div>
          <span>В рублях</span>
          <strong>{formatRub(item.balance_credits * creditRate)}</strong>
        </div>
        <div>
          <span>Заявок</span>
          <strong>{item.orders_count}</strong>
        </div>
      </div>

      <div className="user-actions">
        <button
          type="button"
          className={`btn btn-soft btn-xs${panel === 'credits' ? ' is-active' : ''}`}
          onClick={() => setPanel(panel === 'credits' ? null : 'credits')}
        >
          <CoinsIcon size={14} /> Кредиты
        </button>
      </div>

      {panel === 'credits' ? (
        <div className="user-panel">
          <div className="user-panel-fields">
            <label className="field">
              <span>Кредиты (+/−)</span>
              <input
                className="input input-sm"
                type="number"
                value={amount}
                onChange={(event) => setAmount(event.target.value)}
              />
            </label>
            <label className="field field-grow">
              <span>Причина</span>
              <input
                className="input input-sm"
                placeholder="Например: за моделирование"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
              />
            </label>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy}
              onClick={() => void grantCredits()}
            >
              {busy ? <span className="spinner spinner-light" /> : <CheckIcon size={15} />}
              Применить
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}

function MaterialRow({
  material,
  onSaved,
}: {
  material: Material
  onSaved: (updated: Material) => void
}) {
  const { push } = useToast()
  const [stock, setStock] = useState(String(material.stock_g))
  const [price, setPrice] = useState(String(material.price_per_kg_rub))
  const [vendor, setVendor] = useState(material.vendor)
  const [nozzle, setNozzle] = useState(material.nozzle_temp_c?.toString() ?? '')
  const [bed, setBed] = useState(material.bed_temp_c?.toString() ?? '')
  const [drying, setDrying] = useState(material.drying)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setStock(String(material.stock_g))
    setPrice(String(material.price_per_kg_rub))
    setVendor(material.vendor)
    setNozzle(material.nozzle_temp_c?.toString() ?? '')
    setBed(material.bed_temp_c?.toString() ?? '')
    setDrying(material.drying)
  }, [material])

  const save = async () => {
    setBusy(true)
    try {
      const updated = await materialsApi.update(material.code, {
        stock_g: Number(stock) || 0,
        price_per_kg_rub: Number(price) || 1,
        vendor,
        nozzle_temp_c: nozzle === '' ? null : Number(nozzle),
        bed_temp_c: bed === '' ? null : Number(bed),
        drying,
      })
      onSaved(updated)
      push(`${material.label}: сохранено`, 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className="material-admin-row">
      <div className="material-admin-head">
        <div>
          <strong>{material.label}</strong>
          <span>{material.code}</span>
        </div>
        <span className={`l-stock-badge stock-${material.stock_status}`}>
          {material.in_stock ? `${formatNumber(material.stock_g)} г` : 'нет'}
        </span>
      </div>
      <div className="material-admin-fields">
        <label className="field">
          <span>Остаток, г</span>
          <input className="input input-sm" type="number" min={0} value={stock} onChange={(e) => setStock(e.target.value)} />
        </label>
        <label className="field">
          <span>Цена, ₽/кг</span>
          <input className="input input-sm" type="number" min={1} value={price} onChange={(e) => setPrice(e.target.value)} />
        </label>
        <label className="field">
          <span>Производитель</span>
          <input className="input input-sm" value={vendor} onChange={(e) => setVendor(e.target.value)} />
        </label>
        <label className="field">
          <span>Сопло, °C</span>
          <input className="input input-sm" type="number" value={nozzle} onChange={(e) => setNozzle(e.target.value)} />
        </label>
        <label className="field">
          <span>Стол, °C</span>
          <input className="input input-sm" type="number" value={bed} onChange={(e) => setBed(e.target.value)} />
        </label>
        <label className="field field-grow">
          <span>Сушка</span>
          <input className="input input-sm" value={drying} onChange={(e) => setDrying(e.target.value)} />
        </label>
        <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => void save()}>
          {busy ? <span className="spinner spinner-light" /> : <CheckIcon size={15} />}
          Сохранить
        </button>
      </div>
    </article>
  )
}

function PrinterEditor({
  printer,
  onCancel,
  onSaved,
}: {
  printer: Printer | null
  onCancel: () => void
  onSaved: () => void
}) {
  const { push } = useToast()
  const [form, setForm] = useState<PrinterInput>({
    name: printer?.name ?? '',
    owner_name: printer?.owner_name ?? '',
    build_x: printer?.build_x ?? 220,
    build_y: printer?.build_y ?? 220,
    build_z: printer?.build_z ?? 250,
    materials: printer?.materials ?? ['PLA', 'PETG'],
    hours_per_day: printer?.hours_per_day ?? 8,
    is_active: printer?.is_active ?? true,
    notes: printer?.notes ?? '',
  })
  const [busy, setBusy] = useState(false)

  const toggleMaterial = (code: string) => {
    setForm((current) => ({
      ...current,
      materials: current.materials.includes(code)
        ? current.materials.filter((item) => item !== code)
        : [...current.materials, code],
    }))
  }

  const save = async () => {
    if (form.name.trim().length < 2) {
      push('Укажите название принтера', 'error')
      return
    }
    setBusy(true)
    try {
      if (printer) {
        await adminApi.updatePrinter(printer.id, form)
        push('Принтер обновлён', 'success')
      } else {
        await adminApi.createPrinter(form)
        push('Принтер добавлен', 'success')
      }
      onSaved()
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card printer-editor">
      <div className="section-head">
        <div>
          <h2>{printer ? 'Редактировать принтер' : 'Новый принтер'}</h2>
          <p>Габариты стола и материалы влияют на то, какие заказы увидит печатник.</p>
        </div>
      </div>
      <div className="printer-form">
        <label className="field">
          <span>Название</span>
          <input
            className="input"
            value={form.name}
            onChange={(event) => setForm({ ...form, name: event.target.value })}
            placeholder="Например: Prusa MK4 — Ваня"
          />
        </label>
        <label className="field">
          <span>Владелец / место</span>
          <input
            className="input"
            value={form.owner_name}
            onChange={(event) => setForm({ ...form, owner_name: event.target.value })}
          />
        </label>
        <label className="field">
          <span>Стол X, мм</span>
          <input
            className="input"
            type="number"
            value={form.build_x}
            onChange={(event) => setForm({ ...form, build_x: Number(event.target.value) })}
          />
        </label>
        <label className="field">
          <span>Стол Y, мм</span>
          <input
            className="input"
            type="number"
            value={form.build_y}
            onChange={(event) => setForm({ ...form, build_y: Number(event.target.value) })}
          />
        </label>
        <label className="field">
          <span>Стол Z, мм</span>
          <input
            className="input"
            type="number"
            value={form.build_z}
            onChange={(event) => setForm({ ...form, build_z: Number(event.target.value) })}
          />
        </label>
        <label className="field">
          <span>Часов в день</span>
          <input
            className="input"
            type="number"
            min={0}
            max={24}
            value={form.hours_per_day}
            onChange={(event) => setForm({ ...form, hours_per_day: Number(event.target.value) })}
          />
        </label>
        <label className="field field-wide">
          <span>Комментарий</span>
          <input
            className="input"
            value={form.notes}
            onChange={(event) => setForm({ ...form, notes: event.target.value })}
          />
        </label>
        <div className="field field-wide">
          <span>Материалы</span>
          <div className="chip-row">
            {FALLBACK_CATALOG.materials.map((material) => (
              <button
                key={material.code}
                type="button"
                className={`chip${form.materials.includes(material.code) ? ' is-selected' : ''}`}
                onClick={() => toggleMaterial(material.code)}
              >
                {material.label}
              </button>
            ))}
          </div>
        </div>
        <label className="check-inline field-wide">
          <input
            type="checkbox"
            checked={form.is_active}
            onChange={(event) => setForm({ ...form, is_active: event.target.checked })}
          />
          <span>Принтер активен и доступен для заявок</span>
        </label>
      </div>
      <div className="printer-form-actions">
        <button type="button" className="btn btn-ghost" onClick={onCancel}>
          Отмена
        </button>
        <button type="button" className="btn btn-primary" onClick={() => void save()} disabled={busy}>
          {busy ? <span className="spinner spinner-light" /> : <CheckIcon size={16} />}
          {printer ? 'Сохранить' : 'Добавить'}
        </button>
      </div>
    </section>
  )
}
