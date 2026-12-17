import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { authApi, formatApiError, usersApi } from '../../api/client'
import { useAuth, initials } from '../../context/AuthContext'
import { ROLE_LABELS, formatDate, plural, roleLabel } from '../../data/labels'
import { findSoftware } from '../../data/software'
import type { Role } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { ErrorBanner } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import { SoftwareLogo } from '../../components/ui/SoftwareLogo'
import { SoftwarePicker } from '../../components/ui/SoftwarePicker'
import {
  CheckIcon,
  LogoutIcon,
  PlusIcon,
  PrinterIcon,
  ShieldIcon,
  XIcon,
} from '../../components/ui/icons'

const ROLE_OPTIONS: { code: Role; label: string }[] = [
  { code: 'guest', label: ROLE_LABELS.guest },
  { code: 'student', label: ROLE_LABELS.student },
  { code: 'staff', label: ROLE_LABELS.staff },
  { code: 'modeler', label: ROLE_LABELS.modeler },
  { code: 'printer', label: ROLE_LABELS.printer },
  { code: 'admin', label: ROLE_LABELS.admin },
]

export function Profile() {
  const { me, refresh, logout } = useAuth()
  const navigate = useNavigate()
  const { push } = useToast()

  const [name, setName] = useState(me?.user.full_name ?? '')
  const [contactEmail, setContactEmail] = useState(me?.user.contact_email ?? me?.user.email ?? '')
  const [contactTelegram, setContactTelegram] = useState(me?.user.contact_telegram ?? '')
  const [bio, setBio] = useState(me?.user.modeler_bio ?? '')
  const [specialties, setSpecialties] = useState<string[]>(me?.user.modeler_specialties ?? [])
  const [portfolio, setPortfolio] = useState(me?.user.portfolio_url ?? '')
  const [selectedRoles, setSelectedRoles] = useState<Role[]>([])
  const [pickerOpen, setPickerOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [logoutOpen, setLogoutOpen] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [passwordSaving, setPasswordSaving] = useState(false)

  const roles = me?.user.roles ?? []
  const isModeler = selectedRoles.includes('modeler')
  const canWorkshop = roles.includes('printer') || roles.includes('admin') || me?.user.role === 'printer'
  const isAdmin = roles.includes('admin') || me?.user.role === 'admin'
  const adminRequested = selectedRoles.includes('admin') && !isAdmin

  useEffect(() => {
    const user = me?.user
    setName(user?.full_name ?? '')
    setContactEmail(user?.contact_email ?? user?.email ?? '')
    setContactTelegram(user?.contact_telegram ?? user?.telegram_username ?? '')
    setBio(user?.modeler_bio ?? '')
    setSpecialties(user?.modeler_specialties ?? [])
    setPortfolio(user?.portfolio_url ?? '')
    setSelectedRoles(
      Array.from(
        new Set<Role>([
          ...(user?.roles ?? []),
          ...(user?.requested_roles ?? []),
          ...(user?.role ? [user.role] : []),
        ]),
      ),
    )
  }, [me?.user])

  if (!me) {
    return (
      <div className="page">
        <ErrorBanner message="Требуется вход" />
      </div>
    )
  }

  const toggleRole = (code: Role) => {
    setSelectedRoles((current) => {
      if (code === 'guest') return ['guest']
      const withoutGuest = current.filter((role) => role !== 'guest')
      if (withoutGuest.includes(code)) {
        const next = withoutGuest.filter((role) => role !== code)
        return next.length ? next : ['guest']
      }
      return [...withoutGuest, code]
    })
  }

  const saveProfile = async () => {
    setSaving(true)
    try {
      const updated = await usersApi.updateProfile({
        full_name: name.trim(),
        contact_email: contactEmail.trim() || null,
        contact_telegram: contactTelegram.trim() || null,
        modeler_bio: bio.trim() || null,
        modeler_specialties: specialties,
        portfolio_url: portfolio.trim() || null,
        roles: selectedRoles.length ? selectedRoles : ['guest'],
      })
      await refresh()
      push(
        updated.user.requested_roles?.includes('admin')
          ? 'Профиль сохранён. Заявка на роль администратора отправлена.'
          : 'Профиль сохранён',
        'success',
      )
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSaving(false)
    }
  }

  const savePassword = async () => {
    if (newPassword !== confirmPassword) {
      push('Новые пароли не совпадают', 'error')
      return
    }
    if (newPassword.length < 12) {
      push('Пароль должен быть не короче 12 символов', 'error')
      return
    }
    setPasswordSaving(true)
    try {
      await authApi.changePassword(currentPassword, newPassword)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      push('Пароль изменён. Остальные устройства вышли из аккаунта', 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setPasswordSaving(false)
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

  return (
    <div className="page">
      <PageHeader
        title="Профиль"
        subtitle="Имя, контакты и роли. Всё, что влияет на заказ и связь с мастерской."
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

              <div className="field profile-roles">
                <span>Роли</span>
                <div className="profile-role-options" role="group" aria-label="Роли">
                  {ROLE_OPTIONS.map((role) => {
                    const active = selectedRoles.includes(role.code)
                    const locked = role.code === 'admin' && isAdmin
                    const title =
                      role.code === 'guest'
                        ? 'Роль по умолчанию для новых аккаунтов'
                        : role.code === 'admin' && isAdmin
                          ? 'Роль администратора уже подтверждена'
                          : role.code === 'admin'
                            ? 'Роль выдаётся после подтверждения администрацией'
                            : `Роль «${role.label}»`
                    return (
                      <button
                        key={role.code}
                        type="button"
                        className={`role-toggle${active ? ' is-active' : ''}`}
                        aria-pressed={active}
                        disabled={locked}
                        title={title}
                        onClick={() => toggleRole(role.code)}
                      >
                        {role.label}
                      </button>
                    )
                  })}
                </div>
                <span className="hint">
                  Гость — роль по умолчанию. Студент, сотрудник, 3D-моделист и печатник
                  включаются сразу. Роль администратора выдаётся после подтверждения
                  администрации.
                </span>
                {adminRequested ? (
                  <span className="hint profile-role-pending">
                    Заявка на роль администратора ожидает подтверждения.
                  </span>
                ) : null}
              </div>

              {isModeler ? (
                <>
                  <div className="field">
                    <span>Специализации</span>
                    {specialties.length ? (
                      <div className="profile-specialty-chips">
                        {specialties.map((item) => {
                          const software = findSoftware(item)
                          const label = software?.name ?? item
                          return (
                            <span className="software-selected-chip" key={item}>
                              <SoftwareLogo software={software} name={label} size={16} />
                              <span>{label}</span>
                              <button
                                type="button"
                                className="software-chip-remove"
                                aria-label={`Убрать ${label}`}
                                title="Убрать"
                                onClick={() =>
                                  setSpecialties((current) =>
                                    current.filter((value) => value !== item),
                                  )
                                }
                              >
                                <XIcon size={12} />
                              </button>
                            </span>
                          )
                        })}
                      </div>
                    ) : (
                      <span className="hint">Программы пока не выбраны.</span>
                    )}
                    <div>
                      <button
                        type="button"
                        className="btn btn-soft btn-sm"
                        onClick={() => setPickerOpen(true)}
                      >
                        <PlusIcon size={15} /> Выбрать программы
                      </button>
                    </div>
                    <span className="hint">
                      Логотипы выбранных программ показываются на странице моделистов.
                    </span>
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
                className="btn btn-primary profile-save"
                onClick={() => void saveProfile()}
                disabled={saving}
              >
                {saving ? <span className="spinner spinner-light" /> : <CheckIcon size={16} />}
                Сохранить профиль
              </button>
            </div>
          </section>

          {me.user.email ? (
            <section className="card profile-card">
              <h2>Пароль</h2>
              <p className="hint">
                {me.user.has_password
                  ? 'После смены пароля все остальные сессии будут завершены.'
                  : 'Пароль не задан: вход выполняется через Google или Telegram. Задайте пароль, чтобы входить по почте.'}
              </p>
              <div className="profile-form">
                {me.user.has_password ? (
                  <div className="field">
                    <label htmlFor="profile-current-password">Текущий пароль</label>
                    <input
                      id="profile-current-password"
                      className="input"
                      type="password"
                      autoComplete="current-password"
                      value={currentPassword}
                      onChange={(event) => setCurrentPassword(event.target.value)}
                    />
                  </div>
                ) : null}
                <div className="field-row">
                  <div className="field">
                    <label htmlFor="profile-new-password">Новый пароль</label>
                    <input
                      id="profile-new-password"
                      className="input"
                      type="password"
                      autoComplete="new-password"
                      value={newPassword}
                      onChange={(event) => setNewPassword(event.target.value)}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="profile-confirm-password">Повторите пароль</label>
                    <input
                      id="profile-confirm-password"
                      className="input"
                      type="password"
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={(event) => setConfirmPassword(event.target.value)}
                    />
                  </div>
                </div>
                <span className="hint">
                  Не короче 12 символов: строчная и заглавная буквы, цифра и специальный
                  символ.
                </span>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void savePassword()}
                  disabled={passwordSaving}
                >
                  {passwordSaving ? <span className="spinner spinner-light" /> : null}
                  Изменить пароль
                </button>
              </div>
            </section>
          ) : null}
        </div>

        <aside className="profile-side">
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

          {isAdmin ? (
            <Link to="/admin" className="card link-card">
              <ShieldIcon size={20} />
              <div>
                <strong>Админка</strong>
                <span>Очередь, роли, склад, принтеры</span>
              </div>
              <span aria-hidden="true">→</span>
            </Link>
          ) : null}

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

      <SoftwarePicker
        open={pickerOpen}
        selected={specialties}
        onChange={setSpecialties}
        onClose={() => setPickerOpen(false)}
      />
    </div>
  )
}
