import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { authApi, formatApiError } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import type { AuthConfig } from '../../types'
import { useToast } from '../../components/ui/Toast'
import { AlertIcon, CheckIcon, CubeIcon } from '../../components/ui/icons'

const ERROR_MESSAGES: Record<string, string> = {
  google_not_configured: 'Вход через Google не настроен.',
  oauth_state: 'Сессия входа истекла. Попробуйте ещё раз.',
  oauth_failed: 'Google не подтвердил вход. Попробуйте ещё раз или используйте пароль.',
}

// Та же проверка, что на backend: локальная часть, домен и TLD от 2 букв.
const EMAIL_RE =
  /^(?!\.)(?!.*\.\.)[A-Za-z0-9.!#$%&'*+\/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.[A-Za-z]{2,63}$/

type Mode = 'login' | 'register'

function passwordProblem(value: string, email: string, minLength: number): string {
  if (value.length < minLength) return `Пароль должен быть не короче ${minLength} символов`
  if (value.length > 128) return 'Пароль слишком длинный'
  if (!/[a-zа-яё]/.test(value)) return 'Добавьте строчную букву'
  if (!/[A-ZА-ЯЁ]/.test(value)) return 'Добавьте заглавную букву'
  if (!/\d/.test(value)) return 'Добавьте цифру'
  if (!/[^A-Za-zА-Яа-яЁё0-9]/.test(value)) return 'Добавьте специальный символ'
  const localPart = email.split('@', 1)[0].trim().toLowerCase()
  if (localPart.length >= 4 && value.toLowerCase().includes(localPart)) {
    return 'Пароль не должен содержать адрес почты'
  }
  return ''
}

export function Login() {
  const { me, login, register, refresh } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const { push } = useToast()
  const [config, setConfig] = useState<AuthConfig | null>(null)
  const [mode, setMode] = useState<Mode>('login')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [passwordConfirm, setPasswordConfirm] = useState('')
  const [emailError, setEmailError] = useState('')
  const [passwordError, setPasswordError] = useState('')
  const [confirmError, setConfirmError] = useState('')
  const telegramRef = useRef<HTMLDivElement>(null)

  const from = (location.state as { from?: string } | null)?.from ?? '/'
  const minPasswordLength = config?.password_min_length ?? 12
  const registrationEnabled = config?.registration_enabled !== false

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

  const switchMode = (next: Mode) => {
    setMode(next)
    setError('')
    setEmailError('')
    setPasswordError('')
    setConfirmError('')
    setPassword('')
    setPasswordConfirm('')
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const value = email.trim().toLowerCase()
    const emailMessage = EMAIL_RE.test(value) ? '' : 'Укажите почту в формате student@example.com'
    let passwordMessage = ''
    if (!password) {
      passwordMessage = 'Введите пароль'
    } else if (mode === 'register') {
      passwordMessage = passwordProblem(password, value, minPasswordLength)
    }
    const confirmMessage =
      mode === 'register' && passwordConfirm !== password ? 'Пароли не совпадают' : ''
    setEmailError(emailMessage)
    setPasswordError(passwordMessage)
    setConfirmError(confirmMessage)
    if (emailMessage || passwordMessage || confirmMessage) return

    setBusy(mode)
    setError('')
    try {
      const data =
        mode === 'register'
          ? await register(value, password, fullName.trim())
          : await login(value, password)
      push(`Добро пожаловать, ${data.user.full_name || value}`, 'success')
      navigate(from, { replace: true })
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setBusy(null)
    }
  }

  const title = mode === 'login' ? 'Вход в личный кабинет' : 'Регистрация'
  const subtitle =
    mode === 'login'
      ? 'Войдите по почте и паролю или через Google и Telegram.'
      : 'Аккаунт создаётся сразу. После входа выберите роль в профиле.'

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
          <h1>{title}</h1>
          <p>{subtitle}</p>
        </div>

        {error ? (
          <div className="auth-error" role="alert">
            <AlertIcon size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <div className="auth-tabs" role="tablist" aria-label="Вход или регистрация">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'login'}
            className={`auth-tab${mode === 'login' ? ' is-active' : ''}`}
            onClick={() => switchMode('login')}
            disabled={busy !== null}
          >
            Вход
          </button>
          {registrationEnabled ? (
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'register'}
              className={`auth-tab${mode === 'register' ? ' is-active' : ''}`}
              onClick={() => switchMode('register')}
              disabled={busy !== null}
            >
              Регистрация
            </button>
          ) : null}
        </div>

        <form className="auth-form" onSubmit={handleSubmit} noValidate>
          {mode === 'register' ? (
            <div className="field">
              <label htmlFor="auth-name">Имя</label>
              <input
                id="auth-name"
                className="input"
                type="text"
                name="name"
                autoComplete="name"
                placeholder="Как к вам обращаться"
                maxLength={120}
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
              />
            </div>
          ) : null}

          <div className="field">
            <label htmlFor="auth-email">Почта</label>
            <input
              id="auth-email"
              className={`input${emailError ? ' is-invalid' : ''}`}
              type="email"
              name="email"
              autoComplete="username"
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
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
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

          {mode === 'register' ? (
            <>
              <div className="field">
                <label htmlFor="auth-password-confirm">Повторите пароль</label>
                <input
                  id="auth-password-confirm"
                  className={`input${confirmError ? ' is-invalid' : ''}`}
                  type="password"
                  name="password-confirm"
                  autoComplete="new-password"
                  value={passwordConfirm}
                  onChange={(event) => {
                    setPasswordConfirm(event.target.value)
                    if (confirmError) setConfirmError('')
                  }}
                  aria-invalid={confirmError ? true : undefined}
                  aria-describedby={confirmError ? 'auth-password-confirm-error' : undefined}
                />
                {confirmError ? (
                  <span className="field-error" id="auth-password-confirm-error">
                    {confirmError}
                  </span>
                ) : null}
              </div>
              <p className="auth-note">
                Не короче {minPasswordLength} символов: строчная и заглавная буквы, цифра и
                специальный символ.
              </p>
            </>
          ) : null}

          <button type="submit" className="btn btn-primary btn-block" disabled={busy !== null}>
            {busy === mode ? <span className="spinner spinner-light" /> : null}
            {mode === 'login' ? 'Войти' : 'Зарегистрироваться'}
          </button>

          {mode === 'login' ? (
            <p className="auth-note">
              {registrationEnabled
                ? 'Нет аккаунта? Перейдите на вкладку «Регистрация».'
                : 'Регистрация новых пользователей отключена администратором.'}
            </p>
          ) : null}
        </form>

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
            Вход через Google и Telegram подключается переменными окружения (см.{' '}
            <code>.env.example</code>). Почта и пароль работают всегда.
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
          <p>Внутренний сервис. Данные видны администраторам сервиса.</p>
        </div>
      </aside>
    </div>
  )
}
