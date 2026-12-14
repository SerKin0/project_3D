import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { formatApiError, modelersApi } from '../../api/client'
import type { Modeler } from '../../types'
import { findSoftware } from '../../data/software'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { SoftwareLogo } from '../../components/ui/SoftwareLogo'
import { CubeIcon } from '../../components/ui/icons'

export function Modelers() {
  const [modelers, setModelers] = useState<Modeler[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    modelersApi
      .list()
      .then(setModelers)
      .catch((failure) => setError(formatApiError(failure)))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div className="page">
      <PageHeader
        title="Моделисты ННГУ"
        subtitle="Нужна деталь, которой ещё нет в файле? Напишите моделисту напрямую: контакты берутся из аккаунта."
        actions={
          <Link to="/profile" className="btn btn-ghost btn-sm">
            Заполнить свой профиль
          </Link>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <Spinner label="Загружаем моделистов…" />
      ) : modelers.length === 0 ? (
        <EmptyState
          icon={<CubeIcon size={22} />}
          title="Пока нет анкет моделистов"
          text="Администратор выдаёт роль «3D-моделист», после чего контакты из профиля появляются на этой странице."
        />
      ) : (
        <div className="modeler-grid">
          {modelers.map((modeler) => (
            <article className="card modeler-card" key={modeler.id}>
              <div className="modeler-head">
                <span className="avatar avatar-lg">
                  {modeler.full_name.slice(0, 2).toUpperCase()}
                </span>
                <div>
                  <h2>{modeler.full_name}</h2>
                  <span className="modeler-role">3D-моделист</span>
                </div>
              </div>

              {modeler.specialties.length ? (
                <div className="chip-row">
                  {modeler.specialties.map((item) => {
                    const software = findSoftware(item)
                    return (
                      <span className="chip is-static" key={item}>
                        <SoftwareLogo software={software} name={item} size={16} />
                        {software?.name ?? item}
                      </span>
                    )
                  })}
                </div>
              ) : null}

              <p className="modeler-bio">
                {modeler.bio || 'Описание не заполнено.'}
              </p>

              <div className="modeler-contacts">
                {modeler.telegram ? (
                  <a
                    className="btn btn-soft btn-sm"
                    href={`https://t.me/${modeler.telegram}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Telegram @{modeler.telegram}
                  </a>
                ) : null}
                {modeler.email ? (
                  <a className="btn btn-ghost btn-sm" href={`mailto:${modeler.email}`}>
                    {modeler.email}
                  </a>
                ) : null}
                {modeler.portfolio_url ? (
                  <a
                    className="btn btn-ghost btn-sm"
                    href={modeler.portfolio_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Портфолио
                  </a>
                ) : null}
                {!modeler.telegram && !modeler.email ? (
                  <span className="hint">Контакты не заполнены</span>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
