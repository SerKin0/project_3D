import type { ModelFile, Printer, PrinterInput } from '../types'
import { FALLBACK_CATALOG } from './materials'

export const PRINTER_TECHNOLOGIES = [
  'FDM',
  'FFF',
  'SLA',
  'DLP',
  'LCD',
  'SLS',
  'SLM',
  'MJF',
  'PolyJet',
  'LOM',
] as const

export function derivePrinterMaterials(
  technology: string,
  maxNozzleTempC: number | null,
  enclosed: boolean,
  chamberHeater: boolean,
): string[] {
  const tech = (technology || 'FDM').trim().toUpperCase()
  if (tech === 'FDM' || tech === 'FFF') {
    return FALLBACK_CATALOG.materials
      .filter(
        (material) =>
          material.code !== 'RESIN' &&
          material.nozzle_temp_c != null &&
          (!material.chamber_required || enclosed || chamberHeater) &&
          (maxNozzleTempC == null || material.nozzle_temp_c <= maxNozzleTempC),
      )
      .map((material) => material.code)
  }
  if (['SLA', 'DLP', 'LCD', 'POLYJET'].includes(tech)) {
    return FALLBACK_CATALOG.materials.some((material) => material.code === 'RESIN')
      ? ['RESIN']
      : []
  }
  if (tech === 'SLS' || tech === 'MJF') {
    return ['PA', 'TPU', 'PC'].filter((code) =>
      FALLBACK_CATALOG.materials.some((material) => material.code === code),
    )
  }
  return []
}

export function printerHourCost(
  form: Pick<
    PrinterInput,
    | 'power_w'
    | 'electricity_price_per_kwh'
    | 'depreciation_per_hour'
    | 'maintenance_per_hour'
    | 'other_per_hour'
  >,
): number {
  const value =
    ((Number(form.power_w) || 0) / 1000) * (Number(form.electricity_price_per_kwh) || 0) +
    (Number(form.depreciation_per_hour) || 0) +
    (Number(form.maintenance_per_hour) || 0) +
    (Number(form.other_per_hour) || 0)
  return Math.round(value * 100) / 100
}

export interface FitResult {
  fits: boolean
  materialOk: boolean
  reasons: string[]
}

function dims(bbox: number[]): string {
  return bbox.map((value) => Math.round(value * 10) / 10).join('×')
}

/** Повторяет серверную проверку: материалы + габариты с учётом поворота. */
export function printerFit(
  printer: Printer,
  files: Pick<ModelFile, 'bbox' | 'orig_filename'>[],
  materials: string[],
): FitResult {
  const reasons: string[] = []
  const materialOk = materials.every((material) => printer.materials.includes(material))
  for (const material of materials) {
    if (!printer.materials.includes(material)) reasons.push(`нет материала ${material}`)
  }

  let sizeOk = true
  for (const file of files) {
    if (!file.bbox || file.bbox.length !== 3) continue
    const part = [...file.bbox].sort((a, b) => a - b)
    const build = [printer.build_x, printer.build_y, printer.build_z].sort((a, b) => a - b)
    if (part.some((value, index) => value > build[index] + 0.5)) {
      sizeOk = false
      reasons.push(`${file.orig_filename} (${dims(file.bbox)} мм) больше стола`)
    }
  }
  return { fits: materialOk && sizeOk, materialOk, reasons }
}

export function printerSizeLabel(printer: Printer): string {
  return `${printer.build_x}×${printer.build_y}×${printer.build_z} мм`
}
