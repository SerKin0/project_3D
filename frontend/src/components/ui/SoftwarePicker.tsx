import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  SOFTWARE_CATALOG,
  SOFTWARE_CATEGORIES,
  categoryLabel,
  findSoftware,
  type SoftwareCategoryCode,
} from '../../data/software'
import { CheckIcon, SearchIcon, XIcon } from './icons'
import { SoftwareLogo } from './SoftwareLogo'

interface Props {
  open: boolean
  selected: string[]
  onChange: (next: string[]) => void
  onClose: () => void
}

type CategoryFilter = SoftwareCategoryCode | 'all'

function normalizeSelected(values: string[]): string[] {
  const result: string[] = []
  for (const value of values) {
    const software = findSoftware(value)
    const name = software ? software.name : value.trim()
    if (name && !result.includes(name)) result.push(name)
  }
  return result
}

export function SoftwarePicker({ open, selected, onChange, onClose }: Props) {
  const [draft, setDraft] = useState<string[]>([])
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<CategoryFilter>('all')
  const searchRef = useRef<HTMLInputElement>(null)
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    setDraft(normalizeSelected(selected))
    setQuery('')
    setCategory('all')
    const timer = window.setTimeout(() => searchRef.current?.focus(), 50)
    return () => window.clearTimeout(timer)
  }, [open, selected])

  useEffect(() => {
    if (!open) return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
      if (event.key !== 'Tab') return
      const root = dialogRef.current
      if (!root) return
      const focusable = Array.from(
        root.querySelectorAll<HTMLElement>(
          'button:not([disabled]), input:not([disabled]), [href], [tabindex]:not([tabindex="-1"])',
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

  const selectedSet = useMemo(() => new Set(draft), [draft])

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return SOFTWARE_CATALOG.filter((software) => {
      if (category !== 'all' && software.category !== category) return false
      if (!needle) return true
      return (
        software.name.toLowerCase().includes(needle) ||
        software.slug.toLowerCase().includes(needle) ||
        (software.aliases ?? []).some((alias) => alias.toLowerCase().includes(needle)) ||
        categoryLabel(software.category).toLowerCase().includes(needle)
      )
    })
  }, [category, query])

  if (!open) return null

  const toggle = (name: string) => {
    setDraft((current) =>
      current.includes(name) ? current.filter((item) => item !== name) : [...current, name],
    )
  }

  const remove = (name: string) => {
    setDraft((current) => current.filter((item) => item !== name))
  }

  const hasFilters = Boolean(query.trim()) || category !== 'all'

  return createPortal(
    <div className="software-picker-backdrop" onClick={onClose}>
      <div
        ref={dialogRef}
        className="software-picker-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="software-picker-title"
        onClick={(event) => event.stopPropagation()}
      >
        <header className="software-picker-head">
          <div>
            <span className="eyebrow">Специализации</span>
            <h2 id="software-picker-title">Программы</h2>
            <p>Выберите все программы, в которых работаете.</p>
          </div>
          <button type="button" className="icon-btn" aria-label="Закрыть" onClick={onClose}>
            <XIcon size={19} />
          </button>
        </header>

        <div className="software-picker-body">
          <label className="software-picker-search">
            <SearchIcon size={17} />
            <input
              ref={searchRef}
              type="search"
              value={query}
              placeholder="Поиск программы"
              aria-label="Поиск программы"
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>

          <div className="software-filter-row" role="group" aria-label="Категории программ">
            <button
              type="button"
              className={`software-filter-chip${category === 'all' ? ' is-active' : ''}`}
              aria-pressed={category === 'all'}
              onClick={() => setCategory('all')}
            >
              Все
            </button>
            {SOFTWARE_CATEGORIES.map((item) => (
              <button
                key={item.code}
                type="button"
                className={`software-filter-chip${category === item.code ? ' is-active' : ''}`}
                aria-pressed={category === item.code}
                onClick={() => setCategory(item.code)}
              >
                {item.label}
              </button>
            ))}
          </div>

          {draft.length > 0 ? (
            <div className="software-picker-selected" aria-label="Выбранные программы">
              {draft.map((item) => (
                <button
                  key={item}
                  type="button"
                  className="software-selected-chip"
                  title="Убрать из выбранных"
                  onClick={() => remove(item)}
                >
                  <SoftwareLogo software={findSoftware(item)} name={item} size={15} />
                  <span>{findSoftware(item)?.name ?? item}</span>
                  <XIcon size={12} />
                </button>
              ))}
            </div>
          ) : null}

          {filtered.length > 0 ? (
            <div className="software-picker-grid">
              {filtered.map((software) => {
                const active = selectedSet.has(software.name)
                return (
                  <button
                    key={software.slug}
                    type="button"
                    className={`software-option${active ? ' is-selected' : ''}`}
                    aria-pressed={active}
                    title={software.name}
                    onClick={() => toggle(software.name)}
                  >
                    <span className="software-option-logo">
                      <SoftwareLogo software={software} size={28} />
                    </span>
                    <span className="software-option-name">{software.name}</span>
                    {active ? (
                      <span className="software-option-check">
                        <CheckIcon size={13} />
                      </span>
                    ) : null}
                  </button>
                )
              })}
            </div>
          ) : (
            <p className="software-picker-empty">Ничего не найдено. Попробуйте другой запрос.</p>
          )}
        </div>

        <footer className="software-picker-foot">
          <div className="software-picker-status">
            Выбрано: {draft.length}
            {draft.length > 0 ? (
              <button type="button" className="link-btn" onClick={() => setDraft([])}>
                очистить
              </button>
            ) : null}
          </div>
          <div className="software-picker-actions">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={!hasFilters}
              onClick={() => {
                setQuery('')
                setCategory('all')
              }}
            >
              Сбросить
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => {
                onChange(draft)
                onClose()
              }}
            >
              Готово
            </button>
          </div>
        </footer>
      </div>
    </div>,
    document.body,
  )
}
