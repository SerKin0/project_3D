import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { materialsApi, printersApi } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { FALLBACK_CATALOG } from '../../data/materials'
import type { MaterialsCatalog, Printer } from '../../types'
import {
  ArrowRightIcon,
  CheckIcon,
  ClockIcon,
  CubeIcon,
  LinkIcon,
  PrinterIcon,
  ShieldIcon,
  SparklesIcon,
  UploadIcon,
  WeightIcon,
} from '../../components/ui/icons'

export function Landing() {
  const { me } = useAuth()
  const [catalog, setCatalog] = useState<MaterialsCatalog>(FALLBACK_CATALOG)
  const [printers, setPrinters] = useState<Printer[]>([])

  useEffect(() => {
    materialsApi
      .get()
      .then(setCatalog)
      .catch(() => undefined)
    printersApi
      .list()
      .then(setPrinters)
      .catch(() => undefined)
  }, [])

  const cta = me ? '/order/new' : '/login'
  const ctaLabel = me ? 'Сделать заказ' : 'Войти и заказать'
  const quota = me?.quota
  const quotaTotal = quota?.total ?? 200
  const quotaRemaining = quota?.remaining ?? 164
  const quotaUsed = quota?.used ?? 36
  const quotaPercent = Math.min(100, Math.round((quotaUsed / Math.max(1, quotaTotal)) * 100))

  return (
    <div className="landing">
      <section className="hero">
        <div className="hero-copy">
          <span className="hero-badge">
            <span className="live-dot" /> ННГУ · Радиофизический факультет
          </span>
          <h1>
            От файла до
            <br />
            <span>готовой детали</span>
            <br />
            без своего принтера
          </h1>
          <p className="hero-lead">
            Загрузите STL, OBJ или 3MF. Сервис проверит модель, посчитает пластик и отправит её в очередь
            на принтерах кафедры.
          </p>
          <div className="hero-actions">
            <Link to={cta} className="btn btn-primary btn-lg">
              {ctaLabel}
              <ArrowRightIcon size={18} />
            </Link>
            <a href="#how" className="btn btn-ghost btn-lg">
              Как это работает
            </a>
          </div>
          <div className="hero-points">
            <span>
              <CheckIcon size={16} /> 3D-просмотр до печати
            </span>
            <span>
              <CheckIcon size={16} /> расчёт за секунды
            </span>
            <span>
              <CheckIcon size={16} /> 200 г сотрудникам бесплатно
            </span>
          </div>
        </div>

        <div className="hero-visual" aria-hidden="true">
          <div className="hero-glow" />
          <div className="hero-model-card">
            <div className="hero-model-top">
              <span className="window-dots">
                <i />
                <i />
                <i />
              </span>
              <span className="hero-file">bracket_v3.stl</span>
              <span className="hero-live">3D</span>
            </div>

            <svg viewBox="0 0 340 270" className="iso-cube">
              <defs>
                <linearGradient id="cubeTop" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0" stopColor="#8c7bff" />
                  <stop offset="1" stopColor="#5b5bd6" />
                </linearGradient>
                <linearGradient id="cubeLeft" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0" stopColor="#4f4bb8" />
                  <stop offset="1" stopColor="#332f86" />
                </linearGradient>
                <linearGradient id="cubeRight" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0" stopColor="#6a63e8" />
                  <stop offset="1" stopColor="#433fa6" />
                </linearGradient>
              </defs>
              <ellipse cx="170" cy="235" rx="105" ry="22" fill="#0e1220" opacity="0.55" />
              <path d="M170 38 286 104v104L170 274 54 208V104Z" fill="#1b2030" opacity="0.5" />
              <path d="M170 55 270 113v88l-100 58-100-58v-88Z" fill="url(#cubeTop)" opacity="0.16" />
              <path d="M170 82 246 126v64l-76 44-76-44v-64Z" fill="url(#cubeTop)" />
              <path d="M94 126 170 170v64l-76-44Z" fill="url(#cubeLeft)" />
              <path d="M246 126 170 170v64l76-44Z" fill="url(#cubeRight)" />
              <path d="M170 82 246 126l-76 44-76-44Z" fill="url(#cubeTop)" />
              <path d="M170 170v64M94 126l76 44 76-44" stroke="#b7abff" strokeWidth="1.4" opacity="0.55" fill="none" />
              <g stroke="#9d95ff" strokeWidth="1" opacity="0.35">
                <path d="M170 82v88M132 104l76 44M208 104l-76 44" />
              </g>
              <circle cx="170" cy="82" r="4" fill="#fff" opacity="0.9" />
              <circle cx="246" cy="126" r="3" fill="#fff" opacity="0.55" />
              <circle cx="94" cy="126" r="3" fill="#fff" opacity="0.55" />
            </svg>

            <div className="hero-floating hero-floating-a">
              <WeightIcon size={15} />
              <span>18.4 г · PLA</span>
            </div>
            <div className="hero-floating hero-floating-b">
              <CheckIcon size={15} />
              <span>Помещается</span>
            </div>

            <div className="hero-model-bottom">
              <span>20 × 20 × 20 мм</span>
              <span className="hero-layers">0.2 мм · 15%</span>
            </div>
          </div>
        </div>
      </section>

      <section className="landing-stats">
        <div>
          <strong>{printers.length || 3}</strong>
          <span>принтера в парке</span>
        </div>
        <div>
          <strong>{catalog.materials.length}</strong>
          <span>материалов</span>
        </div>
        <div>
          <strong>{catalog.staff_monthly_quota_g} г</strong>
          <span>бесплатно сотрудникам</span>
        </div>
        <div>
          <strong>1 клик</strong>
          <span>до быстрой заявки</span>
        </div>
      </section>

      <section className="landing-section" id="how">
        <div className="section-title">
          <span className="eyebrow">Процесс</span>
          <h2>Три шага — и деталь у вас</h2>
          <p>Без переписки в чатах и ручных таблиц: заявка, расчёт и очередь живут в одном месте.</p>
        </div>
        <div className="steps-grid">
          <article className="step-card">
            <span className="step-number">01</span>
            <span className="step-icon">
              <UploadIcon size={22} />
            </span>
            <h3>Загрузите модель</h3>
            <p>STL, OBJ или 3MF. Можно несколько файлов — для сборки из частей.</p>
            <span className="step-note">Проверим габариты, объём и замкнутость меша</span>
          </article>
          <article className="step-card">
            <span className="step-number">02</span>
            <span className="step-icon">
              <CubeIcon size={22} />
            </span>
            <h3>Проверьте в 3D и настройте</h3>
            <p>Материал, цвет, качество и заполнение. Цена пересчитывается сразу.</p>
            <span className="step-note">ИИ заполнит поля по одной фразе</span>
          </article>
          <article className="step-card">
            <span className="step-number">03</span>
            <span className="step-icon">
              <PrinterIcon size={22} />
            </span>
            <h3>Заберите готовую деталь</h3>
            <p>Оператор проверит модель, поставит в очередь и сообщит о готовности.</p>
            <span className="step-note">Кафедра или колливинг ННГУ</span>
          </article>
        </div>
      </section>

      <section className="landing-section materials-block">
        <div className="section-title">
          <span className="eyebrow">Материалы</span>
          <h2>Печатаем тем, что нужно задаче</h2>
          <p>PLA и PETG входят в бесплатную квоту сотрудников. Остальное — за кредиты.</p>
        </div>
        <div className="materials-grid">
          {catalog.materials.map((material) => (
            <article className="material-tile" key={material.code}>
              <div className="material-tile-head">
                <strong>{material.label}</strong>
                {material.quota ? <span className="badge badge-quota">входит в квоту</span> : null}
              </div>
              <p>{material.description}</p>
              <div className="material-tile-foot">
                <span>{material.price_per_g} кр/г</span>
                <span>{material.density} г/см³</span>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="quota-promo">
        <div className="quota-promo-copy">
          <span className="badge badge-quota">Для сотрудников кафедры</span>
          <h2>200 граммов PLA или PETG каждый месяц — бесплатно</h2>
          <p>
            Квота обновляется первого числа. Сложные материалы — TPU, нейлон, ABS и фотополимерная смола —
            оплачиваются кредитами по коэффициенту материала.
          </p>
          <div className="quota-promo-actions">
            <Link to={me ? '/profile' : '/login'} className="btn btn-primary">
              {me ? 'Проверить остаток' : 'Войти как сотрудник'}
            </Link>
            <span className="hint">Подписку выдаёт администратор</span>
          </div>
        </div>
        <div className="quota-visual">
          <div
            className="quota-ring"
            style={{
              background: `conic-gradient(var(--brand) 0 ${quotaPercent}%, rgba(255,255,255,0.12) ${quotaPercent}% 100%)`,
            }}
          >
            <div className="quota-ring-inner">
              <strong>{Math.round(quotaRemaining)}</strong>
              <span>из {Math.round(quotaTotal)} г</span>
            </div>
          </div>
          <div className="quota-ring-caption">
            <span>
              <span className="legend-dot" /> осталось {Math.round(quotaRemaining)} г
            </span>
            <span>
              {quota
                ? `до ${new Date(quota.resets_at).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' })}`
                : 'пример для сотрудника'}
            </span>
          </div>
        </div>
      </section>

      <section className="feature-split">
        <div className="feature-copy">
          <span className="eyebrow">Умный импорт</span>
          <h2>Вставьте ссылку — остальное сервис сделает сам</h2>
          <p>
            Printables, Thingiverse, MakerWorld, Cults3D. Мы прочитаем название и превью, найдём прямые
            ссылки на файлы. Если площадка требует авторизацию — честно скажем и предложим загрузить файл
            вручную.
          </p>
          <Link to={cta} className="btn btn-soft">
            Попробовать импорт
            <ArrowRightIcon size={17} />
          </Link>
        </div>
        <div className="link-demo">
          <div className="link-demo-bar">
            <LinkIcon size={16} />
            <span>printables.com/model/…</span>
            <span className="link-demo-go">Читать</span>
          </div>
          <div className="link-demo-result">
            <div className="link-demo-thumb">
              <CubeIcon size={30} />
            </div>
            <div>
              <span className="eyebrow">Printables</span>
              <strong>Bracket for sensor v3</strong>
              <p>3 файла · STL · 20 × 40 × 12 мм</p>
              <span className="badge badge-done">файлы найдены</span>
            </div>
          </div>
        </div>
      </section>

      <section className="landing-section">
        <div className="section-title">
          <span className="eyebrow">Возможности</span>
          <h2>Всё, чтобы не ходить по кабинетам</h2>
        </div>
        <div className="features-grid">
          <article className="feature-card">
            <span className="feature-icon">
              <CubeIcon size={21} />
            </span>
            <h3>3D-просмотр</h3>
            <p>STL, OBJ и 3MF прямо в браузере: вращение, каркас, габариты и объём.</p>
          </article>
          <article className="feature-card">
            <span className="feature-icon">
              <SparklesIcon size={21} />
            </span>
            <h3>ИИ-помощник</h3>
            <p>Одна фраза — и материал, цвет, количество и качество уже заполнены.</p>
          </article>
          <article className="feature-card">
            <span className="feature-icon">
              <ClockIcon size={21} />
            </span>
            <h3>Честная очередь</h3>
            <p>Оператор видит заявки и принтеры, а вы — статус и историю без звонков.</p>
          </article>
          <article className="feature-card">
            <span className="feature-icon">
              <ShieldIcon size={21} />
            </span>
            <h3>Квоты и кредиты</h3>
            <p>Подписка сотрудника, баланс кредитов и история начислений — прозрачно.</p>
          </article>
        </div>
      </section>

      <section className="roadmap-banner">
        <div>
          <span className="badge">Следующий этап</span>
          <h2>Нет модели? Подключим моделиста</h2>
          <p>
            Заявка без файла уйдёт CAD- или Blender-моделисту. За выполненную работу он получит кредиты,
            которые сможет потратить на собственную печать. Это следующий модуль сервиса.
          </p>
        </div>
        <ul className="roadmap-list">
          <li>
            <CheckIcon size={16} /> техническое моделирование: Fusion 360, «Компас-3D»
          </li>
          <li>
            <CheckIcon size={16} /> художественное: Blender, скульптинг
          </li>
          <li>
            <CheckIcon size={16} /> рейтинг и портфолио моделиста
          </li>
        </ul>
      </section>

      <section className="landing-cta">
        <div>
          <h2>Первый заказ — за пару минут</h2>
          <p>Загрузите файл, проверьте расчёт и отправьте заявку. Дальше — очередь и уведомления.</p>
        </div>
        <Link to={cta} className="btn btn-primary btn-lg">
          {ctaLabel}
          <ArrowRightIcon size={18} />
        </Link>
      </section>
    </div>
  )
}
