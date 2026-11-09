import { Suspense, lazy, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  assistantApi,
  filesApi,
  formatApiError,
  materialsApi,
  ordersApi,
  printersApi,
} from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import {
  formatDimensions,
  formatDuration,
  formatFileSize,
  formatWeight,
} from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import type {
  MaterialsCatalog,
  ModelFile,
  Printer,
  Quote,
} from '../../types'
import { FileDropzone } from '../../components/file-dropzone/FileDropzone'
import { LinkImport } from '../../components/file-dropzone/LinkImport'
import { PageHeader } from '../../components/ui/PageHeader'
import { ErrorBanner } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import {
  AlertIcon,
  CheckIcon,
  CoinsIcon,
  CubeIcon,
  FileIcon,
  InfoIcon,
  SparklesIcon,
  TrashIcon,
  WeightIcon,
  ClockIcon,
} from '../../components/ui/icons'

interface FormState {
  title: string
  material: string
  color: string
  quality: string
  infill_pct: number
  quantity: number
  postprocessing: string[]
  deadline: string
  comment: string
  printer_id: number | null
}

interface UploadTask {
  id: string
  name: string
  progress: number
  error?: string
}

const DEFAULT_FORM: FormState = {
  title: '',
  material: 'PLA',
  color: 'black',
  quality: 'standard',
  infill_pct: 15,
  quantity: 1,
  postprocessing: [],
  deadline: '',
  comment: '',
  printer_id: null,
}

const SMART_EXAMPLES = [
  'корпус для датчика, PETG, прочный, 2 шт',
  'шестерёнка 40 мм, PLA, мелкие детали, чёрная',
  'подставка под телефон, черновая печать',
]

const ModelViewer = lazy(() =>
  import('../../components/model-viewer/ModelViewer').then((module) => ({ default: module.ModelViewer })),
)

function todayISO(): string {
  return new Date().toISOString().slice(0, 10)
}

export function NewOrder() {
  const navigate = useNavigate()
  const { push } = useToast()
  const { me } = useAuth()

  const [catalog, setCatalog] = useState<MaterialsCatalog | null>(null)
  const [printers, setPrinters] = useState<Printer[]>([])
  const [files, setFiles] = useState<ModelFile[]>([])
  const [uploads, setUploads] = useState<UploadTask[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [restored, setRestored] = useState(false)

  const [form, setForm] = useState<FormState>(DEFAULT_FORM)
  const [quote, setQuote] = useState<Quote | null>(null)
  const [quoteLoading, setQuoteLoading] = useState(false)
  const [quoteError, setQuoteError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [advancedOpen, setAdvancedOpen] = useState(false)

  const [smartText, setSmartText] = useState('')
  const [smartLoading, setSmartLoading] = useState(false)
  const [smartNotes, setSmartNotes] = useState<string[]>([])
  const [smartSource, setSmartSource] = useState<string | null>(null)

  useEffect(() => {
    materialsApi
      .get()
      .then(setCatalog)
      .catch(() => setError('Не удалось загрузить каталог материалов — обновите страницу'))
    printersApi
      .list()
      .then(setPrinters)
      .catch(() => undefined)
    filesApi
      .staged()
      .then((rows) => {
        if (!rows.length) return
        setFiles((current) => {
          const known = new Set(current.map((file) => file.id))
          return [...current, ...rows.filter((file) => !known.has(file.id))]
        })
        setActiveId((current) => current ?? rows[0].id)
        setRestored(true)
      })
      .catch(() => undefined)
  }, [])

  const activeFile = useMemo(
    () => files.find((file) => file.id === activeId) ?? files[0] ?? null,
    [files, activeId],
  )

  const cat = catalog ?? FALLBACK_CATALOG

  const selectedMaterial = useMemo(
    () => cat.materials.find((material) => material.code === form.material),
    [catalog, form.material],
  )
  const selectedColor = useMemo(
    () => cat.colors.find((color) => color.code === form.color),
    [catalog, form.color],
  )
  const selectedQuality = useMemo(
    () => cat.qualities.find((quality) => quality.code === form.quality),
    [catalog, form.quality],
  )

  useEffect(() => {
    if (!files.length) {
      setQuote(null)
      return
    }
    let cancelled = false
    setQuoteLoading(true)
    setQuoteError('')
    const timer = window.setTimeout(() => {
      ordersApi
        .quote({
          file_ids: files.map((file) => file.id),
          material: form.material,
          color: form.color,
          quality: form.quality,
          infill_pct: form.infill_pct,
          quantity: form.quantity,
          postprocessing: form.postprocessing,
          printer_id: form.printer_id,
        })
        .then((data) => {
          if (cancelled) return
          setQuote(data)
          setQuoteLoading(false)
        })
        .catch((quoteFailure) => {
          if (cancelled) return
          setQuoteError(formatApiError(quoteFailure))
          setQuoteLoading(false)
        })
    }, 350)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [
    files,
    form.material,
    form.color,
    form.quality,
    form.infill_pct,
    form.quantity,
    form.postprocessing,
    form.printer_id,
  ])

  const update = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((current) => ({ ...current, [key]: value }))
  }

  const notifyUploadFailure = (taskId: string, file: File, failure: unknown) => {
    const message = formatApiError(failure)
    setUploads((current) =>
      current.map((task) => (task.id === taskId ? { ...task, error: message } : task)),
    )
    push(`«${file.name}»: ${message}`, 'error')
  }

  const uploadFiles = (incoming: File[]) => {
    incoming.forEach((file) => {
      const taskId =
        typeof crypto.randomUUID === 'function'
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(16).slice(2)}`
      setUploads((current) => [...current, { id: taskId, name: file.name, progress: 0 }])
      filesApi
        .upload(file, (progress) => {
          setUploads((current) =>
            current.map((task) => (task.id === taskId ? { ...task, progress } : task)),
          )
        })
        .then((record) => {
          setFiles((current) => [...current, record])
          setActiveId((current) => current ?? record.id)
          setForm((current) =>
            current.title.trim()
              ? current
              : { ...current, title: record.orig_filename.replace(/\.[^.]+$/, '') },
          )
          setUploads((current) => current.filter((task) => task.id !== taskId))
          if (record.parse_error) {
            push(`«${record.orig_filename}»: ${record.parse_error}`, 'info')
          } else {
            push(`«${record.orig_filename}» загружен`, 'success')
          }
        })
        .catch((failure) => notifyUploadFailure(taskId, file, failure))
    })
  }

  const removeFile = async (file: ModelFile) => {
    try {
      await filesApi.remove(file.id)
    } catch (failure) {
      push(formatApiError(failure), 'error')
      return
    }
    const nextFiles = files.filter((item) => item.id !== file.id)
    setFiles(nextFiles)
    if (activeId === file.id) setActiveId(nextFiles[0]?.id ?? null)
    push('Файл удалён', 'info')
  }

  const runSmart = async (textOverride?: string) => {
    const text = (textOverride ?? smartText).trim()
    if (!text) return
    setSmartText(text)
    setSmartLoading(true)
    setSmartNotes([])
    try {
      const result = await assistantApi.suggest(text, files.map((file) => file.orig_filename))
      const fields = result.fields
      setForm((current) => {
        const next = { ...current }
        if (fields.title) next.title = fields.title
        if (fields.comment) next.comment = fields.comment
        if (fields.material) next.material = fields.material
        if (fields.color) next.color = fields.color
        if (fields.quality) next.quality = fields.quality
        if (typeof fields.infill_pct === 'number') next.infill_pct = fields.infill_pct
        if (typeof fields.quantity === 'number') next.quantity = fields.quantity
        if (Array.isArray(fields.postprocessing)) next.postprocessing = fields.postprocessing
        if (fields.deadline) next.deadline = fields.deadline
        return next
      })
      setSmartSource(result.source)
      setSmartNotes(result.notes)
      push('Поля заполнены — проверьте расчёт', 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setSmartLoading(false)
    }
  }

  const submit = async (quick: boolean) => {
    setError('')
    if (!files.length) {
      setError('Сначала загрузите файл модели — STL, OBJ или 3MF')
      return
    }
    setSubmitting(true)
    const defaultTitle = files[0].orig_filename.replace(/\.[^.]+$/, '')
    const title = form.title.trim() || defaultTitle

    try {
      const order = quick
        ? await ordersApi.create({
            file_ids: files.map((file) => file.id),
            title,
            comment: form.comment.trim(),
            deadline: null,
            quick: true,
            material: 'PLA',
            color: 'black',
            quality: 'standard',
            infill_pct: 15,
            quantity: 1,
            postprocessing: [],
            printer_id: null,
          })
        : await ordersApi.create({
            file_ids: files.map((file) => file.id),
            title,
            comment: form.comment.trim(),
            deadline: form.deadline || null,
            quick: false,
            material: form.material,
            color: form.color,
            quality: form.quality,
            infill_pct: form.infill_pct,
            quantity: form.quantity,
            postprocessing: form.postprocessing,
            printer_id: form.printer_id,
          })
      push(`Заявка ${order.number} создана`, 'success')
      navigate(`/orders/${order.id}`, { state: { created: true } })
    } catch (failure) {
      setError(formatApiError(failure))
      push(formatApiError(failure), 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const priceView = (current: Quote) => {
    if (current.billing === 'quota') {
      return {
        value: '0 кр.',
        label: 'по подписке сотрудника',
        note: 'Спишется из бесплатных граммов PLA/PETG',
      }
    }
    if (current.billing === 'credits') {
      return {
        value: `${current.price_credits} кр.`,
        label: 'с баланса кредитов',
        note: `Баланс: ${current.balance_credits} кр.`,
      }
    }
    return {
      value: 'По согласованию',
      label: 'оператор подтвердит оплату',
      note: `Ориентир: ${current.price_credits} кр.`,
    }
  }

  return (
    <div className="page order-page">
      <PageHeader
        eyebrow="Новая заявка"
        title="Что напечатаем?"
        subtitle="Загрузите модель, проверьте её в 3D и отправьте заявку. Быстрый путь — одна кнопка."
        actions={
          me?.quota ? (
            <span className="head-chip">
              <WeightIcon size={16} /> Остаток подписки: {me.quota.remaining} г
            </span>
          ) : (
            <span className="head-chip">
              <CoinsIcon size={16} /> {me?.balance_credits ?? 0} кр.
            </span>
          )
        }
      />

      {error ? <ErrorBanner message={error} /> : null}

      <section className="smart-bar card">
        <div className="smart-bar-head">
          <span className="smart-icon">
            <SparklesIcon size={21} />
          </span>
          <div>
            <strong>Опишите задачу одной фразой</strong>
            <span>ИИ заполнит материал, цвет, количество и качество — останется проверить</span>
          </div>
          {smartSource ? (
            <span className="smart-source">{smartSource === 'llm' ? 'ИИ' : 'локальный разбор'}</span>
          ) : null}
        </div>
        <div className="smart-input-row">
          <input
            className="input"
            placeholder="Например: корпус для датчика из PETG, прочный, 2 штуки, чёрный"
            value={smartText}
            onChange={(event) => setSmartText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') void runSmart()
            }}
          />
          <button
            type="button"
            className="btn btn-dark"
            onClick={() => void runSmart()}
            disabled={smartLoading || !smartText.trim()}
          >
            {smartLoading ? <span className="spinner spinner-light" /> : <SparklesIcon size={17} />}
            Заполнить
          </button>
        </div>
        <div className="smart-examples">
          {SMART_EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              className="smart-example"
              onClick={() => void runSmart(example)}
              disabled={smartLoading}
            >
              {example}
            </button>
          ))}
        </div>
        {smartNotes.length ? (
          <ul className="smart-notes">
            {smartNotes.map((note) => (
              <li key={note}>
                <InfoIcon size={15} /> {note}
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      <div className="order-layout">
        <div className="order-main">
          <section className="card upload-card">
            <div className="section-head">
              <div>
                <h2>1. Модель</h2>
                <p>Файлы можно добавлять по одному или пачкой. Каждый проверим автоматически.</p>
              </div>
              <span className="step-chip">STL · OBJ · 3MF</span>
            </div>

            <FileDropzone
              onFiles={uploadFiles}
              onError={(message) => push(message, 'error')}
              disabled={submitting}
            />

            {uploads.length ? (
              <div className="upload-list">
                {uploads.map((task) => (
                  <div className="upload-row" key={task.id}>
                    <span className="file-ext">…</span>
                    <div className="upload-main">
                      <div className="upload-line">
                        <strong>{task.name}</strong>
                        <span>{task.error ? 'ошибка' : `${task.progress}%`}</span>
                      </div>
                      <div className="progress">
                        <span style={{ width: `${task.error ? 100 : task.progress}%` }} />
                      </div>
                      {task.error ? <small className="file-error">{task.error}</small> : null}
                    </div>
                    {task.error ? (
                      <button
                        type="button"
                        className="icon-btn"
                        title="Убрать"
                        onClick={() =>
                          setUploads((current) => current.filter((item) => item.id !== task.id))
                        }
                      >
                        <TrashIcon size={17} />
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : null}

            {files.length ? (
              <div className="file-list">
                {files.map((file) => (
                  <div
                    key={file.id}
                    className={`file-row${activeFile?.id === file.id ? ' is-active' : ''}`}
                    role="button"
                    tabIndex={0}
                    onClick={() => setActiveId(file.id)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') setActiveId(file.id)
                    }}
                  >
                    <span className="file-ext">{file.ext.replace('.', '').toUpperCase()}</span>
                    <span className="file-main">
                      <strong>{file.orig_filename}</strong>
                      <small>
                        {formatFileSize(file.size_bytes)} · {formatDimensions(file.bbox)}
                        {file.triangles ? ` · ${file.triangles.toLocaleString('ru-RU')} треуг.` : ''}
                      </small>
                      {file.parse_error ? <em className="file-error">{file.parse_error}</em> : null}
                    </span>
                    {activeFile?.id === file.id ? (
                      <span className="file-active-mark">
                        <CheckIcon size={16} />
                      </span>
                    ) : null}
                    <button
                      type="button"
                      className="icon-btn"
                      title="Удалить файл"
                      onClick={(event) => {
                        event.stopPropagation()
                        void removeFile(file)
                      }}
                    >
                      <TrashIcon size={17} />
                    </button>
                  </div>
                ))}
                {restored ? <p className="hint">Ранее загруженные файлы восстановлены автоматически.</p> : null}
              </div>
            ) : null}
          </section>

          {activeFile ? (
            <section className="card viewer-card">
              <div className="viewer-card-head">
                <div>
                  <h2>Предпросмотр</h2>
                  <span className="hint">Проверьте форму и габариты перед отправкой</span>
                </div>
                <span className="viewer-badge">{activeFile.ext.replace('.', '').toUpperCase()}</span>
              </div>
              {files.length > 1 ? (
                <div className="file-tabs">
                  {files.map((file) => (
                    <button
                      key={file.id}
                      type="button"
                      className={`file-tab${activeFile.id === file.id ? ' is-active' : ''}`}
                      onClick={() => setActiveId(file.id)}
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
                <ModelViewer file={activeFile} colorHex={selectedColor?.hex ?? '#8b929e'} />
              </Suspense>
            </section>
          ) : null}

          <LinkImport
            onImported={(file) => {
              setFiles((current) => [...current, file])
              setActiveId(file.id)
            }}
          />

          <section className="card details-card">
            <div className="section-head">
              <div>
                <h2>2. Параметры печати</h2>
                <p>Разумные значения уже выбраны — меняйте только то, что важно.</p>
              </div>
            </div>

            <div className="field">
              <label htmlFor="order-title">Название заявки</label>
              <input
                id="order-title"
                className="input"
                placeholder="Например: корпус датчика v2"
                value={form.title}
                maxLength={255}
                onChange={(event) => update('title', event.target.value)}
              />
            </div>

            <div className="field">
              <label>Материал</label>
              <div className="material-grid">
                {(cat.materials ?? []).map((material) => (
                  <button
                    key={material.code}
                    type="button"
                    className={`material-option${form.material === material.code ? ' is-selected' : ''}`}
                    onClick={() => update('material', material.code)}
                  >
                    <span className="material-top">
                      <strong>{material.label}</strong>
                      {material.quota ? <span className="material-badge">подписка</span> : null}
                    </span>
                    <span className="material-price">{material.price_per_g} кр/г</span>
                  </button>
                ))}
              </div>
              {selectedMaterial ? <p className="hint">{selectedMaterial.description}</p> : null}
            </div>

            <div className="field-row">
              <div className="field">
                <label>Цвет</label>
                <div className="swatch-row">
                  {(cat.colors ?? []).map((color) => (
                    <button
                      key={color.code}
                      type="button"
                      className={`swatch${form.color === color.code ? ' is-selected' : ''}`}
                      style={{ background: color.hex }}
                      title={color.label}
                      aria-label={color.label}
                      onClick={() => update('color', color.code)}
                    />
                  ))}
                </div>
                <span className="hint">{selectedColor?.label ?? 'Чёрный'}</span>
              </div>

              <div className="field field-quantity">
                <label>Количество</label>
                <div className="stepper">
                  <button
                    type="button"
                    onClick={() => update('quantity', Math.max(1, form.quantity - 1))}
                    aria-label="Меньше"
                  >
                    −
                  </button>
                  <span>{form.quantity}</span>
                  <button
                    type="button"
                    onClick={() => update('quantity', Math.min(50, form.quantity + 1))}
                    aria-label="Больше"
                  >
                    +
                  </button>
                </div>
              </div>
            </div>

            <div className="field">
              <label>Качество</label>
              <div className="segmented">
                {(cat.qualities ?? []).map((quality) => (
                  <button
                    key={quality.code}
                    type="button"
                    className={`segment${form.quality === quality.code ? ' is-selected' : ''}`}
                    onClick={() => update('quality', quality.code)}
                  >
                    <strong>{quality.label}</strong>
                    <small>{quality.layer_mm} мм</small>
                  </button>
                ))}
              </div>
              {selectedQuality ? <p className="hint">{selectedQuality.description}</p> : null}
            </div>

            <div className="field">
              <div className="field-label-row">
                <label htmlFor="infill">Заполнение</label>
                <span className="field-value">{form.infill_pct}%</span>
              </div>
              <input
                id="infill"
                className="range"
                type="range"
                min={5}
                max={100}
                step={5}
                value={form.infill_pct}
                onChange={(event) => update('infill_pct', Number(event.target.value))}
              />
              <div className="preset-row">
                {[10, 15, 25, 40].map((value) => (
                  <button
                    key={value}
                    type="button"
                    className={`preset${form.infill_pct === value ? ' is-active' : ''}`}
                    onClick={() => update('infill_pct', value)}
                  >
                    {value === 10 ? 'Декор' : value === 15 ? 'Обычно' : value === 25 ? 'Прочно' : 'Максимум'} · {value}%
                  </button>
                ))}
              </div>
            </div>

            <button
              type="button"
              className="advanced-toggle"
              onClick={() => setAdvancedOpen((value) => !value)}
              aria-expanded={advancedOpen}
            >
              {advancedOpen ? 'Свернуть дополнительные настройки' : 'Дополнительные настройки'}
              <span>{advancedOpen ? '−' : '+'}</span>
            </button>

            {advancedOpen ? (
              <div className="advanced-panel">
                <div className="field-row">
                  <div className="field">
                    <label htmlFor="printer">Принтер</label>
                    <select
                      id="printer"
                      className="select"
                      value={form.printer_id ?? ''}
                      onChange={(event) =>
                        update('printer_id', event.target.value ? Number(event.target.value) : null)
                      }
                    >
                      <option value="">Любой подходящий</option>
                      {printers.map((printer) => (
                        <option key={printer.id} value={printer.id}>
                          {printer.name} · {printer.build_x}×{printer.build_y}×{printer.build_z} мм
                          {printer.materials.includes(form.material) ? '' : ` · нет ${form.material}`}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="deadline">Нужно к дате</label>
                    <input
                      id="deadline"
                      className="input"
                      type="date"
                      min={todayISO()}
                      value={form.deadline}
                      onChange={(event) => update('deadline', event.target.value)}
                    />
                  </div>
                </div>

                <div className="field">
                  <label>Постобработка</label>
                  <div className="check-grid">
                    {(cat.postprocessing ?? []).map((item) => {
                      const checked = form.postprocessing.includes(item.code)
                      return (
                        <label key={item.code} className={`check-card${checked ? ' is-selected' : ''}`}>
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              update(
                                'postprocessing',
                                checked
                                  ? form.postprocessing.filter((code) => code !== item.code)
                                  : [...form.postprocessing, item.code],
                              )
                            }
                          />
                          <span className="check-copy">
                            <strong>{item.label}</strong>
                            <small>{item.description}</small>
                          </span>
                          <span className="check-price">
                            {item.price ? `+${item.price} кр.` : 'бесплатно'}
                          </span>
                        </label>
                      )
                    })}
                  </div>
                </div>

                <div className="field">
                  <label htmlFor="comment">Комментарий оператору</label>
                  <textarea
                    id="comment"
                    className="textarea"
                    rows={3}
                    maxLength={4000}
                    placeholder="Назначение детали, важные размеры, пожелания по прочности"
                    value={form.comment}
                    onChange={(event) => update('comment', event.target.value)}
                  />
                </div>
              </div>
            ) : null}
          </section>
        </div>

        <aside className="order-side">
          <section className="card quote-card">
            <div className="quote-head">
              <h2>Расчёт</h2>
              {quoteLoading ? <span className="spinner" /> : null}
            </div>

            {quoteError ? <ErrorBanner message={quoteError} /> : null}

            {!files.length ? (
              <div className="quote-empty">
                <CubeIcon size={28} />
                <strong>Добавьте модель</strong>
                <span>Вес и стоимость появятся сразу после загрузки файла.</span>
              </div>
            ) : quote ? (
              <>
                <div className={`quote-price quote-${quote.billing}`}>
                  <span className="quote-price-value">{priceView(quote).value}</span>
                  <span className="quote-price-label">{priceView(quote).label}</span>
                  <span className="quote-price-note">{priceView(quote).note}</span>
                </div>

                <div className="quote-metrics">
                  <div>
                    <span>
                      <WeightIcon size={15} /> Вес
                    </span>
                    <strong>{formatWeight(quote.weight_g)}</strong>
                  </div>
                  <div>
                    <span>
                      <ClockIcon size={15} /> Печать
                    </span>
                    <strong>{formatDuration(quote.print_minutes)}</strong>
                  </div>
                  <div>
                    <span>
                      <FileIcon size={15} /> Файлы
                    </span>
                    <strong>{quote.files_count}</strong>
                  </div>
                </div>

                {quote.quota ? (
                  <div className="quota-block">
                    <div className="wallet-line">
                      <span>Подписка сотрудника</span>
                      <b>
                        {quote.quota.remaining} / {quote.quota.total} г
                      </b>
                    </div>
                    <div className="meter">
                      <span
                        style={{
                          width: `${Math.min(100, (quote.quota.used / quote.quota.total) * 100)}%`,
                        }}
                      />
                    </div>
                    <span className="hint">
                      Бесплатно до {quote.quota.total} г PLA/PETG в месяц. Осталось {quote.quota.remaining} г.
                    </span>
                  </div>
                ) : null}

                {quote.warnings.length ? (
                  <ul className="warnings">
                    {quote.warnings.map((warning) => (
                      <li key={warning}>
                        <AlertIcon size={15} />
                        <span>{warning}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}

                <button
                  type="button"
                  className="btn btn-primary btn-block btn-lg"
                  onClick={() => void submit(false)}
                  disabled={submitting || quoteLoading || !quote.can_place}
                >
                  {submitting ? <span className="spinner spinner-light" /> : <CheckIcon size={18} />}
                  Оформить заявку
                </button>
                <p className="quote-note">
                  Итоговый вес и срок подтвердит оператор после проверки модели. Оплата — после согласования.
                </p>
              </>
            ) : (
              <div className="quote-empty">
                <span className="spinner" />
                <span>Считаем стоимость…</span>
              </div>
            )}
          </section>

          <section className="card quick-card">
            <span className="quick-icon">
              <SparklesIcon size={20} />
            </span>
            <h3>Быстрый заказ</h3>
            <p>PLA · стандарт · 1 шт · чёрный. Один клик — и заявка у оператора.</p>
            <button
              type="button"
              className="btn btn-dark btn-block"
              onClick={() => void submit(true)}
              disabled={submitting || !files.length}
            >
              Оформить за 1 клик
            </button>
            <span className="hint">Детали можно уточнить в комментарии</span>
          </section>

          <section className="card steps-card">
            <h3>Что дальше</h3>
            <ol className="mini-steps">
              <li>
                <span>1</span>
                <div>
                  <strong>Оператор проверит модель</strong>
                  <small>Объём, поддержки, размещение на столе</small>
                </div>
              </li>
              <li>
                <span>2</span>
                <div>
                  <strong>Заявка встанет в очередь</strong>
                  <small>Срок зависит от принтера и загрузки</small>
                </div>
              </li>
              <li>
                <span>3</span>
                <div>
                  <strong>Заберёте готовую деталь</strong>
                  <small>Кафедра или колливинг ННГУ</small>
                </div>
              </li>
            </ol>
          </section>
        </aside>
      </div>

      {files.length ? (
        <div className="mobile-order-bar">
          <div className="mobile-order-price">
            <strong>{quote ? priceView(quote).value : '…'}</strong>
            <span>
              {quote
                ? `${formatWeight(quote.weight_g)} · ${formatDuration(quote.print_minutes)}`
                : 'Считаем стоимость'}
            </span>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void submit(false)}
            disabled={submitting || quoteLoading || !quote?.can_place}
          >
            {submitting ? <span className="spinner spinner-light" /> : <CheckIcon size={17} />}
            Оформить
          </button>
        </div>
      ) : null}
    </div>
  )
}
