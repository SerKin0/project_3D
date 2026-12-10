import type { ModelFile, Printer } from '../types'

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
