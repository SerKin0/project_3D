import { FALLBACK_CATALOG } from '../../data/materials'
import {
  derivePrinterMaterials,
  PRINTER_TECHNOLOGIES,
  printerHourCost,
} from '../../data/printers'
import type { Printer, PrinterInput } from '../../types'

export const DEFAULT_PRINTER_INPUT: PrinterInput = {
  name: '',
  owner_id: null,
  manufacturer: '',
  technology: 'FDM',
  multicolor: false,
  multicolor_system: '',
  color_count: 1,
  tool_changer: false,
  nozzle_count: 1,
  build_x: 220,
  build_y: 220,
  build_z: 250,
  max_nozzle_temp_c: 250,
  enclosed: false,
  chamber_heater: false,
  power_w: 200,
  electricity_price_per_kwh: 5,
  depreciation_per_hour: 10,
  maintenance_per_hour: 2,
  other_per_hour: 0,
  hours_per_day: 8,
  is_active: true,
  notes: '',
}

export function printerInputFrom(printer: Printer | null): PrinterInput {
  if (!printer) return { ...DEFAULT_PRINTER_INPUT }
  return {
    name: printer.name,
    owner_id: printer.owner_id,
    manufacturer: printer.manufacturer ?? '',
    technology: printer.technology ?? 'FDM',
    multicolor: printer.multicolor ?? false,
    multicolor_system: printer.multicolor_system ?? '',
    color_count: printer.color_count ?? 1,
    tool_changer: printer.tool_changer ?? false,
    nozzle_count: printer.nozzle_count ?? 1,
    build_x: printer.build_x,
    build_y: printer.build_y,
    build_z: printer.build_z,
    max_nozzle_temp_c: printer.max_nozzle_temp_c,
    enclosed: printer.enclosed ?? false,
    chamber_heater: printer.chamber_heater ?? false,
    power_w: printer.power_w ?? 200,
    electricity_price_per_kwh: printer.electricity_price_per_kwh ?? 5,
    depreciation_per_hour: printer.depreciation_per_hour ?? 10,
    maintenance_per_hour: printer.maintenance_per_hour ?? 2,
    other_per_hour: printer.other_per_hour ?? 0,
    hours_per_day: printer.hours_per_day,
    is_active: printer.is_active,
    notes: printer.notes,
  }
}

export function PrinterFields({
  form,
  onChange,
}: {
  form: PrinterInput
  onChange: (next: PrinterInput) => void
}) {
  const set = <K extends keyof PrinterInput>(key: K, value: PrinterInput[K]) => {
    onChange({ ...form, [key]: value })
  }

  const materials = derivePrinterMaterials(
    form.technology,
    form.max_nozzle_temp_c,
    form.enclosed,
    form.chamber_heater,
  )
  const hourCost = printerHourCost(form)
  const technologyOptions = PRINTER_TECHNOLOGIES.includes(
    form.technology as (typeof PRINTER_TECHNOLOGIES)[number],
  )
    ? PRINTER_TECHNOLOGIES
    : [form.technology, ...PRINTER_TECHNOLOGIES]

  return (
    <>
      <label className="field">
        <span>Производитель</span>
        <input
          className="input"
          value={form.manufacturer}
          onChange={(event) => set('manufacturer', event.target.value)}
          placeholder="Например: Flashforge"
        />
      </label>
      <label className="field">
        <span>Название</span>
        <input
          className="input"
          value={form.name}
          onChange={(event) => set('name', event.target.value)}
          placeholder="Например: Adventurer 5M"
        />
      </label>
      <label className="field">
        <span>Технология</span>
        <select
          className="select"
          value={form.technology}
          onChange={(event) => set('technology', event.target.value)}
        >
          {technologyOptions.map((technology) => (
            <option key={technology} value={technology}>
              {technology}
            </option>
          ))}
        </select>
      </label>
      <label className="check-inline printer-check">
        <input
          type="checkbox"
          checked={form.multicolor}
          onChange={(event) => set('multicolor', event.target.checked)}
        />
        <span>Мультицвет</span>
      </label>
      <label className="field">
        <span>Система мультицвета</span>
        <input
          className="input"
          value={form.multicolor_system}
          onChange={(event) => set('multicolor_system', event.target.value)}
          placeholder="AMS, MMU, IDEX…"
        />
      </label>
      <label className="field">
        <span>Кол-во цветов</span>
        <input
          className="input"
          type="number"
          min={1}
          max={64}
          value={form.color_count}
          onChange={(event) => set('color_count', Number(event.target.value) || 1)}
        />
      </label>
      <label className="check-inline printer-check">
        <input
          type="checkbox"
          checked={form.tool_changer}
          onChange={(event) => set('tool_changer', event.target.checked)}
        />
        <span>Tool Changer</span>
      </label>
      <label className="field">
        <span>Кол-во сопел</span>
        <input
          className="input"
          type="number"
          min={1}
          max={16}
          value={form.nozzle_count}
          onChange={(event) => set('nozzle_count', Number(event.target.value) || 1)}
        />
      </label>
      <label className="field">
        <span>Ш (мм)</span>
        <input
          className="input"
          type="number"
          min={20}
          max={2000}
          value={form.build_x}
          onChange={(event) => set('build_x', Number(event.target.value) || 0)}
        />
      </label>
      <label className="field">
        <span>Г (мм)</span>
        <input
          className="input"
          type="number"
          min={20}
          max={2000}
          value={form.build_y}
          onChange={(event) => set('build_y', Number(event.target.value) || 0)}
        />
      </label>
      <label className="field">
        <span>В (мм)</span>
        <input
          className="input"
          type="number"
          min={20}
          max={2000}
          value={form.build_z}
          onChange={(event) => set('build_z', Number(event.target.value) || 0)}
        />
      </label>
      <label className="field">
        <span>Макс. температура сопла (°C)</span>
        <input
          className="input"
          type="number"
          min={0}
          max={500}
          value={form.max_nozzle_temp_c ?? ''}
          onChange={(event) =>
            set(
              'max_nozzle_temp_c',
              event.target.value === '' ? null : Number(event.target.value),
            )
          }
        />
      </label>
      <label className="check-inline printer-check">
        <input
          type="checkbox"
          checked={form.enclosed}
          onChange={(event) => set('enclosed', event.target.checked)}
        />
        <span>Закрытая камера</span>
      </label>
      <label className="check-inline printer-check">
        <input
          type="checkbox"
          checked={form.chamber_heater}
          onChange={(event) => set('chamber_heater', event.target.checked)}
        />
        <span>Подогрев камеры</span>
      </label>
      <label className="field">
        <span>Потребляемая мощность, Вт</span>
        <input
          className="input"
          type="number"
          min={0}
          max={5000}
          value={form.power_w}
          onChange={(event) => set('power_w', Number(event.target.value) || 0)}
        />
      </label>
      <label className="field">
        <span>Электроэнергия, ₽/кВт·ч</span>
        <input
          className="input"
          type="number"
          min={0}
          max={100}
          step={0.01}
          value={form.electricity_price_per_kwh}
          onChange={(event) =>
            set('electricity_price_per_kwh', Number(event.target.value) || 0)
          }
        />
      </label>
      <label className="field">
        <span>Амортизация, ₽/ч</span>
        <input
          className="input"
          type="number"
          min={0}
          max={10000}
          step={0.01}
          value={form.depreciation_per_hour}
          onChange={(event) => set('depreciation_per_hour', Number(event.target.value) || 0)}
        />
      </label>
      <label className="field">
        <span>Обслуживание, ₽/ч</span>
        <input
          className="input"
          type="number"
          min={0}
          max={10000}
          step={0.01}
          value={form.maintenance_per_hour}
          onChange={(event) => set('maintenance_per_hour', Number(event.target.value) || 0)}
        />
      </label>
      <label className="field">
        <span>Прочие расходы, ₽/ч</span>
        <input
          className="input"
          type="number"
          min={0}
          max={10000}
          step={0.01}
          value={form.other_per_hour}
          onChange={(event) => set('other_per_hour', Number(event.target.value) || 0)}
        />
      </label>
      <div className="field printer-hour-cost">
        <span>Стоимость часа работы</span>
        <strong>{hourCost.toLocaleString('ru-RU', { maximumFractionDigits: 2 })} ₽/ч</strong>
        <small className="hint">Электроэнергия + амортизация + обслуживание + прочее</small>
      </div>
      <label className="field">
        <span>Часов в день</span>
        <input
          className="input"
          type="number"
          min={0}
          max={24}
          value={form.hours_per_day}
          onChange={(event) => set('hours_per_day', Number(event.target.value) || 0)}
        />
      </label>
      <label className="field field-wide">
        <span>Комментарий</span>
        <input
          className="input"
          value={form.notes}
          onChange={(event) => set('notes', event.target.value)}
        />
      </label>
      <div className="field field-wide">
        <span>Доступные материалы</span>
        {materials.length ? (
          <div className="chip-row">
            {materials.map((code) => {
              const material = FALLBACK_CATALOG.materials.find((item) => item.code === code)
              return (
                <span className="chip is-static" key={code}>
                  {material?.label ?? code}
                </span>
              )
            })}
          </div>
        ) : (
          <span className="hint">Для этой технологии в каталоге пока нет материалов.</span>
        )}
        <span className="hint">
          Материалы подбираются автоматически по технологии, температуре сопла и камере.
        </span>
      </div>
      <label className="check-inline field-wide">
        <input
          type="checkbox"
          checked={form.is_active}
          onChange={(event) => set('is_active', event.target.checked)}
        />
        <span>Принтер активен и доступен для заявок</span>
      </label>
    </>
  )
}
