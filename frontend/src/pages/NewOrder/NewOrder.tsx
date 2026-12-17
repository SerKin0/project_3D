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
import { FALLBACK_CATALOG, availablePalette } from '../../data/materials'
import { printerFit, printerSizeLabel } from '../../data/printers'
import type {
  ColorOption,
  FileMaterialInput,
  FilePartInput,
  FileSettingsInput,
  MaterialsCatalog,
  ModelFile,
  Printer,
  PrinterFit,
  Quote,
  Spool,
} from '../../types'
import { FileDropzone } from '../../components/file-dropzone/FileDropzone'
import { DeadlineCalendar } from '../../components/order/DeadlineCalendar'
import { MaterialPicker } from '../../components/order/MaterialPicker'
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
  PrinterIcon,
  SearchIcon,
  ShieldIcon,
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

interface FileSettings {
  quality: string
  infill_pct: number
  postprocessing: string[]
}

interface UploadTask {
  id: string
  name: string
  progress: number
  error?: string
}

const DEFAULT_FILE_SETTINGS: FileSettings = {
  quality: 'standard',
  infill_pct: 10,
  postprocessing: [],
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

type ModelType = 'decorative' | 'durable' | 'flexible'

interface ModelTypePreset {
  code: ModelType
  label: string
  material: string
  icon: ReactNode
}

const MODEL_TYPES: ModelTypePreset[] = [
  {
    code: 'decorative',
    label: 'Декоративный',
    material: 'PLA',
    icon: <SparklesIcon size={15} />,
  },
  {
    code: 'durable',
    label: 'Прочный',
    material: 'PETG',
    icon: <ShieldIcon size={15} />,
  },
  {
    code: 'flexible',
    label: 'Гибкий',
    material: 'TPU',
    icon: <FlexIcon size={15} />,
  },
]

function typeForMaterial(material: string): ModelType {
  if (material === 'PETG' || material === 'ASA') return 'durable'
  if (material === 'TPU') return 'flexible'
  return 'decorative'
}

function daysUntil(deadline: string): number | null {
  if (!deadline) return null
  const target = new Date(`${deadline}T00:00:00`)
  if (Number.isNaN(target.getTime())) return null
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return Math.ceil((target.getTime() - today.getTime()) / 86_400_000)
}

type Step = 1 | 2 | 3

const STEP_LABELS: { code: Step; label: string; hint?: string }[] = [
  { code: 1, label: 'Модели' },
  { code: 2, label: 'Параметры', hint: 'необязательно' },
  { code: 3, label: 'Подтверждение' },
]

const ModelViewer = lazy(() =>
  import('../../components/model-viewer/ModelViewer').then((module) => ({ default: module.ModelViewer })),
)

async function fetchModelBuffer(fileId: number): Promise<ArrayBuffer> {
  const response = await fetch(filesApi.contentUrl(fileId), { credentials: 'include' })
  if (!response.ok) throw new Error('Не удалось скачать модель')
  return response.arrayBuffer()
}

function materialLabel(catalog: MaterialsCatalog, code: string): string {
  return catalog.materials.find((item) => item.code === code)?.label ?? code
}

function colorLabelOf(catalog: MaterialsCatalog, code: string): string {
  return catalog.colors.find((item) => item.code === code)?.label ?? code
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
  const [fileMaterials, setFileMaterials] = useState<
    Record<number, { material: string; color: string }>
  >({})
  const [fileSettings, setFileSettings] = useState<Record<number, FileSettings>>({})
  const [excludedParts, setExcludedParts] = useState<Record<number, Record<string, boolean>>>({})
  const [pickerFileId, setPickerFileId] = useState<number | null>(null)
  const [duplicatingId, setDuplicatingId] = useState<number | null>(null)
  const [quote, setQuote] = useState<Quote | null>(null)
  const [quoteLoading, setQuoteLoading] = useState(false)
  const [quoteError, setQuoteError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [printerQuery, setPrinterQuery] = useState('')
  const [step, setStep] = useState<Step>(1)
  const [quantities, setQuantities] = useState<Record<number, number>>({})
  const [showFileColors, setShowFileColors] = useState<Record<number, boolean>>({})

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
  const pickerFile = useMemo(
    () => files.find((file) => file.id === pickerFileId) ?? null,
    [files, pickerFileId],
  )

  const cat = catalog ?? FALLBACK_CATALOG

  const paletteFor = useCallback(
    (material: string) => {
      const shared = cat.palettes?.[material]
      if (shared?.length) return shared
      return availablePalette(cat, material)
    },
    [cat],
  )

  const defaultAssignment = useCallback(
    (file: ModelFile) => {
      const material = file.material && paletteFor(file.material).length ? file.material : 'PLA'
      const palette = paletteFor(material)
      const color =
        file.color && palette.some((item) => item.code === file.color)
          ? file.color
          : (palette[0]?.code ?? 'black')
      return { material, color }
    },
    [paletteFor],
  )

  const assignmentFor = useCallback(
    (file: ModelFile) => fileMaterials[file.id] ?? defaultAssignment(file),
    [fileMaterials, defaultAssignment],
  )

  const filePalettes = useMemo(() => {
    const result: Record<number, ColorOption[]> = {}
    for (const file of files) result[file.id] = paletteFor(assignmentFor(file).material)
    return result
  }, [files, assignmentFor, paletteFor])

  const activeAssignment = activeFile ? assignmentFor(activeFile) : null

  const colorHexFor = useCallback(
    (assignment: { material: string; color: string } | null) => {
      if (!assignment) return '#8b929e'
      return (
        paletteFor(assignment.material).find((color) => color.code === assignment.color)?.hex ??
        '#8b929e'
      )
    },
    [paletteFor],
  )

  const selectedPrinter = useMemo(
    () => printers.find((printer) => printer.id === form.printer_id) ?? null,
    [printers, form.printer_id],
  )
  const deadlineDays = daysUntil(form.deadline)

  useEffect(() => {
    if (!files.length) return
    setFileMaterials((current) => {
      let changed = false
      const next = { ...current }
      for (const file of files) {
        if (next[file.id]) continue
        next[file.id] = defaultAssignment(file)
        changed = true
      }
      for (const key of Object.keys(next)) {
        if (!files.some((file) => file.id === Number(key))) {
          delete next[Number(key)]
          changed = true
        }
      }
      return changed ? next : current
    })
  }, [files, defaultAssignment])

  useEffect(() => {
    setFileSettings((current) => {
      let changed = false
      const next = { ...current }
      for (const file of files) {
        if (!next[file.id]) {
          next[file.id] = { ...DEFAULT_FILE_SETTINGS, postprocessing: [] }
          changed = true
        }
      }
      for (const key of Object.keys(next)) {
        if (!files.some((file) => file.id === Number(key))) {
          delete next[Number(key)]
          changed = true
        }
      }
      return changed ? next : current
    })
  }, [files])

  const settingsFor = useCallback(
    (fileId: number): FileSettings => fileSettings[fileId] ?? DEFAULT_FILE_SETTINGS,
    [fileSettings],
  )

  const updateFileSettings = (fileId: number, patch: Partial<FileSettings>) => {
    setFileSettings((current) => ({
      ...current,
      [fileId]: {
        ...(current[fileId] ?? DEFAULT_FILE_SETTINGS),
        ...patch,
      },
    }))
  }

  const toggleFilePostprocessing = (fileId: number, code: string) => {
    const current = settingsFor(fileId).postprocessing
    updateFileSettings(fileId, {
      postprocessing: current.includes(code)
        ? current.filter((item) => item !== code)
        : [...current, code],
    })
  }

  const availableSpools = useMemo(
    () => spools.filter((spool) => spool.mode === 'print' && spool.status === 'accepted' && spool.remaining_g > 0),
    [spools],
  )
  const orderMaterials = useMemo(
    () => [...new Set(files.map((file) => assignmentFor(file).material))],
    [files, assignmentFor],
  )
  const orderSpools = useMemo(() => {
    const seen = new Set<string>()
    const result: { material: string; color: string }[] = []
    for (const file of files) {
      const assignment = assignmentFor(file)
      const key = `${assignment.material}:${assignment.color}`
      if (seen.has(key)) continue
      seen.add(key)
      result.push(assignment)
    }
    return result
  }, [files, assignmentFor])
  const singleMaterial = orderMaterials.length === 1 ? orderMaterials[0] : null
  const compatibleSpools = useMemo(
    () => (singleMaterial ? availableSpools.filter((spool) => spool.material === singleMaterial) : []),
    [availableSpools, singleMaterial],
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

  const fileMaterialsPayload = useMemo<FileMaterialInput[]>(
    () =>
      files.map((file) => ({
        file_id: file.id,
        ...assignmentFor(file),
      })),
    [files, assignmentFor],
  )

  const fileSettingsPayload = useMemo<FileSettingsInput[]>(
    () =>
      files.map((file) => ({
        file_id: file.id,
        ...(fileSettings[file.id] ?? DEFAULT_FILE_SETTINGS),
      })),
    [files, fileSettings],
  )

  const filePartsPayload = useMemo<FilePartInput[]>(() => {
    const rows: FilePartInput[] = []
    for (const file of files) {
      if (!file.parts?.length) continue
      const assignment = assignmentFor(file)
      const excluded = excludedParts[file.id] ?? {}
      const quantity = quantities[file.id] ?? 1
      for (const part of file.parts) {
        rows.push({
          file_id: file.id,
          part_id: part.id,
          material: assignment.material,
          color: assignment.color,
          quantity,
          enabled: !excluded[part.id],
        })
      }
    }
    return rows
  }, [files, assignmentFor, excludedParts, quantities])

  const primaryAssignment = useMemo(
    () => (files[0] ? assignmentFor(files[0]) : { material: 'PLA', color: 'black' }),
    [files, assignmentFor],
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
          material: primaryAssignment.material,
          color: primaryAssignment.color,
          quality: form.quality,
          infill_pct: form.infill_pct,
          quantity: 1,
          quantities: files.map((file) => quantities[file.id] ?? 1),
          postprocessing: form.postprocessing,
          printer_id: form.printer_id,
          spool_id: form.spool_id,
          file_materials: fileMaterialsPayload,
          file_settings: fileSettingsPayload,
          file_parts: filePartsPayload,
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
    primaryAssignment,
    form.quality,
    form.infill_pct,
    quantities,
    form.postprocessing,
    form.printer_id,
    form.spool_id,
    fileMaterialsPayload,
    fileSettingsPayload,
    filePartsPayload,
  ])

  const fitById = useMemo(() => {
    const map = new Map<number, PrinterFit>()
    if (quote?.printer_fits?.length) {
      for (const fit of quote.printer_fits) map.set(fit.id, fit)
    } else {
      for (const printer of printers) {
        const local = printerFit(printer, files, orderMaterials)
        map.set(printer.id, {
          id: printer.id,
          fits: local.fits,
          material_ok: local.materialOk,
          reasons: local.reasons,
        })
      }
    }
    return map
  }, [quote, printers, files, orderMaterials])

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
    setForm((current) => ({ ...current, [key]: value }))
  }

  const assignFile = (fileId: number, material: string, color: string) => {
    setFileMaterials((current) => ({
      ...current,
      [fileId]: { material, color },
    }))
  }

  const setFileType = (fileId: number, type: ModelType) => {
    const preset = MODEL_TYPES.find((item) => item.code === type)
    if (!preset) return
    const palette = paletteFor(preset.material)
    assignFile(fileId, preset.material, palette[0]?.code ?? 'black')
  }

  const togglePart = (fileId: number, partId: string) => {
    setExcludedParts((current) => ({
      ...current,
      [fileId]: {
        ...(current[fileId] ?? {}),
        [partId]: !(current[fileId]?.[partId] ?? false),
      },
    }))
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

  const duplicateFile = async (file: ModelFile) => {
    setDuplicatingId(file.id)
    try {
      const copy = await filesApi.duplicate(file.id)
      const assignment = assignmentFor(file)
      const settings = settingsFor(file.id)
      setFiles((current) => [...current, copy])
      setQuantities((current) => ({ ...current, [copy.id]: current[file.id] ?? 1 }))
      setFileMaterials((current) => ({ ...current, [copy.id]: { ...assignment } }))
      setFileSettings((current) => ({
        ...current,
        [copy.id]: { ...settings, postprocessing: [...settings.postprocessing] },
      }))
      setExcludedParts((current) =>
        current[file.id]
          ? { ...current, [copy.id]: { ...current[file.id] } }
          : current,
      )
      setShowFileColors((current) =>
        current[file.id] ? { ...current, [copy.id]: current[file.id] } : current,
      )
      setActiveId(copy.id)
      push(`Файл «${copy.orig_filename}» продублирован`, 'success')
    } catch (failure) {
      push(formatApiError(failure), 'error')
    } finally {
      setDuplicatingId(null)
    }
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
        material: primaryAssignment.material,
        color: primaryAssignment.color,
        quality: form.quality,
        infill_pct: form.infill_pct,
        quantity: 1,
        quantities: files.map((file) => quantities[file.id] ?? 1),
        postprocessing: form.postprocessing,
        printer_id: form.printer_id,
        spool_id: form.spool_id,
        file_materials: fileMaterialsPayload,
        file_settings: fileSettingsPayload,
        file_parts: filePartsPayload,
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

  const hasPrintableSelection = files.every(
    (file) => !file.parts.length || file.parts.some((part) => !excludedParts[file.id]?.[part.id]),
  )
  const canSubmit = !submitting && !quoteLoading && Boolean(quote?.can_place) && !quoteError && hasPrintableSelection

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
                    colorHex={colorHexFor(activeAssignment)}
                    showFileColors={showFileColors[activeFile.id] ?? false}
                    hiddenParts={
                      activeFile.parts.length
                        ? activeFile.parts
                            .filter((part) => excludedParts[activeFile.id]?.[part.id])
                            .map((part) => part.index)
                        : []
                    }
                    className={activeFile.multicolor ? 'viewer-multicolor' : ''}
                    showHint={false}
                  />
                </Suspense>
              </section>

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
                      <div className="file-controls">
                        <div className="file-type-row">
                          {MODEL_TYPES.map((item) => (
                            <button
                              key={item.code}
                              type="button"
                              className={`file-type${
                                typeForMaterial(assignmentFor(file).material) === item.code
                                  ? ' is-selected'
                                  : ''
                              }`}
                              onClick={() => setFileType(file.id, item.code)}
                            >
                              {item.icon}
                              {item.label}
                            </button>
                          ))}
                        </div>
                        <div className="file-color-row">
                          {(filePalettes[file.id] ?? []).map((color) => (
                            <button
                              key={color.code}
                              type="button"
                              className={`file-color${
                                assignmentFor(file).color === color.code ? ' is-selected' : ''
                              }`}
                              title={color.label}
                              aria-label={color.label}
                              aria-pressed={assignmentFor(file).color === color.code}
                              onClick={() =>
                                assignFile(file.id, assignmentFor(file).material, color.code)
                              }
                            >
                              <FilamentSpool color={color.hex} size={30} />
                            </button>
                          ))}
                          <div className="stepper file-qty" title="Количество копий">
                            <button
                              type="button"
                              onClick={() =>
                                setQuantities((current) => ({
                                  ...current,
                                  [file.id]: Math.max(1, (current[file.id] ?? 1) - 1),
                                }))
                              }
                              aria-label="Меньше копий"
                            >
                              −
                            </button>
                            <span>{fileQuantity(file.id)}</span>
                            <button
                              type="button"
                              onClick={() =>
                                setQuantities((current) => ({
                                  ...current,
                                  [file.id]: Math.min(50, (current[file.id] ?? 1) + 1),
                                }))
                              }
                              aria-label="Больше копий"
                            >
                              +
                            </button>
                          </div>
                        </div>
                        <div className="file-row-actions">
                          <button
                            type="button"
                            className="btn btn-ghost btn-xs"
                            disabled={duplicatingId === file.id}
                            onClick={(event) => {
                              event.stopPropagation()
                              void duplicateFile(file)
                            }}
                          >
                            {duplicatingId === file.id ? (
                              <span className="spinner spinner-sm" />
                            ) : (
                              <FileIcon size={14} />
                            )}
                            Дублировать
                          </button>
                        </div>
                        {file.ext === '.3mf' && file.colors.length > 1 ? (
                          <>
                            <label className="file-show-colors">
                              <input
                                type="checkbox"
                                checked={Boolean(showFileColors[file.id])}
                                onChange={() =>
                                  setShowFileColors((current) => ({
                                    ...current,
                                    [file.id]: !current[file.id],
                                  }))
                                }
                              />
                              Посмотреть цвет в файле
                            </label>
                            {showFileColors[file.id] ? (
                              <small className="file-show-colors-note">
                                Если у печатника нет филамента нужного цвета, будет использован
                                цвет, выбранный для файла по умолчанию.
                              </small>
                            ) : null}
                          </>
                        ) : null}
                      </div>
                      {file.parts.length ? (
                        <div className="file-parts">
                          <div className="file-parts-head">
                            <strong>Детали файла</strong>
                            <span>
                              {file.parts.length - file.parts.filter((part) => excludedParts[file.id]?.[part.id]).length}{' '}
                              из {file.parts.length} в печати
                            </span>
                          </div>
                          {file.parts.map((part) => {
                            const excluded = Boolean(excludedParts[file.id]?.[part.id])
                            return (
                              <label
                                key={part.id}
                                className={`file-part${excluded ? ' is-off' : ''}`}
                              >
                                <input
                                  type="checkbox"
                                  checked={!excluded}
                                  onChange={() => togglePart(file.id, part.id)}
                                />
                                <span className="file-part-name">
                                  {part.name}
                                  {part.plate ? <small>стол {part.plate}</small> : null}
                                </span>
                                <span className="file-part-meta">
                                  {(part.volume_mm3 / 1000).toFixed(1)} см³
                                </span>
                                <span className="file-part-state">
                                  {excluded ? 'исключена' : 'в печати'}
                                </span>
                              </label>
                            )
                          })}
                        </div>
                      ) : null}
                    </div>
                  ))}
                  {restored ? (
                    <p className="hint">Ранее загруженные файлы восстановлены автоматически.</p>
                  ) : null}
                </div>
              ) : null}
            </section>
          </aside>
        </div>
      ) : null}

      {step === 2 ? (
        <div className="step2-column">
          <section className="card files-settings-card">
            <div className="section-head">
              <div>
                <h2>2. Параметры моделей</h2>
                <p>
                  Материал, цвет и точные настройки печати задаются отдельно для каждой модели.
                </p>
              </div>
            </div>
            <div className="order-files-grid">
              {files.map((file) => {
                const assignment = assignmentFor(file)
                const settings = settingsFor(file.id)
                const type = MODEL_TYPES.find(
                  (item) => item.code === typeForMaterial(assignment.material),
                )
                return (
                  <article className="order-file-card" key={file.id}>
                    <div className="order-file-head">
                      <strong>{file.orig_filename}</strong>
                      <div className="order-file-head-actions">
                        <small>{fileQuantity(file.id)} шт.</small>
                        <button
                          type="button"
                          className="btn btn-ghost btn-xs"
                          disabled={duplicatingId === file.id}
                          onClick={() => void duplicateFile(file)}
                        >
                          Дублировать
                        </button>
                      </div>
                    </div>
                    <span className="order-file-type">{type?.label ?? 'Декоративный'}</span>
                    <button
                      type="button"
                      className="file-material"
                      onClick={() => setPickerFileId(file.id)}
                    >
                      <FilamentSpool color={colorHexFor(assignment)} size={24} />
                      <span>
                        <strong>{materialLabel(cat, assignment.material)}</strong>
                        <small>{colorLabelOf(cat, assignment.color)}</small>
                      </span>
                      <em>Изменить</em>
                    </button>
                    <div className="order-file-colors">
                      {(filePalettes[file.id] ?? []).map((color) => (
                        <button
                          key={color.code}
                          type="button"
                          className={`file-color${
                            assignment.color === color.code ? ' is-selected' : ''
                          }`}
                          title={color.label}
                          aria-label={color.label}
                          aria-pressed={assignment.color === color.code}
                          onClick={() => assignFile(file.id, assignment.material, color.code)}
                        >
                          <FilamentSpool color={color.hex} size={26} />
                        </button>
                      ))}
                    </div>
                    <div className="file-settings">
                      <strong className="file-settings-title">Точные настройки</strong>
                      <div className="field">
                        <span>Качество</span>
                        <div className="segmented segmented-sm">
                          {(cat.qualities ?? []).map((quality) => (
                            <button
                              key={quality.code}
                              type="button"
                              className={`segment${
                                settings.quality === quality.code ? ' is-selected' : ''
                              }`}
                              onClick={() =>
                                updateFileSettings(file.id, { quality: quality.code })
                              }
                            >
                              <strong>{quality.label}</strong>
                              <small>{quality.layer_mm} мм</small>
                            </button>
                          ))}
                        </div>
                      </div>
                      <div className="field">
                        <div className="field-label-row">
                          <label htmlFor={`infill-${file.id}`}>Заполнение</label>
                          <span className="field-value">{settings.infill_pct}%</span>
                        </div>
                        <input
                          id={`infill-${file.id}`}
                          className="range"
                          type="range"
                          min={5}
                          max={100}
                          step={5}
                          value={settings.infill_pct}
                          onChange={(event) =>
                            updateFileSettings(file.id, {
                              infill_pct: Number(event.target.value),
                            })
                          }
                        />
                      </div>
                      <div className="field">
                        <span>Постобработка</span>
                        <div className="file-post-list">
                          {(cat.postprocessing ?? []).map((item) => {
                            const checked = settings.postprocessing.includes(item.code)
                            return (
                              <label
                                key={item.code}
                                className={`file-post-option${checked ? ' is-selected' : ''}`}
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() => toggleFilePostprocessing(file.id, item.code)}
                                />
                                <span>{item.label}</span>
                                <small>
                                  {item.price_rub ? `+${formatRub(item.price_rub)}` : '0 ₽'}
                                </small>
                              </label>
                            )
                          })}
                        </div>
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          </section>

          <section className="card details-card">
            <div className="section-head">
              <div>
                <h2>3. Срок и комментарий</h2>
                <p>Качество, заполнение и постобработка задаются выше, у каждой модели.</p>
              </div>
              <span className="step-chip">необязательно</span>
            </div>

            <div className="field">
              <label>Нужно к дате</label>
              <DeadlineCalendar
                value={form.deadline}
                onChange={(value) => update('deadline', value)}
                min={new Date()}
              />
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
                {orderMaterials.length > 1 ? (
                  <p className="hint">
                    В заказе несколько материалов: приглушённая катушка показывает, что у печатника
                    этого пластика нет. Проверьте, кто сможет напечатать все модели.
                  </p>
                ) : null}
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
                        {orderSpools.map((assignment) => {
                          const available = printer.materials.includes(assignment.material)
                          return (
                            <span
                              key={`${assignment.material}:${assignment.color}`}
                              className={`printer-spool${available ? '' : ' is-off'}`}
                              title={
                                available
                                  ? `${materialLabel(cat, assignment.material)} · ${colorLabelOf(cat, assignment.color)}`
                                  : `У печатника нет ${materialLabel(cat, assignment.material)}`
                              }
                            >
                              <FilamentSpool color={colorHexFor(assignment)} size={18} />
                              <small>{materialLabel(cat, assignment.material)}</small>
                            </span>
                          )
                        })}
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
                  disabled={!singleMaterial || compatibleSpools.length === 0}
                  onClick={() => {
                    if (compatibleSpools[0]) update('spool_id', compatibleSpools[0].id)
                  }}
                >
                  <WeightIcon size={17} />
                  <span>
                    <strong>Своя катушка</strong>
                    <small>
                      {!singleMaterial
                        ? 'только для заказа из одного материала'
                        : compatibleSpools.length
                          ? `${compatibleSpools.length} подходящих`
                          : `нет катушек ${materialLabel(cat, singleMaterial)}`}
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
                      {singleMaterial
                        ? `Для ${materialLabel(cat, singleMaterial)} нет принятых катушек.`
                        : 'Своя катушка доступна, только когда у всех моделей один материал.'}{' '}
                      Передайте катушку в <Link to="/profile">профиле</Link>.
                    </span>
                  ) : null}
                </div>
              ) : null}
            </section>
          ) : null}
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
                      <th>Масса</th>
                      <th>Цвет</th>
                      <th>Цена</th>
                    </tr>
                  </thead>
                  <tbody>
                    {files.map((file, index) => {
                      const assignment = assignmentFor(file)
                      const settings = settingsFor(file.id)
                      const cost = quote?.file_costs.find((item) => item.file_id === file.id)
                      const qualityName =
                        cat.qualities.find((quality) => quality.code === settings.quality)?.label ??
                        settings.quality
                      const postText = settings.postprocessing.length
                        ? ` · ${settings.postprocessing.map(postLabel).join(', ')}`
                        : ''
                      return (
                        <tr key={file.id}>
                          <td>{index + 1}</td>
                          <td>
                            <b>{file.orig_filename}</b>
                            <small>
                              {materialLabel(cat, assignment.material)}
                              {file.parts.length
                                ? ` · ${file.parts.length} ${plural(file.parts.length, 'деталь', 'детали', 'деталей')}`
                                : ''}
                            </small>
                            <small>
                              {qualityName} · {settings.infill_pct}%{postText}
                            </small>
                          </td>
                          <td>{fileQuantity(file.id)}</td>
                          <td>{formatWeight(cost?.weight_g)}</td>
                          <td>
                            <span className="receipt-color">
                              <FilamentSpool
                                color={colorHexFor(assignment)}
                                size={18}
                              />
                              {materialLabel(cat, assignment.material)} ·{' '}
                              {colorLabelOf(cat, assignment.color)}
                            </span>
                          </td>
                          <td>{formatRub(cost?.price_rub ?? 0)}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>

                <div className="receipt-params">
                  <div>
                    <span>Печатник</span>
                    <b>{selectedPrinter?.name ?? 'подберёт мастерская'}</b>
                  </div>
                  <div>
                    <span>Всего копий</span>
                    <b>{totalQuantity} шт.</b>
                  </div>
                  <div>
                    <span>Срок</span>
                    <b>
                      {form.deadline
                        ? `${new Date(`${form.deadline}T00:00:00`).toLocaleDateString('ru-RU')}${
                            deadlineDays === null
                              ? ''
                              : deadlineDays === 0
                                ? ' · сегодня'
                                : ` · ${deadlineDays} ${plural(deadlineDays, 'день', 'дня', 'дней')}`
                          }`
                        : 'без срока'}
                    </b>
                  </div>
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
                Параметры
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

      {pickerFile ? (
        <MaterialPicker
          open
          filename={pickerFile.orig_filename}
          catalog={cat}
          material={assignmentFor(pickerFile).material}
          color={assignmentFor(pickerFile).color}
          onSelect={(material, color) => assignFile(pickerFile.id, material, color)}
          onClose={() => setPickerFileId(null)}
        />
      ) : null}
    </div>
  )
}
