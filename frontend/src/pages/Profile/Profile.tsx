import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { formatApiError, materialsApi, spoolsApi, usersApi } from '../../api/client'
import { useAuth, initials } from '../../context/AuthContext'
import {
  formatDate,
  formatNumber,
  formatRub,
  formatWeight,
  plural,
  roleLabel,
  rolesLabel,
  SPOOL_MODE_LABELS,
  SPOOL_STATUS_LABELS,
} from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import type { MaterialsCatalog, Spool, SpoolMode } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import {
  CheckIcon,
  InfoIcon,
  LogoutIcon,
  PrinterIcon,
  ShieldIcon,
  UserIcon,
  WeightIcon,
  PlusIcon,
  TrashIcon,
} from '../../components/ui/icons'

export function Profile() {
  const { me, refresh, logout } = useAuth()
  const navigate = useNavigate()
  const { push } = useToast()
  const [spools, setSpools] = useState<Spool[]>([])
  const [catalog, setCatalog] = useState<MaterialsCatalog>(FALLBACK_CATALOG)

  const [name, setName] = useState(me?.user.full_name ?? '')
  const [contactEmail, setContactEmail] = useState(me?.user.contact_email ?? me?.user.email ?? '')
  const [contactTelegram, setContactTelegram] = useState(me?.user.contact_telegram ?? '')
  const [bio, setBio] = useState(me?.user.modeler_bio ?? '')
  const [specialties, setSpecialties] = useState((me?.user.modeler_specialties ?? []).join(', '))
  const [portfolio, setPortfolio] = useState(me?.user.portfolio_url ?? '')
  const [saving, setSaving] = useState(false)

  const [spoolMaterial, setSpoolMaterial] = useState('PLA')
  const [spoolWeight, setSpoolWeight] = useState('1000')
  const [spoolPrice, setSpoolPrice] = useState('1000')
  const [spoolMode, setSpoolMode] = useState<SpoolMode>('exchange')
  const [spoolNote, setSpoolNote] = useState('')
  const [spoolBusy, setSpoolBusy] = useState(false)
  const [spoolBusyId, setSpoolBusyId] = useState<number | null>(null)
  const [logoutOpen, setLogoutOpen] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)

  const roles = me?.user.roles ?? []
  const isModeler = roles.includes('modeler') || me?.user.role === 'modeler'
  const canWorkshop = roles.includes('printer') || roles.includes('admin') || me?.user.role === 'printer'

  useEffect(() => {
    setName(me?.user.full_name ?? '')
    setContactEmail(me?.user.contact_email ?? me?.user.email ?? '')
    setContactTelegram(me?.user.contact_telegram ?? me?.user.telegram_username ?? '')
    setBio(me?.user.modeler_bio ?? '')
    setSpecialties((me?.user.modeler_specialties ?? []).join(', '))
    setPortfolio(me?.user.portfolio_url ?? '')
  }, [me?.user])

  useEffect(() => {
    spoolsApi
      .mine()
      .then(setSpools)
      .catch(() => undefined)
    materialsApi
      .get()
      .then((data) => {
        setCatalog(data)
        const first = data.materials.find((item) => item.code === 'PLA') ?? data.materials[0]
        if (first) setSpoolPrice(String(first.price_per_kg_rub))
      })
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    const material = catalog.materials.find((item) => item.code === spoolMaterial)
    if (material) setSpoolPrice(String(material.price_per_kg_rub))
  }, [spoolMaterial, catalog.materials])

  const converterRub = useMemo(() => {
    const weight = Number(spoolWeight) || 0
    const pricePerKg = Number(spoolPrice) || 0
    return (weight / 1000) * pricePerKg
  }, [spoolWeight, spoolPrice])

  if (!me) {
    return (
      <div className="page">
        <ErrorBanner message="Требуется вход" />
      </div>
    )
  }

  const saveProfile = async () => {
    setSaving(true)
    try {
      await usersApi.updateProfile({
        full_name: name.trim(),
        contact_email: contactEmail.trim() || null,
        contact_telegram: contactTelegram.trim() || null,
        modeler_bio: bio.trim() || null,
        modeler_specialties: specialties
          .split(',')
          .map((item) => item.trim())
          .filter(Boolean),
        portfolio_url: portfolio.trim() || null,
      })
      await refresh()
      push('Профиль сохранён', 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleLogout = async () => {
    setLoggingOut(true)
    try {
      await logout()
      push('Вы вышли из аккаунта', 'info')
      navigate('/login')
    } finally {
      setLoggingOut(false)
    }
  }

  const createSpool = async () => {
    const weight = Number(spoolWeight)
    if (!Number.isFinite(weight) || weight < 50) {
      push('Укажите вес катушки не меньше 50 г', 'error')
      return
    }
    setSpoolBusy(true)
    try {
      const created = await spoolsApi.create({
        material: spoolMaterial,
        weight_g: Math.round(weight),
        price_per_kg_rub: Number(spoolPrice) || undefined,
        mode: spoolMode,
        note: spoolNote.trim(),
      })
      setSpools((current) => [created, ...current])
      setSpoolNote('')
      push('Катушка отправлена на приём', 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSpoolBusy(false)
    }
  }

  const cancelSpool = async (spool: Spool) => {
    if (!window.confirm('Отменить предложение катушки?')) return
    setSpoolBusyId(spool.id)
    try {
      const updated = await spoolsApi.cancel(spool.id)
      setSpools((current) => current.map((item) => (item.id === updated.id ? updated : item)))
      push('Предложение отменено', 'info')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSpoolBusyId(null)
    }
  }

  return (
    <div className="page">
      <PageHeader
        title="Профиль"
        subtitle="Роли, контакты и катушки. Всё, что влияет на заказ и связь с мастерской."
        actions={
          <span className="role-stack">
            {roles.map((role) => (
              <span className={`role-pill role-${role}`} key={role}>
                <ShieldIcon size={14} />
                {roleLabel(role)}
              </span>
            ))}
          </span>
        }
      />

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
            </div>

            <div className="profile-form">
              <div className="field">
                <label htmlFor="profile-name">Как к вам обращаться</label>
                <input
                  id="profile-name"
                  className="input"
                  value={name}
                  maxLength={120}
                  onChange={(event) => setName(event.target.value)}
                />
              </div>

              <div className="field-row">
                <div className="field">
                  <label htmlFor="profile-email">Почта для связи</label>
                  <input
                    id="profile-email"
                    className="input"
                    type="email"
                    placeholder="name@example.com"
                    value={contactEmail}
                    maxLength={320}
                    onChange={(event) => setContactEmail(event.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="profile-telegram">Telegram</label>
                  <input
                    id="profile-telegram"
                    className="input"
                    placeholder="username без @"
                    value={contactTelegram}
                    maxLength={64}
                    onChange={(event) => setContactTelegram(event.target.value)}
                  />
                </div>
              </div>

              {isModeler ? (
                <>
                  <div className="field">
                    <label htmlFor="profile-specialties">Специализации</label>
                    <input
                      id="profile-specialties"
                      className="input"
                      placeholder="CAD, Blender, реверс-инжиниринг"
                      value={specialties}
                      onChange={(event) => setSpecialties(event.target.value)}
                    />
                    <span className="hint">Через запятую. Показываются на странице моделистов.</span>
                  </div>
                  <div className="field">
                    <label htmlFor="profile-bio">О себе</label>
                    <textarea
                      id="profile-bio"
                      className="textarea"
                      rows={3}
                      maxLength={1200}
                      placeholder="Что моделируете, в каких программах, сроки"
                      value={bio}
                      onChange={(event) => setBio(event.target.value)}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="profile-portfolio">Портфолио</label>
                    <input
                      id="profile-portfolio"
                      className="input"
                      placeholder="https://"
                      value={portfolio}
                      maxLength={512}
                      onChange={(event) => setPortfolio(event.target.value)}
                    />
                  </div>
                </>
              ) : null}

              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void saveProfile()}
                disabled={saving}
              >
                {saving ? <span className="spinner spinner-light" /> : <CheckIcon size={16} />}
                Сохранить профиль
              </button>
            </div>
          </section>

          <section className="card spools-card">
            <div className="section-head">
              <div>
                <h2>Мои катушки</h2>
                <p>
                  Передайте катушку мастерской: сдайте её по цене за килограмм или оставьте для
                  своих заказов, тогда пластик не войдёт в стоимость.
                </p>
              </div>
              <WeightIcon size={22} />
            </div>

            <div className="spool-form">
              <label className="field">
                <span>Материал</span>
                <select
                  className="select"
                  value={spoolMaterial}
                  onChange={(event) => setSpoolMaterial(event.target.value)}
                >
                  {catalog.materials.map((material) => (
                    <option key={material.code} value={material.code}>
                      {material.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Вес, г</span>
                <input
                  className="input"
                  type="number"
                  min={50}
                  max={50000}
                  value={spoolWeight}
                  onChange={(event) => setSpoolWeight(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Цена, ₽/кг</span>
                <input
                  className="input"
                  type="number"
                  min={1}
                  value={spoolPrice}
                  onChange={(event) => setSpoolPrice(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Режим</span>
                <select
                  className="select"
                  value={spoolMode}
                  onChange={(event) => setSpoolMode(event.target.value as SpoolMode)}
                >
                  <option value="exchange">Сдать мастерской</option>
                  <option value="print">Оставить для своих заказов</option>
                </select>
              </label>
              <label className="field field-grow">
                <span>Комментарий</span>
                <input
                  className="input"
                  placeholder="Например: Bestfilament, чёрный, вскрыта"
                  value={spoolNote}
                  onChange={(event) => setSpoolNote(event.target.value)}
                />
              </label>
            </div>

            <div className="spool-converter">
              <div>
                <span className="eyebrow">Конвертер</span>
                <strong>
                  {formatNumber(Number(spoolWeight) || 0)} г ·{' '}
                  {formatRub(Number(spoolPrice) || 0)}/кг
                </strong>
              </div>
              <div className="spool-converter-result">
                <span>Стоимость</span>
                <b>{formatRub(converterRub)}</b>
              </div>
              <button
                type="button"
                className="btn btn-primary"
                disabled={spoolBusy}
                onClick={() => void createSpool()}
              >
                {spoolBusy ? <span className="spinner spinner-light" /> : <PlusIcon size={16} />}
                Предложить катушку
              </button>
            </div>

            {spools.length === 0 ? (
              <EmptyState
                icon={<WeightIcon size={22} />}
                title="Катушек пока нет"
                text="После приёма мастерской катушка появится в списке и её можно будет выбрать при заказе."
              />
            ) : (
              <ul className="spool-list">
                {spools.map((spool) => (
                  <li key={spool.id}>
                    <span className="spool-material">{spool.material}</span>
                    <div className="spool-copy">
                      <strong>
                        {formatWeight(spool.weight_g)} · {formatRub(spool.value_rub)}
                      </strong>
                      <span>
                        {SPOOL_MODE_LABELS[spool.mode]} · {SPOOL_STATUS_LABELS[spool.status]}
                        {spool.mode === 'print' && spool.status === 'accepted'
                          ? ` · осталось ${formatWeight(spool.remaining_g)}`
                          : ''}
                        {spool.payout_rub ? ` · к выплате ${formatRub(spool.payout_rub)}` : ''}
                      </span>
                      {spool.note ? <em>{spool.note}</em> : null}
                    </div>
                    {spool.status === 'offered' ? (
                      <button
                        type="button"
                        className="icon-btn"
                        title="Отменить"
                        disabled={spoolBusyId === spool.id}
                        onClick={() => void cancelSpool(spool)}
                      >
                        <TrashIcon size={17} />
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <aside className="profile-side">
          <section className="card currency-card">
            <h2>
              <InfoIcon size={18} /> Как устроена оплата
            </h2>
            <ul className="currency-list">
              {catalog.materials.map((material) => (
                <li key={material.code}>
                  <span>{material.label}</span>
                  <b>{formatRub(material.price_per_kg_rub)}/кг</b>
                </li>
              ))}
            </ul>
            <p className="hint">
              Цена заказа складывается из пластика и времени печати. Оплата идёт напрямую
              печатнику после согласования заявки, платформа деньги не принимает.
            </p>
          </section>

          {me.user.email || me.user.telegram_username ? (
            <section className="card link-card muted-card">
              <UserIcon size={20} />
              <div>
                <strong>Контакты аккаунта</strong>
                <span>{me.user.email ?? `Telegram @${me.user.telegram_username}`}</span>
              </div>
            </section>
          ) : null}

          {canWorkshop ? (
            <Link to="/workshop" className="card link-card">
              <PrinterIcon size={20} />
              <div>
                <strong>Мастерская</strong>
                <span>Очередь, приём заказов, катушки</span>
              </div>
              <span aria-hidden="true">→</span>
            </Link>
          ) : null}

          {me.user.role === 'admin' || roles.includes('admin') ? (
            <Link to="/admin" className="card link-card">
              <ShieldIcon size={20} />
              <div>
                <strong>Админка</strong>
                <span>Очередь, роли, склад, принтеры</span>
              </div>
              <span aria-hidden="true">→</span>
            </Link>
          ) : (
            <div className="card link-card muted-card">
              <UserIcon size={20} />
              <div>
                <strong>Нужна новая роль?</strong>
                <span>Напишите администратору кафедры, он включит сотрудника, моделиста или печатника.</span>
              </div>
            </div>
          )}

          <div className="card link-card muted-card">
            <InfoIcon size={20} />
            <div>
              <strong>Ваши роли</strong>
              <span>{rolesLabel(roles, me.user.role)}</span>
            </div>
          </div>

          <section className="card logout-card">
            <h2>
              <LogoutIcon size={18} /> Выход из аккаунта
            </h2>
            <p>Заявки, катушки и контакты сохранятся. На этом устройстве придётся войти заново.</p>
            {logoutOpen ? (
              <div className="logout-confirm">
                <strong>Точно выйти?</strong>
                <div className="logout-actions">
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => setLogoutOpen(false)}
                    disabled={loggingOut}
                  >
                    Отмена
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => void handleLogout()}
                    disabled={loggingOut}
                  >
                    {loggingOut ? <span className="spinner spinner-sm" /> : <LogoutIcon size={15} />}
                    Выйти
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                className="btn btn-ghost btn-sm btn-block"
                onClick={() => setLogoutOpen(true)}
              >
                <LogoutIcon size={16} /> Выйти из аккаунта
              </button>
            )}
          </section>
        </aside>
      </div>
    </div>
  )
}
