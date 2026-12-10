import { useMemo } from 'react'
import spoolSvg from '../../assets/filament-spool.svg?raw'

/** Цвет нити в исходной иконке: остальные детали катушки не перекрашиваем. */
const FILAMENT_COLOR = '#fd7706'
const HEX_COLOR = /^#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/i

const srcCache = new Map<string, string>()

export function filamentSpoolSrc(hex: string): string {
  const color = HEX_COLOR.test(hex.trim()) ? hex.trim() : FILAMENT_COLOR
  const cached = srcCache.get(color)
  if (cached) return cached

  const svg = spoolSvg.replaceAll(FILAMENT_COLOR, color)
  const src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
  srcCache.set(color, src)
  return src
}

export function FilamentSpool({
  color,
  size = 32,
  className,
  title,
}: {
  color: string
  size?: number
  className?: string
  title?: string
}) {
  const src = useMemo(() => filamentSpoolSrc(color), [color])
  return (
    <img
      className={`filament-spool${className ? ` ${className}` : ''}`}
      src={src}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      title={title}
      draggable={false}
    />
  )
}
