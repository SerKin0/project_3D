import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { filesApi, formatApiError, materialsApi, ordersApi, printersApi, spoolsApi } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import {
  formatDimensions,
  formatDuration,
  formatFileSize,
  formatNumber,
  formatRub,
  formatWeight,
  plural,
} from '../../data/labels'
import { FALLBACK_CATALOG } from '../../data/materials'
import { printerFit, printerSizeLabel } from '../../data/printers'
import type {
  ColorMapping,
  ColorOption,
  MaterialsCatalog,
  ModelFile,
  PaletteColor,
  Printer,
  PrinterFit,
  Quote,
  Spool,
} from '../../types'
import { FileDropzone } from '../../components/file-dropzone/FileDropzone'
import { FilamentSpool } from '../../components/ui/FilamentSpool'
import { ModelThumb } from '../../components/model-viewer/ModelThumb'
import {
  THUMBNAIL_BACKFILL_BYTES,
  THUMBNAIL_MAX_SOURCE_BYTES,
  THUMBNAIL_MAX_TRIANGLES,
} from '../../components/model-viewer/thumbnailLimits'
import { ErrorBanner } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import {
  AlertIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckIcon,
  CoinsIcon,
  CubeIcon,
  DropperIcon,
  FileIcon,
  FlexIcon,
  PaintIcon,
  PrinterIcon,
  SearchIcon,
  ShieldIcon,
  SlidersIcon,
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
  postprocessing: string[]
  deadline: string
  comment: string
  printer_id: number | null
  spool_id: number | null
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
  infill_pct: 10,
  postprocessing: [],
  deadline: '',
  comment: '',
  printer_id: null,
  spool_id: null,
}

const STOCK_LABELS: Record<string, string> = {
  in_stock: 'в наличии',
  low: 'мало',
  out: 'нет на складе',
}

type PurposeCode = 'decorative' | 'durable' | 'flexible' | 'custom'

interface PurposePreset {
  code: Exclude<PurposeCode, 'custom'>
  label: string
  material: string
  infill_pct: number
  quality: string
  examples: string
  icon: ReactNode
}

const PURPOSE_PRESETS: PurposePreset[] = [
  {
    code: 'decorative',
    label: 'Декоративная',
    material: 'PLA',
    infill_pct: 10,
    quality: 'standard',
    examples: 'макеты, статуэтки, корпуса без нагрузки',
    icon: <SparklesIcon size={22} />,
  },
  {
    code: 'durable',
    label: 'Прочная',
    material: 'PETG',
    infill_pct: 40,
    quality: 'standard',
    examples: 'кронштейны, шестерни, несущие детали',
    icon: <ShieldIcon size={22} />,
  },
  {
    code: 'flexible',
    label: 'Гибкая',
    material: 'TPU',
    infill_pct: 15,
    quality: 'standard',
    examples: 'уплотнения, демпферы, чехлы',
    icon: <FlexIcon size={22} />,
  },
]

type Step = 1 | 2 | 3

const STEP_LABELS: { code: Step; label: string; hint?: string }[] = [
  { code: 1, label: 'Модели' },
  { code: 2, label: 'Настройки', hint: 'необязательно' },
  { code: 3, label: 'Подтверждение' },
]

const ModelViewer = lazy(() =>
  import('../../components/model-viewer/ModelViewer').then((module) => ({ default: module.ModelViewer })),
)

function todayISO(): string {
  return new Date().toISOString().slice(0, 10)
}

async function fetchModelBuffer(fileId: number): Promise<ArrayBuffer> {
  const response = await fetch(filesApi.contentUrl(fileId), { credentials: 'include' })
  if (!response.ok) throw new Error('Не удалось скачать модель')
  return response.arrayBuffer()
}

function normalizeHex(hex: string): string {
  return hex.trim().toLowerCase()
}

function parseHexColor(hex: string): [number, number, number] | null {
  const value = hex.trim().replace('#', '')
  if (value.length !== 6) return null
  const number = Number.parseInt(value, 16)
  if (Number.isNaN(number)) return null
  return [(number >> 16) & 255, (number >> 8) & 255, number & 255]
}

function nearestColorCode(hex: string, options: ColorOption[]): string {
  const source = parseHexColor(hex)
  if (!source || !options.length) return options[0]?.code ?? 'black'
  let best = options[0]
  let bestDistance = Infinity
  for (const option of options) {
    const target = parseHexColor(option.hex)
    if (!target) continue
    const distance =
      (source[0] - target[0]) ** 2 + (source[1] - target[1]) ** 2 + (source[2] - target[2]) ** 2
    if (distance < bestDistance) {
      bestDistance = distance
      best = option
    }
  }
  return best.code
}

export function NewOrder() {
  const navigate = useNavigate()
  const { push } = useToast()
  const { me } = useAuth()

  const [catalog, setCatalog] = useState<MaterialsCatalog | null>(null)
  const [printers, setPrinters] = useState<Printer[]>([])
  const [spools, setSpools] = useState<Spool[]>([])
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
  const [purpose, setPurpose] = useState<PurposeCode>('decorative')
  const [printerQuery, setPrinterQuery] = useState('')
  const [step, setStep] = useState<Step>(1)
  const [quantities, setQuantities] = useState<Record<number, number>>({})
  const [colorMap, setColorMap] = useState<Record<number, Record<string, string>>>({})
  const [activeSource, setActiveSource] = useState<{ fileId: number; hex: string } | null>(null)
  const [pickMode, setPickMode] = useState(false)

  const previewQueue = useRef<Promise<void>>(Promise.resolve())
  const previewRequested = useRef<Set<number>>(new Set())

  /**
   * Превью рисуем в браузере тем же стартовым ракурсом, что и просмотрщик,
   * и отправляем готовый PNG на сервер. Очередь последовательная: не плодим
   * WebGL-контексты и не грузим CPU пачкой моделей.
   */
  const queueThumbnail = (record: ModelFile, source: Blob | (() => Promise<ArrayBuffer>)) => {
    if (record.has_preview) return
    if (record.size_bytes > THUMBNAIL_MAX_SOURCE_BYTES) return
    if ((record.triangles ?? 0) > THUMBNAIL_MAX_TRIANGLES) return
    if (previewRequested.current.has(record.id)) return
    previewRequested.current.add(record.id)

    previewQueue.current = previewQueue.current
      .then(async () => {
        const buffer = source instanceof Blob ? await source.arrayBuffer() : await source()
        const { renderModelThumbnail } = await import(
          '../../components/model-viewer/modelThumbnail'
        )
        const png = await renderModelThumbnail(buffer, record.ext)
        if (!png) return
        await filesApi.uploadPreview(record.id, png)
        setFiles((current) =>
          current.map((item) =>
            item.id === record.id ? { ...item, has_preview: true } : item,
          ),
        )
      })
      .catch(() => undefined)
  }

  useEffect(() => {
    materialsApi
      .get()
      .then(setCatalog)
      .catch(() => setError('Не удалось загрузить каталог материалов. Обновите страницу'))
    printersApi.list().then(setPrinters).catch(() => undefined)
    spoolsApi.mine().then(setSpools).catch(() => undefined)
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
        rows.forEach((row) => {
          if (row.size_bytes > THUMBNAIL_BACKFILL_BYTES) return
          queueThumbnail(row, () => fetchModelBuffer(row.id))
        })
      })
      .catch(() => undefined)
    // queueThumbnail работает через refs и setState — пересоздавать эффект не нужно.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const activeFile = useMemo(
    () => files.find((file) => file.id === activeId) ?? files[0] ?? null,
    [files, activeId],
  )

  const cat = catalog ?? FALLBACK_CATALOG
  const catalogReady = catalog !== null

  const selectedMaterial = useMemo(
    () => cat.materials.find((material) => material.code === form.material),
    [cat, form.material],
  )
  const colorOptions = useMemo(() => {
    const shared = form.spool_id ? null : cat.palettes?.[form.material]
    return shared?.length ? shared : cat.colors ?? []
  }, [cat, form.material, form.spool_id])
  const selectedColor = useMemo(
    () =>
      colorOptions.find((color) => color.code === form.color) ??
      cat.colors.find((color) => color.code === form.color),
    [colorOptions, cat.colors, form.color],
  )
  const selectedQuality = useMemo(
    () => cat.qualities.find((quality) => quality.code === form.quality),
    [cat, form.quality],
  )

  const multicolorFiles = useMemo(() => files.filter((file) => file.multicolor), [files])

  useEffect(() => {
    if (!colorOptions.length) return
    setColorMap((current) => {
      let changed = false
      const next: Record<number, Record<string, string>> = { ...current }
      for (const key of Object.keys(next)) {
        if (!files.some((file) => file.id === Number(key))) {
          delete next[Number(key)]
          changed = true
        }
      }
      for (const file of multicolorFiles) {
        const previous = current[file.id] ?? {}
        const mapping: Record<string, string> = {}
        const sourceKeys = (file.colors ?? []).map((color) => normalizeHex(color.hex))
        for (const hex of sourceKeys) {
          const existing = previous[hex]
          if (existing && colorOptions.some((option) => option.code === existing)) {
            mapping[hex] = existing
          } else {
            mapping[hex] = nearestColorCode(hex, colorOptions)
            changed = true
          }
        }
        const previousKeys = Object.keys(previous)
        if (
          previousKeys.length !== sourceKeys.length ||
          previousKeys.some((key) => !sourceKeys.includes(key))
        ) {
          changed = true
        }
        next[file.id] = mapping
      }
      return changed ? next : current
    })
  }, [multicolorFiles, colorOptions, files])

  const colorPayload = useMemo<ColorMapping[]>(() => {
    if (form.spool_id) return []
    const rows: ColorMapping[] = []
    for (const file of multicolorFiles) {
      const mapping = colorMap[file.id]
      if (!mapping) continue
      for (const [hex, color] of Object.entries(mapping)) {
        rows.push({ file_id: file.id, hex, color })
      }
    }
    return rows
  }, [colorMap, form.spool_id, multicolorFiles])

  const viewerColorMap = useMemo(() => {
    if (!activeFile) return {}
    const mapping = colorMap[activeFile.id] ?? {}
    const result: Record<string, string> = {}
    for (const color of activeFile.colors ?? []) {
      const hex = normalizeHex(color.hex)
      const code = mapping[hex] ?? nearestColorCode(hex, colorOptions)
      const option =
        colorOptions.find((item) => item.code === code) ??
        cat.colors.find((item) => item.code === code)
      if (option) result[hex] = normalizeHex(option.hex)
    }
    return result
  }, [activeFile, colorMap, colorOptions, cat.colors])

  const activeSourceHex =
    activeFile && activeSource?.fileId === activeFile.id ? activeSource.hex : null

  useEffect(() => {
    if (!colorPayload.length) return
    const code = colorPayload[0].color
    setForm((current) => (current.color === code ? current : { ...current, color: code }))
  }, [colorPayload])

  useEffect(() => {
    if (!activeFile || !activeFile.multicolor) {
      setActiveSource(null)
      setPickMode(false)
      return
    }
    setActiveSource((current) => (current?.fileId === activeFile.id ? current : null))
    setPickMode(false)
  }, [activeFile?.id, activeFile?.multicolor])

  const handlePickColor = useCallback(
    (hex: string) => {
      if (!activeFile) return
      setActiveSource({ fileId: activeFile.id, hex: normalizeHex(hex) })
      setPickMode(false)
    },
    [activeFile],
  )

  const togglePickMode = useCallback(() => setPickMode((value) => !value), [])

  const updateColorMapping = (fileId: number, hex: string, color: string) => {
    setColorMap((current) => ({
      ...current,
      [fileId]: { ...(current[fileId] ?? {}), [hex]: color },
    }))
  }

  useEffect(() => {
    if (!colorOptions.length) return
    if (!colorOptions.some((color) => color.code === form.color)) {
      setForm((current) => ({ ...current, color: colorOptions[0].code }))
    }
  }, [colorOptions, form.color])

  const availableSpools = useMemo(
    () => spools.filter((spool) => spool.mode === 'print' && spool.status === 'accepted' && spool.remaining_g > 0),
    [spools],
  )
  const compatibleSpools = useMemo(
    () => availableSpools.filter((spool) => spool.material === form.material),
    [availableSpools, form.material],
  )
  const selectedSpool = useMemo(
    () => availableSpools.find((spool) => spool.id === form.spool_id) ?? null,
    [availableSpools, form.spool_id],
  )

  useEffect(() => {
    if (form.spool_id && !compatibleSpools.some((spool) => spool.id === form.spool_id)) {
      setForm((current) => ({ ...current, spool_id: null }))
    }
  }, [compatibleSpools, form.spool_id])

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
          quantity: 1,
          quantities: files.map((file) => quantities[file.id] ?? 1),
          postprocessing: form.postprocessing,
          printer_id: form.printer_id,
          spool_id: form.spool_id,
          color_map: colorPayload,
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
    quantities,
    form.postprocessing,
    form.printer_id,
    form.spool_id,
    colorPayload,
  ])

  const fitById = useMemo(() => {
    const map = new Map<number, PrinterFit>()
    if (quote?.printer_fits?.length) {
      for (const fit of quote.printer_fits) map.set(fit.id, fit)
    } else {
      for (const printer of printers) {
        const local = printerFit(printer, files, form.material)
        map.set(printer.id, {
          id: printer.id,
          fits: local.fits,
          material_ok: local.materialOk,
          reasons: local.reasons,
        })
      }
    }
    return map
  }, [quote, printers, files, form.material])

  useEffect(() => {
    if (form.printer_id == null) return
    const fit = fitById.get(form.printer_id)
    if (fit && !fit.fits) {
      setForm((current) => ({ ...current, printer_id: null }))
    }
  }, [fitById, form.printer_id])

  const filteredPrinters = useMemo(() => {
    const query = printerQuery.trim().toLowerCase()
    if (!query) return printers
    return printers.filter((printer) =>
      [
        printer.name,
        printer.owner_name,
        printer.notes,
        ...printer.materials.map(
          (code) => FALLBACK_CATALOG.materials.find((item) => item.code === code)?.label ?? code,
        ),
      ]
        .join(' ')
        .toLowerCase()
        .includes(query),
    )
  }, [printers, printerQuery])

  const fittingCount = printers.filter((printer) => fitById.get(printer.id)?.fits).length

  const fileQuantity = (fileId: number) => quantities[fileId] ?? 1
  const totalQuantity = files.reduce((sum, file) => sum + fileQuantity(file.id), 0)

  const update = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    if (key === 'material') {
      const materialCode = String(value)
      const options = cat.palettes?.[materialCode]?.length
        ? cat.palettes[materialCode]
        : cat.colors
      setForm((current) => ({
        ...current,
        material: materialCode,
        color: options.some((color) => color.code === current.color)
          ? current.color
          : options[0]?.code ?? current.color,
      }))
      setPurpose('custom')
      return
    }
    setForm((current) => ({ ...current, [key]: value }))
    if (key === 'infill_pct') {
      setPurpose('custom')
    }
  }

  const selectPurpose = (code: Exclude<PurposeCode, 'custom'>) => {
    const preset = PURPOSE_PRESETS.find((item) => item.code === code)
    if (!preset) return
    setForm((current) => ({
      ...current,
      material: preset.material,
      infill_pct: preset.infill_pct,
      quality: preset.quality,
    }))
    setPurpose(code)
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
          setQuantities((current) => ({ ...current, [record.id]: current[record.id] ?? 1 }))
          setActiveId((current) => current ?? record.id)
          setForm((current) =>
            current.title.trim()
              ? current
              : { ...current, title: record.orig_filename.replace(/\.[^.]+$/, '') },
          )
          setUploads((current) => current.filter((task) => task.id !== taskId))
          queueThumbnail(record, file)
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
    setQuantities((current) => {
      const next = { ...current }
      delete next[file.id]
      return next
    })
    if (activeId === file.id) setActiveId(nextFiles[0]?.id ?? null)
    push('Файл удалён', 'info')
  }

  const submit = async () => {
    setError('')
    if (!files.length) {
      setError('Сначала загрузите файл модели: STL, OBJ или 3MF')
      setStep(1)
      return
    }
    setSubmitting(true)
    const defaultTitle = files[0].orig_filename.replace(/\.[^.]+$/, '')
    const title = form.title.trim() || defaultTitle

    try {
      const order = await ordersApi.create({
        file_ids: files.map((file) => file.id),
        title,
        comment: form.comment.trim(),
        deadline: form.deadline || null,
        quick: false,
        material: form.material,
        color: form.color,
        quality: form.quality,
        infill_pct: form.infill_pct,
        quantity: 1,
        quantities: files.map((file) => quantities[file.id] ?? 1),
        postprocessing: form.postprocessing,
        printer_id: form.printer_id,
        spool_id: form.spool_id,
        color_map: colorPayload,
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
    if (current.billing === 'spool') {
      return {
        value: formatRub(current.price_rub),
        secondary: '',
        label: 'работа; пластик заказчика',
        note: 'Оплата работы напрямую печатнику',
      }
    }
    return {
      value: formatRub(current.price_rub),
      secondary: '',
      label: 'оплата напрямую печатнику',
      note: 'Итоговую цену подтвердит печатник',
    }
  }

  const goToStep = (next: Step) => {
    if (next !== 1 && !files.length) {
      setError('Сначала загрузите файл модели: STL, OBJ или 3MF')
      setStep(1)
      return
    }
    setError('')
    setStep(next)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const postLabel = (code: string) =>
    cat.postprocessing.find((item) => item.code === code)?.label ?? code

  const billingNote = quote
    ? quote.billing === 'spool'
      ? 'Пластик заказчика: оплачивается работа и постобработка'
      : 'Оплата напрямую печатнику после согласования'
    : ''

  const canSubmit = !submitting && !quoteLoading && Boolean(quote?.can_place) && !quoteError

  return (
    <div className="page order-page">
      {error ? <ErrorBanner message={error} /> : null}

      <ol className="wizard-steps">
        {STEP_LABELS.map((item) => (
          <li key={item.code}>
            <button
              type="button"
              className={`wizard-step${step === item.code ? ' is-active' : ''}${
                step > item.code ? ' is-done' : ''
              }`}
              onClick={() => goToStep(item.code)}
              aria-current={step === item.code ? 'step' : undefined}
            >
              <span className="wizard-step-num">
                {step > item.code ? <CheckIcon size={14} /> : item.code}
              </span>
              <span className="wizard-step-copy">
                <strong>{item.label}</strong>
                {item.hint ? <small>{item.hint}</small> : null}
              </span>
            </button>
          </li>
        ))}
      </ol>

      {step === 1 ? (
        <div className="step1-layout">
          <div className="step1-visual">
            {activeFile ? (
              <>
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
                  <ModelViewer
                    file={activeFile}
                    colorHex={selectedColor?.hex ?? '#8b929e'}
                    colorMap={activeFile.multicolor ? viewerColorMap : undefined}
                    pickMode={activeFile.multicolor && pickMode}
                    activeColor={activeFile.multicolor ? activeSourceHex : null}
                    onPickColor={activeFile.multicolor ? handlePickColor : undefined}
                    onTogglePickMode={activeFile.multicolor ? togglePickMode : undefined}
                    className={activeFile.multicolor ? 'viewer-multicolor' : ''}
                    showHint={false}
                  />
                </Suspense>
              </section>
              {activeFile.multicolor ? (
                <section className="card color-map-card">
                  <div className="section-head">
                    <div>
                      <h2>Цвета модели</h2>
                      <p>
                        В файле {activeFile.colors.length}{' '}
                        {plural(activeFile.colors.length, 'цвет', 'цвета', 'цветов')}. Назначьте пластик
                        каждому или найдите цвет на модели.
                      </p>
                    </div>
                    <PaintIcon size={22} />
                  </div>

                  {form.spool_id ? (
                    <p className="hint">
                      Своя катушка: печать одним цветом, раскладка по цветам не передаётся.
                    </p>
                  ) : (
                    <>
                      <div className="color-map-list">
                        {activeFile.colors.map((color) => {
                          const hex = normalizeHex(color.hex)
                          const code =
                            colorMap[activeFile.id]?.[hex] ?? nearestColorCode(hex, colorOptions)
                          const target = colorOptions.find((item) => item.code === code)
                          const grams =
                            quote?.weight_g && files.length === 1 ? quote.weight_g * color.share : null
                          const isActive = activeSourceHex === hex
                          return (
                            <div
                              key={hex}
                              className={`color-map-row${isActive ? ' is-active' : ''}`}
                            >
                              <div className="color-map-source">
                                <span
                                  className="color-map-dot"
                                  style={{ background: color.hex }}
                                  aria-hidden="true"
                                />
                                <span className="color-map-name">
                                  <strong>{color.name || color.hex.toUpperCase()}</strong>
                                  <small>
                                    {Math.round(color.share * 100)}% модели
                                    {grams ? ` · ~${formatWeight(grams)}` : ''}
                                  </small>
                                </span>
                              </div>
                              <div className="color-map-target">
                                <label className="color-map-select">
                                  <span className="sr-only">
                                    Пластик для цвета {color.name || color.hex}
                                  </span>
                                  <select
                                    className="select select-sm"
                                    value={code}
                                    onChange={(event) =>
                                      updateColorMapping(activeFile.id, hex, event.target.value)
                                    }
                                  >
                                    {colorOptions.map((item) => (
                                      <option key={item.code} value={item.code}>
                                        {item.label}
                                      </option>
                                    ))}
                                  </select>
                                </label>
                                <span className="color-map-target-dot" aria-hidden="true">
                                  <FilamentSpool color={target?.hex ?? '#8b929e'} size={22} />
                                </span>
                                <button
                                  type="button"
                                  className={`icon-btn${isActive && pickMode ? ' is-active' : ''}`}
                                  onClick={() => {
                                    setActiveSource({ fileId: activeFile.id, hex })
                                    setPickMode(true)
                                  }}
                                  title="Найти этот цвет на модели"
                                  aria-label={`Найти цвет ${color.name || color.hex} на модели`}
                                >
                                  <DropperIcon size={16} />
                                </button>
                              </div>
                            </div>
                          )
                        })}
                      </div>
                      <p className="hint">
                        {pickMode
                          ? 'Кликните по детали в модели, чтобы выбрать её цвет.'
                          : 'Пипетка на строке включает выбор цвета кликом по модели.'}
                      </p>
                    </>
                  )}
                </section>
              ) : null}
            </>
            ) : (
              <section className="card viewer-card viewer-empty">
                <CubeIcon size={38} />
                <strong>Здесь появится предпросмотр</strong>
                <span>Загрузите модель справа, покажем её в 3D.</span>
              </section>
            )}
          </div>

          <aside className="step1-params">
            <section className="card upload-card">
              <div className="section-head">
                <div>
                  <h2>1. Модели</h2>
                  <p>Добавьте один или несколько файлов: каждый проверим автоматически.</p>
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
                    >
                      <button
                        type="button"
                        className="file-select"
                        aria-pressed={activeFile?.id === file.id}
                        onClick={() => setActiveId(file.id)}
                      >
                        <ModelThumb file={file} />
                        <span className="file-main">
                          <strong>{file.orig_filename}</strong>
                          <small>
                            {formatFileSize(file.size_bytes)} · {formatDimensions(file.bbox)}
                            {file.triangles ? ` · ${file.triangles.toLocaleString('ru-RU')} треуг.` : ''}
                            {file.multicolor
                              ? ` · ${file.colors.length} ${plural(file.colors.length, 'цвет', 'цвета', 'цветов')}`
                              : ''}
                          </small>
                          {file.parse_error ? <em className="file-error">{file.parse_error}</em> : null}
                        </span>
                      </button>
                      {activeFile?.id === file.id ? (
                        <span className="file-active-mark">
                          <CheckIcon size={16} />
                        </span>
                      ) : null}
                      <div className="stepper file-qty" title="Количество копий">
                        <button
                          type="button"
                          onClick={(event) => {
                            event.stopPropagation()
                            setQuantities((current) => ({
                              ...current,
                              [file.id]: Math.max(1, (current[file.id] ?? 1) - 1),
                            }))
                          }}
                          aria-label="Меньше копий"
                        >
                          −
                        </button>
                        <span>{fileQuantity(file.id)}</span>
                        <button
                          type="button"
                          onClick={(event) => {
                            event.stopPropagation()
                            setQuantities((current) => ({
                              ...current,
                              [file.id]: Math.min(50, (current[file.id] ?? 1) + 1),
                            }))
                          }}
                          aria-label="Больше копий"
                        >
                          +
                        </button>
                      </div>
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
                  {restored ? (
                    <p className="hint">Ранее загруженные файлы восстановлены автоматически.</p>
                  ) : null}
                </div>
              ) : null}
            </section>

            <section className="card purpose-card">
              <div className="section-head">
                <div>
                  <h2>2. Параметры печати</h2>
                  <p>Пластик и заполнение подберутся автоматически.</p>
                </div>
              </div>

              <div className="purpose-grid">
                {PURPOSE_PRESETS.map((item) => (
                  <button
                    key={item.code}
                    type="button"
                    className={`purpose-option${purpose === item.code ? ' is-selected' : ''}`}
                    title={item.examples}
                    onClick={() => selectPurpose(item.code)}
                  >
                    <span className="purpose-icon">{item.icon}</span>
                    <span className="purpose-copy">
                      <strong>{item.label}</strong>
                      <small>
                        {item.material} · {item.infill_pct}%
                      </small>
                    </span>
                  </button>
                ))}
              </div>

              <div className="purpose-summary">
                {purpose === 'custom' ? (
                  <span className="purpose-summary-custom">
                    <SlidersIcon size={15} /> Параметры настроены вручную
                  </span>
                ) : (
                  <>
                    <b>{selectedMaterial?.label ?? form.material}</b>
                    <span>· {form.infill_pct}%</span>
                    <span>· {selectedQuality?.label.toLowerCase() ?? 'стандарт'}</span>
                    <span>· {selectedColor?.label.toLowerCase() ?? 'чёрный'}</span>
                  </>
                )}
              </div>
            </section>
          </aside>
        </div>
      ) : null}

      {step === 2 ? (
        <div className="step2-column">
          <section className="card details-card">
            <div className="section-head">
              <div>
                <h2>3. Точные настройки</h2>
                <p>Можно оставить как есть: значения уже подобраны по назначению.</p>
              </div>
              <span className="step-chip">необязательно</span>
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
                    className={`material-option${form.material === material.code ? ' is-selected' : ''}${
                      catalogReady && !material.in_stock ? ' is-out' : ''
                    }`}
                    onClick={() => update('material', material.code)}
                  >
                    <span className="material-top">
                      <strong>{material.label}</strong>
                      <span className={`material-stock stock-${material.stock_status}`}>
                        {catalogReady ? STOCK_LABELS[material.stock_status] : 'нет данных'}
                      </span>
                    </span>
                    <span className="material-vendor">{material.vendor}</span>
                    <span className="material-price">
                      {formatRub(material.price_per_kg_rub)}/кг ·{' '}
                      {catalogReady ? `${formatNumber(material.stock_g)} г` : 'остаток не загружен'}
                    </span>
                  </button>
                ))}
              </div>
              {selectedMaterial ? (
                <div className="material-detail">
                  <p>{selectedMaterial.description}</p>
                  <div className="material-params">
                    <span>
                      Производитель <b>{selectedMaterial.vendor}</b>
                    </span>
                    <span>
                      Сопло <b>{selectedMaterial.nozzle_temp_c ?? 'нет'}°C</b>
                    </span>
                    <span>
                      Стол <b>{selectedMaterial.bed_temp_c ?? 'нет'}°C</b>
                    </span>
                    <span>
                      Камера <b>{selectedMaterial.chamber_required ? 'нужна' : 'не нужна'}</b>
                    </span>
                    <span>
                      Сушка <b>{selectedMaterial.drying}</b>
                    </span>
                  </div>
                </div>
              ) : null}
            </div>

            <div className="field-row">
              <div className="field">
                <div className="field-label-row">
                  <label>Цвет</label>
                  {!form.spool_id && cat.palettes?.[form.material]?.length ? (
                    <span className="field-value">
                      {cat.palettes[form.material].length} в наличии
                    </span>
                  ) : null}
                </div>
                <div className="swatch-row">
                  {colorOptions.map((color) => (
                    <button
                      key={color.code}
                      type="button"
                      className={`spool-swatch${form.color === color.code ? ' is-selected' : ''}`}
                      title={
                        (color as PaletteColor).printers > 1
                          ? `${color.label} · у ${(color as PaletteColor).printers} печатников`
                          : color.label
                      }
                      aria-label={color.label}
                      aria-pressed={form.color === color.code}
                      onClick={() => update('color', color.code)}
                    >
                      <FilamentSpool color={color.hex} size={34} />
                    </button>
                  ))}
                </div>
                <span className="hint">
                  {selectedColor?.label ?? 'не выбран'} ·{' '}
                  {form.spool_id
                    ? 'своя катушка: цвет может быть любым'
                    : cat.palettes?.[form.material]?.length
                      ? 'палитра мастерской'
                      : 'стандартная палитра: печатники ещё не заполнили цвета'}
                </span>
                {multicolorFiles.length ? (
                  <span className="hint">
                    Для многоцветной модели основной цвет берётся из раскладки на шаге «Модели».
                  </span>
                ) : null}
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
                        {item.price_rub ? `+${formatRub(item.price_rub)}` : 'бесплатно'}
                      </span>
                    </label>
                  )
                })}
              </div>
            </div>

            <div className="field">
              <label htmlFor="comment">Комментарий печатнику</label>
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
          </section>

          <section className="card printer-picker-card">
            <div className="section-head">
              <div>
                <h2>4. Принтер</h2>
                <p>
                  Подходит {fittingCount} из {printers.length}. Слишком большие модели не предлагаются,
                  причина видна на карточке.
                </p>
              </div>
              <PrinterIcon size={22} />
            </div>

            <div className="search-box printer-search">
              <SearchIcon size={17} />
              <input
                className="input"
                placeholder="Поиск по названию, владельцу или материалу"
                value={printerQuery}
                onChange={(event) => setPrinterQuery(event.target.value)}
              />
            </div>

            <div className="printer-choice-grid">
              <button
                type="button"
                className={`printer-choice${form.printer_id === null ? ' is-selected' : ''}`}
                onClick={() => update('printer_id', null)}
              >
                <span className="printer-choice-icon">
                  <PrinterIcon size={18} />
                </span>
                <span className="printer-choice-copy">
                  <strong>Любой подходящий</strong>
                  <small>Мастерская выберет сама</small>
                </span>
              </button>

              {filteredPrinters.map((printer) => {
                const fit = fitById.get(printer.id)
                const fits = fit?.fits ?? true
                const reasons = fit?.reasons ?? []
                return (
                  <button
                    key={printer.id}
                    type="button"
                    className={`printer-choice${form.printer_id === printer.id ? ' is-selected' : ''}${
                      fits ? '' : ' is-disabled'
                    }`}
                    disabled={!fits}
                    title={fits ? printer.notes || 'Подходит для этой модели' : reasons.join('; ')}
                    onClick={() => update('printer_id', printer.id)}
                  >
                    <span className="printer-choice-icon">
                      <PrinterIcon size={18} />
                    </span>
                    <span className="printer-choice-copy">
                      <strong>{printer.name}</strong>
                      <small>
                        {printerSizeLabel(printer)} · {printer.owner_name || 'без владельца'}
                      </small>
                      <span className="printer-choice-materials">
                        {printer.materials.map((code) => (
                          <span key={code}>{code}</span>
                        ))}
                      </span>
                      {!fits ? (
                        <span className="printer-reason">
                          <AlertIcon size={13} /> {reasons[0] ?? 'не подходит по размерам'}
                        </span>
                      ) : (
                        <span className="printer-fit-ok">
                          <CheckIcon size={13} /> подходит
                        </span>
                      )}
                    </span>
                  </button>
                )
              })}
            </div>

            {filteredPrinters.length === 0 ? (
              <p className="hint">По запросу ничего не найдено. Очистите поиск.</p>
            ) : null}

            {selectedSpool ? (
              <p className="hint">
                Для катушки заказчика выбран принтер:{' '}
                {printers.find((printer) => printer.id === form.printer_id)?.name ?? 'любой подходящий'}.
              </p>
            ) : null}
          </section>

          {availableSpools.length ? (
            <section className="card spool-card">
              <div className="section-head">
                <div>
                  <h2>5. Материал заказчика</h2>
                  <p>
                    Если вы передали катушку мастерской, пластик не оплачивается: платите только за
                    работу и постобработку.
                  </p>
                </div>
                <WeightIcon size={22} />
              </div>

              <div className="spool-switch">
                <button
                  type="button"
                  className={`spool-option${form.spool_id === null ? ' is-selected' : ''}`}
                  onClick={() => update('spool_id', null)}
                >
                  <CoinsIcon size={17} />
                  <span>
                    <strong>Пластик мастерской</strong>
                    <small>Материал войдёт в стоимость</small>
                  </span>
                </button>
                <button
                  type="button"
                  className={`spool-option${form.spool_id !== null ? ' is-selected' : ''}`}
                  disabled={compatibleSpools.length === 0}
                  onClick={() => {
                    if (compatibleSpools[0]) update('spool_id', compatibleSpools[0].id)
                  }}
                >
                  <WeightIcon size={17} />
                  <span>
                    <strong>Своя катушка</strong>
                    <small>
                      {compatibleSpools.length
                        ? `${compatibleSpools.length} подходящих`
                        : `нет катушек ${form.material}`}
                    </small>
                  </span>
                </button>
              </div>

              {form.spool_id !== null ? (
                <div className="field">
                  <label htmlFor="spool">Катушка</label>
                  <select
                    id="spool"
                    className="select"
                    value={form.spool_id ?? ''}
                    onChange={(event) =>
                      update('spool_id', event.target.value ? Number(event.target.value) : null)
                    }
                  >
                    {compatibleSpools.map((spool) => (
                      <option key={spool.id} value={spool.id}>
                        {spool.material} · осталось {formatNumber(spool.remaining_g)} г из {spool.weight_g} г
                      </option>
                    ))}
                  </select>
                  {selectedSpool ? (
                    <span className="hint">
                      Катушка #{selectedSpool.id} принята мастерской ·{' '}
                      {formatNumber(selectedSpool.remaining_g)} г доступно
                    </span>
                  ) : null}
                  {compatibleSpools.length === 0 ? (
                    <span className="hint">
                      Для {selectedMaterial?.label ?? form.material} нет принятых катушек. Передайте
                      катушку в <Link to="/profile">профиле</Link>.
                    </span>
                  ) : null}
                </div>
              ) : null}
            </section>
          ) : (
            <section className="card spool-card spool-promo">
              <WeightIcon size={24} />
              <div>
                <h2>Есть своя катушка?</h2>
                <p>
                  Передайте её мастерской: пластик не будет входить в стоимость печати, а при сдаче
                  зачислим его стоимость по цене за килограмм.
                </p>
              </div>
              <Link to="/profile" className="btn btn-soft btn-sm">
                Добавить катушку
              </Link>
            </section>
          )}
        </div>
      ) : null}

      {step === 3 ? (
        <div className="order-layout">
          <div className="order-main">
            <section className="card confirm-card">
              <div className="section-head">
                <div>
                  <h2>Подтверждение</h2>
                  <p>Проверьте детали перед отправкой. Чек можно распечатать.</p>
                </div>
                <CheckIcon size={22} />
              </div>

              <div className="receipt" id="order-receipt">
                <div className="receipt-head">
                  <div>
                    <span className="receipt-org">3D-печать · ННГУ</span>
                    <h3>Предварительный чек заказа</h3>
                  </div>
                  <div className="receipt-meta">
                    <span>{new Date().toLocaleDateString('ru-RU')}</span>
                    <span>{me?.user.full_name ?? 'Заказчик'}</span>
                  </div>
                </div>

                <table className="receipt-models">
                  <thead>
                    <tr>
                      <th>№</th>
                      <th>Модель</th>
                      <th>Кол-во</th>
                      <th>Габариты</th>
                      <th>Размер файла</th>
                    </tr>
                  </thead>
                  <tbody>
                    {files.map((file, index) => (
                      <tr key={file.id}>
                        <td>{index + 1}</td>
                        <td>
                          <b>{file.orig_filename}</b>
                          <small>
                            {file.ext.replace('.', '').toUpperCase()}
                            {file.triangles ? ` · ${file.triangles.toLocaleString('ru-RU')} треуг.` : ''}
                          </small>
                        </td>
                        <td>{fileQuantity(file.id)}</td>
                        <td>{formatDimensions(file.bbox)}</td>
                        <td>{formatFileSize(file.size_bytes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div className="receipt-params">
                  <div>
                    <span>Материал</span>
                    <b>{selectedMaterial?.label ?? form.material}</b>
                  </div>
                  <div>
                    <span>Цвет</span>
                    <b className="receipt-color">
                      <FilamentSpool color={selectedColor?.hex ?? '#8b929e'} size={20} />
                      {selectedColor?.label ?? form.color}
                    </b>
                  </div>
                  {colorPayload.length > 1 ? (
                    <div>
                      <span>Цвета 3MF</span>
                      <b>
                        {colorPayload.length}{' '}
                        {plural(colorPayload.length, 'цвет', 'цвета', 'цветов')}
                      </b>
                    </div>
                  ) : null}
                  <div>
                    <span>Качество</span>
                    <b>{selectedQuality?.label ?? form.quality}</b>
                  </div>
                  <div>
                    <span>Заполнение</span>
                    <b>{form.infill_pct}%</b>
                  </div>
                  <div>
                    <span>Всего копий</span>
                    <b>{totalQuantity} шт.</b>
                  </div>
                  {form.postprocessing.length ? (
                    <div>
                      <span>Постобработка</span>
                      <b>{form.postprocessing.map(postLabel).join(', ')}</b>
                    </div>
                  ) : null}
                  {form.deadline ? (
                    <div>
                      <span>Срок</span>
                      <b>{new Date(form.deadline).toLocaleDateString('ru-RU')}</b>
                    </div>
                  ) : null}
                </div>

                {quote?.breakdown.length ? (
                  <table className="receipt-breakdown">
                    <tbody>
                      {quote.breakdown.map((item) => (
                        <tr key={item.label}>
                          <td>{item.label}</td>
                          <td>{formatRub(item.rub)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : null}

                <div className="receipt-total">
                  <span>{billingNote}</span>
                  <b>{quote ? formatRub(quote.price_rub) : 'нет расчёта'}</b>
                </div>

                {quote && (quote.weight_g != null || quote.print_minutes != null) ? (
                  <div className="receipt-estimate">
                    Вес ≈ {formatWeight(quote.weight_g)} · печать ≈ {formatDuration(quote.print_minutes)}
                  </div>
                ) : null}

                <p className="receipt-foot">
                  Номер заявки будет присвоен после отправки. Итоговый вес и срок подтвердит печатник
                  после проверки модели.
                </p>
              </div>

              <div className="confirm-actions">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => window.print()}
                  disabled={!files.length}
                >
                  <PrinterIcon size={17} /> Распечатать чек
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-lg"
                  onClick={() => void submit()}
                  disabled={!canSubmit}
                >
                  {submitting ? <span className="spinner spinner-light" /> : <CheckIcon size={18} />}
                  Отправить заявку
                </button>
              </div>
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
                    <span className="quote-price-secondary">{priceView(quote).secondary}</span>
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

                  {quote.breakdown.length ? (
                    <ul className="quote-breakdown">
                      {quote.breakdown.map((item) => (
                        <li key={item.label}>
                          <span>{item.label}</span>
                          <b>{formatRub(item.rub)}</b>
                        </li>
                      ))}
                    </ul>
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
                </>
              ) : (
                <div className="quote-empty">
                  <span className="spinner" />
                  <span>Считаем стоимость…</span>
                </div>
              )}
            </section>

            <section className="card steps-card">
              <h3>Что дальше</h3>
              <ol className="mini-steps">
                <li>
                  <span>1</span>
                  <div>
                    <strong>Печатник проверит модель</strong>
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
      ) : null}

      <div className="order-bar">
        <div className="order-bar-price">
          {files.length ? (
            <>
              <small>Оценка</small>
              <strong>{quote ? formatRub(quote.price_rub) : quoteLoading ? '…' : 'нет расчёта'}</strong>
            </>
          ) : (
            <small>Загрузите модель, чтобы увидеть цену</small>
          )}
        </div>
        <div className="order-bar-actions">
          {step === 1 ? (
            <>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => goToStep(2)}
                disabled={!files.length}
              >
                Настройки
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => goToStep(3)}
                disabled={!files.length}
              >
                Далее
                <ArrowRightIcon size={17} />
              </button>
            </>
          ) : null}
          {step === 2 ? (
            <>
              <button type="button" className="btn btn-ghost" onClick={() => goToStep(1)}>
                <ArrowLeftIcon size={17} /> Назад
              </button>
              <button type="button" className="btn btn-primary" onClick={() => goToStep(3)}>
                Далее
                <ArrowRightIcon size={17} />
              </button>
            </>
          ) : null}
          {step === 3 ? (
            <>
              <button type="button" className="btn btn-ghost" onClick={() => goToStep(2)}>
                <ArrowLeftIcon size={17} /> Назад
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void submit()}
                disabled={!canSubmit}
              >
                {submitting ? <span className="spinner spinner-light" /> : <CheckIcon size={17} />}
                Оформить
              </button>
            </>
          ) : null}
        </div>
      </div>
    </div>
  )
}
