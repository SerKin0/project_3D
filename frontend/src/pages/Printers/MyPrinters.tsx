import { useCallback, useEffect, useState } from 'react'
import { formatApiError, printersApi } from '../../api/client'
import { FALLBACK_CATALOG } from '../../data/materials'
import type { Printer } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { PrinterIcon, RotateIcon } from '../../components/ui/icons'

function materialLabel(code: string): string {
  return FALLBACK_CATALOG.materials.find((material) => material.code === code)?.label ?? code
}

export function MyPrinters() {
  const [printers, setPrinters] = useState<Printer[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setPrinters(await printersApi.mine())
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="page">
      <PageHeader
        title="Мои принтеры"
        subtitle="Принтеры, которые закреплены за вашим аккаунтом."
        actions={
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()}>
            <RotateIcon size={16} /> Обновить
          </button>
        }
      />

      {error ? <ErrorBanner message={error} onRetry={() => void load()} /> : null}

      {loading ? (
        <Spinner label="Загружаем принтеры…" />
      ) : printers.length === 0 ? (
        <EmptyState
          icon={<PrinterIcon size={22} />}
          title="Принтеров пока нет"
          text="Когда администратор привяжет принтер к вашему аккаунту, он появится здесь."
        />
      ) : (
        <div className="printer-grid">
          {printers.map((printer) => (
            <article
              className={`printer-card${printer.is_active ? '' : ' is-off'}`}
              key={printer.id}
            >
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
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
