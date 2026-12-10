import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'
import { formatApiError, materialsApi, printerMaterialsApi } from '../../api/client'
import { FALLBACK_CATALOG, AVAILABLE_PALETTE } from '../../data/materials'
import { plural } from '../../data/labels'
import type {
  ColorOption,
  Material,
  MaterialsCatalog,
  PaletteColor,
  PrinterMaterialItem,
} from '../../types'
import { PageHeader } from '../../components/ui/PageHeader'
import { EmptyState, ErrorBanner } from '../../components/ui/Feedback'
import { FilamentSpool } from '../../components/ui/FilamentSpool'
import { useToast } from '../../components/ui/Toast'
import {
  ArrowLeftIcon,
  CheckIcon,
  ChevronRightIcon,
  PaintIcon,
  PlusIcon,
  RotateIcon,
  XIcon,
} from '../../components/ui/icons'

const GROUP_ACCENTS: Record<string, string> = {
  pla: '#3f9d6e',
  petg: '#3f6fd6',
  styrene: '#e79a1c',
  nylon: '#7c5cd6',
  pc: '#5b5bd6',
  flex: '#14b8a6',
  support: '#8b929e',
  engineering: '#e8833a',
  hightemp: '#d94848',
  resin: '#8b5cf6',
  other: '#717889',
}

function groupAccent(code: string): string {
  return GROUP_ACCENTS[code] ?? GROUP_ACCENTS.other
}

function temperatureLabel(material: Material): string {
  if (material.nozzle_temp_c == null) return 'фотополимер'
  return `сопло ${material.nozzle_temp_c}°C`
}

interface SheetProps {
  open: boolean
  initialMaterial: string | null
  materials: Material[]
  colors: ColorOption[]
  palettes: Record<string, PaletteColor[]>
  entries: PrinterMaterialItem[]
  savingColor: string | null
  error: string
  onClose: () => void
  onPick: (material: Material, color: ColorOption) => void
}

function MaterialSheet({
  open,
  initialMaterial,
  materials,
  colors,
  palettes,
  entries,
  savingColor,
  error,
  onClose,
  onPick,
}: SheetProps) {
  const [step, setStep] = useState<1 | 2>(1)
  const [selected, setSelected] = useState<Material | null>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const sheetRef = useRef<HTMLElement>(null)

  useEffect(() => {
    if (!open) return
    const initial = initialMaterial
      ? materials.find((material) => material.code === initialMaterial)
      : null
    const allowed = Boolean(
      initial && (palettes[initial.code]?.length || AVAILABLE_PALETTE[initial.code]),
    )
    setSelected(allowed && initial ? initial : null)
    setStep(allowed ? 2 : 1)
    const timer = window.setTimeout(() => closeRef.current?.focus(), 50)
    return () => window.clearTimeout(timer)
  }, [open, initialMaterial, materials])

  useEffect(() => {
    if (!open) return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
      if (event.key !== 'Tab') return
      const root = sheetRef.current
      if (!root) return
      const focusable = Array.from(
        root.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      ).filter((element) => element.offsetParent !== null)
      if (focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [open, onClose])

  const groups = useMemo(() => {
    const map = new Map<string, { code: string; label: string; items: Material[] }>()
    for (const material of materials) {
      if (!(palettes[material.code]?.length ?? 0) && !AVAILABLE_PALETTE[material.code]) continue
      const code = material.group || 'other'
      const group = map.get(code) ?? {
        code,
        label: material.group_label || 'Прочее',
        items: [],
      }
      group.items.push(material)
      map.set(code, group)
    }
    return [...map.values()]
  }, [materials, palettes])

  const ownedCounts = useMemo(() => {
    const result = new Map<string, number>()
    for (const item of entries) {
      result.set(item.material, (result.get(item.material) ?? 0) + 1)
    }
    return result
  }, [entries])

  const selectedCodes = useMemo(
    () =>
      new Set(
        entries
          .filter((item) => item.material === selected?.code)
          .map((item) => item.color_code),
      ),
    [entries, selected?.code],
  )

  if (!open) return null

  const sharedByCode = new Map(
    (selected ? palettes[selected.code] ?? [] : []).map((color) => [color.code, color]),
  )
  const paletteColors = selected
    ? palettes[selected.code]?.length
      ? palettes[selected.code]
      : colors.filter((color) => AVAILABLE_PALETTE[selected.code]?.includes(color.code))
    : colors

  return createPortal(
    <div className="inv-sheet-backdrop" onClick={onClose}>
      <section
        ref={sheetRef}
        className="inv-sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="inv-sheet-title"
        onClick={(event) => event.stopPropagation()}
      >
        <span className="inv-sheet-grab" aria-hidden="true" />
        <header className="inv-sheet-head">
          {step === 2 ? (
            <button
              type="button"
              className="inv-icon-btn"
              onClick={() => setStep(1)}
              aria-label="Назад к выбору типа"
            >
              <ArrowLeftIcon size={19} />
            </button>
          ) : (
            <span className="inv-icon-spacer" aria-hidden="true" />
          )}
          <div className="inv-sheet-title">
            <span className="eyebrow">
              {step === 1 ? 'Шаг 1 из 2' : `Шаг 2 из 2 · ${selected?.label ?? ''}`}
            </span>
            <h2 id="inv-sheet-title">{step === 1 ? 'Какой пластик?' : 'Какой цвет?'}</h2>
            <p>
              {step === 1
                ? 'Сначала семейство, затем конкретный тип'
                : `${selected?.grade ?? ''} · ${selected ? temperatureLabel(selected) : ''}`}
            </p>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="inv-icon-btn"
            onClick={onClose}
            aria-label="Закрыть"
          >
            <XIcon size={19} />
          </button>
        </header>

        <div className="inv-sheet-body">
          {error ? <ErrorBanner message={error} /> : null}

          {step === 1 ? (
            <div className="inv-pick-groups">
              {groups.map((group) => (
                <section className="inv-pick-group" key={group.code}>
                  <h3>
                    <span
                      className="inv-group-mark"
                      style={{ background: groupAccent(group.code) }}
                    />
                    {group.label}
                  </h3>
                  <div className="inv-pick-grid">
                    {group.items.map((material) => {
                      const owned = ownedCounts.get(material.code) ?? 0
                      return (
                        <button
                          type="button"
                          key={material.code}
                          className={`inv-pick-type${owned ? ' is-owned' : ''}`}
                          onClick={() => {
                            setSelected(material)
                            setStep(2)
                          }}
                        >
                          <span className="inv-pick-type-copy">
                            <strong>{material.label}</strong>
                            <small>
                              {material.grade} · {temperatureLabel(material)}
                            </small>
                          </span>
                          {owned ? (
                            <span className="inv-pick-owned">
                              <CheckIcon size={11} /> {owned}
                            </span>
                          ) : (
                            <ChevronRightIcon size={16} />
                          )}
                        </button>
                      )
                    })}
                  </div>
                </section>
              ))}
            </div>
          ) : (
            <div className="inv-palette-step">
              <div className="inv-palette-head">
                <div>
                  <strong>Палитра мастерской</strong>
                  <span>Нажмите на цвет, он сразу появится в наличии</span>
                </div>
                <span className="inv-palette-count">{paletteColors.length} цветов</span>
              </div>
              <div className="inv-palette-grid">
                {paletteColors.map((color) => {
                  const owned = selectedCodes.has(color.code)
                  const shared = sharedByCode.get(color.code)
                  const busy = savingColor === color.code
                  return (
                    <button
                      type="button"
                      key={color.code}
                      className={`inv-palette-color${owned ? ' is-owned' : ''}`}
                      disabled={owned || Boolean(savingColor)}
                      onClick={() => {
                        if (selected) onPick(selected, color)
                      }}
                      aria-label={
                        owned ? `${color.label} уже добавлен` : `Добавить ${color.label}`
                      }
                    >
                      <span
                        className={`inv-palette-swatch${
                          color.code === 'transparent' ? ' is-clear' : ''
                        }`}
                      >
                        <FilamentSpool color={color.hex} size={46} />
                        {busy ? (
                          <span className="spinner spinner-sm" />
                        ) : owned ? (
                          <span className="inv-palette-check">
                            <CheckIcon size={13} />
                          </span>
                        ) : null}
                      </span>
                      <span className="inv-palette-label">{color.label}</span>
                      {!owned && shared && shared.printers > 0 ? (
                        <small>
                          {shared.printers}{' '}
                          {plural(shared.printers, 'печатник', 'печатника', 'печатников')}
                        </small>
                      ) : null}
                    </button>
                  )
                })}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>,
    document.body,
  )
}

export function WorkshopMaterials() {
  const { push } = useToast()
  const [catalog, setCatalog] = useState<MaterialsCatalog>(FALLBACK_CATALOG)
  const [items, setItems] = useState<PrinterMaterialItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [sheetOpen, setSheetOpen] = useState(false)
  const [initialMaterial, setInitialMaterial] = useState<string | null>(null)
  const [savingColor, setSavingColor] = useState<string | null>(null)
  const [sheetError, setSheetError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const library = await printerMaterialsApi.list()
      setItems(
        library.items.filter((item) =>
          AVAILABLE_PALETTE[item.material]?.includes(item.color_code),
        ),
      )
    } catch (failure) {
      setError(formatApiError(failure))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
    materialsApi
      .get()
      .then(setCatalog)
      .catch(() => undefined)
  }, [load])

  const materialByCode = useMemo(
    () => new Map(catalog.materials.map((material) => [material.code, material])),
    [catalog.materials],
  )

  const groups = useMemo(() => {
    const groupOrder = new Map<string, number>()
    catalog.materials.forEach((material, index) => {
      if (!groupOrder.has(material.group)) groupOrder.set(material.group, index)
    })

    const result = new Map<
      string,
      {
        code: string
        label: string
        accent: string
        types: {
          code: string
          label: string
          grade: string
          temperature: string
          entries: PrinterMaterialItem[]
        }[]
      }
    >()

    for (const item of items) {
      const material = materialByCode.get(item.material)
      const groupCode = material?.group ?? 'other'
      const group = result.get(groupCode) ?? {
        code: groupCode,
        label: material?.group_label ?? 'Другие',
        accent: groupAccent(groupCode),
        types: [],
      }
      let type = group.types.find((candidate) => candidate.code === item.material)
      if (!type) {
        type = {
          code: item.material,
          label: material?.label ?? item.material_label,
          grade: material?.grade ?? '',
          temperature: material ? temperatureLabel(material) : '',
          entries: [],
        }
        group.types.push(type)
      }
      type.entries.push(item)
      result.set(groupCode, group)
    }

    const rows = [...result.values()]
    rows.sort(
      (left, right) =>
        (groupOrder.get(left.code) ?? 10_000) - (groupOrder.get(right.code) ?? 10_000),
    )
    for (const group of rows) {
      group.types.sort(
        (left, right) =>
          catalog.materials.findIndex((material) => material.code === left.code) -
          catalog.materials.findIndex((material) => material.code === right.code),
      )
    }
    return rows
  }, [items, materialByCode, catalog.materials])

  const typeCount = new Set(items.map((item) => item.material)).size

  const openSheet = useCallback((materialCode: string | null = null) => {
    setInitialMaterial(materialCode)
    setSheetError('')
    setSheetOpen(true)
  }, [])

  const closeSheet = useCallback(() => {
    if (savingColor) return
    setSheetOpen(false)
    setInitialMaterial(null)
    setSheetError('')
  }, [savingColor])

  const addColor = async (material: Material, color: ColorOption) => {
    if (savingColor) return
    setSavingColor(color.code)
    setSheetError('')
    try {
      const created = await printerMaterialsApi.add({
        material: material.code,
        color_code: color.code,
      })
      setItems((current) => [
        ...current.filter(
          (item) =>
            item.id !== created.id &&
            !(item.material === created.material && item.color_code === created.color_code),
        ),
        created,
      ])
      setSheetOpen(false)
      setInitialMaterial(null)
      push(`${material.label} · ${color.label}: теперь в наличии`, 'success')
    } catch (failure) {
      setSheetError(formatApiError(failure))
    } finally {
      setSavingColor(null)
    }
  }

  const removeColor = async (item: PrinterMaterialItem) => {
    const previous = items
    setItems((current) => current.filter((candidate) => candidate.id !== item.id))
    try {
      await printerMaterialsApi.remove(item.id)
      push(`${item.material_label} · ${item.color_label} убрано из наличия`, 'info')
    } catch (failure) {
      setItems(previous)
      push(formatApiError(failure), 'error')
    }
  }

  return (
    <div className="page inv-page">
      <PageHeader
        title="Мои пластики"
        subtitle="Отметьте типы и цвета, которые есть в наличии. Эта полка собирает общую палитру мастерской. Заказчик видит только реально доступные цвета."
        actions={
          <button type="button" className="btn btn-primary" onClick={() => openSheet()}>
            <PlusIcon size={17} /> Добавить пластик
          </button>
        }
      />

      <section className="inv-overview">
        <div className="inv-overview-main">
          <span className="inv-overview-icon">
            <PaintIcon size={21} />
          </span>
          <div>
            <strong>
              {typeCount} {plural(typeCount, 'тип', 'типа', 'типов')} · {items.length}{' '}
              {plural(items.length, 'цвет', 'цвета', 'цветов')}
            </strong>
            <span>Цвета из библиотеки сразу попадают в палитру заказа</span>
          </div>
        </div>
        <div className="inv-overview-side">
          Общая база мастерской
        </div>
        <button
          type="button"
          className="inv-sync"
          onClick={() => void load()}
          title="Обновить библиотеку"
          aria-label="Обновить библиотеку"
        >
          <RotateIcon size={16} />
        </button>
      </section>

      {error ? <ErrorBanner message={error} onRetry={() => void load()} /> : null}

      {loading ? (
        <div className="inv-loading">
          <span className="spinner" />
          <span>Загружаем вашу полку…</span>
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<PaintIcon size={23} />}
          title="На полке пока пусто"
          text="Добавьте первый тип и цвет: заказчики увидят его в палитре и не отменят заказ из-за отсутствия пластика."
          action={
            <button type="button" className="btn btn-primary" onClick={() => openSheet()}>
              <PlusIcon size={17} /> Добавить первый пластик
            </button>
          }
        />
      ) : (
        <div className="inv-groups">
          {groups.map((group) => (
            <section className="inv-group" key={group.code}>
              <header className="inv-group-head">
                <span className="inv-group-mark" style={{ background: group.accent }} />
                <h2>{group.label}</h2>
                <span>
                  {group.types.length} {plural(group.types.length, 'тип', 'типа', 'типов')}
                </span>
              </header>

              <div className="inv-type-list">
                {group.types.map((type) => (
                  <article className="inv-type" key={type.code}>
                    <button
                      type="button"
                      className="inv-type-open"
                      onClick={() => openSheet(type.code)}
                      aria-label={`Добавить цвет: ${type.label}`}
                    >
                      <span
                        className="inv-type-badge"
                        style={
                          {
                            '--inv-accent': group.accent,
                          } as CSSProperties
                        }
                      >
                        {type.label.slice(0, 2).toUpperCase()}
                      </span>
                      <span className="inv-type-copy">
                        <strong>{type.label}</strong>
                        <small>
                          {type.grade}
                          {type.grade && type.temperature ? ' · ' : ''}
                          {type.temperature}
                        </small>
                      </span>
                      <span className="inv-type-count">
                        {type.entries.length}{' '}
                        {plural(type.entries.length, 'цвет', 'цвета', 'цветов')}
                      </span>
                      <span className="inv-type-plus">
                        <PlusIcon size={17} />
                      </span>
                    </button>

                    <div className="inv-color-list">
                      {type.entries.map((item) => (
                        <button
                          type="button"
                          className="inv-color-chip"
                          key={item.id}
                          onClick={() => void removeColor(item)}
                          aria-label={`Убрать из наличия: ${type.label}, ${item.color_label}`}
                          title="Убрать из наличия"
                        >
                          <span className="inv-color-spool">
                            <FilamentSpool color={item.color_hex} size={22} />
                          </span>
                          <span>{item.color_label}</span>
                          <span className="inv-color-x">
                            <XIcon size={12} />
                          </span>
                        </button>
                      ))}
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}

      {items.length > 0 ? (
        <div className="inv-footnote">
          <PaintIcon size={16} />
          <span>
            Нажмите на тип, чтобы быстро добавить ещё один цвет. Крестик у цвета убирает его из
            наличия.
          </span>
        </div>
      ) : null}

      {items.length > 0 ? (
        <button type="button" className="inv-fab" onClick={() => openSheet()}>
          <PlusIcon size={20} /> Добавить пластик
        </button>
      ) : null}

      <MaterialSheet
        open={sheetOpen}
        initialMaterial={initialMaterial}
        materials={catalog.materials}
        colors={catalog.colors}
        palettes={catalog.palettes ?? {}}
        entries={items}
        savingColor={savingColor}
        error={sheetError}
        onClose={closeSheet}
        onPick={(material, color) => void addColor(material, color)}
      />
    </div>
  )
}
