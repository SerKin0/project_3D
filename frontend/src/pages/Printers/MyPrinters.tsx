import { useCallback, useEffect, useState } from 'react'
import { formatApiError, printersApi } from '../../api/client'
import { FALLBACK_CATALOG } from '../../data/materials'
import type { Printer, PrinterInput } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import { PrinterFields, printerInputFrom } from '../../components/printer/PrinterFields'
import { CheckIcon, PlusIcon, PrinterIcon, RotateIcon, TrashIcon } from '../../components/ui/icons'

function materialLabel(code: string): string {
  return FALLBACK_CATALOG.materials.find((material) => material.code === code)?.label ?? code
}

export function MyPrinters() {
  const { push } = useToast()
  const [printers, setPrinters] = useState<Printer[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState<Printer | null>(null)
  const [form, setForm] = useState<PrinterInput>(() => printerInputFrom(null))
  const [saving, setSaving] = useState(false)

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

  const openCreate = () => {
    setForm(printerInputFrom(null))
    setEditing(null)
    setCreating(true)
  }

  const openEdit = (printer: Printer) => {
    setForm(printerInputFrom(printer))
    setEditing(printer)
    setCreating(false)
  }

  const cancelEditor = () => {
    setCreating(false)
    setEditing(null)
  }

  const save = async () => {
    if (form.name.trim().length < 2) {
      push('Укажите название принтера', 'error')
      return
    }
    setSaving(true)
    try {
      if (editing) {
        await printersApi.updateMine(editing.id, form)
        push('Принтер обновлён', 'success')
      } else {
        await printersApi.createMine(form)
        push('Принтер добавлен', 'success')
      }
      cancelEditor()
      await load()
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSaving(false)
    }
  }

  const remove = async (printer: Printer) => {
    if (!window.confirm(`Удалить принтер «${printer.name}»?`)) return
    try {
      await printersApi.deleteMine(printer.id)
      setPrinters((current) => current.filter((item) => item.id !== printer.id))
      push('Принтер удалён', 'info')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    }
  }

  return (
    <div className="page">
      <PageHeader
        title="Мои принтеры"
        subtitle="Принтеры, которые закреплены за вашим аккаунтом."
        actions={
          <>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()}>
              <RotateIcon size={16} /> Обновить
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
              <PlusIcon size={16} /> Добавить принтер
            </button>
          </>
        }
      />

      {error ? <ErrorBanner message={error} onRetry={() => void load()} /> : null}

      {creating || editing ? (
        <section className="card printer-editor">
          <div className="section-head">
            <div>
              <h2>{editing ? 'Редактировать принтер' : 'Новый принтер'}</h2>
              <p>Укажите характеристики принтера, чтобы заказчики могли выбрать подходящий.</p>
            </div>
          </div>
          <div className="printer-form">
            <PrinterFields form={form} onChange={setForm} />
          </div>
          <div className="printer-form-actions">
            <button type="button" className="btn btn-ghost" onClick={cancelEditor}>
              Отмена
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void save()}
              disabled={saving}
            >
              {saving ? <span className="spinner spinner-light" /> : <CheckIcon size={16} />}
              {editing ? 'Сохранить' : 'Добавить'}
            </button>
          </div>
        </section>
      ) : null}

      {loading ? (
        <Spinner label="Загружаем принтеры…" />
      ) : printers.length === 0 ? (
        <EmptyState
          icon={<PrinterIcon size={22} />}
          title="Принтеров пока нет"
          text="Добавьте свой принтер кнопкой «Добавить принтер»."
          action={
            <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
              <PlusIcon size={16} /> Добавить принтер
            </button>
          }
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
                  <span>
                    {[printer.manufacturer, printer.technology].filter(Boolean).join(' · ') ||
                      printer.owner_name ||
                      'владелец не указан'}
                  </span>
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
                  <span>Сопла</span>
                  <strong>
                    {printer.nozzle_count}
                    {printer.max_nozzle_temp_c != null
                      ? ` · ${printer.max_nozzle_temp_c}°C`
                      : ''}
                  </strong>
                </div>
                <div>
                  <span>Цвета</span>
                  <strong>
                    {printer.multicolor
                      ? `${printer.color_count}${printer.multicolor_system ? ` · ${printer.multicolor_system}` : ''}`
                      : '1'}
                  </strong>
                </div>
                <div>
                  <span>Час работы</span>
                  <strong>
                    {printer.hour_cost_rub.toLocaleString('ru-RU', {
                      maximumFractionDigits: 2,
                    })}{' '}
                    ₽/ч
                  </strong>
                </div>
              </div>
              <div className="table-tags">
                {printer.materials.map((material) => (
                  <span key={material}>{materialLabel(material)}</span>
                ))}
                {printer.tool_changer ? <span>Tool Changer</span> : null}
                {printer.enclosed ? <span>закрытая камера</span> : null}
                {printer.chamber_heater ? <span>подогрев камеры</span> : null}
              </div>
              {printer.notes ? <p className="hint">{printer.notes}</p> : null}
              <div className="printer-actions">
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => openEdit(printer)}
                >
                  Изменить
                </button>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  aria-label={`Удалить принтер «${printer.name}»`}
                  title="Удалить принтер"
                  onClick={() => void remove(printer)}
                >
                  <TrashIcon size={15} />
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
