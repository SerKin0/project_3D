import { softwareLogo, type Software } from '../../data/software'

interface Props {
  software?: Software
  name?: string
  size?: number
  className?: string
}

export function SoftwareLogo({ software, name, size = 18, className }: Props) {
  if (!software) return null
  const logo = softwareLogo(software)
  if (logo) {
    return (
      <img
        src={logo}
        alt=""
        width={size}
        height={size}
        loading="lazy"
        className={`software-logo${className ? ` ${className}` : ''}`}
      />
    )
  }
  const label = (software.name || name || '').trim()
  const fallback = label.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase()
  return (
    <span
      className={`software-logo software-logo-fallback${className ? ` ${className}` : ''}`}
      style={{ width: size, height: size, fontSize: Math.max(8, Math.round(size * 0.38)) }}
      aria-hidden="true"
    >
      {fallback || '?'}
    </span>
  )
}
