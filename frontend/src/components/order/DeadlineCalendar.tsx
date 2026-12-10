import { useEffect, useMemo, useState } from 'react'

const WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
const MONTHS_VISIBLE = 3

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate())
}

function parseISO(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  if (!match) return null
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  return Number.isNaN(date.getTime()) ? null : date
}

function toISO(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function monthStart(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), 1)
}

function addMonths(date: Date, delta: number): Date {
  return new Date(date.getFullYear(), date.getMonth() + delta, 1)
}

function monthLabel(date: Date): string {
  return date.toLocaleDateString('ru-RU', { month: 'long', year: 'numeric' })
}

interface MonthGridProps {
  month: Date
  value: string
  minimum: Date
  today: Date
  onChange: (value: string) => void
}

function MonthGrid({ month, value, minimum, today, onChange }: MonthGridProps) {
  const days = useMemo(() => {
    const first = monthStart(month)
    const offset = (first.getDay() + 6) % 7
    const start = new Date(first.getFullYear(), first.getMonth(), 1 - offset)
    return Array.from({ length: 42 }, (_, index) => {
      const date = new Date(start.getFullYear(), start.getMonth(), start.getDate() + index)
      return {
        date,
        iso: toISO(date),
        inMonth: date.getMonth() === first.getMonth(),
        isPast: date < minimum,
        isToday: date.getTime() === today.getTime(),
        isWeekend: date.getDay() === 0 || date.getDay() === 6,
      }
    })
  }, [month, minimum, today])

  return (
    <section className="date-month" aria-label={monthLabel(month)}>
      <strong className="date-month-title">{monthLabel(month)}</strong>
      <div className="date-calendar-weekdays" aria-hidden="true">
        {WEEKDAYS.map((day) => (
          <span key={day}>{day}</span>
        ))}
      </div>
      <div className="date-calendar-grid">
        {days.map((day) => (
          <button
            type="button"
            key={day.iso}
            className={`date-day${day.inMonth ? '' : ' is-outside'}${
              day.isWeekend ? ' is-weekend' : ''
            }${day.isToday ? ' is-today' : ''}${day.iso === value ? ' is-selected' : ''}`}
            disabled={day.isPast}
            aria-pressed={day.iso === value}
            aria-label={day.date.toLocaleDateString('ru-RU', {
              day: 'numeric',
              month: 'long',
              year: 'numeric',
            })}
            onClick={() => onChange(day.iso)}
          >
            {day.date.getDate()}
          </button>
        ))}
      </div>
    </section>
  )
}

interface Props {
  value: string
  onChange: (value: string) => void
  min?: Date
}

export function DeadlineCalendar({ value, onChange, min }: Props) {
  const today = useMemo(() => startOfDay(new Date()), [])
  const minimum = startOfDay(min ?? today)
  const selected = parseISO(value)
  const [view, setView] = useState(() => monthStart(selected ?? today))

  useEffect(() => {
    const parsed = parseISO(value)
    if (parsed) setView(monthStart(parsed))
  }, [value])

  const months = useMemo(
    () => Array.from({ length: MONTHS_VISIBLE }, (_, index) => addMonths(view, index)),
    [view],
  )
  const rangeLabel =
    months.length > 1
      ? `${monthLabel(months[0])} — ${monthLabel(months[months.length - 1])}`
      : monthLabel(months[0])

  return (
    <div className="date-calendar">
      <div className="date-calendar-head">
        <button
          type="button"
          className="icon-btn"
          onClick={() => setView((current) => addMonths(current, -1))}
          aria-label="Предыдущий месяц"
        >
          ‹
        </button>
        <strong>{rangeLabel}</strong>
        <button
          type="button"
          className="icon-btn"
          onClick={() => setView((current) => addMonths(current, 1))}
          aria-label="Следующий месяц"
        >
          ›
        </button>
      </div>
      <div className="date-calendar-months">
        {months.map((month) => (
          <MonthGrid
            key={toISO(month)}
            month={month}
            value={value}
            minimum={minimum}
            today={today}
            onChange={onChange}
          />
        ))}
      </div>
      <div className="date-calendar-foot">
        <span>
          {selected
            ? selected.toLocaleDateString('ru-RU', {
                day: 'numeric',
                month: 'long',
                year: 'numeric',
              })
            : 'Срок не указан'}
        </span>
        {value ? (
          <button type="button" className="link-btn" onClick={() => onChange('')}>
            Без срока
          </button>
        ) : null}
      </div>
    </div>
  )
}
