import { useEffect, useMemo, useState, type CSSProperties } from 'react'
import type { MaterialsCatalog } from '../../types'
import { availablePalette } from '../../data/materials'
import { FilamentSpool } from '../ui/FilamentSpool'
import { CheckIcon, ChevronRightIcon, XIcon } from '../ui/icons'
import { formatRub, plural } from '../../data/labels'

interface Props {
  open: boolean
  filename: string
  catalog: MaterialsCatalog
  material: string
  color: string
  onSelect: (material: string, color: string) => void
  onClose: () => void
}

export function MaterialPicker({
  open,
  filename,
  catalog,
  material,
  color,
  onSelect,
  onClose,
}: Props) {
  const [step, setStep] = useState<'material' | 'color'>('material')
  const [picked, setPicked] = useState(material)

  useEffect(() => {
    if (!open) return
    setStep('material')
    setPicked(material)
  }, [open, material])

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const groups = useMemo(() => {
    const result: { label: string; items: MaterialsCatalog['materials'] }[] = []
    for (const item of catalog.materials) {
      if (!catalog.palettes?.[item.code]?.length && !availablePalette(catalog, item.code).length) {
        continue
      }
      const group = result.find((row) => row.label === item.group_label)
      if (group) group.items.push(item)
      else result.push({ label: item.group_label, items: [item] })
    }
    return result
  }, [catalog])

  const palette = useMemo(() => {
    const shared = catalog.palettes?.[picked]
    return shared?.length ? shared : availablePalette(catalog, picked)
  }, [catalog, picked])

  const pickedMaterial = catalog.materials.find((item) => item.code === picked)

  if (!open) return null

  return (
    <div
      className="inv-sheet-backdrop"
      role="presentation"
      onClick={onClose}
    >
      <section
        className="inv-sheet"
        role="dialog"
        aria-modal="true"
        aria-label="Материал модели"
        onClick={(event) => event.stopPropagation()}
      >
        <span className="inv-sheet-grab" aria-hidden="true" />
        <header className="inv-sheet-head">
          {step === 'color' ? (
            <button
              type="button"
              className="icon-btn"
              onClick={() => setStep('material')}
              aria-label="Назад к материалам"
            >
              <ChevronRightIcon size={18} className="icon-back" />
            </button>
          ) : null}
          <div className="inv-sheet-title">
            <span className="eyebrow">
              {step === 'material' ? 'Шаг 1 из 2 · материал' : `Шаг 2 из 2 · ${pickedMaterial?.label ?? picked}`}
            </span>
            <h2>{step === 'material' ? 'Материал модели' : 'Какой цвет?'}</h2>
            <p>{filename}</p>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Закрыть">
            <XIcon size={18} />
          </button>
        </header>

        <div className="inv-sheet-body">
          {step === 'material' ? (
            <div className="inv-pick-groups">
              {groups.map((group) => (
                <section className="inv-pick-group" key={group.label}>
                  <h3>{group.label}</h3>
                  <div className="inv-pick-grid">
                    {group.items.map((item) => (
                      <button
                        type="button"
                        key={item.code}
                        className={`inv-pick-type${item.code === picked ? ' is-current' : ''}`}
                        onClick={() => {
                          setPicked(item.code)
                          setStep('color')
                        }}
                      >
                        <span
                          className="inv-type-badge"
                          style={{ '--inv-accent': '#5b5bd6' } as CSSProperties}
                        >
                          {item.label.slice(0, 2).toUpperCase()}
                        </span>
                        <span className="inv-pick-type-copy">
                          <strong>{item.label}</strong>
                          <small>
                            {item.grade} · {formatRub(item.price_per_kg_rub)}/кг
                          </small>
                        </span>
                        <ChevronRightIcon size={15} />
                      </button>
                    ))}
                  </div>
                </section>
              ))}
            </div>
          ) : (
            <div className="inv-palette-step">
              <div className="inv-palette-head">
                <div>
                  <strong>{pickedMaterial?.label ?? picked}</strong>
                  <span>
                    {pickedMaterial?.grade ?? ''} · {palette.length}{' '}
                    {plural(palette.length, 'цвет', 'цвета', 'цветов')}
                  </span>
                </div>
              </div>
              <div className="inv-palette-grid">
                {palette.map((option) => {
                  const selected = option.code === color
                  return (
                    <button
                      type="button"
                      key={option.code}
                      className={`inv-palette-color${selected ? ' is-owned' : ''}`}
                      onClick={() => {
                        onSelect(picked, option.code)
                        onClose()
                      }}
                      aria-label={option.label}
                    >
                      <span className="inv-palette-swatch">
                        <FilamentSpool color={option.hex} size={46} />
                        {selected ? (
                          <span className="inv-palette-check">
                            <CheckIcon size={13} />
                          </span>
                        ) : null}
                      </span>
                      <span className="inv-palette-label">{option.label}</span>
                    </button>
                  )
                })}
              </div>
              {palette.length === 0 ? (
                <p className="hint">Для этого материала пока нет доступных цветов.</p>
              ) : null}
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
