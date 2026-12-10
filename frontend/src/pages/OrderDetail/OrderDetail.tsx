import { Suspense, lazy, useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import {
  adminApi,
  filesApi,
  formatApiError,
  ordersApi,
  printersApi,
  workshopApi,
} from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import {
  formatDate,
  formatDimensions,
  formatDuration,
  formatFileSize,
  formatRub,
  formatWeight,
  plural,
} from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import { printerFit, printerSizeLabel } from '../../data/printers'
import type { DeclineReason, OrderDetail as OrderDetailType, OrderStatus, Printer } from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { FilamentSpool } from '../../components/ui/FilamentSpool'
import { ModelThumb } from '../../components/model-viewer/ModelThumb'
import { ErrorBanner, Spinner } from '../../components/ui/Feedback'
import { BillingBadge, StatusBadge, statusLabel } from '../../components/ui/StatusBadge'
import { useToast } from '../../components/ui/Toast'
import {
  AlertIcon,
  CheckIcon,
  DownloadIcon,
  FileIcon,
  InfoIcon,
  PaintIcon,
  PrinterIcon,
  RotateIcon,
  ShieldIcon,
  TrashIcon,
  WeightIcon,
  ClockIcon,
  CoinsIcon,
} from '../../components/ui/icons'

const STATUS_OPTIONS: OrderStatus[] = ['new', 'accepted', 'printing', 'done', 'rejected', 'cancelled']

const DECLINE_FALLBACK: Record<string, string> = {
  too_large: 'Модель не проходит по габаритам принтера',
  too_complex: 'Слишком сложная модель или много поддержек',
  material_missing: 'Нет нужного материала в наличии',
  queue_full: 'Нет свободного времени в очереди',
  equipment: 'Принтер неисправен или на обслуживании',
  other: 'Другая причина',
}

const STEPS: { code: OrderStatus; label: string }[] = [
  { code: 'new', label: 'Новая' },
  { code: 'accepted', label: 'Принята' },
  { code: 'printing', label: 'Печать' },
  { code: 'done', label: 'Готово' },
]

const ModelViewer = lazy(() =>
  import('../../components/model-viewer/ModelViewer').then((module) => ({ default: module.ModelViewer })),
)

function materialLabel(code: string): string {
  return FALLBACK_CATALOG.materials.find((material) => material.code === code)?.label ?? code
}

function colorLabel(code: string): string {
  return FALLBACK_CATALOG.colors.find((color) => color.code === code)?.label ?? code
}

function qualityLabel(code: string): string {
  return FALLBACK_CATALOG.qualities.find((quality) => quality.code === code)?.label ?? code
}

function normalizeHex(hex: string): string {
  return hex.trim().toLowerCase()
}

function fileColorName(file: OrderDetailType['files'][number], hex: string): string {
  const color = (file.colors ?? []).find((item) => normalizeHex(item.hex) === normalizeHex(hex))
  return color?.name || hex.toUpperCase()
}

function fileColorMap(order: OrderDetailType, file: OrderDetailType['files'][number]): Record<string, string> {
  const result: Record<string, string> = {}
  for (const item of order.color_map ?? []) {
    if (item.file_id !== file.id) continue
    const option = FALLBACK_CATALOG.colors.find((color) => color.code === item.color)
    if (option) result[normalizeHex(item.hex)] = option.hex
  }
  return result
}

export function OrderDetail() {
  const { id } = useParams()
  const orderId = Number(id)
  const location = useLocation()
  const { me } = useAuth()
  const { push } = useToast()

  const [order, setOrder] = useState<OrderDetailType | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [activeFileId, setActiveFileId] = useState<number | null>(null)
  const [showCreated, setShowCreated] = useState(
    Boolean((location.state as { created?: boolean } | null)?.created),
  )

  const [printers, setPrinters] = useState<Printer[]>([])
  const [declineReasons, setDeclineReasons] = useState<DeclineReason[]>([])
  const [statusDraft, setStatusDraft] = useState<OrderStatus>('new')
  const [printerDraft, setPrinterDraft] = useState<number | null>(null)
  const [priceDraft, setPriceDraft] = useState('')
  const [adminNote, setAdminNote] = useState('')
  const [saving, setSaving] = useState(false)

  const [consoleComment, setConsoleComment] = useState('')
  const [acceptPrinterId, setAcceptPrinterId] = useState<number | ''>('')
  const [declineOpen, setDeclineOpen] = useState(false)
  const [declineReason, setDeclineReason] = useState('too_large')
  const [declineComment, setDeclineComment] = useState('')
  const [consoleBusy, setConsoleBusy] = useState(false)

  const roles = me?.user.roles ?? []
  const isAdmin = me?.user.role === 'admin' || roles.includes('admin')
  const isPrinter = me?.user.role === 'printer' || roles.includes('printer')
  const showConsole = isPrinter && !isAdmin

  const syncDrafts = useCallback((data: OrderDetailType) => {
    setStatusDraft(data.status)
    setPrinterDraft(data.printer?.id ?? null)
    setPriceDraft(String(data.price_rub))
    setAdminNote(data.admin_note ?? '')
  }, [])

  const load = useCallback(async () => {
    if (!Number.isFinite(orderId)) {
      setError('Некорректный номер заявки')
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    try {
      const data = await ordersApi.get(orderId)
      setOrder(data)
      setActiveFileId(data.files[0]?.id ?? null)
      syncDrafts(data)
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setLoading(false)
    }
  }, [orderId, syncDrafts])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!isAdmin && !showConsole) return
    printersApi
      .list(true)
      .then(setPrinters)
      .catch(() => undefined)
  }, [isAdmin, showConsole])

  useEffect(() => {
    if (!showConsole) return
    workshopApi
      .declineReasons()
      .then(setDeclineReasons)
      .catch(() => undefined)
  }, [showConsole])

  const activeFile = useMemo(
    () => order?.files.find((file) => file.id === activeFileId) ?? order?.files[0] ?? null,
    [order, activeFileId],
  )

  const orderMaterials = useMemo(() => {
    if (!order) return []
    const materials = [...new Set(order.files.map((file) => file.material).filter(Boolean) as string[])]
    return materials.length ? materials : [order.material]
  }, [order])

  const orderColors = useMemo(() => {
    if (!order) return []
    const colors = [...new Set(order.files.map((file) => file.color).filter(Boolean) as string[])]
    return colors.length ? colors : [order.color]
  }, [order])

  const hiddenParts = useMemo(() => {
    if (!order || !activeFile || !activeFile.parts.length) return []
    const selected = new Set(
      order.part_map
        .filter((part) => part.file_id === activeFile.id)
        .map((part) => part.part_id),
    )
    return activeFile.parts.filter((part) => !selected.has(part.id)).map((part) => part.index)
  }, [order, activeFile])

  const viewerColorMap = useMemo(() => {
    if (!order || !activeFile) return {}
    return fileColorMap(order, activeFile)
  }, [order, activeFile])

  const printerChoices = useMemo(() => {
    if (!order) return []
    const materials = [
      ...new Set(order.files.map((file) => file.material).filter(Boolean) as string[]),
    ]
    if (!materials.length) materials.push(order.material)
    return printers
      .filter((printer) => printer.is_active)
      .map((printer) => ({
        printer,
        fit: printerFit(printer, order.files, materials),
      }))
  }, [printers, order])

  const fittingPrinters = printerChoices.filter((item) => item.fit.fits)

  useEffect(() => {
    if (!order || acceptPrinterId !== '' || !fittingPrinters.length) return
    setAcceptPrinterId(fittingPrinters[0].printer.id)
  }, [acceptPrinterId, fittingPrinters, order])

  const cancelOrder = async () => {
    if (!order) return
    if (!window.confirm(`Отменить заявку ${order.number}?`)) return
    try {
      const updated = await ordersApi.cancel(order.id)
      setOrder(updated)
      syncDrafts(updated)
      push('Заявка отменена', 'info')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    }
  }

  const applyAdmin = async (patch: Parameters<typeof adminApi.updateOrder>[1]) => {
    if (!order) return
    setSaving(true)
    try {
      const updated = await adminApi.updateOrder(order.id, patch)
      setOrder(updated)
      syncDrafts(updated)
      push('Заявка обновлена', 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSaving(false)
    }
  }

  const saveAdmin = async () => {
    if (!order) return
    const patch: Parameters<typeof adminApi.updateOrder>[1] = {}
    if (statusDraft !== order.status) patch.status = statusDraft
    if (adminNote !== order.admin_note) patch.admin_note = adminNote
    if (printerDraft !== (order.printer?.id ?? null)) patch.printer_id = printerDraft
    const parsedPrice = Number(priceDraft)
    if (priceDraft !== '' && Number.isFinite(parsedPrice) && parsedPrice !== order.price_rub) {
      patch.price_rub = parsedPrice
    }
    if (Object.keys(patch).length === 0) {
      push('Изменений нет', 'info')
      return
    }
    await applyAdmin(patch)
  }

  const runConsole = async (action: () => Promise<OrderDetailType>, success: string): Promise<boolean> => {
    setConsoleBusy(true)
    try {
      const updated = await action()
      setOrder(updated)
      syncDrafts(updated)
      push(success, 'success')
      return true
    } catch (failure) {
      push(formatApiError(failure), 'error')
      return false
    } finally {
      setConsoleBusy(false)
    }
  }

  const acceptOrder = async () => {
    if (!order) return
    if (acceptPrinterId === '') {
      push('Выберите принтер', 'error')
      return
    }
    const ok = await runConsole(
      () => workshopApi.accept(order.id, Number(acceptPrinterId), consoleComment),
      'Заказ принят',
    )
    if (ok) setConsoleComment('')
  }

  const startOrder = () => {
    if (!order) return
    void runConsole(() => workshopApi.start(order.id), 'Печать начата')
  }

  const finishOrder = () => {
    if (!order) return
    void runConsole(() => workshopApi.finish(order.id, consoleComment), 'Заказ готов')
  }

  const sendComment = () => {
    if (!order || !consoleComment.trim()) return
    void runConsole(() => workshopApi.comment(order.id, consoleComment), 'Комментарий отправлен')
  }

  const submitDecline = async () => {
    if (!order) return
    if (!window.confirm('Отказаться от заказа? Заказ будет отклонён, клиент увидит причину.')) return
    const ok = await runConsole(
      () => workshopApi.decline(order.id, declineReason, declineComment),
      'Отказ отправлен',
    )
    if (ok) {
      setDeclineOpen(false)
      setDeclineComment('')
    }
  }

  if (loading) {
    return (
      <div className="page page-loading">
        <Spinner label="Загружаем заявку…" />
      </div>
    )
  }

  if (error || !order) {
    return (
      <div className="page">
        <ErrorBanner message={error || 'Заявка не найдена'} onRetry={() => void load()} />
        <Link to="/orders" className="btn btn-ghost">
          ← К списку заявок
        </Link>
      </div>
    )
  }

  const canCancel = order.status === 'new' && (me?.user.id === order.user.id || isAdmin)
  const terminal = order.status === 'done' || order.status === 'rejected' || order.status === 'cancelled'
  const currentStep = STEPS.findIndex((step) => step.code === order.status)

  return (
    <div className="page">
      {showConsole ? (
        <Link to="/workshop" className="back-link">
          ← Очередь мастерской
        </Link>
      ) : (
        <Link to="/orders" className="back-link">
          ← Все заявки
        </Link>
      )}

      {showCreated ? (
        <div className="success-banner">
          <span className="success-icon">
            <CheckIcon size={20} />
          </span>
          <div>
            <strong>Заявка {order.number} создана</strong>
            <span>Печатник увидит её в очереди и проверит модель. Статус обновится здесь.</span>
          </div>
          <button
            type="button"
            className="icon-btn"
            aria-label="Скрыть сообщение"
            title="Скрыть сообщение"
            onClick={() => setShowCreated(false)}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
      ) : null}

      <PageHeader
        title={order.title}
        subtitle={`Заявка ${order.number} · создана ${formatDate(order.created_at, true)} · ${order.files.length} ${plural(
          order.files.length,
          'файл',
          'файла',
          'файлов',
        )} · ${
          orderMaterials.length === 1
            ? materialLabel(orderMaterials[0])
            : `${orderMaterials.length} материала`
        }`}
        actions={
          <>
            <StatusBadge status={order.status} />
            <a className="btn btn-soft btn-sm" href={ordersApi.archiveUrl(order.id)}>
              <DownloadIcon size={16} /> ZIP моделей
            </a>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()}>
              <RotateIcon size={16} /> Обновить
            </button>
            {canCancel ? (
              <button type="button" className="btn btn-danger btn-sm" onClick={() => void cancelOrder()}>
                <TrashIcon size={16} /> Отменить
              </button>
            ) : null}
          </>
        }
      />

      {!terminal || order.status === 'rejected' ? (
        <div className="order-progress">
          {STEPS.map((step, index) => (
            <div
              key={step.code}
              className={`order-progress-step${
                index < currentStep || order.status === 'done' ? ' is-done' : ''
              }${index === currentStep ? ' is-current' : ''}`}
            >
              <span>{index + 1}</span>
              <strong>{step.label}</strong>
            </div>
          ))}
        </div>
      ) : null}

      {showConsole ? (
        <section className={`card printer-console status-${order.status}`}>
          <div className="console-head">
            <div>
              <span className="eyebrow">Пульт печатника</span>
              <h2>{order.number} · {statusLabel(order.status)}</h2>
            </div>
            <div className="console-head-actions">
              <a className="btn btn-soft btn-sm" href={ordersApi.archiveUrl(order.id)}>
                <DownloadIcon size={16} /> Скачать архив
              </a>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setDeclineOpen((value) => !value)}
              >
                <AlertIcon size={16} /> Отказаться
              </button>
            </div>
          </div>

          <div className="console-body">
            <ol className="console-steps">
              <li className={`console-step${order.status === 'new' ? ' is-current' : ' is-done'}`}>
                <span className="console-dot" />
                <div className="console-step-body">
                  <strong>Новая заявка</strong>
                  <small>Проверьте материал и габариты, выберите принтер.</small>
                  {order.status === 'new' ? (
                    <div className="console-action">
                      <select
                        className="select select-sm"
                        value={acceptPrinterId}
                        onChange={(event) =>
                          setAcceptPrinterId(event.target.value ? Number(event.target.value) : '')
                        }
                      >
                        <option value="">Выберите принтер</option>
                        {printerChoices.map(({ printer, fit }) => (
                          <option key={printer.id} value={printer.id} disabled={!fit.fits}>
                            {printer.name} · {printerSizeLabel(printer)}
                            {fit.fits ? '' : ' · не подходит'}
                          </option>
                        ))}
                      </select>
                      {fittingPrinters.length === 0 ? (
                        <span className="hint">
                          Нет активного принтера под материал и габариты. Сообщите администратору.
                        </span>
                      ) : null}
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={consoleBusy || acceptPrinterId === ''}
                        onClick={acceptOrder}
                      >
                        <CheckIcon size={15} /> Принять заказ
                      </button>
                    </div>
                  ) : null}
                </div>
              </li>

              <li
                className={`console-step${
                  order.status === 'accepted' ? ' is-current' : currentStep > 1 ? ' is-done' : ''
                }`}
              >
                <span className="console-dot" />
                <div className="console-step-body">
                  <strong>В работе</strong>
                  <small>
                    {order.printer ? `Принтер: ${order.printer.name}` : 'Принтер не назначен'}
                  </small>
                  {order.status === 'accepted' ? (
                    <div className="console-action">
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={consoleBusy}
                        onClick={startOrder}
                      >
                        <PrinterIcon size={15} /> Начать печать
                      </button>
                    </div>
                  ) : null}
                </div>
              </li>

              <li
                className={`console-step${
                  order.status === 'printing' ? ' is-current' : order.status === 'done' ? ' is-done' : ''
                }`}
              >
                <span className="console-dot" />
                <div className="console-step-body">
                  <strong>Печать</strong>
                  <small>
                    {order.print_minutes ? `Оценка: ${formatDuration(order.print_minutes)}` : 'Время не рассчитано'}
                  </small>
                  {order.status === 'printing' ? (
                    <div className="console-action">
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={consoleBusy}
                        onClick={finishOrder}
                      >
                        <CheckIcon size={15} /> Завершить
                      </button>
                    </div>
                  ) : null}
                </div>
              </li>

              <li className={`console-step${order.status === 'done' ? ' is-current is-done' : ''}`}>
                <span className="console-dot" />
                <div className="console-step-body">
                  <strong>Готово</strong>
                  <small>Клиент забирает деталь в мастерской.</small>
                </div>
              </li>
            </ol>

            <div className="console-side">
              <label className="field">
                <span>Комментарий клиенту</span>
                <textarea
                  className="textarea"
                  rows={3}
                  maxLength={2000}
                  placeholder="Например: модель проверена, начну завтра утром"
                  value={consoleComment}
                  onChange={(event) => setConsoleComment(event.target.value)}
                />
              </label>
              <button
                type="button"
                className="btn btn-soft btn-sm btn-block"
                disabled={consoleBusy || !consoleComment.trim()}
                onClick={sendComment}
              >
                Сохранить комментарий
              </button>

              {declineOpen ? (
                <div className="decline-panel">
                  <label className="field">
                    <span>Причина отказа</span>
                    <select
                      className="select select-sm"
                      value={declineReason}
                      onChange={(event) => setDeclineReason(event.target.value)}
                    >
                      {(declineReasons.length
                        ? declineReasons
                        : Object.entries(DECLINE_FALLBACK).map(([code, label]) => ({ code, label }))
                      ).map((reason) => (
                        <option key={reason.code} value={reason.code}>
                          {reason.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="field">
                    <span>Комментарий</span>
                    <textarea
                      className="textarea"
                      rows={2}
                      maxLength={2000}
                      placeholder="Что именно не подошло"
                      value={declineComment}
                      onChange={(event) => setDeclineComment(event.target.value)}
                    />
                  </label>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm btn-block"
                    disabled={consoleBusy}
                    onClick={submitDecline}
                  >
                    Отправить отказ
                  </button>
                </div>
              ) : null}

              <ul className="console-facts">
                <li>
                  <WeightIcon size={15} /> {formatWeight(order.weight_g)} · {order.quantity} шт
                </li>
                <li>
                  <ClockIcon size={15} /> {formatDuration(order.print_minutes)}
                </li>
                <li>
                  <CoinsIcon size={15} /> {formatRub(order.price_rub)}
                </li>
                <li>
                  <FileIcon size={15} /> {order.files.length}{' '}
                  {plural(order.files.length, 'файл', 'файла', 'файлов')}
                </li>
                {order.multicolor ? (
                  <li>
                    <PaintIcon size={15} /> {order.color_map.length}{' '}
                    {plural(order.color_map.length, 'цвет', 'цвета', 'цветов')}
                  </li>
                ) : null}
              </ul>
            </div>
          </div>
        </section>
      ) : null}

      <div className="detail-layout">
        <div className="detail-main">
          {activeFile ? (
            <section className="card viewer-card">
              <div className="viewer-card-head">
                <div>
                  <h2>Модель</h2>
                  <span className="hint">Предпросмотр приложенного файла</span>
                </div>
                <span className="viewer-badge">{activeFile.ext.replace('.', '').toUpperCase()}</span>
              </div>
              {order.files.length > 1 ? (
                <div className="file-tabs">
                  {order.files.map((file) => (
                    <button
                      key={file.id}
                      type="button"
                      className={`file-tab${activeFile.id === file.id ? ' is-active' : ''}`}
                      onClick={() => setActiveFileId(file.id)}
                    >
                      {file.orig_filename}
                    </button>
                  ))}
                </div>
              ) : null}
              <Suspense
                fallback={
                  <div className="viewer-loading">
                    <span className="spinner" />
                    <span>Загружаем 3D-просмотрщик…</span>
                  </div>
                }
              >
                <ModelViewer file={activeFile} colorMap={viewerColorMap} hiddenParts={hiddenParts} />
              </Suspense>
            </section>
          ) : null}

          <section className="card files-card">
            <div className="section-head">
              <div>
                <h2>Файлы</h2>
                <p>Скачать можно в исходном формате или одним архивом.</p>
              </div>
              <a className="btn btn-soft btn-sm" href={ordersApi.archiveUrl(order.id)}>
                <DownloadIcon size={15} /> Всё в ZIP
              </a>
            </div>
            <div className="download-list">
              {order.files.map((file) => (
                <div className="download-row" key={file.id}>
                  <ModelThumb file={file} />
                  <div className="download-copy">
                    <strong>{file.orig_filename}</strong>
                    <span>
                      {materialLabel(file.material ?? order.material)} ·{' '}
                      {colorLabel(file.color ?? order.color)} · {file.quantity} шт. ·{' '}
                      {formatFileSize(file.size_bytes)} · {formatDimensions(file.bbox)}
                      {file.parts.length
                        ? ` · ${file.parts.length} ${plural(file.parts.length, 'деталь', 'детали', 'деталей')}`
                        : ''}
                    </span>
                  </div>
                  <a
                    className="btn btn-ghost btn-sm"
                    href={filesApi.contentUrl(file.id)}
                    download={file.orig_filename}
                  >
                    <DownloadIcon size={16} /> Скачать
                  </a>
                </div>
              ))}
            </div>
          </section>

          {order.comment ? (
            <section className="card comment-card">
              <h2>Комментарий к заявке</h2>
              <p>{order.comment}</p>
            </section>
          ) : null}

          {order.admin_note && !isAdmin ? (
            <section className="card comment-card admin-note-card">
              <h2>
                <InfoIcon size={18} /> Сообщение печатника
              </h2>
              <p>{order.admin_note}</p>
            </section>
          ) : null}

          <section className="card timeline-card">
            <div className="section-head">
              <div>
                <h2>История статусов</h2>
                <p>Кто и когда менял заявку.</p>
              </div>
            </div>
            <ol className="timeline">
              {order.events.map((event) => (
                <li key={event.id}>
                  <span className={`timeline-dot dot-${event.status}`} />
                  <div className="timeline-body">
                    <div className="timeline-top">
                      <strong>{statusLabel(event.status)}</strong>
                      <span>{formatDate(event.created_at, true)}</span>
                    </div>
                    {event.note ? <p>{event.note}</p> : null}
                    <span className="timeline-author">
                      {event.author?.full_name ?? 'Пользователь'}
                    </span>
                  </div>
                </li>
              ))}
            </ol>
          </section>
        </div>

        <aside className="detail-side">
          <section className="card spec-card">
            <div className="spec-head">
              <h2>Параметры</h2>
              <BillingBadge billing={order.billing} />
            </div>
            <dl className="spec-list">
              <div>
                <dt>Материал</dt>
                <dd>
                  {orderMaterials.length === 1
                    ? materialLabel(orderMaterials[0])
                    : orderMaterials.map((material) => materialLabel(material)).join(', ')}
                </dd>
              </div>
              <div>
                <dt>Цвет</dt>
                <dd>
                  {orderColors.length === 1
                    ? colorLabel(orderColors[0])
                    : orderColors.map((color) => colorLabel(color)).join(', ')}
                </dd>
              </div>
              <div>
                <dt>Качество</dt>
                <dd>{qualityLabel(order.quality)}</dd>
              </div>
              <div>
                <dt>Заполнение</dt>
                <dd>{order.infill_pct}%</dd>
              </div>
              <div>
                <dt>Количество</dt>
                <dd>{order.quantity} шт</dd>
              </div>
              <div>
                <dt>Вес</dt>
                <dd>{formatWeight(order.weight_g)}</dd>
              </div>
              <div>
                <dt>Время печати</dt>
                <dd>{formatDuration(order.print_minutes)}</dd>
              </div>
              <div>
                <dt>Дедлайн</dt>
                <dd>{order.deadline ? formatDate(order.deadline) : 'не указан'}</dd>
              </div>
              <div>
                <dt>Принтер</dt>
                <dd>{order.printer?.name ?? 'подберёт печатник'}</dd>
              </div>
              <div>
                <dt>Постобработка</dt>
                <dd>
                  {order.postprocessing.length
                    ? order.postprocessing
                        .map(
                          (code) =>
                            FALLBACK_CATALOG.postprocessing.find((item) => item.code === code)?.label ??
                            code,
                        )
                        .join(', ')
                    : 'нет'}
                </dd>
              </div>
            </dl>

            {order.color_map.length ? (
              <div className="order-colors">
                <span className="hint">Цвета модели</span>
                <ul className="order-color-list">
                  {order.color_map.map((item) => {
                    const file = order.files.find((row) => row.id === item.file_id)
                    const target = FALLBACK_CATALOG.colors.find((color) => color.code === item.color)
                    return (
                      <li key={`${item.file_id}-${item.hex}`}>
                        <span
                          className="order-color-dot"
                          style={{ background: item.hex }}
                          aria-hidden="true"
                        />
                        <span>{file ? fileColorName(file, item.hex) : item.hex}</span>
                        <span className="order-color-arrow" aria-hidden="true">
                          →
                        </span>
                        <span className="order-color-spool" aria-hidden="true">
                          <FilamentSpool color={target?.hex ?? '#8b929e'} size={18} />
                        </span>
                        <span>{colorLabel(item.color)}</span>
                      </li>
                    )
                  })}
                </ul>
              </div>
            ) : null}

            {order.spool ? (
              <div className="spool-note">
                <WeightIcon size={16} />
                <div>
                  <strong>Материал заказчика</strong>
                  <span>
                    Катушка #{order.spool.id} · {formatWeight(order.spool.weight_g)} · осталось{' '}
                    {formatWeight(order.spool.remaining_g)}
                  </span>
                </div>
              </div>
            ) : null}

            {order.decline_reason ? (
              <div className="decline-note">
                <AlertIcon size={16} />
                <div>
                  <strong>Причина отказа</strong>
                  <span>{DECLINE_FALLBACK[order.decline_reason] ?? order.decline_reason}</span>
                </div>
              </div>
            ) : null}

            <div className="payment-box">
              <div className="wallet-line">
                <span>
                  <CoinsIcon size={15} /> Стоимость
                </span>
                <b>{formatRub(order.price_rub)}</b>
              </div>
              <span className="hint">
                {order.billing === 'spool'
                  ? 'Пластик заказчика: оплачиваются работа и постобработка. Оплата напрямую печатнику.'
                  : 'Оплата напрямую печатнику после согласования. Платформа деньги не принимает.'}
              </span>
            </div>

            {isAdmin ? (
              <div className="order-owner-box">
                <span className="hint">Заказчик</span>
                <strong>{order.user.full_name}</strong>
                <span>{order.user.email ?? 'без email'}</span>
              </div>
            ) : null}
          </section>

          <section className="card summary-card">
            <h2>Как это будет</h2>
            <ul className="summary-list">
              <li>
                <PrinterIcon size={17} />
                <div>
                  <strong>Проверка и очередь</strong>
                  <span>Печатник проверит меш и размещение</span>
                </div>
              </li>
              <li>
                <ClockIcon size={17} />
                <div>
                  <strong>Срок</strong>
                  <span>{order.deadline ? `к ${formatDate(order.deadline)}` : 'зависит от загрузки'}</span>
                </div>
              </li>
              <li>
                <WeightIcon size={17} />
                <div>
                  <strong>Выдача</strong>
                  <span>Кафедра или колливинг ННГУ</span>
                </div>
              </li>
            </ul>
          </section>

          {isAdmin ? (
            <section className="card admin-order-card">
              <div className="section-head">
                <div>
                  <h2>
                    <ShieldIcon size={19} /> Оператор
                  </h2>
                  <p>Статус, принтер и комментарий для пользователя.</p>
                </div>
              </div>

              <div className="field">
                <label htmlFor="admin-status">Статус</label>
                <select
                  id="admin-status"
                  className="select"
                  value={statusDraft}
                  onChange={(event) => setStatusDraft(event.target.value as OrderStatus)}
                >
                  {STATUS_OPTIONS.map((status) => (
                    <option value={status} key={status}>
                      {statusLabel(status)}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label htmlFor="admin-printer">Принтер</label>
                <select
                  id="admin-printer"
                  className="select"
                  value={printerDraft ?? ''}
                  onChange={(event) =>
                    setPrinterDraft(event.target.value ? Number(event.target.value) : null)
                  }
                >
                  <option value="">Не назначен</option>
                  {printers.map((printer) => (
                    <option key={printer.id} value={printer.id}>
                      {printer.name} {printer.is_active ? '' : '· выкл'}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label htmlFor="admin-price">Стоимость, ₽</label>
                <input
                  id="admin-price"
                  className="input"
                  type="number"
                  min={0}
                  value={priceDraft}
                  onChange={(event) => setPriceDraft(event.target.value)}
                />
              </div>

              <div className="field">
                <label htmlFor="admin-note">Комментарий пользователю</label>
                <textarea
                  id="admin-note"
                  className="textarea"
                  rows={3}
                  maxLength={2000}
                  value={adminNote}
                  onChange={(event) => setAdminNote(event.target.value)}
                  placeholder="Например: модель проверена, печать начнём завтра"
                />
              </div>

              <button
                type="button"
                className="btn btn-primary btn-block"
                onClick={() => void saveAdmin()}
                disabled={saving}
              >
                {saving ? <span className="spinner spinner-light" /> : <CheckIcon size={17} />}
                Сохранить
              </button>

              {!terminal ? (
                <div className="admin-quick">
                  {order.status === 'new' ? (
                    <button
                      type="button"
                      className="btn btn-soft btn-sm"
                      disabled={saving}
                      onClick={() => void applyAdmin({ status: 'accepted' })}
                    >
                      Принять
                    </button>
                  ) : null}
                  {order.status === 'accepted' ? (
                    <button
                      type="button"
                      className="btn btn-soft btn-sm"
                      disabled={saving}
                      onClick={() => void applyAdmin({ status: 'printing' })}
                    >
                      В печать
                    </button>
                  ) : null}
                  {order.status === 'printing' ? (
                    <button
                      type="button"
                      className="btn btn-soft btn-sm"
                      disabled={saving}
                      onClick={() => void applyAdmin({ status: 'done' })}
                    >
                      Готово
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    disabled={saving}
                    onClick={() => void applyAdmin({ status: 'rejected' })}
                  >
                    Отклонить
                  </button>
                </div>
              ) : (
                <span className="hint">Заявка закрыта, статус можно изменить вручную выше.</span>
              )}
            </section>
          ) : null}
        </aside>
      </div>
    </div>
  )
}
