import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { materialsApi, modelersApi } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { FALLBACK_CATALOG, AVAILABLE_PALETTE } from '../../data/materials'
import type { MaterialsCatalog, Modeler } from '../../types'
import { FilamentSpool } from '../../components/ui/FilamentSpool'
import {
  ArrowRightIcon,
  CheckIcon,
  CubeIcon,
  PrinterIcon,
  UploadIcon,
  UserIcon,
} from '../../components/ui/icons'

const FEATURED_CODES = ['PLA', 'PETG', 'ASA', 'TPU']

export function Landing() {
  const { me } = useAuth()
  const [catalog, setCatalog] = useState<MaterialsCatalog>(FALLBACK_CATALOG)
  const [catalogReady, setCatalogReady] = useState(false)
  const [modelers, setModelers] = useState<Modeler[]>([])

  useEffect(() => {
    materialsApi
      .get()
      .then((data) => {
        setCatalog(data)
        setCatalogReady(true)
      })
      .catch(() => undefined)
    modelersApi.list().then(setModelers).catch(() => undefined)
  }, [])

  const cta = me ? '/order/new' : '/login'
  const availableMaterials = useMemo(
    () =>
      catalog.materials.filter(
        (material) =>
          Boolean(catalog.palettes?.[material.code]?.length) ||
          Boolean(AVAILABLE_PALETTE[material.code]),
      ),
    [catalog.materials, catalog.palettes],
  )
  const inStock = useMemo(
    () => availableMaterials.filter((material) => material.in_stock).length,
    [availableMaterials],
  )
  const topModelers = modelers.slice(0, 3)
  const featuredMaterials = useMemo(
    () =>
      FEATURED_CODES.map((code) =>
        catalog.materials.find((material) => material.code === code),
      ).filter((material) => material !== undefined),
    [catalog.materials],
  )

  return (
    <div className="landing l-home">
      <section className="l-hero">
        <div className="l-hero-copy">
          <span className="hero-badge">ННГУ · Радиофизический факультет</span>
          <h1>
            Печать деталей
            <br />
            <span>без своего принтера</span>
          </h1>
          <p>
            Загрузите STL, OBJ или 3MF: сервис проверит модель, покажет цену в рублях и поставит
            заказ в очередь мастерской.
          </p>
          <div className="l-hero-actions">
            <Link to={cta} className="btn btn-primary btn-lg">
              {me ? 'Сделать заказ' : 'Войти и заказать'}
              <ArrowRightIcon size={18} />
            </Link>
            <Link to="/modelers" className="btn btn-ghost btn-lg">
              Найти моделиста
            </Link>
          </div>
          <div className="l-points">
            <span>
              <CheckIcon size={15} /> 3D-просмотр и проверка меша
            </span>
            <span>
              <CheckIcon size={15} /> своя катушка вместо оплаты пластика
            </span>
            <span>
              <CheckIcon size={15} /> мастера и моделисты рядом
            </span>
          </div>
        </div>

        <aside className="l-hero-panel">
          <div className="l-panel-head">
            <strong>От файла до детали</strong>
            <span>заявка занимает несколько минут</span>
          </div>
          <ol className="l-steps">
            <li>
              <span className="l-step-icon">
                <UploadIcon size={18} />
              </span>
              <div>
                <strong>Загрузите модель</strong>
                <small>STL, OBJ, 3MF · до 200 МБ</small>
              </div>
            </li>
            <li>
              <span className="l-step-icon">
                <CubeIcon size={18} />
              </span>
              <div>
                <strong>Выберите материал и принтер</strong>
                <small>Габариты и запас проверяются сразу</small>
              </div>
            </li>
            <li>
              <span className="l-step-icon">
                <PrinterIcon size={18} />
              </span>
              <div>
                <strong>Печатник берёт в работу</strong>
                <small>Можно передать свою катушку</small>
              </div>
            </li>
          </ol>
          <Link to={cta} className="btn btn-primary btn-block">
            {me ? 'Оформить заказ' : 'Начать'}
            <ArrowRightIcon size={17} />
          </Link>
        </aside>
      </section>

      <section className="l-stats">
        <div>
          <strong>3</strong>
          <span>формата файлов: STL, OBJ, 3MF</span>
        </div>
        <div>
          <strong>{catalogReady ? `${inStock}/${availableMaterials.length}` : 'н/д'}</strong>
          <span>материалов на выбор</span>
        </div>
        <div>
          <strong>0 ₽</strong>
          <span>за проверку модели и расчёт</span>
        </div>
        <div>
          <strong>напрямую</strong>
          <span>оплата печатнику после согласования</span>
        </div>
      </section>

      <section className="l-grid">
        <article className="card l-card">
          <div className="l-card-head">
            <div>
              <h2>Материалы в наличии</h2>
            </div>
            <Link to={cta} className="link-btn">
              Заказать
            </Link>
          </div>
          <ul className="l-material-list">
            {featuredMaterials.map((material) => {
              const shared = catalog.palettes?.[material.code]
              const colors = shared?.length
                ? shared
                : catalog.colors.filter((color) =>
                    AVAILABLE_PALETTE[material.code]?.includes(color.code),
                  )
              return (
                <li key={material.code}>
                  <div className="l-material-name">
                    <strong>{material.label}</strong>
                  </div>
                  <div className="l-material-spools">
                    {colors.map((color) => (
                      <FilamentSpool
                        key={color.code}
                        color={color.hex}
                        size={26}
                        title={color.label}
                      />
                    ))}
                  </div>
                </li>
              )
            })}
          </ul>
        </article>

        <article className="card l-card">
          <div className="l-card-head">
            <div>
              <h2>Моделисты</h2>
            </div>
            <Link to="/modelers" className="link-btn">
              Все
            </Link>
          </div>
          {topModelers.length ? (
            <ul className="l-modeler-list">
              {topModelers.map((modeler) => (
                <li key={modeler.id}>
                  <span className="avatar">{modeler.full_name.slice(0, 2).toUpperCase()}</span>
                  <div className="l-modeler-copy">
                    <strong>{modeler.full_name}</strong>
                    <small>
                      {modeler.specialties.length
                        ? modeler.specialties.join(' · ')
                        : '3D-моделирование'}
                    </small>
                    <div className="l-contact-row">
                      {modeler.telegram ? (
                        <a href={`https://t.me/${modeler.telegram}`} target="_blank" rel="noreferrer">
                          Telegram
                        </a>
                      ) : null}
                      {modeler.email ? <a href={`mailto:${modeler.email}`}>Почта</a> : null}
                    </div>
                  </div>
                  <UserIcon size={17} />
                </li>
              ))}
            </ul>
          ) : (
            <div className="l-empty">
              <UserIcon size={26} />
              <strong>Пока нет анкет</strong>
              <p>Моделисты появятся здесь, когда администратор выдаст роль и они заполнят контакты.</p>
              <Link to="/modelers" className="btn btn-soft btn-sm">
                Страница моделистов
              </Link>
            </div>
          )}
        </article>

      </section>
    </div>
  )
}
