import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { authApi, formatApiError } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import type { AuthConfig, Role } from '../../types'
import { useToast } from '../../components/ui/Toast'
import {
  AlertIcon,
  ArrowRightIcon,
  CheckIcon,
  CubeIcon,
  PrinterIcon,
  ShieldIcon,
  SparklesIcon,
  UserIcon,
} from '../../components/ui/icons'

const ERROR_MESSAGES: Record<string, string> = {
  google_not_configured: 'Вход через Google не настроен. Используйте демо-вход или Telegram.',
  oauth_state: 'Сессия входа истекла. Попробуйте ещё раз.',
  oauth_failed: 'Google не подтвердил вход. Попробуйте ещё раз или используйте другой способ.',
}

const DEMO_ROLES: { role: Role; title: string; text: string; icon: typeof UserIcon }[] = [
  {
    role: 'student',
    title: 'Студент',
    text: 'Заказ печати: кредиты, своя катушка, история.',
    icon: UserIcon,
  },
  {
    role: 'staff',
    title: 'Сотрудник',
    text: 'Стартовый баланс кредитов вместо граммовой квоты.',
    icon: SparklesIcon,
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
    text: 'Роли, склад материалов, кредиты, заявки.',
    icon: ShieldIcon,
  },
]

export function Login() {
  const { me, loginDemo, refresh } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const { push } = useToast()
  const [config, setConfig] = useState<AuthConfig | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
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
          <span className="eyebrow">Внутренний сервис</span>
          <h1>Вход в личный кабинет</h1>
          <p>
            Оформите заказ на печать, передайте свою катушку или найдите моделиста. Регистрация не
            нужна — аккаунт создаётся при первом входе.
          </p>
        </div>

        {error ? (
          <div className="auth-error">
            <AlertIcon size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <div className="demo-block">
          <div className="auth-label">
            <span>Быстрый демо-вход</span>
            <span className="auth-hint">для проверки прототипа</span>
          </div>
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
                <ArrowRightIcon size={16} />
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
          При первом входе начисляется {config?.welcome_credits ?? 100} кредитов. Сотрудникам —
          стартовый баланс {config?.staff_welcome_credits ?? 1500} кредитов. 1 кредит ={' '}
          {config?.credit_rub_rate ?? 2} ₽.
        </p>
      </div>

      <aside className="auth-side">
        <div className="auth-side-glow" />
        <div className="auth-side-cube">
          <CubeIcon size={120} />
        </div>
        <div className="auth-side-copy">
          <span className="hero-badge">3D-печать · ННГУ</span>
          <h2>Файл — расчёт — готовая деталь</h2>
          <ul>
            <li>
              <CheckIcon size={17} /> Онлайн-просмотр STL, OBJ и 3MF
            </li>
            <li>
              <CheckIcon size={17} /> Цена в рублях и кредитах до печати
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
