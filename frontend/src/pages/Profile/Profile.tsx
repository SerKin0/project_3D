import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { formatApiError, usersApi } from '../../api/client'
import { useAuth, initials } from '../../context/AuthContext'
import { formatDate, plural, roleLabel } from '../../data/labels'
import type { Transaction } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import {
  CheckIcon,
  CoinsIcon,
  InfoIcon,
  ShieldIcon,
  UserIcon,
  WeightIcon,
} from '../../components/ui/icons'

export function Profile() {
  const { me, refresh } = useAuth()
  const { push } = useToast()
  const [transactions, setTransactions] = useState<Transaction[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [name, setName] = useState(me?.user.full_name ?? '')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setName(me?.user.full_name ?? '')
  }, [me?.user.full_name])

  useEffect(() => {
    usersApi
      .transactions()
      .then(setTransactions)
      .catch((failure) => setError(formatApiError(failure)))
      .finally(() => setLoading(false))
  }, [])

  if (!me) {
    return (
      <div className="page">
        <ErrorBanner message="Требуется вход" />
      </div>
    )
  }

  const saveName = async () => {
    setSaving(true)
    try {
      await usersApi.updateProfile(name.trim())
      await refresh()
      push('Имя сохранено', 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSaving(false)
    }
  }

  const quota = me.quota
  const usedPercent = quota ? Math.min(100, (quota.used / Math.max(1, quota.total)) * 100) : 0

  return (
    <div className="page">
      <PageHeader
        eyebrow="Личный кабинет"
        title="Профиль и баланс"
        subtitle="Роль, квота сотрудника и история кредитов. Всё, что влияет на стоимость печати."
        actions={
          <span className={`role-pill role-${me.user.role}`}>
            <ShieldIcon size={15} />
            {roleLabel(me.user.role)}
          </span>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}

      <div className="profile-grid">
        <div className="profile-main">
          <section className="card profile-card">
            <div className="profile-identity">
              <span className="avatar avatar-lg">{initials(me.user.full_name)}</span>
              <div>
                <h2>{me.user.full_name || 'Без имени'}</h2>
                <span>{me.user.email ?? 'Вход через Telegram'}</span>
                <span className="profile-since">В сервисе с {formatDate(me.user.created_at)}</span>
              </div>
            </div>

            <div className="profile-stats">
              <div>
                <strong>{me.stats.orders_total}</strong>
                <span>{plural(me.stats.orders_total, 'заявка', 'заявки', 'заявок')} всего</span>
              </div>
              <div>
                <strong>{me.stats.orders_active}</strong>
                <span>в работе</span>
              </div>
              <div>
                <strong>{me.balance_credits}</strong>
                <span>кредитов</span>
              </div>
            </div>

            <div className="profile-form">
              <div className="field">
                <label htmlFor="profile-name">Как к вам обращаться</label>
                <div className="inline-form">
                  <input
                    id="profile-name"
                    className="input"
                    value={name}
                    maxLength={120}
                    onChange={(event) => setName(event.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-soft"
                    onClick={() => void saveName()}
                    disabled={saving || name.trim() === me.user.full_name}
                  >
                    {saving ? <span className="spinner" /> : <CheckIcon size={16} />}
                    Сохранить
                  </button>
                </div>
              </div>
            </div>
          </section>

          <section className="card transactions-card">
            <div className="section-head">
              <div>
                <h2>История начислений</h2>
                <p>Бонусы, оплата заявок и корректировки администратора.</p>
              </div>
            </div>

            {loading ? (
              <Spinner label="Загружаем историю…" />
            ) : transactions.length === 0 ? (
              <EmptyState
                icon={<CoinsIcon size={22} />}
                title="Операций пока нет"
                text="Приветственный бонус и оплата заявок появятся здесь."
              />
            ) : (
              <ul className="transaction-list">
                {transactions.map((item) => (
                  <li key={item.id}>
                    <span className={`tx-delta${item.delta > 0 ? ' is-plus' : ' is-minus'}`}>
                      {item.delta > 0 ? '+' : ''}
                      {item.delta} кр.
                    </span>
                    <div className="tx-copy">
                      <strong>{item.reason || 'Операция'}</strong>
                      <span>
                        {formatDate(item.created_at, true)}
                        {item.order_id ? (
                          <>
                            {' · '}
                            <Link to={`/orders/${item.order_id}`}>заявка 3D-{String(item.order_id).padStart(4, '0')}</Link>
                          </>
                        ) : null}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <aside className="profile-side">
          {quota ? (
            <section className="card balance-card">
              <div className="balance-card-head">
                <span className="balance-icon">
                  <WeightIcon size={20} />
                </span>
                <div>
                  <span className="eyebrow">Подписка сотрудника</span>
                  <h2>{quota.remaining} г осталось</h2>
                </div>
              </div>
              <div className="meter meter-lg">
                <span style={{ width: `${usedPercent}%` }} />
              </div>
              <div className="balance-legend">
                <span>Использовано {quota.used} г</span>
                <span>Всего {quota.total} г</span>
              </div>
              <p className="hint">
                Квота обновляется {formatDate(quota.resets_at)}. Бесплатно печатаются PLA и PETG; TPU, PA,
                ABS и смола — за кредиты.
              </p>
            </section>
          ) : (
            <section className="card balance-card">
              <div className="balance-card-head">
                <span className="balance-icon">
                  <CoinsIcon size={20} />
                </span>
                <div>
                  <span className="eyebrow">Баланс</span>
                  <h2>{me.balance_credits} кредитов</h2>
                </div>
              </div>
              <p className="hint">
                Кредиты тратятся на печать. Пополнить баланс может администратор кафедры.
              </p>
            </section>
          )}

          <section className="card currency-card">
            <h2>
              <InfoIcon size={18} /> Как устроена валюта
            </h2>
            <ul className="currency-list">
              <li>
                <span>PLA</span>
                <b>1 кр/г</b>
              </li>
              <li>
                <span>PETG</span>
                <b>1.15 кр/г</b>
              </li>
              <li>
                <span>TPU</span>
                <b>1.7 кр/г</b>
              </li>
              <li>
                <span>PA</span>
                <b>2 кр/г</b>
              </li>
              <li>
                <span>Смола</span>
                <b>2.8 кр/г</b>
              </li>
            </ul>
            <p className="hint">
              Один кредит ≈ 1 грамм PLA. Сложные материалы дороже за грамм, поэтому смола и пластик
              считаются в одной валюте без второго кошелька.
            </p>
          </section>

          {me.user.role === 'admin' ? (
            <Link to="/admin" className="card link-card">
              <ShieldIcon size={20} />
              <div>
                <strong>Админка</strong>
                <span>Очередь, роли, принтеры, кредиты</span>
              </div>
              <span aria-hidden="true">→</span>
            </Link>
          ) : (
            <div className="card link-card muted-card">
              <UserIcon size={20} />
              <div>
                <strong>Нужна роль сотрудника?</strong>
                <span>Напишите администратору кафедры — он включит квоту.</span>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
