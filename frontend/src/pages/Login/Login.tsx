import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { authApi, formatApiError } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import type { AuthConfig, Role } from '../../types'
import { useToast } from '../../components/ui/Toast'
import {
  AlertIcon,
  CheckIcon,
  CubeIcon,
  ListIcon,
  PrinterIcon,
  ShieldIcon,
  UserIcon,
} from '../../components/ui/icons'

const ERROR_MESSAGES: Record<string, string> = {
  google_not_configured: 'Вход через Google не настроен. Используйте демо-вход или Telegram.',
  oauth_state: 'Сессия входа истекла. Попробуйте ещё раз.',
  oauth_failed: 'Google не подтвердил вход. Попробуйте ещё раз или используйте другой способ.',
}

// Та же проверка, что на backend: локальная часть, домен и TLD от 2 букв.
const EMAIL_RE =
  /^(?!\.)(?!.*\.\.)[A-Za-z0-9.!#$%&'*+\/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.[A-Za-z]{2,63}$/

const DEMO_ROLES: { role: Role; title: string; text: string; icon: typeof UserIcon }[] = [
  {
    role: 'student',
    title: 'Студент',
    text: 'Заказ печати: цена, своя катушка, история.',
    icon: UserIcon,
  },
  {
    role: 'staff',
    title: 'Сотрудник',
    text: 'Работа с заявками кафедры и связь с печатниками.',
    icon: ShieldIcon,
  },
  {
    role: 'modeler',
    title: '3D-моделист',
    text: 'Профиль с контактами на странице моделистов.',
    icon: CubeIcon,
  },
  {
    role: 'printer',
    title: 'Печатник',
    text: 'Очередь, приём, отказ с причиной, архив моделей.',
    icon: PrinterIcon,
  },
  {
    role: 'admin',
    title: 'Администратор',
    text: 'Роли, склад материалов, принтеры, заявки.',
    icon: ListIcon,
  },
]

export function Login() {
  const { me, login, loginDemo, refresh } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const { push } = useToast()
  const [config, setConfig] = useState<AuthConfig | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [emailError, setEmailError] = useState('')
  const [passwordError, setPasswordError] = useState('')
  const telegramRef = useRef<HTMLDivElement>(null)

  const from = (location.state as { from?: string } | null)?.from ?? '/'

  useEffect(() => {
    authApi
      .config()
      .then(setConfig)
      .catch(() => setError('Сервер недоступен. Проверьте, что backend запущен.'))
  }, [])

  useEffect(() => {
    const params = new URLSearchParams(location.search)
    const code = params.get('error')
    if (code) setError(ERROR_MESSAGES[code] ?? code)
  }, [location.search])

  useEffect(() => {
    if (me) navigate(from, { replace: true })
  }, [me, from, navigate])

  useEffect(() => {
    const username = config?.telegram_bot_username
    if (!username) return

    ;(window as unknown as { onTelegramAuth?: (user: Record<string, unknown>) => void }).onTelegramAuth =
      async (user) => {
        setBusy('telegram')
        setError('')
        try {
          await authApi.telegram(user)
          await refresh()
          navigate(from, { replace: true })
        } catch (failure) {
          setError(formatApiError(failure))
        } finally {
          setBusy(null)
        }
      }

    const container = telegramRef.current
    if (!container) return
    const script = document.createElement('script')
    script.src = 'https://telegram.org/js/telegram-widget.js?22'
    script.async = true
    script.setAttribute('data-telegram-login', username)
    script.setAttribute('data-size', 'large')
    script.setAttribute('data-radius', '12')
    script.setAttribute('data-userpic', 'false')
    script.setAttribute('data-onauth', 'onTelegramAuth(user)')
    container.appendChild(script)

    return () => {
      script.remove()
      delete (window as unknown as { onTelegramAuth?: unknown }).onTelegramAuth
    }
  }, [config?.telegram_bot_username, from, navigate, refresh])

  const handleCredentials = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const value = email.trim().toLowerCase()
    const emailMessage = EMAIL_RE.test(value) ? '' : 'Укажите почту в формате student@example.com'
    const passwordMessage = password.trim() ? '' : 'Введите пароль'
    setEmailError(emailMessage)
    setPasswordError(passwordMessage)
    if (emailMessage || passwordMessage) return

    setBusy('email')
    setError('')
    try {
      const data = await login(value, password)
      push(`Добро пожаловать, ${data.user.full_name || value}`, 'success')
      navigate(from, { replace: true })
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setBusy(null)
    }
  }

  const handleDemo = async (role: Role) => {
    setBusy(role)
    setError('')
    try {
      const data = await loginDemo(role)
      push(`Добро пожаловать, ${data.user.full_name}`, 'success')
      navigate(from, { replace: true })
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-panel">
        <Link to="/" className="brand auth-brand">
          <span className="brand-mark">
            <CubeIcon size={22} />
          </span>
          <span className="brand-text">
            <strong>3D-печать</strong>
            <small>ННГУ · РФФ</small>
          </span>
        </Link>

        <div className="auth-copy">
          <h1>Вход в личный кабинет</h1>
          <p>
            Оформите заказ на печать, передайте свою катушку или найдите моделиста. Регистрация не
            нужна: аккаунт создаётся при первом входе.
          </p>
        </div>

        {error ? (
          <div className="auth-error">
            <AlertIcon size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <form className="auth-form" onSubmit={handleCredentials} noValidate>
          <div className="field">
            <label htmlFor="auth-email">Почта</label>
            <input
              id="auth-email"
              className={`input${emailError ? ' is-invalid' : ''}`}
              type="email"
              name="email"
              autoComplete="email"
              placeholder="student@example.com"
              value={email}
              onChange={(event) => {
                setEmail(event.target.value)
                if (emailError) setEmailError('')
              }}
              aria-invalid={emailError ? true : undefined}
              aria-describedby={emailError ? 'auth-email-error' : undefined}
            />
            {emailError ? (
              <span className="field-error" id="auth-email-error">
                {emailError}
              </span>
            ) : null}
          </div>

          <div className="field">
            <label htmlFor="auth-password">Пароль</label>
            <input
              id="auth-password"
              className={`input${passwordError ? ' is-invalid' : ''}`}
              type="password"
              name="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => {
                setPassword(event.target.value)
                if (passwordError) setPasswordError('')
              }}
              aria-invalid={passwordError ? true : undefined}
              aria-describedby={passwordError ? 'auth-password-error' : undefined}
            />
            {passwordError ? (
              <span className="field-error" id="auth-password-error">
                {passwordError}
              </span>
            ) : null}
          </div>

          <button type="submit" className="btn btn-primary btn-block" disabled={busy !== null}>
            {busy === 'email' ? <span className="spinner spinner-light" /> : null}
            Войти
          </button>

          <p className="auth-note">
            Пароль не сверяется, достаточно непустого. Почта проверяется по формату, аккаунт
            создаётся при первом входе.
          </p>
        </form>

        <div className="auth-divider">
          <span>или демо-вход</span>
        </div>

        <div className="demo-block">
          <div className="demo-grid demo-grid-five">
            {DEMO_ROLES.map(({ role, title, text, icon: Icon }) => (
              <button
                key={role}
                type="button"
                className="demo-card"
                onClick={() => void handleDemo(role)}
                disabled={busy !== null || config?.demo_mode === false}
              >
                <span className="demo-icon">
                  {busy === role ? <span className="spinner" /> : <Icon size={20} />}
                </span>
                <span className="demo-copy">
                  <strong>{title}</strong>
                  <small>{text}</small>
                </span>
              </button>
            ))}
          </div>
          {config && !config.demo_mode ? (
            <p className="hint">Демо-вход отключён администратором.</p>
          ) : null}
        </div>

        {config?.google_enabled || config?.telegram_bot_username ? (
          <>
            <div className="auth-divider">
              <span>или войдите через</span>
            </div>
            <div className="auth-providers">
              {config.google_enabled ? (
                <button
                  type="button"
                  className="btn btn-soft btn-block"
                  onClick={() => {
                    window.location.href = authApi.googleStartUrl()
                  }}
                >
                  <span className="google-g">G</span>
                  Google
                </button>
              ) : null}
              {config.telegram_bot_username ? <div ref={telegramRef} className="telegram-slot" /> : null}
            </div>
          </>
        ) : config ? (
          <p className="hint">
            Google и Telegram подключаются через переменные окружения (см. <code>.env.example</code>). В
            прототипе доступен демо-вход.
          </p>
        ) : null}

        <p className="auth-legal">
          Оплата печати происходит напрямую между заказчиком и печатником: платформа считает
          стоимость, но деньги не принимает.
        </p>
      </div>

      <aside className="auth-side">
        <div className="auth-side-cube">
          <CubeIcon size={120} />
        </div>
        <div className="auth-side-copy">
          <h2>Файл, расчёт, готовая деталь</h2>
          <ul>
            <li>
              <CheckIcon size={17} /> Онлайн-просмотр STL, OBJ и 3MF
            </li>
            <li>
              <CheckIcon size={17} /> Цена в рублях до печати
            </li>
            <li>
              <CheckIcon size={17} /> Очередь и мастерская печатников
            </li>
            <li>
              <CheckIcon size={17} /> Своя катушка вместо оплаты пластика
            </li>
            <li>
              <CheckIcon size={17} /> Моделисты с контактами для связи
            </li>
          </ul>
          <p>Внутренний прототип. Данные видны администраторам сервиса.</p>
        </div>
      </aside>
    </div>
  )
}
