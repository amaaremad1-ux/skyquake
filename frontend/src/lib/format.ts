export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  const abs = Math.abs(value)
  if (abs !== 0 && (abs >= 1e9 || abs < 1e-3)) {
    return value.toExponential(Math.min(3, digits))
  }
  return value.toLocaleString(undefined, { maximumFractionDigits: digits })
}

export function formatInt(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return Math.round(value).toLocaleString()
}

export function formatPercent(value: number | null | undefined, digits = 1, alreadyPercent = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  const scaled = alreadyPercent ? value : value * 100
  return `${scaled.toFixed(digits)}%`
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)))
  return `${(bytes / Math.pow(1024, index)).toFixed(index === 0 ? 0 : 1)} ${units[index]}`
}

export function formatDate(value: string | null | undefined, withTime = true): string {
  if (!value) return '—'
  const normalized = value.endsWith('Z') || /[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`
  const date = new Date(normalized)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  })
}

export function formatDateShort(value: string | null | undefined): string {
  if (!value) return '—'
  const normalized = value.endsWith('Z') ? value : `${value}Z`
  const date = new Date(normalized)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: '2-digit' })
}

export function titleCase(value: string): string {
  return value
    .replaceAll('_', ' ')
    .replaceAll('-', ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value))
}

export function labelTone(label: string): string {
  if (label === 'REAL') return 'ok'
  if (label === 'SYNTHETIC') return 'synthetic'
  return 'neutral'
}

export function shortHash(hash: string | null | undefined, length = 12): string {
  if (!hash) return '—'
  return hash.length > length ? `${hash.slice(0, length)}…` : hash
}

export function sortedEntries(record: Record<string, number> | null | undefined): [string, number][] {
  if (!record) return []
  return Object.entries(record).sort((a, b) => b[1] - a[1])
}

export function safeJson(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}
